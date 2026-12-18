"""Single-responder V3 environment with full observations and tabular state keys."""

import random

from .maps import Difficulty, MOVES, SCENARIOS, fixed_layout, generate, solvable

ACTIONS = ("UP", "DOWN", "LEFT", "RIGHT", "RESCUE", "WAIT")
BASE = SCENARIOS[0].spawn
CHANGE_INTERVAL = 5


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
        self.rescued_mask = 0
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
        return (self.map_key, self.position, self.rescued_mask, self.spec.limit - self.steps, phase)

    def _victim_bit(self):
        for index, cell in enumerate(self.layout.victims):
            if cell == self.position:
                return 1 << index
        return 0

    def allowed_actions(self):
        actions = [0, 1, 2, 3, 5]
        if self._victim_bit() & ~self.rescued_mask:
            actions.append(4)
        return actions

    def _change_map(self):
        remaining = [cell for i, cell in enumerate(self.layout.victims)
                     if not self.rescued_mask & (1 << i)]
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
        return {
            "difficulty": self.spec.name, "steps": self.steps,
            "total_reward": self.total_reward, "energy_used": self.energy_used,
            "rescued_count": rescued, "remaining_victims": self.spec.victim_count - rescued,
            "hazards_encountered": self.hazard_visits, "blocked_movements": self.blocked,
            "invalid_actions": self.invalid_actions, "success": self.terminated,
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
            "victims": [{"position": list(cell), "rescued": bool(self.rescued_mask & (1 << i))}
                        for i, cell in enumerate(self.layout.victims)],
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
            return -5, 1
        self.position = target
        if target in self.hazards:
            self.hazard_visits += 1
            self.last_event = "Hazard encountered"
            return -10, 3
        return -1, 1

    def advance(self, action):
        """Apply one policy action and return its reward without copying the full map."""
        if self.done:
            raise RuntimeError("Mission has ended. Reset before taking another step.")
        if not isinstance(action, str) or action.upper() not in ACTIONS:
            raise ValueError(f"Action must be one of {', '.join(ACTIONS)}")
        action = action.upper()
        self.robot_collision = False
        self.steps += 1
        self.last_event = action.title()
        if action == "WAIT":
            reward, energy = -1, 0.5
        elif action == "RESCUE":
            bit = self._victim_bit()
            energy = 2
            if bit and not self.rescued_mask & bit:
                self.rescued_mask |= bit
                reward = 50
                self.last_event = f"Victim {bit.bit_length()} rescued"
            else:
                reward = -5
                self.invalid_actions += 1
                self.last_event = "No unrescued victim here"
        else:
            reward, energy = self._move(ACTIONS.index(action))

        self.energy_used += energy
        self.path.append(self.position)
        if self.rescued_mask.bit_count() == self.spec.victim_count:
            self.terminated = True
            reward += 100
            self.last_event = "Mission completed: all victims rescued"
        elif self.steps >= self.spec.limit:
            self.truncated = True
            reward -= 25
            self.last_event = "Mission time limit reached"
        elif self.moving and self.steps % CHANGE_INTERVAL == 0:
            self._change_map()
        self.total_reward += reward
        return reward

    def step(self, action):
        reward = self.advance(action)
        return {"action": action.upper(), "reward": reward, "terminated": self.terminated,
                "truncated": self.truncated, "mission": self.snapshot()}
