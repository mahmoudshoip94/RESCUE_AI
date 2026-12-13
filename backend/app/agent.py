"""Small in-memory tabular Q-learning baseline."""

import math
import random
from collections import defaultdict

from .environment import ACTIONS, RescueEnvironment, SCENARIOS, potential


ACTION_COUNT = 6


def _empty_values():
    return [0.0] * ACTION_COUNT


class QLearningAgent:
    def __init__(self, seed=0, alpha=0.25, gamma=0.96):
        if isinstance(alpha, bool) or not isinstance(alpha, (int, float)) or not math.isfinite(alpha) or not 0 < alpha <= 1:
            raise ValueError("alpha must be a finite number in (0, 1]")
        if isinstance(gamma, bool) or not isinstance(gamma, (int, float)) or not math.isfinite(gamma) or not 0 <= gamma <= 1:
            raise ValueError("gamma must be a finite number in [0, 1]")
        self.rng = random.Random(seed)
        self.alpha = alpha
        self.gamma = gamma
        self.q_values = defaultdict(_empty_values)
        self.trained_episodes = 0
        self.training_success_rate = None

    def select_action(self, state, allowed_actions, epsilon=0.0):
        if isinstance(epsilon, bool) or not isinstance(epsilon, (int, float)) or not math.isfinite(epsilon) or not 0 <= epsilon <= 1:
            raise ValueError("epsilon must be a finite number in [0, 1]")
        if not allowed_actions:
            raise ValueError("At least one action must be allowed")
        if any(not isinstance(action, int) or isinstance(action, bool) or not 0 <= action < ACTION_COUNT for action in allowed_actions):
            raise ValueError("allowed_actions contains an invalid action ID")
        if self.rng.random() < epsilon:
            return self.rng.choice(allowed_actions)
        values = self.q_values.get(tuple(state), _empty_values())
        highest = max(values[action] for action in allowed_actions)
        best_actions = [action for action in allowed_actions if abs(values[action] - highest) < 1e-10]
        return self.rng.choice(best_actions)

    def update(self, state, action, reward, next_state, done, next_actions):
        if not isinstance(action, int) or isinstance(action, bool) or not 0 <= action < ACTION_COUNT:
            raise ValueError("action must be an integer action ID in range")
        target = reward
        if not done:
            if not next_actions:
                raise ValueError("next_actions must not be empty for a non-terminal update")
            if any(not isinstance(item, int) or isinstance(item, bool) or not 0 <= item < ACTION_COUNT for item in next_actions):
                raise ValueError("next_actions contains an invalid action ID")
            next_values = self.q_values.get(tuple(next_state), _empty_values())
            target += self.gamma * max(next_values[item] for item in next_actions)
        current = self.q_values[tuple(state)][action]
        self.q_values[tuple(state)][action] = current + self.alpha * (target - current)

    def status(self):
        return {
            "algorithm": "Q-Learning",
            "trained": self.trained_episodes > 0,
            "training_episodes": self.trained_episodes,
            "training_scenarios": [scenario.name for scenario in SCENARIOS[:-1]],
            "states_learned": len(self.q_values),
            "last_training_success_rate": self.training_success_rate,
            "persistence": "in memory; cleared when the backend restarts",
        }


def train_agent(episodes=4000, seed=11):
    """Train on the three fixed training scenarios; hold out the changed map."""
    if not isinstance(episodes, int) or isinstance(episodes, bool) or episodes < 1:
        raise ValueError("episodes must be a positive integer")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError("seed must be an integer")
    agent = QLearningAgent(seed=seed)
    scenario_rng = random.Random(seed)
    recent_success = []

    for episode in range(episodes):
        scenario_id = scenario_rng.randrange(len(SCENARIOS) - 1)
        env = RescueEnvironment(scenario_id, seed=seed * 100_000 + episode)
        epsilon = max(0.05, 1.0 - 0.95 * episode / max(1, int(episodes * 0.75)))
        while not env.done:
            state = env.state()
            action = agent.select_action(state, env.allowed_actions(), epsilon)
            transition = env.step(ACTIONS[action])
            done = transition["terminated"] or transition["truncated"]
            next_state = env.state()
            reward = transition["reward"] + (0.0 if done else agent.gamma * potential(next_state)) - potential(state)
            next_actions = [] if done else env.allowed_actions()
            agent.update(state, action, reward, next_state, done, next_actions)
        recent_success.append(env.snapshot()["success"])
        if len(recent_success) > 200:
            recent_success.pop(0)

    agent.trained_episodes = episodes
    agent.training_success_rate = sum(recent_success) / len(recent_success) if recent_success else 0.0
    return agent


def evaluate_agent(agent, episodes=100, seed=9000, scenario_ids=None):
    """Evaluate a frozen policy on fixed seeds without changing its Q table."""
    if not isinstance(episodes, int) or isinstance(episodes, bool) or episodes < 1:
        raise ValueError("episodes must be a positive integer")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError("seed must be an integer")
    if scenario_ids is None:
        scenario_ids = list(range(len(SCENARIOS)))
    else:
        scenario_ids = list(scenario_ids)
        if not scenario_ids or any(not isinstance(item, int) or isinstance(item, bool) or not 0 <= item < len(SCENARIOS) for item in scenario_ids):
            raise ValueError("scenario_ids must contain valid scenario IDs")
    rng = random.Random(seed)
    results = []
    for scenario_id in scenario_ids:
        successes = 0
        rewards = []
        steps = []
        energy_used = []
        hazards = []
        victims_rescued = []
        for episode in range(episodes):
            env = RescueEnvironment(scenario_id, seed=seed + scenario_id * 100_000 + episode)
            while not env.done:
                state = env.state()
                allowed = env.allowed_actions()
                values = agent.q_values.get(tuple(state), _empty_values())
                best_value = max(values[action] for action in allowed)
                best_actions = [action for action in allowed if abs(values[action] - best_value) < 1e-10]
                env.step(ACTIONS[rng.choice(best_actions)])
            mission = env.snapshot()
            successes += int(mission["success"])
            rewards.append(mission["total_reward"])
            steps.append(mission["steps"])
            energy_used.append(mission["max_energy"] - mission["energy"])
            hazards.append(mission["hazards_encountered"])
            victims_rescued.append(mission["rescued_count"])
        results.append({
            "scenario": SCENARIOS[scenario_id].name,
            "episodes": episodes,
            "success_rate": successes / episodes,
            "average_reward": sum(rewards) / episodes,
            "average_steps": sum(steps) / episodes,
            "average_energy_used": sum(energy_used) / episodes,
            "average_hazards": sum(hazards) / episodes,
            "average_victims_rescued": sum(victims_rescued) / episodes,
        })
    return {"algorithm": "Q-Learning", "seed": seed, "results": results}
