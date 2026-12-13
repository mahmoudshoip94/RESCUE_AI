"""Dashboard reports use only frozen policies and recorded experimental results."""
import csv
from pathlib import Path

from .environment import SCENARIOS, RescueEnvironment
from .training import evaluate, validate_budget


def studies():
    path = Path(__file__).resolve().parents[2] / "docs" / "phase3-summary.csv"
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def geometry(env):
    return env.layout.start, frozenset(env.layout.victims), env.layout.walls, env.layout.hazards


def comparison(jobs, model_id, index, map_type, episodes, seed=9000):
    validate_budget(episodes, seed, 100)
    with jobs.lock:
        jobs._require_idle()
        if not jobs.models or jobs.model_id != model_id:
            raise RuntimeError("Load a saved model before evaluating")
        models, history, config = jobs.models, jobs.history, jobs.config
    difficulty = SCENARIOS[index].name
    duration = {}
    seen = set()
    # Reconstruct initial layouts from the exact training seeds, including older bundles.
    layouts = set()
    for row in history:
        name = row["algorithm"]
        duration[name] = row["seconds"]
        if row["difficulty"] == difficulty:
            seen.add(name)
            if config.map_type != "fixed":
                layouts.add(row["seed"])
    if seen and config.map_type == "fixed":
        layouts.add(None)
    trained = {geometry(RescueEnvironment(index, s, map_type=config.map_type)) for s in layouts}
    if map_type != "fixed":
        # Reject the whole common evaluation block on any overlap, even across learners.
        for attempt in range(50):
            if all(geometry(RescueEnvironment(index, seed + index * 100_000 + i,
                                              map_type=map_type)) not in trained for i in range(episodes)):
                break
            seed = (seed + episodes) % 2**32
        else:
            raise ValueError("Could not isolate held-out maps")
    rows = []
    for name, agent in models.items():
        result = evaluate(agent, episodes, seed, [index], map_type)["results"][0]
        members = [a.name for a in getattr(agent, "members", (agent,))]
        familiar = map_type == config.map_type == "fixed" and seen.issuperset(members)
        # A generated training layout may also match the fixed benchmark by chance.
        overlap = map_type == "fixed" and geometry(RescueEnvironment(index)) in trained
        group = "Familiar" if familiar else "Shared layout" if overlap else "Held-out"
        rows.append(dict(model_id=model_id, algorithm=name, evaluation="Frozen", group=group,
                         seed=seed, training_seconds=sum(duration[m] for m in members),
                         **{k: v for k, v in result.items() if not isinstance(v, dict)}))
    return rows
