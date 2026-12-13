"""End-to-end dashboard API and policy regression checks."""
import copy
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from backend.app import __main__ as api, calibration, voice
from backend.app.agent import LEARNERS, Ensemble
from backend.app.dashboard import comparison, studies
from backend.app.deployment import Deployment
from backend.app.environment import ACTIONS, RescueEnvironment
from backend.app.jobs import TrainingJobs
from backend.app.training import Config
from backend.tests import test_phase3


class DashboardTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.jobs = TrainingJobs(self.root)

    def train(self, **kwargs):
        self.jobs.start(Config(episodes=12, **kwargs))
        self.jobs.worker.join(10)
        self.assertEqual(self.jobs.job["status"], "completed")
        return self.jobs.model_id

    def test_online_learner_types_voting_and_restart(self):
        model_id = self.train(algorithm="all")
        for name in (*LEARNERS, "Ensemble"):
            with self.subTest(name=name):
                policy = self.jobs.policy(name)
                originals = getattr(policy, "members", (policy,))
                before = [copy.deepcopy(a.q_values) for a in originals]
                kwargs = dict(directory=self.root, model_id=model_id)
                session = Deployment(RescueEnvironment(1, 21, map_type="dynamic"), policy, 15, **kwargs)
                if name == "Ensemble":
                    self.assertIsInstance(session.memory, Ensemble)
                    self.assertEqual(session.memory.method, "vote")
                while not session.env.done:
                    pending = session.pending
                    action, _ = session.step()
                    if pending is not None:
                        self.assertEqual(action, ACTIONS[pending])
                self.assertGreater(session.updates, 0)
                restored = Deployment(RescueEnvironment(1, 22, map_type="dynamic"), policy, 16, **kwargs)
                for i, learner in enumerate(session.learners):
                    self.assertIs(type(learner), LEARNERS[learner.name])
                    self.assertNotEqual(before[i], learner.q_values)
                    self.assertEqual(before[i], originals[i].q_values)
                    self.assertEqual(learner.q_values, restored.learners[i].q_values)

    def test_comparison_all_scenarios_and_map_types(self):
        model = self.train(algorithm="all")
        for level in range(4):
            for mode in ("fixed", "random", "dynamic"):
                rows = comparison(self.jobs, model, level, mode, 2)
                self.assertEqual([r["algorithm"] for r in rows], [*LEARNERS, "Ensemble"])
                self.assertEqual({r["group"] for r in rows}, {"Familiar" if mode == "fixed" else "Held-out"})
                self.assertAlmostEqual(rows[-1]["training_seconds"], sum(r["training_seconds"] for r in rows[:-1]))
                self.assertTrue(all(r["evaluation"] == "Frozen" for r in rows))
        with self.assertRaises(RuntimeError):
            comparison(self.jobs, "wrong", 0, "fixed", 1)

    def test_held_out_excludes_training_seed(self):
        model = self.train(algorithm="SARSA", difficulty="Easy", map_type="random", seed=0)
        row, = comparison(self.jobs, model, 0, "dynamic", 1, seed=0)
        self.assertNotEqual(row["seed"], 0)
        self.assertEqual(row["group"], "Held-out")
        self.assertEqual(row["algorithm"], "SARSA")

    def test_single_learner_does_not_substitute_or_form_an_ensemble(self):
        for name in ("SARSA", "Expected SARSA", "Hierarchical", "Transfer Q", "Cooperative"):
            self.train(algorithm=name)
            self.assertEqual(self.jobs.status()["available"], [name])
            self.assertEqual(self.jobs.policy().name, name)
            with self.assertRaises(ValueError):
                self.jobs.selection("Q-Learning")

    def test_failed_calibration_cannot_enable_live_commands(self):
        with patch.object(calibration, "ROOT", self.root):
            # The legacy speech experiment path must never be used for live recognition.
            with patch.object(voice, "MODEL", self.root / "voice.npz"):
                voice.MODEL.write_bytes(b"legacy")
                self.assertFalse(calibration.status()["ready"])
            sample = test_phase3.VoiceTests.samples
            for word, freq in zip(voice.COMMANDS, (200, 600, 1200, 2000)):
                for offset in (-1, 0, 1):
                    calibration.record(sample(freq + offset), "train", word)
                calibration.record(sample(freq + .5), "test", word)
            calibration.record(sample(200.4), "test", "unknown")
            self.assertFalse(calibration.calibrate(True)["ready"])
            with self.assertRaises(RuntimeError):
                calibration.recognize(sample(200.5))

    def test_intervention_archive(self):
        arms = {r["arm"] for r in studies() if r["mode"] == "intervention"}
        self.assertEqual(arms, {"online", "frozen"})

    def test_http_training_lock_and_live_metrics(self):
        class Quiet(api.Handler):
            def log_message(self, *args):
                pass

        model = self.train(algorithm="Cooperative")
        server = api.ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)

        def request(path, body=None, status=200):
            req = Request(f"http://127.0.0.1:{server.server_port}/api/{path}",
                          json.dumps(body).encode() if body is not None else None,
                          {"Content-Type": "application/json"})
            try:
                response = urlopen(req, timeout=5)
            except HTTPError as exc:
                response = exc
            with response:
                self.assertEqual(response.status, status)
                return json.load(response)

        with patch.multiple(api, jobs=self.jobs, active_mission=None, deployment=None):
            request("mission/reset", {"algorithm": "SARSA"}, 400)
            request("mission/reset", {"algorithm": "Cooperative", "model_id": model}, 201)
            first = request("mission/agent-step", {"steps": 0})["mission"]
            self.assertEqual(len(first["robots"]), 2)
            request("mission/agent-step", {"steps": 0}, 409)
            job = request("agent/train", {"episodes": 20000, "algorithm": "all"}, 202)["job"]
            request("mission/agent-step", {}, 409)
            for _ in range(100):
                live = request("training/metrics?offset=1")
                if live["history"]:
                    break
            self.assertEqual(live["model_id"], job["id"])
            self.assertGreater(len(live["history"]), 0)
            self.assertEqual(live["history"][0]["episode"], 2)
            request("training/cancel", {"id": job["id"]})
            self.jobs.worker.join(5)
            self.assertEqual(request("training/metrics")["model_id"], model)
            request("comparison", {"model_id": model, "scenario": "Easy", "map_type": "fixed", "episodes": 1})
            request("training/metrics?offset=-1", status=400)

    def test_calibration_record_validate_and_reject_tampering(self):
        # Acoustic fixtures exercise the pipeline in a disposable directory only.
        sample = test_phase3.VoiceTests.samples
        with patch.object(calibration, "ROOT", self.root):
            with self.assertRaises(RuntimeError):
                calibration.recognize(sample(200))
            with self.assertRaises(ValueError):
                calibration.calibrate(True)
            with self.assertRaises(ValueError):
                calibration.record(sample(0), "test", "unknown")
            for word, freq in zip(voice.COMMANDS, (200, 600, 1200, 2000)):
                for offset in (-1, 0, 1):
                    calibration.record(sample(freq + offset), "train", word)
                calibration.record(sample(freq + .5), "test", word)
            with self.assertRaises(ValueError):
                calibration.record(sample(200), "test", "start")
            calibration.record(sample(3600), "test", "unknown")
            with self.assertRaises(ValueError):
                calibration.calibrate(False)
            report = calibration.calibrate(True)
            self.assertTrue(report["ready"], report)
            self.assertEqual(calibration.recognize(sample(600.5))["command"], "stop")
            (self.root / "human.npz").write_bytes(b"changed")
            self.assertFalse(calibration.status()["ready"])
            with self.assertRaises(RuntimeError):
                calibration.recognize(sample(600.5))
