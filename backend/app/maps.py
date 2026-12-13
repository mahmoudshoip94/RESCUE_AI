"""Immutable rescue layouts and validation. No navigation data leaves the validator."""

from collections import deque
from dataclasses import dataclass
from functools import lru_cache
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


def solvable(spec, position, walls, remaining, budget):
    """BFS over cells and visited victims. Reserve one RESCUE per victim."""
    if not remaining:
        return True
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
            return True
        for dr, dc in MOVES:
            cell = row + dr, col + dc
            if spec.contains(cell) and cell not in walls:
                state = cell, mask | bits.get(cell, 0)
                if state not in seen:
                    seen.add(state)
                    queue.append((state, distance + 1))
    return False


def generate(spec, rng, start):
    cells = [(r, c) for r in range(spec.rows) for c in range(spec.columns)
             if (r, c) != start]
    walls, hazards = spec.counts
    for _ in range(100):
        rng.shuffle(cells)
        layout = Layout(start, tuple(cells[-spec.victim_count:]),
                        frozenset(cells[:walls]), frozenset(cells[walls:walls + hazards]))
        if solvable(spec, start, layout.walls, layout.victims, spec.limit):
            return layout
    raise ValueError("No solvable layout found in 100 attempts")


@lru_cache(maxsize=64)
def fixed_layout(spec, start):
    if spec == SCENARIOS[0] and start == (4, 0):
        # Retain the V2 Easy terrain and first victim.
        layout = Layout(start, ((0, 1),), frozenset({(2, 2), (3, 2)}), frozenset({(1, 2)}))
        if not solvable(spec, start, layout.walls, layout.victims, spec.limit):
            raise ValueError("Invalid Easy layout")
        return layout
    return generate(spec, random.Random(2026), start)
