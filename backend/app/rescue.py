"""Option control and alternating turns in a single shared rescue mission."""

from dataclasses import dataclass
from collections import deque
import random

from .agent import Policy, QLearningAgent, greedy
from .environment import ACTIONS, MOVES
from .route import distances

OPTION_LIMIT = 12
ADVANCED = ("Hierarchical", "Cooperative")


def sign(n):
    return (n > 0) - (n < 0)


def local_key(env, target):
    """Target offset plus immediately adjacent terrain and teammate occupancy."""
    r, c = env.position
    tr, tc = env.layout.victims[target]
    terrain = 0
    for dr, dc in MOVES:
        cell = r + dr, c + dc
        blocked = not env.spec.contains(cell) or cell in env.walls or cell in env.occupied
        terrain = 3 * terrain + (2 if blocked else int(cell in env.hazards))
    return (tr - r, tc - c, terrain)


def goal_key(env):
    r, c = env.position
    teammate = next(iter(env.occupied), env.position)
    key = [*env.victim_key(), sign(teammate[0]-r), sign(teammate[1]-c)]
    for v in env.victims:
        # Relative distance and absolute time left complement fractional health.
        key.extend((v.position[0]-r, v.position[1]-c, min(7, v.remaining(env.steps)//4)))
    return tuple(key)


def remaining(env):
    return [i for i in range(env.spec.victim_count) if env.victims[i].status == "Waiting"]


def second_start(env, start):
    """Place the second responder far away in the same reachable area."""
    distance = {start: 0}
    queue = deque([start])
    while queue:
        row, col = queue.popleft()
        for dr, dc in MOVES:
            cell = row + dr, col + dc
            if env.spec.contains(cell) and cell not in env.walls and cell not in distance:
                distance[cell] = distance[row, col] + 1
                queue.append(cell)
    candidates = [cell for cell in distance if cell != start and cell not in env.layout.victims]
    if not candidates:
        candidates = [cell for cell in distance if cell != start]
    if not candidates:
        raise ValueError("The map needs two connected cells for Cooperative mode")
    safe = [cell for cell in candidates if cell not in env.hazards]
    return max(safe or candidates, key=lambda cell: (distance[cell], cell))


class RescuePolicy(Policy):
    """Each responder owns both a goal table and a primitive-action table."""
    representation = "options-v3"

    def __init__(self, name, seed, alpha, gamma):
        if name not in ADVANCED:
            raise ValueError("Unknown rescue policy")
        self.name, self.alpha, self.gamma = name, alpha, gamma
        self.rng = random.Random(seed)
        self.count = 2 if name == "Cooperative" else 1
        self.high = [QLearningAgent(seed + i, alpha, gamma) for i in range(self.count)]
        self.low = [QLearningAgent(seed + i, alpha, gamma) for i in range(self.count)]
        self.scenarios = []
        self.trained_episodes = 0
        self.training_success_rate = None

    @property
    def tables(self):
        return self.high + self.low

    def size(self):
        return sum(a.size() for a in self.tables)


@dataclass
class Option:
    state: tuple
    goal: int
    elapsed: int = 0
    value: float = 0


class Responders:
    """Episode-local decisions. Frozen sessions never modify the shared tables."""

    def __init__(self, env, policy, rng):
        self.env, self.policy, self.rng = env, policy, rng
        self.options = [None] * policy.count
        self.pending = [None] * policy.count
        self.decisions = [0] * policy.count
        self.positions = [env.position]
        if policy.count == 2:
            self.positions.append(second_start(env, env.position))
        self.paths = [[cell] for cell in self.positions]
        self.energy = [0.] * policy.count
        self.rewards = [0.] * policy.count
        self.rescues = [0] * policy.count
        self.collisions = [0] * policy.count

    def available(self, index):
        goals = remaining(self.env)
        reserved = {opt.goal for j, opt in enumerate(self.options) if j != index and opt}
        goals = [goal for goal in goals if goal not in reserved] or goals
        env = self.env
        costs = []
        for goal in goals:
            victim = env.victims[goal]
            teammate = self.positions[1-index] if self.policy.count == 2 else None
            blocked = frozenset(env.walls | ({teammate} if teammate != victim.position and teammate is not None else set()))
            field = distances(env.spec.rows, env.spec.columns, blocked,
                              frozenset(env.hazards), victim.position)
            distance = field.get(self.positions[index])
            if distance:
                costs.append((distance, goal))
        if not costs:
            return goals
        nearest = min(distance for distance, _ in costs)
        return [goal for distance, goal in costs if distance == nearest]

    def choose(self, table, state, actions, epsilon):
        if epsilon and self.rng.random() < epsilon:
            return self.rng.choice(actions)
        return greedy(table.values(state), actions, self.rng)

    def _finish(self, index, learn):
        option = self.options[index]
        if learn:
            q = self.policy.high[index]
            target = option.value
            if not self.env.done:
                values = q.values(goal_key(self.env))
                target += q.gamma ** option.elapsed * max(values[i] for i in self.available(index))
            row = q.q_values[option.state]
            row[option.goal] += q.alpha * (target - row[option.goal])
        self.options[index] = None

    def _update_low(self, index, learn, terminal):
        # Delay the bootstrap until this responder's next observation, after teammate motion.
        pending = self.pending[index]
        if learn and pending:
            key, action, reward = pending
            following, allowed = None, []
            if not terminal:
                following = local_key(self.env, self.options[index].goal)
                allowed = self.actions(index)
            self.policy.low[index].update(key, action, reward, following, terminal, allowed)
        self.pending[index] = None

    def actions(self, index):
        # Restrict low level choices to shortest safe routes when one exists.
        env = self.env
        goal = env.layout.victims[self.options[index].goal]
        if env.position == goal:
            return [4]
        blocked = frozenset(env.walls | (env.occupied - {goal}))
        hazards = frozenset(env.hazards)
        costs = distances(env.spec.rows, env.spec.columns, blocked, hazards, goal)
        current = costs.get(env.position)
        moves = []
        for action, (dr, dc) in enumerate(MOVES):
            cell = env.position[0] + dr, env.position[1] + dc
            following = costs.get(cell)
            if cell not in blocked and following and current == (following[0] + 1, following[1] + int(cell in hazards)):
                moves.append(action)
        return moves or [0, 1, 2, 3, 5]

    def _observe(self, index):
        self.env.position = self.positions[index]
        self.env.occupied = set(self.positions) - {self.env.position}

    def step(self, epsilon=0., learn=False):
        env = self.env
        if env.done:
            raise RuntimeError("Mission finished")
        i = env.steps % self.policy.count
        self._observe(i)
        # Reconsider the target on each turn as robots and terrain move.
        if self.options[i] and self.options[i].goal not in self.available(i):
            self._update_low(i, learn, True)
            self._finish(i, learn)
        self._update_low(i, learn, False)
        if self.options[i] is None:
            state = goal_key(env)
            goal = self.choose(self.policy.high[i], state, self.available(i), epsilon)
            self.options[i] = Option(state, goal)
            self.decisions[i] += 1
        option = self.options[i]
        key = local_key(env, option.goal)
        action = self.choose(self.policy.low[i], key, self.actions(i), epsilon)
        before = env.energy_used
        reward = env.advance(ACTIONS[action])
        if action == 4 and env.victims[option.goal].status == "Rescued":
            self.rescues[i] += 1
        self.positions[i] = env.position
        self.paths[i].append(env.position)
        self.energy[i] += env.energy_used - before
        self.rewards[i] += reward
        self.collisions[i] += int(env.robot_collision)
        self.pending[i] = key, action, reward
        # Goals use the shared return, discounted in primitive team interactions.
        for j, active in enumerate(self.options):
            if active is None:
                continue
            active.value += self.policy.gamma ** active.elapsed * reward
            active.elapsed += 1
            if env.done or env.victims[active.goal].status != "Waiting" or active.elapsed >= OPTION_LIMIT:
                self._observe(j)
                self._update_low(j, learn, True)
                self._finish(j, learn)
        self._observe(i)
        return ACTIONS[action], reward

    def robots(self):
        return [{"position": list(p), "path": list(map(list, self.paths[i])),
                 "energy_used": self.energy[i], "reward": self.rewards[i],
                 "rescues": self.rescues[i], "collisions": self.collisions[i], "decisions": self.decisions[i],
                 "target": self.options[i].goal if self.options[i] else None}
                for i, p in enumerate(self.positions)]
