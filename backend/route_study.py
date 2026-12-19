"""Train Route Q and compare it with the saved ensemble on paired missions."""

import argparse
import gzip
import json
from pathlib import Path
from time import time_ns

from .app.jobs import STORE, bundle, restore
from .app.route import RouteQAgent
from .app.training import Config, evaluate, train

BASELINE = "1797614970110894400"
EVALUATION_SEED = 42000
EPISODES_PER_CASE = 100


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-id", help="Evaluate an existing Route Q bundle")
    args = parser.parse_args()
    config = Config(algorithm=RouteQAgent.name, map_type="mixed", episodes=800,
                    seed=73, decay=.995)
    def progress(row):
        if row["episode"] % 100 == 0:
            print(f"Training {row['episode']}/{config.episodes}", flush=True)

    model_id = args.model_id
    if model_id is not None and not model_id.isdecimal():
        parser.error("model ID must be numeric")
    if model_id is None:
        agent, history = train(config, progress=progress)
        model_id = str(time_ns())
        destination = STORE / f"{model_id}.json.gz"
        temporary = destination.with_suffix(".tmp")
        STORE.mkdir(parents=True, exist_ok=True)
        with gzip.open(temporary, "wt", compresslevel=1) as stream:
            json.dump(bundle(config, [agent], history), stream, allow_nan=False)
        temporary.replace(destination)
    destination = STORE / f"{model_id}.json.gz"
    with gzip.open(destination, "rt") as stream:
        config, models, _ = restore(json.load(stream))
    candidate = models[RouteQAgent.name]
    print(f"Saved and restored {model_id}", flush=True)

    with gzip.open(STORE / f"{BASELINE}.json.gz", "rt") as stream:
        _, baseline_models, _ = restore(json.load(stream))
    baseline = baseline_models["Ensemble"]
    results = []
    for mode in ("fixed", "random", "dynamic"):
        for policy in (baseline, candidate):
            print(f"Evaluating {policy.name} on {mode}", flush=True)
            result = evaluate(policy, EPISODES_PER_CASE, EVALUATION_SEED, map_type=mode)
            results.append(result)
    output = dict(model_id=model_id, baseline_id=BASELINE, training=config.__dict__,
                  evaluation_seed=EVALUATION_SEED, episodes_per_case=EPISODES_PER_CASE,
                  results=results)
    path = Path(__file__).resolve().parents[1] / "docs" / "route-q-results.json"
    path.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(f"Results written to {path}", flush=True)


if __name__ == "__main__":
    main()
