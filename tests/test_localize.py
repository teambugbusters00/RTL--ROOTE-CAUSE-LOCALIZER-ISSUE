import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest

import localize

ROOT = Path(__file__).resolve().parents[1]


class LocalizerTest(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "localize.py"), *args],
                              cwd=ROOT, capture_output=True, text=True)

    def test_fixture_accuracy_abstention_and_reproducibility(self):
        completed = self.run_cli("--json")
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        self.assertEqual(completed.stdout, (ROOT / "evidence/report.json").read_text(encoding="utf-8"))
        report = json.loads(completed.stdout)
        self.assertTrue(report["expected_outcomes_observed"])
        self.assertEqual(report["summary"], {
            "single_fault_fixtures": 3, "trace_top1_correct": 3,
            "output_only_top1_correct": 1, "clean_controls": 1, "clean_abstentions": 1,
            "ambiguous_controls": 1, "correct_tie_abstentions": 1,
        })
        decode = report["cases"][0]
        evidence = decode["ranked_modules"][0]["first_direct"]
        self.assertEqual(evidence, {"cycle": 1, "matched_inputs": {"sample": 5},
                                    "output": "decoded", "reference": 8, "candidate": 9})
        self.assertGreater(decode["ranked_modules"][1]["propagated_hits"], 0)
        self.assertIsNone(report["cases"][-1]["winner"])

    def test_selects_single_fixture(self):
        selected = self.run_cli("--case", "scale_bias", "--json")
        self.assertEqual(selected.returncode, 0, selected.stderr or selected.stdout)
        self.assertEqual([r["case"] for r in json.loads(selected.stdout)["cases"]], ["scale_bias"])

    def test_abstains_if_only_already_diverged_state_is_observed(self):
        report = json.loads((ROOT / "evidence/report.json").read_text(encoding="utf-8"))
        trusted = report["reference_trace"]
        partial = copy.deepcopy(trusted)
        partial[1]["prev_total"] += 1
        partial[1]["total"] += 1
        result = localize.localize(trusted, partial)
        self.assertEqual(result["verdict"], "no_direct_evidence")
        self.assertIsNone(result["winner"])

    def test_refuses_different_stimulus_or_cycle_alignment(self):
        report = json.loads((ROOT / "evidence/report.json").read_text(encoding="utf-8"))
        trusted = report["reference_trace"]
        different_inputs = copy.deepcopy(trusted)
        different_inputs[1]["sample"] += 1
        with self.assertRaisesRegex(ValueError, "different external stimulus"):
            localize.localize(trusted, different_inputs)
        with self.assertRaisesRegex(ValueError, "different cycle sets"):
            localize.localize(trusted, trusted[:-1])
        with self.assertRaisesRegex(ValueError, "ordered cycles"):
            localize.localize(trusted, trusted[::-1])


if __name__ == "__main__":
    unittest.main()
