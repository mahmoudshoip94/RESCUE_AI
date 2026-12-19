"""Seeded training and frozen evaluation, shared by the API and experiments."""

from collections import deque
from dataclasses import dataclass
import random
from statistics import fmean
from time import perf_counter

from .agent import LEARNERS, STATE_VERSION, Ensemble, SarsaAgent, TransferAgent, encode, greedy, probability
from .curriculum import Curriculum
from .rescue import ADVANCED, RescuePolicy, Responders
from .route import RouteQAgent, route_actions
from .environment import SEVERITIES, ACTIONS, SCENARIOS, RescueEnvironment

MODES = ("fixed", "random", "dynamic", "mixed")
DIFFICULTIES = tuple(s.name for s in SCENARIOS)


def validate_budget(episodes, seed, maximum):
    if type(episodes) is not int or not 1 <= episodes <= maximum:
        raise ValueError(f"episodes must be an integer from 1 to {maximum}")
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("seed must be a nonnegative 32-bit integer")


@dataclass(frozen=True)
class Config:
    algorithm: str = "Q-Learning"
    difficulty: str = "all"
    map_type: str = "fixed"
    episodes: int = 4000
    alpha: float = 0.25
    gamma: float = 0.96
    epsilon: float = 1.0
    decay: float = 0.999
    minimum: float = 0.05
    seed: int = 11

    difficulty_mode: str | None = None

    def __post_init__(self):
        if self.difficulty_mode is None:
            # Preserve the existing API for callers that omit the mode.
            object.__setattr__(self, "difficulty_mode", "balanced" if self.difficulty == "all" else "adaptive")
        if self.difficulty_mode not in ("fixed", "adaptive", "balanced"):
            raise ValueError("Unknown difficulty mode")
        if (self.difficulty_mode == "balanced") != (self.difficulty == "all"):
            raise ValueError("Balanced training uses all difficulties; fixed and adaptive require a named level")
        validate_budget(self.episodes, self.seed, 20_000)
        if self.algorithm not in (*LEARNERS, *ADVANCED, TransferAgent.name, RouteQAgent.name, "all", "Responders"):
            raise ValueError("Unknown algorithm")
        if self.difficulty not in (*DIFFICULTIES, "all") or self.map_type not in MODES:
            raise ValueError("Invalid difficulty or map_type")
        for name in ("alpha", "gamma", "epsilon", "decay", "minimum"):
            probability(name, getattr(self, name), positive=name in ("alpha", "decay"))
        if self.minimum > self.epsilon:
            raise ValueError("minimum must not exceed epsilon")

    @property
    def algorithms(self):
        if self.algorithm == "Responders":
            return list(ADVANCED)
        return list(LEARNERS) if self.algorithm == "all" else [self.algorithm]


class Cancelled(Exception):
    pass


def learn_episode(agent, env, epsilon, cancelled):
    state = encode(env, agent.representation)
    action = (agent.select_for(env, epsilon) if isinstance(agent, RouteQAgent)
              else agent.select_action(state, env.allowed_actions(), epsilon))
    while True:
        if cancelled():
            raise Cancelled()
        reward = env.advance(ACTIONS[action])
        reward = env.learning_reward
        if env.done:
            agent.update(state, action, reward, None, True, [])
            return
        following = encode(env, agent.representation)
        allowed = route_actions(env) if isinstance(agent, RouteQAgent) else env.allowed_actions()
        # SARSA must execute the same action it sampled for the target.
        next_action = None
        if isinstance(agent, SarsaAgent):
            next_action = agent.select_action(following, allowed, epsilon)
        agent.update(state, action, reward, following, False, allowed,
                     next_action=next_action, epsilon=epsilon)
        state = following
        action = (next_action if next_action is not None else agent.select_for(env, epsilon)
                  if isinstance(agent, RouteQAgent) else agent.select_action(state, allowed, epsilon))


def make_agent(config, representation=STATE_VERSION):
    args = config.seed, config.alpha, config.gamma
    if config.algorithm == RouteQAgent.name:
        return RouteQAgent(*args)
    if config.algorithm in ADVANCED:
        return RescuePolicy(config.algorithm, *args)
    if config.algorithm == TransferAgent.name:
        return TransferAgent(*args)
    return LEARNERS[config.algorithm](*args, representation)


def train(config, *, representation=STATE_VERSION, schedule="exponential", balanced=True,
          adaptive=True,
          progress=None, episode_started=None, cancelled=lambda: False):
    if config.algorithm == "all":
        raise ValueError("Use TrainingJobs to train all three learners")
    if schedule not in ("linear", "exponential"):
        raise ValueError("Unknown exploration schedule")
    agent = make_agent(config, representation)
    rng = random.Random(config.seed)
    ids = (list(range(len(SCENARIOS))) if config.difficulty == "all"
           else [DIFFICULTIES.index(config.difficulty)])
    agent.scenarios = []
    controller = Curriculum(ids[0]) if adaptive and config.difficulty_mode == "adaptive" else None
    windows = {i: deque(maxlen=100) for i in range(len(SCENARIOS))}
    recent = deque(maxlen=200)
    history = []
    start = perf_counter()
    level_episode = 0
    previous_level = None
    for episode in range(config.episodes):
        if cancelled():
            raise Cancelled()
        if controller:
            index = controller.level
        elif balanced:
            if episode % len(ids) == 0:
                rng.shuffle(ids)
            index = ids[episode % len(ids)]
        else:
            index = rng.choice(ids)
        if controller and index != previous_level:
            level_episode = 0
        previous_level = index
        if episode_started:
            episode_started(agent.name, episode + 1, SCENARIOS[index])
        if DIFFICULTIES[index] not in agent.scenarios:
            agent.scenarios.append(DIFFICULTIES[index])
        env_seed = config.seed * 100_000 + episode
        episode_map = ("fixed" if episode % 2 == 0 else "random") if config.map_type == "mixed" else config.map_type
        env = RescueEnvironment(index, env_seed, map_type=episode_map)
        epsilon = config.epsilon * config.decay**(level_episode if controller else episode)
        if schedule == "linear":
            epsilon = config.epsilon - (config.epsilon - config.minimum) * episode / max(
                1, int(config.episodes * .75))
        epsilon = max(config.minimum, epsilon)
        level_episode += 1
        if isinstance(agent, RescuePolicy):
            team = Responders(env, agent, agent.rng)
            while not env.done:
                if cancelled():
                    raise Cancelled()
                team.step(epsilon, learn=True)
        else:
            learn_episode(agent, env, epsilon, cancelled)
        metrics = env.metrics()
        metrics["severity_counts"] = {name: list(counts) for name, counts in metrics["severity_counts"].items()}
        if isinstance(agent, RescuePolicy):
            metrics["robots"] = team.robots()
        if controller and episode + 1 < config.episodes:
            metrics["transition"] = controller.observe(episode + 1, metrics)
        recent.append(metrics["success"])
        window = windows[index]
        window.append(metrics)
        row = dict(metrics, episode=episode + 1, algorithm=agent.name, map_type=config.map_type,
                   seed=env_seed, epsilon=epsilon, states=agent.size(), seconds=perf_counter() - start,
                   rolling_reward=fmean(m["total_reward"] for m in window),
                   rolling_success=fmean(m["success"] for m in window),
                   average_steps=fmean(m["steps"] for m in window))
        history.append(row)
        if progress:
            progress(row)
    agent.trained_episodes = config.episodes
    agent.training_success_rate = fmean(recent)
    return agent, history


def summarize(rows):
    if not rows:
        return {"episodes": 0}
    result = {"episodes": len(rows), "success_rate": fmean(m["success"] for m in rows)}
    result["victim_rescue_rate"] = fmean(m["victim_rescue_rate"] for m in rows)
    result["partial_rate"] = fmean(m["outcome"] == "Partial rescue" for m in rows)
    result["failure_rate"] = fmean(m["outcome"] == "Complete failure" for m in rows)
    rescued = sum(m["rescued_count"] for m in rows)
    result["average_rescue_time"] = sum(m["rescue_tick_sum"] for m in rows) / rescued if rescued else None
    result["average_expired"] = fmean(m["expired_count"] for m in rows)
    for severity in SEVERITIES:
        totals = [m["severity_counts"][severity] for m in rows]
        rescued, present = map(sum, zip(*totals))
        result[severity.lower() + "_rescue_rate"] = rescued / present if present else None
    for label, field in (("reward", "total_reward"), ("steps", "steps"), ("energy_used", "energy_used"),
                         ("hazards", "hazards_encountered"), ("victims_rescued", "rescued_count"),
                         ("blocked_movements", "blocked_movements")):
        result["average_" + label] = fmean(m[field] for m in rows)
    return result


def evaluate(agent, episodes=100, seed=9000, scenario_ids=None, map_type="fixed"):
    validate_budget(episodes, seed, 1000)
    ids = list(range(len(SCENARIOS))) if scenario_ids is None else list(scenario_ids)
    if not ids or any(type(i) is not int or i not in range(len(SCENARIOS)) for i in ids):
        raise ValueError("Invalid scenario IDs")
    if map_type not in ("fixed", "random", "dynamic"):
        raise ValueError("Invalid map_type")
    results = []
    for index in ids:
        rows = []
        seen = 0
        for episode in range(episodes):
            env_seed = seed + index * 100_000 + episode
            env = RescueEnvironment(index, env_seed, map_type=map_type)
            rng = random.Random(env_seed + 2**40)
            if isinstance(agent, RescuePolicy):
                team = Responders(env, agent, rng)
                while not env.done:
                    team.step()
            while not env.done:
                if isinstance(agent, RouteQAgent):
                    key = encode(env, agent.representation)
                    seen += key in agent.q_values
                    env.advance(ACTIONS[agent.select_for(env, rng=rng)])
                    continue
                key = encode(env, agent.representation)
                members = getattr(agent, "members", (agent,))
                seen += any(key in member.q_values for member in members)
                allowed = env.allowed_actions()
                values = agent.values(key, allowed, rng) if isinstance(agent, Ensemble) else agent.values(key)
                env.advance(ACTIONS[greedy(values, allowed, rng)])
            rows.append(env.metrics())
        results.append(dict(summarize(rows), scenario=DIFFICULTIES[index], map_type=map_type,
                            visited_fraction=None if isinstance(agent, RescuePolicy) else seen / sum(m["steps"] for m in rows),
                            successful=summarize([m for m in rows if m["success"]]),
                            failed=summarize([m for m in rows if not m["success"]])))
    return {"algorithm": agent.name, "seed": seed, "results": results}
