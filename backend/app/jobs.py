"""One background trainer per server. Publish only complete, compatible model bundles."""

from dataclasses import asdict, replace
import gzip
import json
import math
import os
import zlib
from pathlib import Path
from statistics import fmean
from tempfile import NamedTemporaryFile
from threading import Event, Lock, Thread
from time import time_ns

from .agent import Ensemble, STATE_VERSION
from .rescue import RescuePolicy
from .environment import ACTIONS, SCENARIOS
from .training import Cancelled, Config, make_agent, train

STORE = Path(__file__).resolve().parents[2] / "models" / "phase2"
FORMAT = {"schema": 6, "environment": "v4-phase4-r3", "state": STATE_VERSION,
          "actions": list(ACTIONS), "difficulties": [asdict(s) for s in SCENARIOS]}


def tables(agent):
    return agent.tables if isinstance(agent, RescuePolicy) else [agent]


def pack(agent):
    if agent.representation == STATE_VERSION:
        return {"algorithm": agent.name, "completed": agent.trained_episodes,
                "table": list(agent.q_values.items())}
    return {"algorithm": agent.name, "state": agent.representation,
            "completed": agent.trained_episodes,
            "tables": [list(t.q_values.items()) for t in tables(agent)]}


def unpack(agent, model):
    if "table" in model:  # Phase 2 stored a single local-v1 table
        if agent.representation != STATE_VERSION:
            raise ValueError("Incompatible old table")
        records = [model["table"]]
    else:
        if model["state"] != agent.representation:
            raise ValueError("Incompatible policy state")
        records = model["tables"]
    if len(records) != len(tables(agent)):
        raise ValueError("Missing policy tables")
    for index, (table, rows) in enumerate(zip(tables(agent), records)):
        base = 9 if agent.representation == STATE_VERSION else 4
        lengths = {14} if agent.representation == STATE_VERSION else {base + 1 + s.victim_count for s in SCENARIOS}
        if isinstance(agent, RescuePolicy):
            lengths = {(3 + 4 * s.victim_count if index < agent.count else 3) for s in SCENARIOS}
        for key, values in rows:
            if (len(key) not in lengths or any(type(i) is not int for i in key)
                    or len(values) != len(ACTIONS)
                    or any(type(q) not in (int, float) or not math.isfinite(q) for q in values)):
                raise ValueError("Invalid state or action values")
            table.q_values[tuple(key)] = values
        if len(table.q_values) != len(rows):
            raise ValueError("Duplicate state")


def bundle(config, agents, history):
    return {**FORMAT, "config": asdict(config), "history": history,
            "models": [pack(a) for a in agents]}


def policies(agents, seed):
    result = {a.name: a for a in agents}
    if len(result) == 3:
        result[Ensemble.name] = Ensemble(agents, seed, method="vote")
    return result


def restore(data):
    if any(data.get(key) != value for key, value in FORMAT.items()):
        raise ValueError("Incompatible environment, state or model format")
    config = Config(**data["config"])
    if asdict(config) != data["config"]:
        raise ValueError("Missing training configuration")
    models, history = data["models"], data["history"]
    if [m["algorithm"] for m in models] != config.algorithms or len(history) != len(models) * config.episodes:
        raise ValueError("Incomplete model bundle")
    agents = []
    for index, model in enumerate(models):
        name = model["algorithm"]
        rows = history[index * config.episodes:(index + 1) * config.episodes]
        if model["completed"] != config.episodes or any(
                row["algorithm"] != name or row["episode"] != i or row["map_type"] != config.map_type
                for i, row in enumerate(rows, 1)):
            raise ValueError("Inconsistent episode metadata")
        expected = config.difficulty
        for row in rows:
            if expected != "all" and row["difficulty"] != expected:
                raise ValueError("Inconsistent curriculum")
            if row.get("transition"):
                expected = row["transition"]["following"]
        if any(row["difficulty"] not in {s.name for s in SCENARIOS}
               or row["seed"] != config.seed * 100_000 + i
               or type(row["success"]) is not bool for i, row in enumerate(rows)):
            raise ValueError("Incompatible training history")
        for row in rows:
            for key in ("rolling_reward", "rolling_success", "average_steps", "energy_used",
                        "epsilon", "hazards_encountered", "seconds"):
                if type(row[key]) not in (int, float) or not math.isfinite(row[key]):
                    raise ValueError("Invalid training metrics")
        agent = make_agent(replace(config, algorithm=name))
        unpack(agent, model)
        if not agent.size() or agent.size() != rows[-1]["states"]:
            raise ValueError("Inconsistent state count")
        agent.trained_episodes = config.episodes
        agent.training_success_rate = fmean(row["success"] for row in rows[-200:])
        agent.scenarios = list(dict.fromkeys(row["difficulty"] for row in rows))
        agents.append(agent)
    return config, policies(agents, config.seed), history


class TrainingJobs:
    def __init__(self, directory=STORE):
        self.directory = Path(directory)
        self.instance_id = str(time_ns())
        self.lock = Lock()
        self.cancelled = Event()
        self.models = {}
        self.history = []
        self.live = []
        self.config = None
        self.active = None
        self.model_id = None
        self.job = {"status": "idle"}
        saved = self.saved()
        if saved:
            try:
                self.load(saved[0])
            except ValueError as error:
                self.job = {"status": "failed", "error": str(error)}

    def saved(self):
        return sorted((p.name.split(".")[0] for p in self.directory.glob("*.json.gz")
                       if p.name.split(".")[0].isdigit()), reverse=True)

    def _activate(self, model_id, config, models, history):
        self.model_id, self.config = model_id, config
        self.models, self.history = models, history
        self.active = list(models)[-1]

    def load(self, model_id):
        if model_id not in self.saved():
            raise ValueError("Unknown model ID")
        try:
            with gzip.open(self.directory / f"{model_id}.json.gz", "rt") as stream:
                restored = restore(json.load(stream))
        except (OSError, EOFError, ValueError, TypeError, KeyError, AttributeError, OverflowError, zlib.error) as exc:
            raise ValueError("Corrupt or incompatible model bundle") from exc
        with self.lock:
            self._require_idle()
            self._activate(model_id, *restored)
            self.job = {"status": "idle"}

    def _require_idle(self):
        if self.job["status"] in ("running", "cancelling"):
            raise RuntimeError("Training already in progress")

    def policy(self, name=None):
        return self.selection(name)[0]

    def selection(self, name=None):
        with self.lock:
            if name is None:
                name = self.active
            if not isinstance(name, str) or name not in self.models:
                raise ValueError("Requested policy is not trained")
            return self.models[name], self.model_id, self.config

    def metrics(self, offset):
        with self.lock:
            live = self.job["status"] in ("running", "cancelling")
            model_id = self.job["id"] if live else self.model_id
            rows = (self.live if live else self.history)[offset:]
        return {"model_id": model_id, "history": rows}

    def status(self):
        with self.lock:
            agent = self.models.get(self.active)
            return {"instance_id": self.instance_id, "agent": agent.status() if agent else {"trained": False, "algorithm": None},
                    "available": list(self.models), "model_id": self.model_id,
                    "config": asdict(self.config) if self.config else None, "job": self.job.copy()}

    def start(self, config):
        with self.lock:
            self._require_idle()
            self.cancelled.clear()
            self.live = []
            self.job = {"id": str(time_ns()), "status": "running", "completed": 0,
                        "total": config.episodes * len(config.algorithms), "config": asdict(config)}
            self.worker = Thread(target=self._run, args=(config,), daemon=True)
            self.worker.start()
            return self.job.copy()

    def cancel(self, job_id):
        with self.lock:
            if self.job["status"] != "running" or self.job["id"] != job_id:
                raise RuntimeError("No matching running job")
            self.cancelled.set()
            self.job["status"] = "cancelling"
            return self.job.copy()

    def _episode_started(self, algorithm, episode, spec):
        with self.lock:
            self.job["current"] = dict(algorithm=algorithm, episode=episode, difficulty=spec.name,
                                       dimensions=[spec.rows, spec.columns])

    def _progress(self, row):
        with self.lock:
            self.live.append(row)
            self.job["completed"] += 1
            self.job["latest"] = row

    def _run(self, config):
        temporary = None
        try:
            agents, history = [], []
            for name in config.algorithms:
                agent, rows = train(replace(config, algorithm=name), progress=self._progress, episode_started=self._episode_started,
                                    cancelled=self.cancelled.is_set)
                agents.append(agent)
                history.extend(rows)
            models = policies(agents, config.seed)
            self.directory.mkdir(exist_ok=True, parents=True)
            with NamedTemporaryFile(dir=self.directory, delete=False) as file:
                temporary = Path(file.name)
                with gzip.open(file, "wt", compresslevel=1) as stream:
                    json.dump(bundle(config, agents, history), stream, allow_nan=False)
                file.flush()
                os.fsync(file.fileno())
            with self.lock:
                if self.cancelled.is_set():
                    raise Cancelled()
                model_id = self.job["id"]
                temporary.replace(self.directory / f"{model_id}.json.gz")
                self._activate(model_id, config, models, history)
                self.job["status"] = "completed"
        except Cancelled:
            with self.lock:
                self.job["status"] = "cancelled"
        except Exception as error:
            with self.lock:
                self.job.update(status="failed", error=str(error))
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
