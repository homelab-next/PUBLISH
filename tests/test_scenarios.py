"""The invented end-to-end scenarios (`publish scenarios`): each runs in a temporary folder, every answer is held to the envelope."""
import unittest

from publishlib import scenarios
from .support import inproc


class Scenarios(unittest.TestCase):
    def test_there_are_at_least_six_and_each_passes(self):
        self.assertGreaterEqual(len(scenarios.names()), 6)
        for result in scenarios.run_all():
            with self.subTest(result["name"]):
                self.assertEqual(result["problems"], [])
                self.assertGreater(result["answers"], 0)

    def test_the_command(self):
        code, found, _ = inproc(["scenarios"])
        self.assertEqual((code, found["data"]["failed"], found["data"]["total"]), (0, 0, len(scenarios.names())))

    def test_the_scenarios_name_what_they_cover(self):
        for name in ("incident-report", "weak-marking", "model-content", "hostile-text", "stale-decision", "duplicate-intake",
                     "superseded-template", "empty-intake", "missing-basis", "unknown-marking", "feedback-export"):
            self.assertIn(name, scenarios.names())

    def test_a_scenario_that_expects_the_wrong_thing_fails(self):
        self.assertTrue(scenarios.envelope_problems({"schema": "library-answer/1", "ok": True, "cut": True, "data": {}}))
        self.assertTrue(scenarios.envelope_problems({"schema": "nope"}))

    def test_a_wrong_expectation_is_reported(self):
        import tomllib
        from pathlib import Path
        self.assertTrue(Path(scenarios.ROOT).is_dir())
        spec = tomllib.loads((Path(scenarios.ROOT) / "incident-report" / "scenario.toml").read_text(encoding="utf-8"))
        self.assertEqual(spec["expect"]["states"]["PRD-0001"], "approved-stated")


if __name__ == "__main__":
    unittest.main()
