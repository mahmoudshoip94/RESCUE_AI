"""Deadline aware route planning with learned choices between equivalent moves."""

from functools import lru_cache
from heapq import heappop, heappush
from itertools import permutations

from .agent import QLearningAgent, encode, greedy
from .environment import MOVES, SEVERITIES


@lru_cache(maxsize=512)
def distances(rows, columns, walls, hazards, goal):
    """Shortest distances to a goal, breaking ties by hazard entries."""
    result = {goal: (0, 0)}
    queue = [(0, 0, goal)]
    while queue:
        steps, risk, cell = heappop(queue)
        if result[cell] != (steps, risk):
            continue
        for dr, dc in MOVES:
            previous = cell[0] + dr, cell[1] + dc
            if not (0 <= previous[0] < rows and 0 <= previous[1] < columns) or previous in walls:
                continue
            cost = steps + 1, risk + int(cell in hazards)
            if cost < result.get(previous, (float("inf"), float("inf"))):
                result[previous] = cost
                heappush(queue, (*cost, previous))
    return result


def route_actions(env):
    """Return moves on the best feasible rescue tour under the current map."""
    waiting = [v for v in env.victims if v.status == "Waiting"]
    if not waiting:
        return env.allowed_actions()
    walls, hazards = frozenset(env.walls), frozenset(env.hazards)
    maps = [distances(env.spec.rows, env.spec.columns, walls, hazards, v.position) for v in waiting]
    best_score = None
    targets = set()
    # With the standard scenarios there are at most four victims.
    for length in range(1, len(waiting) + 1):
        for order in permutations(range(len(waiting)), length):
            position, elapsed, risk, priority = env.position, 0, 0, 0
            for index in order:
                victim = waiting[index]
                cost = maps[index].get(position)
                if cost is None:
                    break
                elapsed += cost[0] + 1
                risk += cost[1]
                if elapsed > victim.remaining(env.steps) or elapsed > env.spec.limit - env.steps:
                    break
                priority += SEVERITIES.index(victim.severity) + 1
                position = victim.position
            else:
                score = (length, priority, -elapsed, -risk)
                if best_score is None or score > best_score:
                    best_score, targets = score, {order[0]}
                elif score == best_score:
                    targets.add(order[0])
    if not targets:
        # A rescue can still be useful when the current deadline estimate is infeasible.
        return env.allowed_actions()
    actions = set()
    for index in targets:
        distance = maps[index].get(env.position)
        if distance == (0, 0):
            actions.add(4)
            continue
        if distance is None:
            continue
        for action, (dr, dc) in enumerate(MOVES):
            cell = env.position[0] + dr, env.position[1] + dc
            following = maps[index].get(cell)
            if following and (following[0] + 1, following[1] + int(cell in hazards)) == distance:
                actions.add(action)
    return sorted(actions) or env.allowed_actions()


class RouteQAgent(QLearningAgent):
    """Q learning breaks ties between moves supported by the route planner."""

    name = "Route Q"

    def select_for(self, env, epsilon=0.0, rng=None):
        rng = self.rng if rng is None else rng
        actions = route_actions(env)
        if epsilon and rng.random() < epsilon:
            return rng.choice(actions)
        return greedy(self.values(encode(env, self.representation)), actions, rng)
