"""Select only on separate, repeatable benchmark layouts before testing."""
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import random
from statistics import fmean

from .app.agent import Ensemble, LEARNERS, encode, greedy
from .app.environment import ACTIONS, RescueEnvironment
from .app.training import learn_episode, summarize

ROOT = Path("results/phase3")
METHODS = ("equal", "vote", "normalized")


def run(task):
    split, seed = task
    validation = split == "validation"
    maps = [RescueEnvironment(i, seed * 100 + i, map_type="random" if validation else "fixed")
            for i in range(4)]
    fixed = [RescueEnvironment(i).layout for i in range(4)]
    if validation:
        assert all(env.layout != fixed[i] for i, env in enumerate(maps))
    members = []
    for cls in LEARNERS.values():
        learner = cls(seed)
        rng = random.Random(seed)
        ids = list(range(4))
        for episode in range(4000):
            if episode % 4 == 0:
                rng.shuffle(ids)
            env = maps[ids[episode % 4]]
            # The initial layouts never change within a training run.
            env.reset()
            learn_episode(learner, env, max(.05, .999**episode), lambda: False)
        learner.trained_episodes = 4000
        members.append(learner)
    records = []
    for method in METHODS:
        policy = Ensemble(members, seed, method)
        for i in range(4):
            for mode in (["benchmark"] if validation else ["fixed", "random", "dynamic"]):
                outcomes = []
                count = 30 if mode in ("benchmark", "fixed") else 8
                for j in range(count):
                    test_seed = 5000000 + seed*1000 + i*100 + j
                    env = maps[i] if mode == "benchmark" else RescueEnvironment(i, test_seed, map_type=mode)
                    if mode == "benchmark":
                        env.reset()
                    if mode in ("random", "dynamic"):
                        assert env.layout != fixed[i]
                    rng = random.Random(test_seed)
                    while not env.done:
                        allowed = env.allowed_actions()
                        scores = policy.values(encode(env), allowed, rng)
                        env.advance(ACTIONS[greedy(scores, allowed, rng)])
                    outcomes.append(env.metrics())
                records.append(dict(split=split, seed=seed, method=method, mode=mode,
                                    difficulty=env.spec.name, **summarize(outcomes)))
    return records


if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(3) as pool:
        for split, seeds in (("validation", (61, 73, 89)), ("test", (11, 23, 47))):
            rows = sum(pool.map(run, [(split, seed) for seed in seeds]), [])
            (ROOT / f"{split}.json").write_text(json.dumps(rows, indent=2))
            if split == "validation":
                scores = {method: fmean(r["success_rate"] for r in rows if r["method"] == method)
                          for method in METHODS}
                choice = max(scores, key=scores.get)
                print(scores, choice, flush=True)
                (ROOT / "selection.json").write_text(json.dumps(dict(scores=scores, choice=choice)))
