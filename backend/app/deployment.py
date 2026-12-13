"""Online deployment with isolated model-specific memory. Evaluation remains frozen."""

from copy import deepcopy
import gzip
import json
import os
import random
from tempfile import NamedTemporaryFile
from time import perf_counter

from .agent import Ensemble, QLearningAgent, encode, greedy
from .environment import ACTIONS
from .jobs import FORMAT, pack, unpack
from .rescue import RescuePolicy, Responders


class Deployment:
    def __init__(self, env, policy, seed=None, *, directory=None, model_id=None, online=True):
        self.env, self.base = env, policy
        self.rng = random.Random(seed)
        self.online = online and env.map_type == "dynamic"
        self.events = []
        self.updates = 0
        self.seconds = 0.
        self.file = None
        self.team = None
        if isinstance(policy, RescuePolicy):
            self.memory = deepcopy(policy) if self.online else policy
            self.team = Responders(env, self.memory, self.rng)
        else:
            source = policy.members[0] if isinstance(policy, Ensemble) else policy
            self.memory = QLearningAgent(seed, source.alpha, source.gamma, policy.representation)
            self.memory.name = policy.name
        if self.online and directory is not None:
            self.file = directory / "online" / f"{model_id}-{policy.name}.json.gz"
            if self.file.exists():
                with gzip.open(self.file, "rt") as stream:
                    data = json.load(stream)
                if (data["format"] != FORMAT or data["source"] != model_id
                        or data["model"]["algorithm"] != policy.name):
                    raise ValueError("Incompatible deployment memory")
                unpack(self.memory, data["model"])
        self.model_id = model_id

    def save(self):
        if not self.file or not self.updates:
            return
        self.file.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=self.file.parent, delete=False) as temp:
            try:
                with gzip.open(temp, "wt", compresslevel=1) as stream:
                    json.dump(dict(format=FORMAT, source=self.model_id, model=pack(self.memory),
                                   events=self.events, updates=self.updates, seconds=self.seconds),
                              stream, allow_nan=False)
                temp.close()
                os.replace(temp.name, self.file)
            finally:
                temp.close()
                if os.path.exists(temp.name):
                    os.unlink(temp.name)

    def scores(self, state, allowed):
        if state in self.memory.q_values:
            return self.memory.values(state)
        if isinstance(self.base, Ensemble):
            return self.base.values(state, allowed, self.rng)
        return self.base.values(state)

    def step(self):
        env = self.env
        changes = len(env.changes)
        rescues = env.rescued_mask
        adapting = self.online and bool(changes)
        epsilon = .08 if adapting else 0.
        start = perf_counter()
        if self.team:
            action, reward = self.team.step(epsilon, adapting)
        else:
            key = encode(env, self.base.representation)
            allowed = env.allowed_actions()
            scores = self.scores(key, allowed)
            if epsilon and self.rng.random() < epsilon:
                index = self.rng.choice(allowed)
            else:
                index = greedy(scores, allowed, self.rng)
            action = ACTIONS[index]
            reward = env.advance(action)
            if adapting:
                # Sparse off-policy continuation, initialized from the frozen policy.
                row = self.memory.q_values.setdefault(key, list(scores))
                target = reward
                if not env.done:
                    following = encode(env, self.base.representation)
                    mask = env.allowed_actions()
                    future = self.scores(following, mask)
                    target += self.memory.gamma * max(future[a] for a in mask)
                row[index] += self.memory.alpha * (target - row[index])
        if adapting:
            self.seconds += perf_counter() - start
            self.updates += 1
        if env.rescued_mask != rescues:
            for event in self.events:
                if event["recovery_steps"] is None:
                    event["recovery_steps"] = env.steps - event["step"]
        if len(env.changes) > changes:
            self.events.append(dict(step=env.steps, changes=env.changes[changes:], recovery_steps=None))
        if env.done:
            self.save()
        return action, reward

    def snapshot(self):
        return dict(self.env.snapshot(), algorithm=self.base.name, model_id=self.model_id,
                    robots=self.team.robots() if self.team else None,
                    adaptation=dict(events=self.events, updates=self.updates, seconds=self.seconds))
