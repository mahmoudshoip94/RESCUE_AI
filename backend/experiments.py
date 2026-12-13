"""Run with python -m backend.experiments. Outputs are independent of the live model store."""

import csv
import gzip
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from pathlib import Path
from statistics import fmean

from .app.agent import Ensemble, LEARNERS, STATE_VERSION
from .app.training import Config, evaluate, train

ROOT = Path("results/phase2")
SEEDS = (11, 23, 47)
# Each ablation changes one factor from the previous control or named default.
TRIALS = {
    "phase1": ("exact", "linear", False, {}),
    "compact": (STATE_VERSION, "linear", False, {}),
    "balanced": (STATE_VERSION, "linear", True, {}),
    "default": (STATE_VERSION, "exponential", True, {}),
    "relative": ("relative", "exponential", True, {}),
    "alpha": (STATE_VERSION, "exponential", True, {"alpha": .5}),
    "budget": (STATE_VERSION, "exponential", True, {"episodes": 8000}),
}


def write_csv(path, rows):
    with (gzip.open if path.suffix == ".gz" else open)(path, "wt", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def scales(agents):
    """Compare raw and rescaled greedy sets over learned rows, excluding masked rescue."""
    keys = set().union(*(a.q_values for a in agents))
    def actions(key):
        return range(6) if key[-1] else (0, 1, 2, 3, 5)
    magnitudes = [fmean(abs(row[i]) for key, row in a.q_values.items()
                        for i in actions(key)) for a in agents]
    def best(scores):
        return {i for i in scores if scores[i] == max(scores.values())}
    changed = 0
    for key in keys:
        rows = [agent.values(key) for agent in agents]
        raw = {i: sum(row[i] for row in rows) for i in actions(key)}
        scaled = {i: sum(row[i] / (factor or 1) for row, factor in zip(rows, magnitudes))
                  for i in actions(key)}
        changed += best(raw) != best(scaled)
    return dict(zip(LEARNERS, magnitudes), keys=len(keys), changed=changed)


def run(task):
    trial, seed = task
    encoding, schedule, balanced, overrides = TRIALS[trial]
    config = Config(seed=seed, **overrides)
    directory = ROOT / f"{trial}-{seed}"
    directory.mkdir(parents=True, exist_ok=True)
    algorithms = list(LEARNERS) if trial == "default" else ["Q-Learning"]
    cases = {"fixed": 100}
    if trial in ("default", "relative", "phase1"):
        cases.update(random=12, dynamic=8)
    eval_seed = 9000 + SEEDS.index(seed) * 1000
    settings = dict(config=asdict(replace(config, algorithm="all" if len(algorithms)>1 else algorithms[0])),
                    representation=encoding, schedule=schedule, balanced=balanced,
                    evaluation_seed=eval_seed, episodes_per_difficulty=cases)
    (directory / "config.json").write_text(json.dumps(settings, indent=2))
    agents, times, rows = [], {}, []
    for name in algorithms:
        agent, history = train(replace(config, algorithm=name), representation=encoding,
                               balanced=balanced, schedule=schedule)
        agents.append(agent)
        times[name] = history[-1]["seconds"]
        write_csv(directory / f"{name}.csv.gz", history)
    if len(agents) == 3:
        (directory / "scales.json").write_text(json.dumps(scales(agents), indent=2))
        agents.append(Ensemble(agents))
    for agent in agents:
        for mode, count in cases.items():
            for result in evaluate(agent, count, eval_seed, map_type=mode)["results"]:
                successful, failed = result.pop("successful"), result.pop("failed")
                row = dict(trial=trial, seed=seed, algorithm=agent.name, states=agent.size(),
                           training_seconds=times.get(agent.name, sum(times.values())), **result)
                for label, group in (("success", successful), ("failure", failed)):
                    for key in result:
                        if key == "episodes" or key.startswith("average_"):
                            row[label + "_" + key] = group.get(key)
                rows.append(row)
    write_csv(directory / "comparison.csv", rows)
    print(trial, seed, [(r["algorithm"], r["success_rate"]) for r in rows if r["map_type"]=="fixed"], flush=True)
    return rows


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=3) as pool:
        runs = pool.map(run, [(t,s) for t in TRIALS for s in SEEDS])
        write_csv(ROOT / "comparison.csv", [row for run_rows in runs for row in run_rows])
