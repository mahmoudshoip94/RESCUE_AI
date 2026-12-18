"""Immutable rescue layouts and validation. No navigation data leaves the validator."""

from collections import deque
from dataclasses import dataclass
from functools import lru_cache
from itertools import permutations
import random

Cell = tuple[int, int]
MOVES = ((-1, 0), (1, 0), (0, -1), (0, 1))


@dataclass(frozen=True)
class Difficulty:
    name: str
    rows: int
    columns: int
    victim_count: int
    wall_density: float
    hazard_density: float
    limit: int
    slip: float = 0.0

    def __post_init__(self):
        for value in (self.rows, self.columns, self.victim_count, self.limit):
            if type(value) is not int or value < 1:
                raise ValueError("Dimensions, victims and step limit must be positive integers")
        if not all(0 <= x <= 1 for x in (self.wall_density, self.hazard_density, self.slip)):
            raise ValueError("Probabilities must be between zero and one")
        if sum(self.counts) + self.victim_count + 1 > self.rows * self.columns:
            raise ValueError("Not enough space for the requested entities")
        if self.limit < 2 * self.victim_count:
            raise ValueError("Too few steps to visit and rescue all victims")

    @property
    def spawn(self):
        return self.rows - 1, 0

    @property
    def counts(self):
        cells = self.rows * self.columns
        return round(cells * self.wall_density), round(cells * self.hazard_density)

    def contains(self, cell):
        row, column = cell
        return 0 <= row < self.rows and 0 <= column < self.columns


SCENARIOS = (
    Difficulty("Easy", 5, 5, 1, .08, .04, 30),
    Difficulty("Medium", 8, 8, 2, .14, .08, 64),
    Difficulty("Hard", 12, 12, 3, .18, .10, 120),
    Difficulty("Expert", 15, 15, 4, .22, .12, 180),
)


@dataclass(frozen=True)
class Layout:
    start: Cell
    victims: tuple[Cell, ...]
    walls: frozenset[Cell]
    hazards: frozenset[Cell]


def rescue_ticks(spec, position, walls, remaining, budget):
    """BFS over cells and visited victims. Reserve one RESCUE per victim."""
    if not remaining:
        return 0
    moves_left = budget - len(remaining)
    bits = {cell: 1 << i for i, cell in enumerate(remaining)}
    goal = (1 << len(remaining)) - 1
    initial = (position, bits.get(position, 0))
    queue = deque([(initial, 0)])
    seen = {initial}
    while queue:
        ((row, col), mask), distance = queue.popleft()
        if distance > moves_left:
            break
        if mask == goal:
            return distance + len(remaining)
        for dr, dc in MOVES:
            cell = row + dr, col + dc
            if spec.contains(cell) and cell not in walls:
                state = cell, mask | bits.get(cell, 0)
                if state not in seen:
                    seen.add(state)
                    queue.append((state, distance + 1))
    return None


def solvable(spec, position, walls, remaining, budget):
    return rescue_ticks(spec, position, walls, remaining, budget) is not None


@lru_cache(maxsize=256)
def initial_rescue_ticks(spec, layout):
    return rescue_ticks(spec, layout.start, layout.walls, layout.victims, spec.limit)


@lru_cache(maxsize=64)
def benchmark_deadline(spec, layout, severities, deadlines):
    """Select one deadline separating two feasible visit orders on a fixed map."""
    if spec not in SCENARIOS or len(layout.victims) < 2:
        return None
    cells = (layout.start, *layout.victims)
    distances = {(a, b): rescue_ticks(spec, a, layout.walls, (b,), spec.limit)
                 for a in cells for b in layout.victims if a != b}
    arrivals = []
    for order in permutations(range(len(layout.victims))):
        elapsed, position = 0, layout.start
        times = [0] * len(order)
        for i in order:
            target = layout.victims[i]
            elapsed += distances[position, target]
            times[i], position = elapsed, target
        if elapsed <= spec.limit:
            arrivals.append(times)
    feasible = [times for times in arrivals if all(t <= d for t, d in zip(times, deadlines))]
    for i in sorted(range(len(deadlines)), key=severities.__getitem__, reverse=True):
        earliest = min(times[i] for times in feasible)
        latest = max(times[i] for times in arrivals)
        if earliest < latest:
            return i, (earliest + latest) // 2
    return None


def valid_layout(spec, layout):
    """Check the initial spawn, disjoint terrain and a rescue route within budget."""
    occupied = layout.walls | layout.hazards | set(layout.victims) | {layout.start}
    expected = 1 + len(layout.walls) + len(layout.hazards) + spec.victim_count
    return (len(layout.victims) == spec.victim_count and len(occupied) == expected
            and all(spec.contains(cell) for cell in occupied)
            and initial_rescue_ticks(spec, layout) is not None)


def generate(spec, rng, start):
    if not spec.contains(start):
        raise ValueError("Spawn outside map")
    cells = [(r, c) for r in range(spec.rows) for c in range(spec.columns)
             if (r, c) != start]
    walls, hazards = spec.counts
    for _ in range(100):
        rng.shuffle(cells)
        layout = Layout(start, tuple(cells[-spec.victim_count:]),
                        frozenset(cells[:walls]), frozenset(cells[walls:walls + hazards]))
        if valid_layout(spec, layout):
            return layout
    raise ValueError("No solvable layout found in 100 attempts")


@lru_cache(maxsize=64)
def fixed_layout(spec, start):
    if spec == SCENARIOS[0] and start == spec.spawn:
        # Retain the V2 Easy terrain and first victim.
        layout = Layout(start, ((0, 1),), frozenset({(2, 2), (3, 2)}), frozenset({(1, 2)}))
        if not valid_layout(spec, layout):
            raise ValueError("Invalid Easy layout")
        return layout
    return generate(spec, random.Random(2026), start)
