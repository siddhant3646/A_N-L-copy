"""Regression test for the 2026-12-04 seniority-level answer in qa_results.csv.

Row #497: "Seniority level ?" on a Workable-hosted LinkedIn Easy Apply form
offered Fresh (<2) / Junior (2-4) / Intermediate (5-7) / Senior (7+) / Lead.
The candidate has 4.5 years and an SDE-2 title, but the job-level handler's
mid-level regex did not recognise "Intermediate", so it fell through to
"Senior (7+ years)". The intermediate band must be preferred before the
senior fallback.
"""

import inspect
import unittest

from src.sentinel.agent import SentinelAgent


class TestLinkedInJobLevelHandler(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = inspect.getsource(SentinelAgent._handle_scripted_fallback)

    def test_seniority_select_is_handled(self):
        self.assertIn("JOB TITLE / SENIORITY LEVEL HANDLER", self.src)
        self.assertIn("lowerLabel.includes('seniority')", self.src)
        self.assertIn("inputType: 'select-job-level'", self.src)

    def test_intermediate_band_precedes_senior_fallback(self):
        intermediate = self.src.index(r"\\bintermediate\\b")
        senior = self.src.index(r"\\bsenior\\b")
        self.assertLess(
            intermediate,
            senior,
            "The Intermediate (5-7 years) option must be selected before the "
            "Senior (7+ years) fallback for a 4.5-year candidate.",
        )

    def test_sde2_still_takes_priority(self):
        self.assertIn(r"sde\\s*[-–]?\\s*2", self.src)
        sde2 = self.src.index(r"sde\\s*[-–]?\\s*2")
        intermediate = self.src.index(r"\\bintermediate\\b")
        self.assertLess(sde2, intermediate)


if __name__ == "__main__":
    unittest.main()
