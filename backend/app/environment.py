"""Discrete rescue mission shared by single and cooperative responders."""

from dataclasses import dataclass
import random

from .maps import Difficulty, MOVES, SCENARIOS, benchmark_deadline, fixed_layout, generate, initial_rescue_ticks, solvable

ACTIONS = ("UP", "DOWN", "LEFT", "RIGHT", "RESCUE", "WAIT")
BASE = SCENARIOS[0].spawn
CHANGE_INTERVAL = 5


SEVERITIES = ("Stable", "Serious", "Critical")
RESCUE_REWARD = dict(zip(SEVERITIES, (50, 65, 80)))
MOVE, BLOCKED, HAZARD, INVALID_RESCUE = -1, -5, -10, -5
EXPIRATION, FULL_SUCCESS, TIMEOUT = -60, 100, -25


@dataclass
class Victim:
    id: int
    position: tuple
    severity: str
    deadline: int
    status: str = "Waiting"
    resolved_at: int | None = None

    def remaining(self, tick):
        return max(0, self.deadline - (tick if self.resolved_at is None else self.resolved_at))

    def snapshot(self, tick):
        left = self.remaining(tick)
        return dict(id=self.id, position=list(self.position), severity=self.severity,
                    initial_deadline=self.deadline, remaining_time=left,
                    health=round(100 * left / self.deadline, 1), status=self.status,
                    rescued=self.status == "Rescued")


class RescueEnvironment:
    def __init__(self, scenario=0, seed=None, *, map_type="fixed", start=None):
        if map_type not in ("fixed", "random", "dynamic"):
            raise ValueError("map_type must be fixed, random or dynamic")
        self.map_type = map_type
        self.start = start
        self.seed = seed
        self.reset(scenario)

    def reset(self, scenario=None, seed=None):
        if scenario is None:
            scenario = self.scenario
        if isinstance(scenario, Difficulty):
            spec = scenario
        elif type(scenario) is int and 0 <= scenario < len(SCENARIOS):
            spec = SCENARIOS[scenario]
        else:
            raise ValueError("Expected a difficulty or valid scenario ID")
        seed = self.seed if seed is None else seed
        if seed is not None and type(seed) is not int:
            raise ValueError("Seed must be an integer")
        if seed is None and self.map_type != "fixed":
            # Keep reset replayable even when the caller requested a fresh random map.
            seed = random.SystemRandom().getrandbits(32)
        start = spec.spawn if self.start is None else tuple(self.start)
        if len(start) != 2 or any(type(n) is not int for n in start) or not spec.contains(start):
            raise ValueError("Invalid robot start")
        rng = random.Random(seed)
        layout = (fixed_layout(spec, start) if self.map_type == "fixed"
                  else generate(spec, rng, start))

        self.scenario, self.spec, self.seed, self.rng = scenario, spec, seed, rng
        self.layout = layout
        self.occupied = set()
        self.robot_collision = False
        self.position = start
        self.walls, self.hazards = set(layout.walls), set(layout.hazards)
        self.moving = {}
        if self.map_type == "dynamic":
            for kind, cells in (("wall", self.walls), ("hazard", self.hazards)):
                if cells:
                    self.moving[kind] = rng.choice(sorted(cells))
        self._encode_map()
        # A full rescue tour fits before even the earliest deadline. The validator
        # supplies only its length; policies never receive a route.
        earliest = initial_rescue_ticks(spec, layout)
        attributes = random.Random(2026 if self.map_type == "fixed" else seed)
        self.victims = []
        for i, cell in enumerate(layout.victims):
            rank = attributes.randrange(len(SEVERITIES))
            slack = (spec.limit - earliest) * (3 - rank) // 4
            deadline = earliest + slack + attributes.randrange(1 + spec.limit // 12)
            self.victims.append(Victim(i + 1, cell, SEVERITIES[rank], deadline))
        if self.map_type == "fixed":
            bound = benchmark_deadline(spec, layout, tuple(SEVERITIES.index(v.severity) for v in self.victims),
                                       tuple(v.deadline for v in self.victims))
            if bound:
                i, deadline = bound
                self.victims[i].deadline = min(self.victims[i].deadline, deadline)
        self.steps = self.blocked = self.invalid_actions = self.hazard_visits = 0
        self.total_reward = self.energy_used = 0.0
        self.terminated = self.truncated = False
        self.last_event = "Mission ready"
        self.path = [start]
        self.changes = []
        return self.snapshot()

    @property
    def done(self):
        return self.terminated or self.truncated

    def _encode_map(self):
        def bitmap(cells):
            return sum(1 << (r * self.spec.columns + c) for r, c in cells)

        self.map_key = (self.spec.rows, self.spec.columns, self.spec.slip,
                        self.layout.victims, bitmap(self.walls), bitmap(self.hazards),
                        self.map_type, self.moving.get("wall"), self.moving.get("hazard"),
                        self.layout.start if self.moving else None)

    def state(self):
        phase = self.steps % CHANGE_INTERVAL if self.moving else 0
        return (self.map_key, self.position, self.rescued_mask, self.spec.limit - self.steps, phase,
                tuple((v.severity, v.deadline, v.status, v.resolved_at) for v in self.victims))

    @property
    def rescued_mask(self):
        return sum(1 << i for i, v in enumerate(self.victims) if v.status == "Rescued")

    def victim_key(self):
        # Four time bands, signed directions and stable victim order.
        row, col = self.position
        key = [min(3, 4 * (self.spec.limit - self.steps) // self.spec.limit)]
        for v in self.victims:
            dr, dc = v.position[0] - row, v.position[1] - col
            direction = 3 * ((dr > 0) - (dr < 0) + 1) + (dc > 0) - (dc < 0) + 1
            urgency = min(3, 4 * v.remaining(self.steps) // v.deadline)
            state = 4 if v.status == "Rescued" else 5 if v.status == "Expired" else urgency
            key.append((SEVERITIES.index(v.severity) * 6 + state) * 9 + direction)
        return tuple(key)

    def _victim_bit(self):
        for index, cell in enumerate(self.layout.victims):
            if cell == self.position and self.victims[index].status == "Waiting":
                return 1 << index
        return 0

    def allowed_actions(self):
        actions = [0, 1, 2, 3, 5]
        if self._victim_bit():
            actions.append(4)
        return actions

    def _change_map(self):
        remaining = [cell for i, cell in enumerate(self.layout.victims)
                     if self.victims[i].status == "Waiting"]
        budget = self.spec.limit - self.steps
        for kind, old in self.moving.items():
            occupied = self.walls | self.hazards | set(self.layout.victims) | self.occupied
            occupied.update((self.position, self.layout.start))
            candidates = [(r, c) for r in range(self.spec.rows) for c in range(self.spec.columns)
                          if (r, c) not in occupied]
            self.rng.shuffle(candidates)
            for new in candidates[:8]:
                if kind == "wall":
                    proposed = (self.walls - {old}) | {new}
                    row, col = self.position
                    neighbors = [(row + dr, col + dc) for dr, dc in MOVES]
                    if not any(self.spec.contains(n) and n not in proposed for n in neighbors):
                        continue
                    if not solvable(self.spec, self.position, proposed, remaining, budget):
                        continue
                    if any(not solvable(self.spec, cell, proposed, remaining, budget)
                           for cell in self.occupied):
                        continue
                    self.walls = proposed
                else:
                    # Hazards are always traversable and cannot exhaust the battery.
                    self.hazards.remove(old)
                    self.hazards.add(new)
                self.moving[kind] = new
                self.changes.append({"step": self.steps, "kind": kind,
                                     "from": list(old), "to": list(new)})
                break
        self._encode_map()

    def metrics(self):
        rescued = self.rescued_mask.bit_count()
        full = rescued == len(self.victims)
        outcome = "Active"
        if self.done:
            outcome = "Full success" if full else "Partial rescue" if rescued else "Complete failure"
        counts = {}
        for severity in SEVERITIES:
            group = [v for v in self.victims if v.severity == severity]
            counts[severity] = (sum(v.status == "Rescued" for v in group), len(group))
        return {
            "rescue_tick_sum": sum(v.resolved_at for v in self.victims if v.status == "Rescued"),
            "outcome": outcome, "victim_rescue_rate": rescued / len(self.victims),
            "severity_counts": counts, "expired_count": sum(v.status == "Expired" for v in self.victims),
            "difficulty": self.spec.name, "steps": self.steps,
            "total_reward": self.total_reward, "energy_used": self.energy_used,
            "rescued_count": rescued, "remaining_victims": sum(v.status == "Waiting" for v in self.victims),
            "hazards_encountered": self.hazard_visits, "blocked_movements": self.blocked,
            "invalid_actions": self.invalid_actions, "success": full,
            "change_count": len(self.changes),
        }

    def snapshot(self):
        """Return a detached, JSON-ready observation of the entire current mission."""
        return {
            **self.metrics(),
            "scenario": self.spec.name, "map_type": self.map_type,
            "dimensions": [self.spec.rows, self.spec.columns],
            "slip_probability": self.spec.slip,
            "change_interval": CHANGE_INTERVAL if self.moving else None,
            "base": list(self.layout.start), "position": list(self.position),
            "walls": list(map(list, sorted(self.walls))),
            "hazards": list(map(list, sorted(self.hazards))),
            "dynamic_entities": {kind: list(cell) for kind, cell in self.moving.items()},
            "changes": [{**e, "from": e["from"][:], "to": e["to"][:]} for e in self.changes],
            "victims": [v.snapshot(self.steps) for v in self.victims],
            "step_limit": self.spec.limit, "remaining_steps": self.spec.limit - self.steps,
            "terminated": self.terminated, "truncated": self.truncated, "done": self.done,
            "last_event": self.last_event, "path": list(map(list, self.path)),
        }

    def _move(self, direction):
        if self.spec.slip and self.rng.random() < self.spec.slip:
            direction = self.rng.choice([i for i in range(4) if i != direction])
            self.last_event = f"Slip: {ACTIONS[direction].lower()}"
        dr, dc = MOVES[direction]
        target = self.position[0] + dr, self.position[1] + dc
        self.robot_collision = target in self.occupied
        if self.robot_collision or not self.spec.contains(target) or target in self.walls:
            self.blocked += 1
            self.invalid_actions += 1
            self.last_event = "Robot collision" if self.robot_collision else "Blocked route"
            return BLOCKED, 1
        self.position = target
        if target in self.hazards:
            self.hazard_visits += 1
            self.last_event = "Hazard encountered"
            return HAZARD, 3
        return MOVE, 1

    def advance(self, action):
        """Apply one policy action and return its reward without copying the full map."""
        if self.done:
            raise RuntimeError("Mission has ended. Reset before taking another step.")
        if not isinstance(action, str) or action.upper() not in ACTIONS:
            raise ValueError(f"Action must be one of {', '.join(ACTIONS)}")
        action = action.upper()
        prior_position = self.path[-2] if len(self.path) > 1 else None
        waiting = [v for v in self.victims if v.status == "Waiting"]
        target = min(waiting, key=lambda v: (v.remaining(self.steps) - abs(v.position[0]-self.position[0]) - abs(v.position[1]-self.position[1]), -SEVERITIES.index(v.severity))) if waiting else None
        before_distance = (abs(target.position[0]-self.position[0]) + abs(target.position[1]-self.position[1])) if target else 0
        shaping = 0
        self.robot_collision = False
        self.steps += 1
        self.last_event = action.title()
        if action == "WAIT":
            reward, energy = MOVE, 0.5
            shaping -= 6
        elif action == "RESCUE":
            bit = self._victim_bit()
            energy = 2
            if bit:
                victim = self.victims[bit.bit_length() - 1]
                victim.status, victim.resolved_at = "Rescued", self.steps
                reward = RESCUE_REWARD[victim.severity]
                if target is not None and victim is not target:
                    distance = abs(target.position[0]-self.position[0]) + abs(target.position[1]-self.position[1])
                    if target.remaining(self.steps) <= distance + 5:
                        shaping -= 80
                self.last_event = f"Victim {bit.bit_length()} rescued"
            else:
                reward = INVALID_RESCUE
                self.invalid_actions += 1
                self.last_event = "No unrescued victim here"
        else:
            reward, energy = self._move(ACTIONS.index(action))
            if target:
                after_distance = abs(target.position[0]-self.position[0]) + abs(target.position[1]-self.position[1])
                shaping += 3 * (before_distance - after_distance)
            if prior_position is not None and self.position == prior_position:
                shaping -= 4

        self.energy_used += energy
        self.path.append(self.position)
        for victim in self.victims:
            if victim.status == "Waiting" and self.steps >= victim.deadline:
                victim.status, victim.resolved_at = "Expired", self.steps
                reward += EXPIRATION
                self.last_event += f"; victim {victim.id} expired"
        if self.rescued_mask.bit_count() == self.spec.victim_count:
            self.terminated = True
            reward += FULL_SUCCESS
            self.last_event = "Mission completed: all victims rescued"
        elif self.steps >= self.spec.limit:
            self.truncated = True
            reward += TIMEOUT
            self.last_event = "Mission time limit reached"
        elif all(v.status != "Waiting" for v in self.victims):
            self.terminated = True
        elif self.moving and self.steps % CHANGE_INTERVAL == 0:
            self._change_map()
        self.total_reward += reward
        self.learning_reward = reward + shaping
        return reward

    def step(self, action):
        reward = self.advance(action)
        return {"action": action.upper(), "reward": reward, "terminated": self.terminated,
                "truncated": self.truncated, "mission": self.snapshot()}
