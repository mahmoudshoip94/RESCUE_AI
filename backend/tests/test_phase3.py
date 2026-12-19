import copy
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch


from backend.app.agent import Ensemble, LEARNERS, QLearningAgent
from backend.app.curriculum import Curriculum
from backend.app.deployment import Deployment
from backend.app.environment import FULL_SUCCESS, RESCUE_REWARD, ACTIONS, MOVES, RescueEnvironment
from backend.app.jobs import TrainingJobs
from backend.app.rescue import Option, RescuePolicy, Responders, goal_key, local_key
from backend.app.training import Config, evaluate, train
from backend.phase3_study import Intervention, run_episode


class EnsembleTests(unittest.TestCase):
    def test_vote_and_normalization_limit_outlier(self):
        agents = [cls() for cls in LEARNERS.values()]
        for agent, values in zip(agents, [(5, 0), (1, 0), (0, 500)]):
            agent.trained_episodes = 1
            agent.q_values[(0,)][:2] = values
            agent.q_values[(0,)][4] = 9999
        for method, expected in (("equal", 1), ("vote", 0), ("normalized", 0)):
            ensemble = Ensemble(agents, method=method)
            self.assertEqual(ensemble.select_action((0,), [0, 1]), expected)
            self.assertEqual(ensemble.values((1,), [0, 1]), (0,) * 6)

    def test_saved_ensemble_uses_selected_method(self):
        with tempfile.TemporaryDirectory() as root:
            jobs = TrainingJobs(root)
            jobs.start(Config(algorithm="all", episodes=4))
            jobs.worker.join(10)
            restored = TrainingJobs(root)
            self.assertEqual(restored.policy().method, "vote")
            model = restored.policy()
            before = model.rng.getstate()
            self.assertEqual(evaluate(model, 2, 3), evaluate(model, 2, 3))
            self.assertEqual(model.rng.getstate(), before)


class ResponderTests(unittest.TestCase):
    def test_goal_choice_option_discount_and_low_update(self):
        env = RescueEnvironment(1)
        policy = RescuePolicy("Hierarchical", 7, 1., .5)
        team = Responders(env, policy, random.Random(7))
        key = goal_key(env)
        nearest, = team.available(0)
        policy.high[0].q_values[key][nearest] = 6
        team.step(learn=True)
        self.assertEqual(team.options[0].goal, nearest)
        low, action, reward = team.pending[0]
        team._update_low(0, True, True)
        self.assertEqual(policy.low[0].values(low)[action], reward)
        team.options[0].value = -1.5
        team.options[0].elapsed = 2
        following, = team.available(0)
        policy.high[0].q_values[goal_key(env)][following] = 6
        team._finish(0, True)
        self.assertEqual(policy.high[0].values(key)[nearest], -1.5 + .25 * 6)

    def test_rescue_terminates_option_and_rewards_both_levels(self):
        env = RescueEnvironment(0)
        env.position = env.layout.victims[0]
        policy = RescuePolicy("Hierarchical", 2, 1., .9)
        team = Responders(env, policy, random.Random(2))
        high, low = goal_key(env), local_key(env, 0)
        policy.low[0].q_values[low][4] = 1
        expected = FULL_SUCCESS + RESCUE_REWARD[env.victims[0].severity]
        self.assertEqual(team.step(learn=True), ("RESCUE", expected))
        self.assertEqual(policy.high[0].values(high)[0], expected)
        self.assertEqual(policy.low[0].values(low)[4], expected)
        self.assertIsNone(team.options[0])

    def test_alternation_collision_reservations_and_energy(self):
        env = RescueEnvironment(1)
        policy = RescuePolicy("Cooperative", 3, .25, .96)
        team = Responders(env, policy, random.Random(3))
        self.assertNotEqual(team.positions[0], team.positions[1])
        # Arrange adjacent robots to exercise a collision from any starting layout.
        row, col = team.positions[0]
        team.positions[1] = next((row+dr, col+dc) for dr, dc in MOVES
                                 if env.spec.contains((row+dr, col+dc)) and (row+dr, col+dc) not in env.walls)
        initial = team.positions.copy()
        direction = MOVES.index(tuple(b-a for a, b in zip(*initial)))
        with patch.object(team, "choose", side_effect=lambda table, state, actions, epsilon: actions[0]), \
                patch.object(team, "actions", side_effect=[[direction], [5]]):
            self.assertEqual(team.step(learn=True), (ACTIONS[direction], -5))
            self.assertNotIn(team.options[0].goal, team.available(1))
            self.assertEqual(team.step(learn=True), ("WAIT", -1))
        self.assertEqual(team.positions, initial)
        self.assertEqual(team.collisions, [1, 0])
        self.assertEqual(team.energy, [1, .5])
        self.assertEqual(team.rewards, [-5, -1])
        self.assertEqual(sum(team.rewards), env.total_reward)
        self.assertEqual(env.steps, 2)

    def test_teammate_cannot_repeat_rescue(self):
        env = RescueEnvironment(1)
        policy = RescuePolicy("Cooperative", 5, 1., .9)
        team = Responders(env, policy, random.Random(4))
        team.positions[0] = env.layout.victims[0]
        with patch.object(team, "choose", side_effect=[0, 4]):
            self.assertEqual(team.step(learn=True)[1], RESCUE_REWARD[env.victims[0].severity])
        self.assertEqual(team.available(1), [1])
        self.assertNotIn(4, env.allowed_actions())
        self.assertEqual(env.metrics()["remaining_victims"], 1)

    def test_team_dynamic_mission_and_independent_learning(self):
        env = RescueEnvironment(1, 8, map_type="dynamic")
        policy = RescuePolicy("Cooperative", 5, .25, .96)
        team = Responders(env, policy, random.Random(4))
        while not env.done:
            team.step(.2, True)
            self.assertEqual(len(set(team.positions)), 2)
            self.assertTrue(env.walls.isdisjoint(team.positions))
        self.assertTrue(all(a.size() for a in policy.tables))
        self.assertIsNot(policy.low[0].q_values, policy.low[1].q_values)
        self.assertEqual(sum(team.rewards), env.total_reward)
        self.assertEqual(sum(team.energy), env.energy_used)
        self.assertGreater(min(team.energy), 0)

    def test_persist_option_and_transfer_tables(self):
        for name in ("Cooperative", "Hierarchical", "Transfer Q"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as root:
                jobs = TrainingJobs(root)
                jobs.start(Config(algorithm=name, difficulty="Medium", episodes=8, map_type="random"))
                jobs.worker.join(10)
                restored = TrainingJobs(root)
                self.assertEqual(restored.active, name)
                self.assertEqual(restored.policy().size(), jobs.policy().size())
                before = copy.deepcopy(restored.history)
                self.assertEqual(evaluate(restored.policy(), 2, 15), evaluate(jobs.policy(), 2, 15))
                self.assertEqual(before, restored.history)


class AdaptationTests(unittest.TestCase):
    def test_window_cooldown_thresholds_and_bounds(self):
        controller = Curriculum(0)
        good = dict(success=True, total_reward=140)
        poor = dict(success=False, total_reward=-100)
        for i in range(1, 40):
            self.assertIsNone(controller.observe(i, good))
        self.assertEqual(controller.observe(40, good)["following"], "Medium")
        for i in range(41, 80):
            self.assertIsNone(controller.observe(i, poor))
        self.assertEqual(controller.observe(80, poor)["following"], "Easy")
        for i in range(81, 150):
            self.assertIsNone(controller.observe(i, poor))
        top = Curriculum(3)
        for i in range(1, 100):
            self.assertIsNone(top.observe(i, dict(success=True, total_reward=230)))
        self.assertEqual(top.level, 3)

    def test_initial_level_and_control(self):
        config = Config(algorithm="Transfer Q", episodes=50, difficulty="Expert", seed=8)
        _, history = train(config)
        self.assertEqual(history[0]["difficulty"], "Expert")
        self.assertEqual(history[39]["transition"]["following"], "Hard")
        self.assertEqual(history[40]["difficulty"], "Hard")
        self.assertEqual(config.difficulty, "Expert")
        _, control = train(config, adaptive=False)
        self.assertTrue(all(row["difficulty"] == "Expert" for row in control))

    def test_fixed_deployment_is_frozen(self):
        agent, _ = train(Config(episodes=8))
        before = copy.deepcopy(agent.q_values)
        session = Deployment(RescueEnvironment(), agent, 4)
        while not session.env.done:
            session.step()
        self.assertEqual(session.updates, 0)
        self.assertEqual(before, agent.q_values)

    def test_online_td_and_restart_isolated_from_base(self):
        with tempfile.TemporaryDirectory() as directory:
            kwargs = dict(directory=Path(directory), model_id="test")
            agent = QLearningAgent()
            env = Intervention(1, 18, map_type="dynamic")
            session = Deployment(env, agent, 2, **kwargs)
            _, reward = session.step()
            self.assertEqual(session.updates, 1)
            self.assertEqual(session.events[0]["step"], 1)
            self.assertAlmostEqual(sum(next(iter(session.memory.q_values.values()))), .25 * env.learning_reward)
            session.step()
            self.assertEqual(session.updates, 2)
            self.assertFalse(agent.q_values)
            session.save()
            other = Deployment(Intervention(1, 18, map_type="dynamic"), agent, 2, **kwargs)
            self.assertEqual(session.memory.q_values, other.memory.q_values)
            self.assertFalse(agent.q_values)

    def test_online_team_reloads_both_levels_without_mutating_offline_tables(self):
        agent, _ = train(Config(algorithm="Cooperative", episodes=8))
        before = [copy.deepcopy(t.q_values) for t in agent.tables]
        with tempfile.TemporaryDirectory() as directory:
            kwargs = dict(directory=Path(directory), model_id="team")
            session = Deployment(RescueEnvironment(1, 3, map_type="dynamic"), agent, 12, **kwargs)
            while not session.env.done:
                session.step()
            restored = Deployment(RescueEnvironment(1, 3, map_type="dynamic"), agent, 12, **kwargs)
            self.assertEqual(before, [t.q_values for t in agent.tables])
            for original, saved, loaded in zip(before, session.memory.tables, restored.memory.tables):
                self.assertNotEqual(original, saved.q_values)
                self.assertEqual(saved.q_values, loaded.q_values)

    def test_first_post_change_rescue_records_recovery(self):
        env = Intervention(0, 21, map_type="dynamic")
        session = Deployment(env, QLearningAgent(), 7)
        session.step()
        self.assertIsNone(session.events[0]["recovery_steps"])
        env.position = env.layout.victims[0]
        with patch("backend.app.deployment.greedy", return_value=4):
            session.step()
        self.assertTrue(env.terminated)
        self.assertEqual(session.events[0]["recovery_steps"], 1)

    def test_paired_dynamic_events_match(self):
        env = Intervention(1, 73, map_type="dynamic")
        base = QLearningAgent()
        frozen, online = [run_episode(copy.deepcopy(env), base, 11, flag) for flag in (False, True)]
        self.assertEqual(frozen["events"][0]["changes"], online["events"][0]["changes"])
        self.assertEqual(frozen["updates"], 0)
        self.assertGreater(online["updates"], 0)
