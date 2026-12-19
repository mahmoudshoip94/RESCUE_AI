"""Dashboard reports use only frozen policies and recorded experimental results."""
import csv
from pathlib import Path

from .environment import SCENARIOS, RescueEnvironment
from .training import summarize, validate_budget
from .deployment import Deployment


def studies():
    path = Path(__file__).resolve().parents[2] / "docs" / "phase3-summary.csv"
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def geometry(env):
    return env.layout.start, frozenset(env.layout.victims), env.layout.walls, env.layout.hazards


def comparison(jobs, model_id, index, map_type, episodes, seed=9000, mode="Frozen"):
    if mode not in ("Frozen", "Paired"):
        raise ValueError("Unknown evaluation mode")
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
    fixed_seen = set()
    for row in history:
        name = row["algorithm"]
        duration[name] = row["seconds"]
        if row["difficulty"] == difficulty:
            seen.add(name)
            actual = ("fixed" if (row["episode"] - 1) % 2 == 0 else "random") if config.map_type == "mixed" else config.map_type
            if actual == "fixed":
                fixed_seen.add(name)
                layouts.add(("fixed", None))
            else:
                layouts.add((actual, row["seed"]))
    trained = {geometry(RescueEnvironment(index, seed, map_type=kind)) for kind, seed in layouts}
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
        members = [a.name for a in getattr(agent, "members", (agent,))]
        familiar = map_type == "fixed" and fixed_seen.issuperset(members)
        # A generated training layout may also match the fixed benchmark by chance.
        overlap = map_type == "fixed" and geometry(RescueEnvironment(index)) in trained
        group = "Familiar" if familiar else "Shared layout" if overlap else "Held-out"
        epsilon = .08 if mode == "Paired" else 0.
        for online in ([False, True] if mode == "Paired" else [False]):
            outcomes = []
            updates = events = recovered = recovery_ticks = 0
            for episode in range(episodes):
                episode_seed = seed + index * 100_000 + episode
                env = RescueEnvironment(index, episode_seed, map_type=map_type)
                session = Deployment(env, agent, episode_seed + 2**40, online=online, epsilon=epsilon)
                while not env.done:
                    session.step()
                outcomes.append(env.metrics())
                updates += session.updates
                events += len(session.events)
                for event in session.events:
                    if event["recovery_steps"] is not None:
                        recovered += 1
                        recovery_ticks += event["recovery_steps"]
            rows.append(dict(model_id=model_id, algorithm=name, evaluation="Online" if online else "Frozen",
                             scenario=difficulty, map_type=map_type, group=group, seed=seed, epsilon=epsilon,
                             training_seconds=sum(duration[m] for m in members), updates_per_episode=updates/episodes,
                             events=events, recovered=recovered, recovery_steps=recovery_ticks/recovered if recovered else None,
                             **summarize(outcomes)))
    return rows
