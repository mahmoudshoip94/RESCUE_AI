"""Tabular control. The environment's full observation remains independent of these keys."""

from collections import defaultdict
import math
import random

from .environment import ACTIONS, MOVES, SEVERITIES

STATE_VERSION = "general-v5"
ZERO = (0.0,) * len(ACTIONS)
SEVERITY_RANK = {name: i for i, name in enumerate(SEVERITIES)}


def encode(env, representation=STATE_VERSION):
    if representation == STATE_VERSION:
        waiting = [v for v in env.victims if v.status == "Waiting"]
        row, col = env.position
        terrain = tuple(int(not env.spec.contains((row+dr, col+dc)) or (row+dr, col+dc) in env.walls) for dr, dc in MOVES)
        horizon = (tuple(int(not env.spec.contains((row+2*dr, col+2*dc)) or (row+2*dr, col+2*dc) in env.walls) for dr, dc in MOVES)
                   if env.map_type == "fixed" else (0, 0, 0, 0))
        previous = env.path[-2] if len(env.path) > 1 else env.position
        last_move = (max(-1, min(1, row-previous[0])), max(-1, min(1, col-previous[1])))
        location = (row, col) if env.map_type == "fixed" else (-1, -1)
        if not waiting:
            return (0, 0, 0, 0, 0, *terrain, *horizon, 0, *last_move, *location)
        # Share values between layouts: urgency, severity and relative target geometry.
        target = min(waiting, key=lambda v: (v.remaining(env.steps) - abs(v.position[0]-row) - abs(v.position[1]-col), -SEVERITY_RANK[v.severity]))
        dr, dc = target.position[0]-row, target.position[1]-col
        return (min(3, len(waiting)), max(-2, min(2, dr)), max(-2, min(2, dc)),
                min(3, (abs(dr)+abs(dc))//4), min(2, target.remaining(env.steps)//10),
                *terrain, *horizon, SEVERITY_RANK[target.severity], *last_move, *location)
    if representation == "exact":
        return env.state()
    context = env.victim_key()
    row, col = env.position
    terrain = 0
    for dr, dc in MOVES:
        cell = row + dr, col + dc
        code = 2 if not env.spec.contains(cell) or cell in env.walls else int(cell in env.hazards)
        terrain = terrain * 3 + code
    # Victim index order is stable. No routing or action ranking is involved.
    vr, vc = next((cell for i, cell in enumerate(env.layout.victims)
                   if env.victims[i].status == "Waiting"), env.position)
    if representation == "direction":
        return ((vr > row) - (vr < row), (vc > col) - (vc < col), terrain, *context,
                int(4 in env.allowed_actions()))
    if representation == "relative":
        return (sum(v.status == "Waiting" for v in env.victims), vr - row, vc - col, terrain, *context,
                int(env.position in env.layout.victims and 4 in env.allowed_actions()))
    if representation != STATE_VERSION:
        raise ValueError("Unknown state encoding")
    return (env.spec.rows, env.spec.columns, row, col, env.rescued_mask, vr - row, vc - col, terrain, *context,
            int(4 in env.allowed_actions()))


def probability(name, value, *, positive=False):
    if (type(value) not in (int, float) or not 0 <= value <= 1
            or (positive and value == 0)):
        raise ValueError(f"{name} must be in {'(0, 1]' if positive else '[0, 1]'}")


def check_actions(actions):
    if not actions or any(type(a) is not int or not 0 <= a < len(ACTIONS) for a in actions):
        raise ValueError("Expected valid action IDs")


def greedy(values, allowed, rng):
    best = max(values[a] for a in allowed)
    return rng.choice([a for a in allowed if abs(values[a] - best) < 1e-10])


class Policy:
    def select_action(self, state, allowed_actions, epsilon=0.0):
        probability("epsilon", epsilon)
        check_actions(allowed_actions)
        if self.rng.random() < epsilon:
            return self.rng.choice(allowed_actions)
        return greedy(self.values(state), allowed_actions, self.rng)

    def status(self):
        return {
            "algorithm": self.name, "trained": self.trained_episodes > 0,
            "training_episodes": self.trained_episodes,
            "training_scenarios": self.scenarios,
            "states_learned": self.size(),
            "last_training_success_rate": self.training_success_rate,
            "persistence": "local model bundle",
        }


class TabularAgent(Policy):
    def __init__(self, seed=0, alpha=0.25, gamma=0.96, representation=STATE_VERSION):
        probability("alpha", alpha, positive=True)
        probability("gamma", gamma)
        self.rng = random.Random(seed)
        self.alpha, self.gamma = alpha, gamma
        self.representation = representation
        self.q_values = defaultdict(lambda: list(ZERO))
        self.trained_episodes = 0
        self.training_success_rate = None
        self.scenarios = []

    def values(self, state):
        return self.q_values.get(state, ZERO)

    def size(self):
        return len(self.q_values)

    def update(self, state, action, reward, next_state, done, next_actions,
               *, next_action=None, epsilon=0.0):
        check_actions([action])
        target = reward
        if not done:
            check_actions(next_actions)
            target += self.gamma * self.bootstrap(
                self.values(next_state), next_actions, next_action, epsilon)
        row = self.q_values[state]
        row[action] += self.alpha * (target - row[action])


class QLearningAgent(TabularAgent):
    name = "Q-Learning"

    def bootstrap(self, values, allowed, next_action, epsilon):
        return max(values[a] for a in allowed)


class TransferAgent(QLearningAgent):
    name = "Transfer Q"

    def __init__(self, seed, alpha, gamma):
        super().__init__(seed, alpha, gamma, "direction")


class SarsaAgent(TabularAgent):
    name = "SARSA"

    def bootstrap(self, values, allowed, next_action, epsilon):
        if type(next_action) is not int or next_action not in allowed:
            raise ValueError("SARSA requires the actual next action")
        return values[next_action]


class ExpectedSarsaAgent(TabularAgent):
    name = "Expected SARSA"

    def bootstrap(self, values, allowed, next_action, epsilon):
        probability("epsilon", epsilon)
        scores = [values[a] for a in allowed]
        best = max(scores)
        ties = [value for value in scores if abs(value - best) < 1e-10]
        return (1 - epsilon) * sum(ties) / len(ties) + epsilon * sum(scores) / len(scores)


LEARNERS = {cls.name: cls for cls in (QLearningAgent, SarsaAgent, ExpectedSarsaAgent)}


class Ensemble(Policy):
    name = "Ensemble"
    training_success_rate = None

    def __init__(self, agents, seed=0, method="equal"):
        if method not in ("equal", "vote", "normalized"):
            raise ValueError("Invalid ensemble method")
        self.method = method
        self.members = tuple(agents)
        if (len(self.members) != 3 or {a.name for a in self.members} != set(LEARNERS)
                or len({a.representation for a in self.members}) != 1
                or min(a.trained_episodes for a in self.members) <= 0):
            raise ValueError("Expected three compatible trained algorithms")
        self.rng = random.Random(seed)
        self.representation = self.members[0].representation
        self.trained_episodes = min(a.trained_episodes for a in self.members)
        self.scenarios = self.members[0].scenarios
        self._size = len(set().union(*(a.q_values for a in self.members)))

    def size(self):
        return self._size

    def values(self, state, allowed=None, rng=None):
        if self.method == "equal":
            return tuple(math.fsum(column) / 3 for column in zip(*(a.values(state) for a in self.members)))
        if allowed is None:
            allowed = range(len(ACTIONS))
        scores = list(ZERO)
        for member in self.members:
            row = member.values(state)
            if self.method == "vote":
                if state in member.q_values:
                    best = max(row[i] for i in allowed)
                    for i in allowed:
                        if abs(row[i] - best) < 1e-10:
                            scores[i] += 1 / sum(abs(row[j] - best) < 1e-10 for j in allowed)
            else:
                low, high = min(row[i] for i in allowed), max(row[i] for i in allowed)
                if high > low:
                    for i in allowed:
                        scores[i] += (row[i] - low) / (high - low) / len(self.members)
        return tuple(scores)

    def select_action(self, state, allowed_actions, epsilon=0.0):
        check_actions(allowed_actions)
        if epsilon != 0:
            raise ValueError("Ensemble selection is greedy")
        return greedy(self.values(state, allowed_actions), allowed_actions, self.rng)


def train_agent(episodes=4000, seed=11):
    """Compatibility entry point for the original Python callers."""
    from .training import Config, train
    return train(Config(episodes=episodes, seed=seed))[0]


def evaluate_agent(agent, episodes=100, seed=9000, scenario_ids=None, map_type="fixed"):
    from .training import evaluate
    return evaluate(agent, episodes, seed, scenario_ids, map_type)
