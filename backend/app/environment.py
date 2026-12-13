"""Small stochastic grid environment for the rescue project."""

from collections import deque
from dataclasses import dataclass
from functools import lru_cache
import random


ACTIONS = ("UP", "DOWN", "LEFT", "RIGHT", "RESCUE", "WAIT")
MOVES = ((-1, 0), (1, 0), (0, -1), (0, 1))
SIZE = 5
BASE = (4, 0)


@dataclass(frozen=True)
class Scenario:
    name: str
    walls: tuple
    hazards: tuple
    victims: tuple
    energy: int
    limit: int
    slip: float


SCENARIOS = (
    Scenario("Easy", ((2, 2), (3, 2)), ((1, 2),), ((0, 1), (1, 4)), 32, 30, 0.02),
    Scenario("Medium", ((1, 1), (2, 1), (2, 2), (3, 3)), ((0, 2), (2, 3), (3, 1)), ((0, 4), (1, 2)), 30, 28, 0.06),
    Scenario("Hard", ((0, 2), (1, 2), (2, 2), (3, 0)), ((2, 1), (4, 2), (1, 3), (2, 4)), ((0, 4), (0, 0)), 38, 34, 0.10),
    Scenario("Changed (unseen)", ((1, 0), (1, 1), (2, 3), (3, 3)), ((2, 1), (3, 2), (0, 3)), ((0, 4), (2, 0)), 30, 28, 0.08),
)
SCENARIO_BY_NAME = {scenario.name.lower(): index for index, scenario in enumerate(SCENARIOS)}


def _inside(position):
    return 0 <= position[0] < SIZE and 0 <= position[1] < SIZE


def _neighbor(position, action):
    dr, dc = MOVES[action]
    return position[0] + dr, position[1] + dc


def _reachable_positions(scenario):
    reached = {BASE}
    queue = deque([BASE])
    while queue:
        position = queue.popleft()
        for action in range(4):
            target = _neighbor(position, action)
            if _inside(target) and target not in scenario.walls and target not in reached:
                reached.add(target)
                queue.append(target)
    return reached


for _scenario in SCENARIOS:
    if not set(_scenario.victims).issubset(_reachable_positions(_scenario)):
        raise ValueError(f"Scenario {_scenario.name!r} contains an unreachable victim")


@lru_cache(maxsize=None)
def distance(scenario_id, start, end):
    scenario = SCENARIOS[scenario_id]
    queue = deque([(start, 0)])
    seen = {start}
    while queue:
        position, steps = queue.popleft()
        if position == end:
            return steps
        for action in range(4):
            target = _neighbor(position, action)
            if _inside(target) and target not in scenario.walls and target not in seen:
                seen.add(target)
                queue.append((target, steps + 1))
    return SIZE * SIZE


@lru_cache(maxsize=100_000)
def potential(state):
    scenario_id, row, column, rescued_mask, _energy, _time = state
    remaining = [victim for index, victim in enumerate(SCENARIOS[scenario_id].victims) if not rescued_mask & (1 << index)]
    if not remaining:
        return 0.0
    position = (row, column)
    route_distance = min(
        distance(scenario_id, position, first)
        + sum(distance(scenario_id, first, other) for other in remaining if other != first)
        for first in remaining
    )
    return -3.0 * (route_distance + len(remaining))


class RescueEnvironment:
    """Finite-horizon rescue mission with movement slip, hazards, and two victims."""

    def __init__(self, scenario=0, seed=None):
        self.rng = random.Random(seed)
        self.reset(scenario=scenario)

    @property
    def spec(self):
        return SCENARIOS[self.scenario]

    def reset(self, scenario=None, seed=None):
        if scenario is not None:
            if not isinstance(scenario, int) or isinstance(scenario, bool):
                raise ValueError("Scenario must be an integer ID")
            self.scenario = scenario
        if not isinstance(self.scenario, int) or isinstance(self.scenario, bool) or self.scenario not in range(len(SCENARIOS)):
            raise ValueError("Unknown scenario")
        if seed is not None:
            self.rng.seed(seed)
        self.position = BASE
        self.rescued_mask = 0
        self.energy = self.spec.energy
        self.steps = 0
        self.total_reward = 0.0
        self.hazards = 0
        self.invalid_actions = 0
        self.done = False
        self.last_event = "Mission ready"
        self.path = [self.position]
        return self.snapshot()

    def state(self):
        return (self.scenario, *self.position, self.rescued_mask, self.energy, self.spec.limit - self.steps)

    def allowed_actions(self):
        actions = [0, 1, 2, 3, 5]
        if self.position in self.spec.victims:
            victim_index = self.spec.victims.index(self.position)
            if not self.rescued_mask & (1 << victim_index):
                actions.append(4)
        return actions

    def snapshot(self):
        return {
            "scenario": self.spec.name,
            "dimensions": [SIZE, SIZE],
            "base": list(BASE),
            "position": list(self.position),
            "walls": [list(point) for point in self.spec.walls],
            "hazards": [list(point) for point in self.spec.hazards],
            "victims": [
                {"position": list(point), "rescued": bool(self.rescued_mask & (1 << index))}
                for index, point in enumerate(self.spec.victims)
            ],
            "energy": self.energy,
            "max_energy": self.spec.energy,
            "steps": self.steps,
            "step_limit": self.spec.limit,
            "remaining_steps": self.spec.limit - self.steps,
            "rescued_count": self.rescued_mask.bit_count(),
            "success": self.rescued_mask == (1 << len(self.spec.victims)) - 1,
            "done": self.done,
            "total_reward": self.total_reward,
            "hazards_encountered": self.hazards,
            "invalid_actions": self.invalid_actions,
            "last_event": self.last_event,
            "path": [list(point) for point in self.path],
        }

    def step(self, action):
        if self.done:
            raise RuntimeError("Mission has ended; reset it before taking another step")
        if not isinstance(action, str) or action.upper() not in ACTIONS:
            raise ValueError(f"Action must be one of: {', '.join(ACTIONS)}")

        action_id = ACTIONS.index(action.upper())
        self.steps += 1
        energy_cost = 1
        reward = -1.0
        event = action.upper().title()

        if action_id < 4:
            actual_action = action_id
            if self.rng.random() < self.spec.slip:
                actual_action = self.rng.choice([item for item in range(4) if item != action_id])
                event = f"Slip: {ACTIONS[actual_action].lower()}"
            target = _neighbor(self.position, actual_action)
            if not _inside(target) or target in self.spec.walls:
                reward -= 3
                self.invalid_actions += 1
                event = "Blocked route"
            else:
                self.position = target
                if target in self.spec.hazards:
                    energy_cost += 2
                    reward -= 6
                    self.hazards += 1
                    event = "Hazard encountered"
        elif action_id == 4:
            if self.position in self.spec.victims:
                victim_index = self.spec.victims.index(self.position)
                if not self.rescued_mask & (1 << victim_index):
                    self.rescued_mask |= 1 << victim_index
                    reward += 35
                    event = f"Victim {victim_index + 1} rescued"
                else:
                    reward -= 5
                    self.invalid_actions += 1
                    event = "Victim already rescued"
            else:
                reward -= 5
                self.invalid_actions += 1
                event = "No unrescued victim here"

        self.energy = max(0, self.energy - energy_cost)
        self.path.append(self.position)
        success = self.rescued_mask == (1 << len(self.spec.victims)) - 1
        terminated = success or self.energy == 0
        truncated = not terminated and self.steps >= self.spec.limit
        if success:
            reward += 45
            event = "Mission completed: both victims rescued"
        elif terminated:
            reward -= 25
            event = "Energy exhausted"
        elif truncated:
            reward -= 25
            event = "Mission time limit reached"
        self.done = terminated or truncated
        self.total_reward += reward
        self.last_event = event
        return {"action": action.upper(), "reward": reward, "terminated": terminated, "truncated": truncated, "mission": self.snapshot()}
