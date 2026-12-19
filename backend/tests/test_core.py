from dataclasses import replace
import copy
import unittest

from backend.app.agent import QLearningAgent, evaluate_agent, train_agent
from backend.app.environment import FULL_SUCCESS, RESCUE_REWARD, BASE, SCENARIOS, RescueEnvironment


class FixedRandom:
    def random(self):
        return 0.0

    def choice(self, values):
        return values[0]


class EnvironmentTests(unittest.TestCase):
    def test_reset_and_legal_move(self):
        env = RescueEnvironment(seed=7)
        self.assertEqual(env.snapshot()["position"], list(BASE))
        transition = env.step("UP")
        self.assertEqual(transition["mission"]["position"], [3, 0])
        self.assertEqual(transition["mission"]["energy_used"], 1)
        self.assertEqual(transition["mission"]["steps"], 1)

    def test_invalid_move_hits_boundary_and_consumes_step_and_energy(self):
        env = RescueEnvironment(seed=1)
        transition = env.step("LEFT")
        self.assertEqual(transition["mission"]["position"], list(BASE))
        self.assertEqual(transition["mission"]["invalid_actions"], 1)
        self.assertEqual(transition["mission"]["energy_used"], 1)
        self.assertEqual(transition["reward"], -5)

    def test_obstacle_blocks_movement(self):
        env = RescueEnvironment(seed=1)
        env.position = (3, 1)
        transition = env.step("RIGHT")
        self.assertEqual(transition["mission"]["position"], [3, 1])
        self.assertEqual(transition["mission"]["invalid_actions"], 1)
        self.assertEqual(transition["mission"]["last_event"], "Blocked route")

    def test_hazard_penalty_and_additional_energy(self):
        env = RescueEnvironment(seed=1)
        env.position = (1, 1)
        transition = env.step("RIGHT")
        self.assertEqual(transition["mission"]["position"], [1, 2])
        self.assertEqual(transition["mission"]["hazards_encountered"], 1)
        self.assertEqual(transition["mission"]["energy_used"], 3)
        self.assertEqual(transition["reward"], -10)

    def test_slip_changes_actual_move(self):
        env = RescueEnvironment(replace(SCENARIOS[0], slip=1), seed=1)
        env.position = (3, 0)
        env.rng = FixedRandom()
        transition = env.step("LEFT")
        self.assertEqual(transition["mission"]["position"], [2, 0])
        self.assertEqual(transition["mission"]["last_event"], "Slip: up")

    def test_rescue_requires_unrescued_victim(self):
        env = RescueEnvironment(1, seed=1)
        env.position = env.layout.victims[0]
        first = env.step("RESCUE")
        self.assertEqual(first["reward"], RESCUE_REWARD[env.victims[0].severity])
        self.assertEqual(first["mission"]["rescued_count"], 1)
        second = env.step("RESCUE")
        self.assertEqual(second["reward"], -5)
        self.assertEqual(second["mission"]["invalid_actions"], 1)

    def test_off_victim_rescue_is_invalid(self):
        env = RescueEnvironment(seed=1)
        transition = env.step("RESCUE")
        self.assertEqual(transition["reward"], -5)
        self.assertEqual(transition["mission"]["rescued_count"], 0)

    def test_all_victims_terminate_successfully_and_reject_more_steps(self):
        env = RescueEnvironment(1, seed=1)
        env.position = env.layout.victims[0]
        env.step("RESCUE")
        env.position = env.layout.victims[1]
        final = env.step("RESCUE")
        self.assertTrue(final["terminated"])
        self.assertFalse(final["truncated"])
        self.assertTrue(final["mission"]["success"])
        self.assertEqual(final["reward"], FULL_SUCCESS + RESCUE_REWARD[env.victims[1].severity])
        with self.assertRaises(RuntimeError):
            env.step("WAIT")

    def test_unlimited_energy_and_time_termination(self):
        env = RescueEnvironment(seed=1)
        env.victims[0].deadline = env.spec.limit + 1
        for _ in range(25):
            env.advance("RESCUE")
        self.assertFalse(env.done)
        self.assertEqual(env.energy_used, 50)

        timed = RescueEnvironment(seed=1)
        timed.victims[0].deadline = timed.spec.limit + 1
        timed.steps = timed.spec.limit - 1
        result = timed.step("WAIT")
        self.assertFalse(result["terminated"])
        self.assertTrue(result["truncated"])
        self.assertEqual(result["mission"]["remaining_steps"], 0)

    def test_invalid_scenario_and_action_are_rejected(self):
        with self.assertRaises(ValueError):
            RescueEnvironment(True)
        env = RescueEnvironment()
        with self.assertRaises(ValueError):
            env.step("FLY")


class AgentTests(unittest.TestCase):
    def test_q_values_start_zero_and_selection_does_not_create_state(self):
        agent = QLearningAgent(seed=2)
        state = (0, 4, 0, 0, 32, 30)
        self.assertEqual(agent.q_values.get(state), None)
        self.assertEqual(agent.select_action(state, [5], epsilon=1.0), 5)
        self.assertNotIn(state, agent.q_values)
        self.assertIn(agent.select_action(state, [0, 1], epsilon=0.0), [0, 1])

    def test_greedy_selection_uses_highest_allowed_q_value(self):
        agent = QLearningAgent(seed=4)
        state = (0, 1)
        agent.q_values[state] = [-3, 2, 5, 1, 0, 4]
        for _ in range(10):
            self.assertEqual(agent.select_action(state, [1, 2, 5]), 2)

    def test_q_update_and_terminal_target(self):
        agent = QLearningAgent(alpha=0.5, gamma=0.9)
        current, following = (0,), (1,)
        agent.q_values[following] = [10, 4, 0, 0, 0, 0]
        agent.update(current, 0, 1, following, False, [0, 1])
        self.assertAlmostEqual(agent.q_values[current][0], 5.0)
        agent.update(current, 1, 4, following, True, [])
        self.assertAlmostEqual(agent.q_values[current][1], 2.0)

    def test_action_and_learning_parameters_are_validated(self):
        with self.assertRaises(ValueError):
            QLearningAgent(alpha=1.1)
        with self.assertRaises(ValueError):
            QLearningAgent(gamma=-0.1)
        agent = QLearningAgent()
        with self.assertRaises(ValueError):
            agent.select_action((0,), [-1])
        with self.assertRaises(ValueError):
            agent.select_action((0,), [0], epsilon=1.1)
        with self.assertRaises(ValueError):
            agent.update((0,), -1, 1, (1,), True, [])
        with self.assertRaises(ValueError):
            agent.update((0,), 0, 1, (1,), False, [])
        with self.assertRaises(ValueError):
            agent.update((0,), 0, 1, (1,), False, [6])

    def test_training_and_evaluation_are_seeded_and_evaluation_is_frozen(self):
        agent = train_agent(250, seed=17)
        repeat = train_agent(250, seed=17)
        self.assertEqual(agent.trained_episodes, 250)
        self.assertEqual(agent.q_values, repeat.q_values)
        self.assertEqual(agent.training_success_rate, repeat.training_success_rate)
        self.assertGreater(len(agent.q_values), 0)
        before = copy.deepcopy(agent.q_values)
        result = evaluate_agent(agent, episodes=3, seed=31)
        self.assertEqual([row["scenario"] for row in result["results"]], [scenario.name for scenario in SCENARIOS])
        self.assertEqual(agent.q_values, before)
        for row, spec in zip(result["results"], SCENARIOS):
            self.assertGreaterEqual(row["success_rate"], 0.0)
            self.assertLessEqual(row["success_rate"], 1.0)
            self.assertGreaterEqual(row["average_energy_used"], 0.0)
            self.assertLessEqual(row["average_victims_rescued"], spec.victim_count)

    def test_training_and_evaluation_reject_empty_budgets(self):
        for operation in (lambda: train_agent(0), lambda: evaluate_agent(QLearningAgent(), 0)):
            with self.assertRaises(ValueError):
                operation()


if __name__ == "__main__":
    unittest.main()
