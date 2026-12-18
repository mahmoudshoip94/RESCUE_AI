import copy
import gzip
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from backend.app import __main__ as api
from backend.app.agent import (LEARNERS, Ensemble, ExpectedSarsaAgent, QLearningAgent,
                               SarsaAgent, encode)
from backend.app.environment import FULL_SUCCESS, RESCUE_REWARD, RescueEnvironment
from backend.app.jobs import TrainingJobs, bundle, restore
from backend.app.training import Config, evaluate, learn_episode, train


class ControlTests(unittest.TestCase):
    def test_three_distinct_targets_with_mask(self):
        # Q=2, reward=3, alpha=.5, gamma=.8. Allowed next scores 10 and 2.
        for cls, future in [(QLearningAgent, 10), (SarsaAgent, 2), (ExpectedSarsaAgent, 9)]:
            with self.subTest(cls=cls):
                agent = cls(alpha=.5, gamma=.8)
                agent.q_values[(0,)][0] = 2
                agent.q_values[(1,)] = [10, 2, 99, 0, 0, 0]
                agent.update((0,), 0, 3, (1,), False, [0, 1], next_action=1, epsilon=.25)
                self.assertAlmostEqual(agent.values((0,))[0], 2 + .5 * (3 + .8 * future - 2))

    def test_expected_sarsa_ties_and_exploration(self):
        agent = ExpectedSarsaAgent(alpha=1, gamma=1)
        agent.q_values[(1,)] = [6, 6, 0, 100, 0, 0]
        for epsilon, expected in [(0, 6), (.5, 5), (1, 4)]:
            agent.update((0,), 0, 0, (1,), False, [0, 1, 2], epsilon=epsilon)
            self.assertEqual(agent.values((0,))[0], expected)

    def test_sarsa_executes_sampled_action(self):
        env = RescueEnvironment()
        env.steps = env.spec.limit - 2
        env.victims[0].deadline = env.spec.limit + 1
        agent = SarsaAgent(alpha=1)
        with patch.object(agent, "select_action", side_effect=[5, 0]) as choose, \
                patch.object(agent, "update", wraps=agent.update) as update:
            learn_episode(agent, env, .2, lambda: False)
        self.assertEqual(choose.call_count, 2)
        self.assertEqual(update.call_args_list[0].kwargs["next_action"], 0)
        self.assertEqual(update.call_args_list[1].args[1], 0)
        self.assertEqual(env.position, (3, 0))
        with self.assertRaises(ValueError):
            agent.update((0,), 0, 0, (1,), False, [1], next_action=2)

    def test_no_bootstrap_on_either_terminal_outcome(self):
        for cls in LEARNERS.values():
            for success in (True, False):
                env = RescueEnvironment()
                env.steps = env.spec.limit - 1
                env.victims[0].deadline = env.spec.limit + 1
                if success:
                    env.position = env.layout.victims[0]
                state = encode(env)
                agent = cls(alpha=1)
                with patch.object(agent, "select_action", return_value=4 if success else 5), \
                        patch.object(agent, "bootstrap", side_effect=AssertionError):
                    learn_episode(agent, env, 0, lambda: False)
                self.assertEqual(agent.values(state)[4 if success else 5], env.learning_reward)

    def test_compact_key_and_full_observation(self):
        env = RescueEnvironment()
        before, exact = encode(env), env.state()
        env.advance("WAIT")
        self.assertEqual(before, encode(env))
        self.assertNotEqual(exact, env.state())
        self.assertEqual(env.snapshot()["remaining_steps"], 29)
        env.hazards.add((3, 0))
        self.assertEqual(before, encode(env))  # The compact key encodes walls, not hazards.
        self.assertIn([3, 0], env.snapshot()["hazards"])

    def test_ensemble_average_missing_and_no_writes(self):
        members = [cls() for cls in LEARNERS.values()]
        with self.assertRaises(ValueError):
            Ensemble(members)
        for member in members:
            member.trained_episodes = 1
        members[0].q_values[(1,)][1] = 6
        members[1].q_values[(1,)][0] = 9
        ensemble = Ensemble(members)
        self.assertEqual(ensemble.values((1,))[:2], (3, 2))
        self.assertEqual(ensemble.select_action((1,), [0, 1]), 0)
        self.assertEqual(ensemble.values((2,)), (0,) * 6)
        self.assertEqual({ensemble.select_action((2,), [1, 5]) for _ in range(40)}, {1, 5})
        self.assertEqual([a.size() for a in members], [1, 1, 0])
        members[1].representation = "exact"
        with self.assertRaises(ValueError):
            Ensemble(members)

    def test_config_validation(self):
        for key, value in (("episodes", True), ("episodes", 20001), ("algorithm", "fake"),
                           ("difficulty", "Unknown"), ("map_type", "test"), ("alpha", 0),
                           ("gamma", 1.1), ("epsilon", float("nan")), ("decay", 0),
                           ("minimum", -1), ("seed", False), ("seed", -1)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                Config(**{key: value})
        with self.assertRaises(ValueError):
            Config(epsilon=.1, minimum=.2)

    def test_balanced_history_and_reproducibility(self):
        for name in LEARNERS:
            cfg = Config(algorithm=name, episodes=8, epsilon=.6, decay=.5, minimum=.2)
            a, rows = train(cfg)
            b, _ = train(cfg)
            self.assertEqual(a.q_values, b.q_values)
            self.assertEqual(len({r["difficulty"] for r in rows[:4]}), 4)
            self.assertEqual([r["epsilon"] for r in rows[:3]], [.6, .3, .2])
            for last in rows[4:]:
                first = next(r for r in rows if r["difficulty"] == last["difficulty"])
                self.assertEqual(last["rolling_reward"], (first["total_reward"] + last["total_reward"]) / 2)
                self.assertEqual(last["average_steps"], (first["steps"] + last["steps"]) / 2)
                self.assertGreater(last["seconds"], 0)

    def test_frozen_evaluation_on_all_map_types(self):
        for mode in ("fixed", "random", "dynamic"):
            agents = [train(Config(algorithm=name, difficulty="Easy", episodes=3, map_type=mode))[0]
                      for name in LEARNERS]
            tables = [copy.deepcopy(a.q_values) for a in agents]
            for policy in [*agents, Ensemble(agents)]:
                rng = policy.rng.getstate()
                result = evaluate(policy, 3, 700, [0], mode)
                self.assertEqual(result, evaluate(policy, 3, 700, [0], mode))
                row = result["results"][0]
                self.assertEqual(row["successful"]["episodes"] + row["failed"]["episodes"], 3)
                self.assertEqual(rng, policy.rng.getstate())
            self.assertEqual(tables, [a.q_values for a in agents])


class JobTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.jobs = TrainingJobs(self.root)

    def finish(self):
        self.jobs.worker.join(10)
        self.assertFalse(self.jobs.worker.is_alive())

    def test_save_restart_and_switch(self):
        first = self.jobs.start(Config(algorithm="all", episodes=8))["id"]
        self.finish()
        restored = TrainingJobs(self.root)
        self.assertEqual(restored.status()["job"]["status"], "idle")
        self.assertEqual(restored.active, "Ensemble")
        self.assertEqual(restored.history, self.jobs.history)
        self.assertEqual(len(restored.history), 24)
        for name in LEARNERS:
            self.assertEqual(restored.policy(name).q_values, self.jobs.policy(name).q_values)
        self.jobs.start(Config(algorithm="SARSA", episodes=3))
        self.finish()
        self.assertEqual(self.jobs.active, "SARSA")
        self.jobs.load(first)
        self.assertEqual(self.jobs.active, "Ensemble")

    def test_reject_incompatible_data_and_corrupt_file(self):
        config = Config(episodes=4)
        agent, history = train(config)
        data = bundle(config, [agent], history)
        for key in ("schema", "environment", "state", "actions", "difficulties"):
            with self.assertRaises(ValueError):
                restore({**data, key: "old"})
        data["models"][0]["table"][0][1][0] = float("inf")
        with self.assertRaises(ValueError):
            restore(data)
        with gzip.open(self.root / "1.json.gz", "wt") as stream:
            json.dump({"schema": 0}, stream)
        self.assertEqual(TrainingJobs(self.root).status()["job"]["status"], "failed")

    def test_failed_save_keeps_previous_policy(self):
        self.jobs.start(Config(episodes=4))
        self.finish()
        previous = self.jobs.policy()
        with patch.object(Path, "replace", side_effect=OSError("write failure")):
            self.jobs.start(Config(episodes=4))
            self.finish()
        self.assertIs(previous, self.jobs.policy())
        self.assertEqual(self.jobs.job["status"], "failed")
        self.assertEqual(len(list(self.root.iterdir())), 1)

    def test_live_api_conflict_progress_cancellation_and_restart(self):
        class Quiet(api.Handler):
            def log_message(self, *args):
                pass

        server = api.ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)

        def request(path, body=None, status=200):
            url = f"http://127.0.0.1:{server.server_port}/api/{path}"
            req = Request(url, None if body is None else json.dumps(body).encode(),
                          {"Content-Type": "application/json"})
            try:
                response = urlopen(req, timeout=5)
            except HTTPError as exc:
                response = exc
            with response:
                self.assertEqual(response.status, status)
                return json.load(response)

        with patch.object(api, "jobs", self.jobs), patch.object(api, "active_mission", None):
            request("agent/train", {"reward": 100}, 400)
            request("agent/train", {"episodes": 8, "algorithm": "all"}, 202)
            self.finish()
            before = request("training")
            self.assertEqual(before["job"]["completed"], 24)
            self.assertEqual(len(request("training/metrics")["history"]), 24)
            job = request("agent/train", {"episodes": 20000}, 202)["job"]
            self.assertEqual(request("health")["status"], "ok")
            request("agent/train", {}, 409)
            request("training/cancel", {"id": "old"}, 409)
            request("training/cancel", {"id": job["id"]})
            self.finish()
            self.assertEqual(request("training")["job"]["status"], "cancelled")
            self.assertEqual(request("agent")["model_id"], before["model_id"])
            self.assertEqual(len(request("models")["models"]), 1)
            api.jobs = TrainingJobs(self.root)
            request("mission/reset", {}, 201)
            for name in [*LEARNERS, "Ensemble"]:
                result = request("agent/evaluate", {"algorithm": name, "episodes": 1})
                self.assertEqual(result["algorithm"], name)
            self.assertEqual(request("mission/agent-step", {})["mission"]["steps"], 1)
