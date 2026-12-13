"""Automatic training-only difficulty controller."""

from collections import deque
from statistics import fmean

from .maps import SCENARIOS


class Curriculum:
    def __init__(self, initial, window=40):
        self.level = initial
        self.window = deque(maxlen=window)
        self.transitions = []
        self.last_change = 0

    def observe(self, episode, metrics):
        spec = SCENARIOS[self.level]
        # Conservative bounds from the actual per-action and terminal rewards.
        floor = -10 * spec.limit - 25
        ceiling = 50 * spec.victim_count + 100
        score = (metrics["total_reward"] - floor) / (ceiling - floor)
        self.window.append((metrics["success"], score))
        if len(self.window) < self.window.maxlen or episode - self.last_change < self.window.maxlen:
            return None
        success, reward = map(fmean, zip(*self.window))
        delta = 0
        if success >= .8 and reward >= .85:
            delta = 1
        elif success <= .25 and reward <= .80:
            delta = -1
        target = self.level + delta
        if not delta or not 0 <= target < len(SCENARIOS):
            return None
        change = dict(episode=episode, previous=spec.name, following=SCENARIOS[target].name,
                      success=success, normalized_reward=reward)
        self.transitions.append(change)
        self.level, self.last_change = target, episode
        self.window.clear()
        return change
