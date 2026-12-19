"""Summarize a completed experiment without pooling different tasks."""

from collections import defaultdict
import csv
import gzip
from statistics import fmean

from .experiments import ROOT, SEEDS, write_csv
from .app.training import DIFFICULTIES

SERIES = [
    ("phase1", "Q-Learning", "Phase 1 Q", "#667085"),
    ("default", "Q-Learning", "Compact Q", "#007e73"),
    ("default", "SARSA", "SARSA", "#c35415"),
    ("default", "Expected SARSA", "Expected SARSA", "#5244c4"),
]


def summarize_runs():
    groups = defaultdict(list)
    with (ROOT / "comparison.csv").open() as stream:
        for row in csv.DictReader(stream):
            key = tuple(row[k] for k in ("trial", "algorithm", "scenario", "map_type"))
            groups[key].append(row)
    summary = []
    for (trial, algorithm, difficulty, mode), rows in groups.items():
        assert {int(r["seed"]) for r in rows} == set(SEEDS) and len(rows) == len(SEEDS)
        assert len({r["episodes"] for r in rows}) == 1
        result = dict(trial=trial, algorithm=algorithm, difficulty=difficulty, map_type=mode,
                      episodes=sum(int(r["episodes"]) for r in rows))
        for field in ("success_rate", "average_reward", "average_steps", "average_energy_used",
                      "average_hazards", "average_victims_rescued", "average_blocked_movements",
                      "training_seconds", "states", "visited_fraction"):
            result[field] = round(fmean(float(r[field]) for r in rows), 5)
        summary.append(result)
    write_csv(ROOT / "summary.csv", summary)


def plot():
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1040 690" font-family="sans-serif" fill="#172c40">',
           '<rect width="100%" height="100%" fill="white"/>',
           '<text x="45" y="40" font-size="24" font-weight="bold">Fixed layouts · training success</text>',
           '<text x="45" y="67">Trailing 100 episodes per difficulty, averaged over three seeds</text>']
    for i, name in enumerate(DIFFICULTIES):
        x, y = 75 + 505 * (i % 2), 165 + 250 * (i // 2)
        svg.append(f'<text x="{x}" y="{y-18}" font-weight="bold">{name}</text>')
        for percent in (0, 50, 100):
            height = y + 170 - percent * 1.7
            svg.append(f'<path d="M{x} {height}h410" stroke="#d1dae3"/>')
            svg.append(f'<text x="{x-8}" y="{height+4}" font-size="13" text-anchor="end">{percent}%</text>')
        for step in range(0, 4001, 1000):
            svg.append(f'<text x="{x+410*step/4000}" y="{y+192}" font-size="13" text-anchor="middle">{step}</text>')
    for j, (trial, algorithm, label, color) in enumerate(SERIES):
        svg.append(f'<text x="{45+j*225}" y="105" font-weight="bold" fill="{color}">━ {label}</text>')
        runs = []
        for seed in SEEDS:
            latest = {}
            sample = defaultdict(list)
            with gzip.open(ROOT / f"{trial}-{seed}" / f"{algorithm}.csv.gz", "rt") as stream:
                for row in csv.DictReader(stream):
                    latest[row["difficulty"]] = float(row["rolling_success"])
                    if int(row["episode"]) % 40 == 0:
                        for name in DIFFICULTIES:
                            sample[name].append(latest[name])
            runs.append(sample)
        for i, name in enumerate(DIFFICULTIES):
            x, y = 75 + 505 * (i % 2), 165 + 250 * (i // 2)
            points = " ".join(f"{x+4.1*k:.1f},{y+170*(1-fmean(values)):.1f}"
                              for k, values in enumerate(zip(*(r[name] for r in runs)), 1))
            svg.append(f'<polyline points="{points}" stroke="{color}" stroke-width="2.2" fill="none"/>')
    svg.append('<text x="520" y="654" text-anchor="middle">Total training episodes per learner</text></svg>')
    (ROOT / "learning-curves.svg").write_text("\n".join(svg) + "\n")


if __name__ == "__main__":
    summarize_runs()
    plot()
