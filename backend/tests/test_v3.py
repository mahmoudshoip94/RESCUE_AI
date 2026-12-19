"""V3 engine contracts, including independent checks of generated map feasibility."""

from collections import deque
from dataclasses import replace
from itertools import permutations, pairwise
import json
import unittest

from backend.app.environment import FULL_SUCCESS, RESCUE_REWARD, ACTIONS, RescueEnvironment
from backend.app.maps import Difficulty, SCENARIOS, solvable


def required_steps(env):
    """Independent test oracle: compare every victim ordering using pair distances."""
    victims = [v.position for v in env.victims if v.status == "Waiting"]
    distances = {}
    for origin in [env.position, *victims]:
        queue = deque([origin])
        distances[origin] = {origin: 0}
        while queue:
            r, c = queue.popleft()
            for cell in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
                if env.spec.contains(cell) and cell not in env.walls and cell not in distances[origin]:
                    distances[origin][cell] = distances[origin][r, c] + 1
                    queue.append(cell)
    return len(victims) + min(
        sum(distances[a].get(b, float("inf")) for a, b in pairwise((env.position, *order)))
        for order in permutations(victims)
    )


class LayoutTests(unittest.TestCase):
    def test_defaults_and_reproducible_fixed_maps(self):
        self.assertEqual(ACTIONS, ("UP", "DOWN", "LEFT", "RIGHT", "RESCUE", "WAIT"))
        for i, size in enumerate((5, 8, 12, 15)):
            env = RescueEnvironment(i, seed=1)
            observation = env.snapshot()
            self.assertEqual(observation, RescueEnvironment(i, seed=987).snapshot())
            self.assertEqual(observation["dimensions"], [size, size])
            self.assertEqual(observation["remaining_victims"], i + 1)
            self.assertEqual(observation["steps"], 0)
            self.assertEqual(observation["energy_used"], 0)
            self.assertLessEqual(required_steps(env), env.spec.limit)
            env.advance("WAIT")
            self.assertEqual(env.reset(), observation)

    def test_custom_rectangle_and_start(self):
        spec = Difficulty("Lab", 3, 7, 2, .1, .05, 24)
        env = RescueEnvironment(spec, start=(1, 3), seed=0, map_type="random")
        self.assertEqual(env.snapshot()["dimensions"], [3, 7])
        self.assertEqual(env.position, (1, 3))
        self.assertLessEqual(required_steps(env), 24)

    def test_bad_configuration(self):
        for kwargs in ({"map_type": "other"}, {"start": (-1, 0)}, {"seed": True}):
            with self.assertRaises(ValueError):
                RescueEnvironment(**kwargs)
        for kwargs in ({"rows": 0}, {"victim_count": 0}, {"limit": 1}, {"wall_density": 1}):
            with self.assertRaises(ValueError):
                replace(SCENARIOS[0], **kwargs)

    def test_random_reproduction_and_distinct_state_keys(self):
        env = RescueEnvironment(1, seed=10, map_type="random")
        other = RescueEnvironment(1, seed=11, map_type="random")
        self.assertEqual(env.position, other.position)
        self.assertNotEqual(env.layout, other.layout)
        self.assertNotEqual(env.state(), other.state())
        self.assertEqual(env.reset(seed=11), other.snapshot())
        self.assertEqual(env.state(), other.state())

    def test_seeded_maps_are_solvable_and_entities_disjoint(self):
        for i, spec in enumerate(SCENARIOS):
            for mode in ("random", "dynamic"):
                for seed in range(8):
                    with self.subTest(difficulty=i, mode=mode, seed=seed):
                        env = RescueEnvironment(i, seed, map_type=mode)
                        self.assertEqual((len(env.walls), len(env.hazards)), spec.counts)
                        cells = [env.position, *env.walls, *env.hazards, *env.layout.victims]
                        self.assertEqual(len(set(cells)), len(cells))
                        self.assertTrue(all(spec.contains(cell) for cell in cells))
                        self.assertLessEqual(required_steps(env), spec.limit)

    def test_validator_counts_rescue_and_all_remaining_victims(self):
        spec = SCENARIOS[0]
        victims = [(0, 0), (0, 4)]
        self.assertFalse(solvable(spec, (0, 2), set(), victims, 7))
        self.assertTrue(solvable(spec, (0, 2), set(), victims, 8))
        self.assertFalse(solvable(spec, (0, 2), {(0, 1), (1, 0)}, victims, 30))
        self.assertTrue(solvable(spec, (0, 0), set(), [(0, 0)], 1))


class EpisodeTests(unittest.TestCase):
    def test_metrics_replacement_rewards_and_energy(self):
        env = RescueEnvironment()
        for action, reward in [("WAIT", -1), ("LEFT", -5), ("RESCUE", -5), ("UP", -1)]:
            self.assertEqual(env.step(action)["reward"], reward)
        env.position = (1, 1)
        self.assertEqual(env.advance("RIGHT"), -10)
        self.assertLessEqual({
            "difficulty": "Easy", "steps": 5, "total_reward": -22, "energy_used": 7.5,
            "rescued_count": 0, "remaining_victims": 1, "hazards_encountered": 1,
            "blocked_movements": 1, "invalid_actions": 2, "success": False, "change_count": 0,
        }.items(), {k: v for k, v in env.metrics().items() if k != "severity_counts"}.items())

    def test_last_step_success_takes_priority(self):
        env = RescueEnvironment()
        env.position = env.layout.victims[0]
        env.victims[0].deadline = env.spec.limit
        env.steps = env.spec.limit - 1
        result = env.step("RESCUE")
        self.assertEqual(result["reward"], FULL_SUCCESS + RESCUE_REWARD[env.victims[0].severity])
        self.assertTrue(result["terminated"])
        self.assertFalse(result["truncated"])
        self.assertEqual(env.energy_used, 2)
        self.assertEqual(env.metrics()["remaining_victims"], 0)
        with self.assertRaises(RuntimeError):
            env.advance("RESCUE")
        self.assertEqual(env.snapshot(), result["mission"])

    def test_timeout_only_once_and_no_battery(self):
        env = RescueEnvironment()
        env.victims[0].deadline = env.spec.limit + 1
        for _ in range(env.spec.limit - 1):
            self.assertEqual(env.advance("RESCUE"), -5)
        self.assertEqual(env.advance("WAIT"), -26)
        self.assertTrue(env.truncated)
        self.assertFalse(env.terminated)
        self.assertEqual(env.energy_used, 58.5)
        with self.assertRaises(RuntimeError):
            env.step("WAIT")
        self.assertEqual(env.total_reward, -171)

    def test_hashable_state_and_detached_observation(self):
        env = RescueEnvironment(1)
        keys = {env.state()}
        snapshot = env.snapshot()
        json.dumps(snapshot)
        snapshot["victims"][0]["rescued"] = True
        snapshot["walls"].clear()
        self.assertFalse(env.snapshot()["victims"][0]["rescued"])
        self.assertTrue(env.walls)
        env.advance("WAIT")
        self.assertNotIn(env.state(), keys)
        env.position = env.layout.victims[0]
        self.assertIn(4, env.allowed_actions())
        env.advance("RESCUE")
        self.assertNotIn(4, env.allowed_actions())
        self.assertEqual(env.state()[2], 1)

    def test_reset_replays_initial_random_layout_after_completion(self):
        env = RescueEnvironment(map_type="random")
        initial = env.snapshot()
        env.position = env.layout.victims[0]
        env.advance("RESCUE")
        self.assertTrue(env.done)
        self.assertEqual(env.reset(), initial)

    def test_timeout_after_partial_rescue(self):
        env = RescueEnvironment(1)
        env.position = env.layout.victims[0]
        env.steps = env.spec.limit - 1
        env.victims[0].deadline = env.spec.limit + 1
        env.victims[1].deadline = env.spec.limit + 1
        self.assertEqual(env.advance("RESCUE"), 25)
        self.assertTrue(env.truncated)
        self.assertFalse(env.terminated)
        self.assertEqual(env.metrics()["remaining_victims"], 1)

    def test_dynamic_changes_replay_and_reset(self):
        for i in range(4):
            env = RescueEnvironment(i, seed=15, map_type="dynamic")
            first = env.snapshot()
            key = env.state()[0]
            for _ in range(5):
                env.advance("WAIT")
            changed = env.snapshot()
            self.assertNotEqual(key, env.state()[0])
            self.assertEqual(changed["change_count"], 2)
            self.assertEqual({e["kind"] for e in changed["changes"]}, {"wall", "hazard"})
            for event in changed["changes"]:
                self.assertEqual(event["step"], 5)
                self.assertEqual(event["to"], changed["dynamic_entities"][event["kind"]])
                self.assertNotEqual(event["from"], event["to"])
            self.assertEqual(env.reset(), first)
            for _ in range(5):
                env.advance("WAIT")
            self.assertEqual(env.snapshot(), changed)

    def test_dynamic_wall_changes_preserve_budget_and_entities(self):
        for i in range(4):
            env = RescueEnvironment(i, seed=23, map_type="dynamic")
            original = env.walls - {env.moving["wall"]}
            while not env.done:
                walls = env.walls.copy()
                env.advance("WAIT")
                if walls != env.walls:
                    self.assertLessEqual(required_steps(env), env.spec.limit - env.steps)
                self.assertTrue(original <= env.walls)
                self.assertFalse(env.walls & env.hazards)
                self.assertTrue((env.walls | env.hazards).isdisjoint(
                    {env.position, *env.layout.victims}))
                self.assertEqual((len(env.walls), len(env.hazards)), env.spec.counts)
            self.assertTrue(env.done)

    def test_illegal_input_does_not_consume_step(self):
        env = RescueEnvironment()
        initial = env.snapshot()
        for action in ("FLY", None, 42):
            with self.assertRaises(ValueError):
                env.step(action)
        self.assertEqual(env.snapshot(), initial)
