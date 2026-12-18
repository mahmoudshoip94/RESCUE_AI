"""Matched primitive-action budgets. No model files are loaded or changed."""

from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import csv
import json
from pathlib import Path
from functools import lru_cache
import random
from statistics import fmean

from .app.curriculum import Curriculum
from .app.deployment import Deployment
from .app.environment import RescueEnvironment
from .app.rescue import RescuePolicy, Responders
from .app.training import Config, Cancelled, learn_episode, make_agent, summarize

ROOT = Path("results/phase3")
BUDGET = 40000
SEEDS = (13, 37, 53)


def identity(env):
    layout = env.layout
    return (layout.start, frozenset(layout.victims), layout.walls, layout.hazards)


@lru_cache(maxsize=1)
def held_out():
    # Disjoint seeds alone are insufficient on small grids. Reserve test geometry
    # across every run before fitting, even when victim ordering differs.
    layouts = {identity(RescueEnvironment(i)) for i in range(4)}
    for seed in SEEDS:
        for i in range(4):
            for base, count in ((8000000, 12), (9000000, 40 if i < 2 else 0)):
                for j in range(count):
                    code = base + seed * 1000 + i * 100 + j
                    layouts.add(identity(RescueEnvironment(i, code, map_type="random")))
    return layouts


def fit(name, seed, mode="random", adaptive=False):
    policy = make_agent(Config(algorithm=name, seed=seed))
    curriculum = Curriculum(0)
    used, episode, draw = 0, 0, 0
    layouts = set()
    curve = []
    while used < BUDGET:
        difficulty = curriculum.level if mode == "fixed" else episode % 2
        while True:
            env = RescueEnvironment(difficulty, seed * 100000 + draw, map_type=mode)
            draw += 1
            if mode == "fixed" or identity(env) not in held_out():
                break
        layouts.add(env.layout)
        epsilon = max(.05, 1 - used / (BUDGET * .8))
        if isinstance(policy, RescuePolicy):
            team = Responders(env, policy, policy.rng)
            while not env.done and used + env.steps < BUDGET:
                team.step(epsilon, True)
        else:
            try:
                learn_episode(policy, env, epsilon, lambda: used + env.steps >= BUDGET)
            except Cancelled:
                pass
        used += env.steps
        if env.done:
            episode += 1
            metrics = env.metrics()
            curve.append(dict(metrics, interactions=used))
            if adaptive:
                curriculum.observe(episode, metrics)
    assert used == BUDGET
    policy.trained_episodes = episode
    return policy, layouts, dict(episodes=curve, changes=curriculum.transitions, interactions=used)


def run_episode(env, policy, seed, online=False, epsilon=None):
    session = Deployment(env, policy, seed, online=online, epsilon=epsilon)
    while not env.done:
        session.step()
    return dict(env.metrics(), seed=seed, events=session.events, updates=session.updates,
                adaptation_seconds=session.seconds, robots=session.team.robots() if session.team else None)


class Intervention(RescueEnvironment):
    """One exogenous hazard relocation at tick one. Never changes connectivity."""
    def advance(self, action):
        result = super().advance(action)
        if self.steps == 1:
            old = min(self.hazards)
            cells = [(r, c) for r in range(self.spec.rows) for c in range(self.spec.columns)
                     if (r, c) not in self.walls | self.hazards | set(self.layout.victims)
                     and (r, c) != self.layout.start]
            # Only cells that cannot be occupied on the first tick.
            pool = [p for p in cells if abs(p[0]-self.layout.start[0])+abs(p[1]-self.layout.start[1]) > 1]
            new = random.Random(self.seed).choice(pool)
            self.hazards.remove(old)
            self.hazards.add(new)
            self.changes.append(dict(step=1, kind="hazard", previous=old, following=new))
            self._encode_map()
        return result

    def _change_map(self):
        pass


def experiment(seed):
    arms = {}
    layouts = set()
    raw = {}
    for name in ("Q-Learning", "Transfer Q", "Hierarchical", "Cooperative"):
        policy, maps, raw[name] = fit(name, seed)
        layouts.update(maps)
        arms[name] = policy
    for adaptive in (False, True):
        label = "adaptive" if adaptive else "fixed"
        arms[label], _, raw[label] = fit("Transfer Q", seed, "fixed", adaptive)
    tests = []
    for difficulty in range(4):
        for mode in ("random", "dynamic", "fixed"):
            for j in range(12 if mode != "fixed" else 8):
                code = 8000000 + seed*1000 + difficulty*100 + j
                env = RescueEnvironment(difficulty, code, map_type=mode)
                if mode != "fixed":
                    assert env.layout not in layouts
                for name, agent in arms.items():
                    outcome = run_episode(deepcopy(env), agent, code)
                    tests.append(dict(arm=name, map_type=mode, **outcome))
    for difficulty in (0, 1):
        for j in range(40):
            code = 9000000 + seed*1000 + difficulty*100 + j
            env = Intervention(difficulty, code, map_type="dynamic")
            assert env.layout not in layouts
            pair = []
            for online in (False, True):
                row = run_episode(deepcopy(env), arms["Transfer Q"], code, online, epsilon=.08)
                pair.append(row["events"][0]["changes"])
                tests.append(dict(arm="online" if online else "frozen", map_type="intervention", **row))
            assert pair[0] == pair[1]
    (ROOT / f"study-{seed}.json").write_text(json.dumps(dict(seed=seed, training=raw, tests=tests)))
    return tests


def report(rows):
    keys = sorted({(r["map_type"], r["difficulty"], r["arm"]) for r in rows})
    output = []
    for mode, difficulty, name in keys:
        group = [r for r in rows if (r["map_type"], r["difficulty"], r["arm"]) == (mode, difficulty, name)]
        recoveries = [r["events"][0]["recovery_steps"] for r in group
                      if r["events"] and r["events"][0]["recovery_steps"] is not None]
        output.append(dict(mode=mode, difficulty=difficulty, arm=name, **summarize(group),
                           mean_adaptation_seconds=fmean(r["adaptation_seconds"] for r in group),
                           recovered=len(recoveries), recovery_steps=fmean(recoveries) if recoveries else None))
    (ROOT / "summary.json").write_text(json.dumps(output, indent=2))
    with (ROOT / "summary.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=output[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(output)


if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(3) as pool:
        report(sum(pool.map(experiment, SEEDS), []))
