"""Online deployment with isolated model-specific memory. Evaluation remains frozen."""

from copy import deepcopy
import gzip
import json
import os
import random
from tempfile import NamedTemporaryFile
from time import perf_counter

from .agent import Ensemble, SarsaAgent, encode, greedy
from .environment import ACTIONS
from .jobs import FORMAT, pack, unpack
from .rescue import RescuePolicy, Responders
from .route import RouteQAgent, route_actions


class Deployment:
    def __init__(self, env, policy, seed=None, *, directory=None, model_id=None, online=None, epsilon=None):
        self.env, self.base = env, policy
        self.rng = random.Random(seed)
        self.online = (env.map_type == "dynamic" or policy.name == "Cooperative") if online is None else online
        self.epsilon = (.08 if self.online else 0.) if epsilon is None else epsilon
        self.events = []
        self.updates = 0
        self.seconds = 0.
        self.file = None
        self.team = None
        self.pending = None
        self.memory = deepcopy(policy) if self.online else policy
        self.learners = getattr(self.memory, "members", (self.memory,))
        if isinstance(policy, RescuePolicy):
            self.team = Responders(env, self.memory, self.rng)
        if self.online and directory is not None:
            # Phase 3 single-table overlays cannot represent the voting policy.
            self.file = directory / "online" / f"{model_id}-{policy.name}-v4.json.gz"
            if self.file.exists():
                try:
                    with gzip.open(self.file, "rt") as stream:
                        data = json.load(stream)
                    records = data["models"]
                    if (data["format"] != FORMAT or data["source"] != model_id
                            or [m["algorithm"] for m in records] != [a.name for a in self.learners]):
                        raise ValueError("Incompatible deployment memory")
                    for learner, record in zip(self.learners, records):
                        unpack(learner, record)
                except (KeyError, TypeError, AttributeError, IndexError) as error:
                    raise ValueError("Damaged deployment memory") from error
        self.model_id = model_id

    def save(self):
        if not self.file or not self.updates:
            return
        self.file.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=self.file.parent, delete=False) as temp:
            try:
                with gzip.open(temp, "wt", compresslevel=1) as stream:
                    json.dump(dict(format=FORMAT, source=self.model_id, models=[pack(a) for a in self.learners],
                                   events=self.events, updates=self.updates, seconds=self.seconds),
                              stream, allow_nan=False)
                temp.close()
                os.replace(temp.name, self.file)
            finally:
                temp.close()
                if os.path.exists(temp.name):
                    os.unlink(temp.name)

    def choose(self, key, allowed, epsilon):
        if epsilon and self.rng.random() < epsilon:
            return self.rng.choice(allowed)
        scores = (self.memory.values(key, allowed, self.rng)
                  if isinstance(self.memory, Ensemble) else self.memory.values(key))
        return greedy(scores, allowed, self.rng)

    def step(self):
        env = self.env
        changes = len(env.changes)
        rescues = env.rescued_mask
        adapting = self.online
        epsilon = self.epsilon
        start = perf_counter()
        if self.team:
            action, reward = self.team.step(epsilon, adapting)
        else:
            key = encode(env, self.base.representation)
            allowed = env.allowed_actions()
            index = (self.memory.select_for(env, epsilon, self.rng) if isinstance(self.memory, RouteQAgent)
                     else self.pending if self.pending is not None else self.choose(key, allowed, epsilon))
            self.pending = None
            action = ACTIONS[index]
            reward = env.advance(action)
            if adapting:
                learning_reward = env.learning_reward
                following = encode(env, self.base.representation)
                mask = ((route_actions(env) if isinstance(self.memory, RouteQAgent) else env.allowed_actions())
                        if not env.done else ())
                # SARSA bootstraps from the action actually executed next, including a team vote.
                if mask and any(isinstance(a, SarsaAgent) for a in self.learners):
                    self.pending = self.choose(following, mask, epsilon)
                for learner in self.learners:
                    learner.update(key, index, learning_reward, following, env.done, mask,
                                   next_action=self.pending, epsilon=epsilon)
        if adapting:
            self.seconds += perf_counter() - start
            self.updates += 1
        if env.rescued_mask != rescues:
            for event in self.events:
                if event["recovery_steps"] is None:
                    event["recovery_steps"] = env.steps - event["step"]
        events = env.changes[changes:] + [
            dict(kind="expiration", victim=v.id) for v in env.victims
            if v.status == "Expired" and v.resolved_at == env.steps]
        if events:
            self.events.append(dict(step=env.steps, changes=events, recovery_steps=None))
        if env.done:
            self.save()
        return action, reward

    def snapshot(self):
        return dict(self.env.snapshot(), algorithm=self.base.name, model_id=self.model_id,
                    robots=self.team.robots() if self.team else None,
                    online=self.online, adaptation=dict(events=self.events, updates=self.updates, seconds=self.seconds))
