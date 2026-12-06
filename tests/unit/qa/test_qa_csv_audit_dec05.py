"""
Regression tests for the 2026-12-05 .. 2026-12-07 qa_results.csv audit.

Replaying the run through ``_fuzzy_match_question`` + ``_match_answer_to_options``
surfaced three genuine Q&A bugs (the logged ``selected_option`` was usually an
artifact, so each row is judged on the real fact it should carry):

* LinkedIn requirement bullets ("• Proficiency in Java.", "• Experience with
  Devops", "• Available to join within 45 days").  The control is a Yes/No
  "do you meet this requirement?" radio, but the bare bullet text was stolen by
  the experience/notice fingerprints (``proficiency in java`` -> 4.5 years -> "4",
  ``available to join within 45 days`` -> "15").  PHASE 0.1 now answers the
  bullet as ``Yes`` unless it explicitly asks for a quantity/rating.

* ``Will you be available for C2H, apply only if yes`` (naukri).  The broad
  synthetic ``preference_9273`` group ("available for" -> "Any weekday - flexible
  timing") stole it.  ``c2h_interest`` now owns the "available for c2h" phrasing
  and ``preference_9273`` hands it back via ``negative_patterns``.

* ``Which role category most closely matches your current or recent position?``
  was answered ``Backend`` by the frontend/backend preferred-position intercept
  (``position_keywords`` contains ``which role``).  ``role category`` is now its
  own intercept returning the canonical ``Software Engineering & Development``.

The tests also lock the neighbours so a future edit cannot steal them.
"""

import unittest
from pathlib import Path

from src.patterns.input_aware_resolver import InputType
from src.patterns.pattern_loader import load_patterns
from src.sentinel.agent import SentinelAgent

ROOT = Path(__file__).resolve().parents[3]

ROLE_CATEGORY_OPTIONS = [
    "Software Engineering & Development",
    "IT",
    "Infrastructure",
    "DevOps & Cloud Operations",
    "Artificial Intelligence & Machine Learning",
    "Data",
    "Analytics & Business Intelligence",
    "Other",
]


class TestQACSVAuditDec05(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_patterns(str(ROOT / "config" / "qa_patterns.json"))
        cls.agent = SentinelAgent()

    def setUp(self):
        self.agent._current_platform = "linkedin"

    def tearDown(self):
        self.agent._current_platform = None

    def _ans(self, question, platform="linkedin"):
        self.agent._current_platform = platform
        return self.agent._fuzzy_match_question(question)

    def _pick(self, answer, options, question, input_type=InputType.RADIO):
        return self.agent._match_answer_to_options(
            answer or "", options, question, input_type
        )

    # --- LinkedIn requirement bullets ---------------------------------------
    def test_bullet_proficiency_java_yes(self):
        ans, conf = self._ans("• Proficiency in Java.")
        self.assertEqual(ans, "Yes")
        self.assertGreaterEqual(conf, 0.9)

    def test_bullet_proficiency_elasticsearch_yes(self):
        ans, conf = self._ans("• Proficiency in ElasticSearch")
        self.assertEqual(ans, "Yes")
        self.assertGreaterEqual(conf, 0.9)

    def test_bullet_proficiency_apache_kafka_yes(self):
        ans, _ = self._ans("• Proficiency in Apache Kafka")
        self.assertEqual(ans, "Yes")

    def test_bullet_proficiency_apache_spark_yes(self):
        ans, _ = self._ans("• Proficiency in Apache Spark")
        self.assertEqual(ans, "Yes")

    def test_bullet_experience_with_devops_yes(self):
        ans, _ = self._ans("• Experience with Devops")
        self.assertEqual(ans, "Yes")

    def test_bullet_available_to_join_within_45_days_yes(self):
        ans, conf = self._ans("• Available to join within 45 days")
        self.assertEqual(ans, "Yes")
        self.assertGreaterEqual(conf, 0.9)

    def test_bullet_picks_yes_on_yesno_control(self):
        """The sibling rows log the same bullets with a real Yes/No control."""
        q = "• Proficiency in Java."
        ans, _ = self._ans(q)
        picked, conf = self._pick(ans, ["Yes", "No"], q)
        self.assertEqual(picked, "Yes")
        self.assertGreaterEqual(conf, 0.9)

    def test_bullet_join_picks_yes_on_yesno_control(self):
        q = "• Available to join within 45 days"
        ans, _ = self._ans(q)
        picked, _ = self._pick(ans, ["Yes", "No"], q)
        self.assertEqual(picked, "Yes")

    # --- C2H availability ---------------------------------------------------
    def test_c2h_available_answers_yes(self):
        q = "Will you be available for C2H, apply only if yes"
        ans, conf = self._ans(q, "naukri")
        self.assertEqual(ans, "Yes")
        self.assertGreaterEqual(conf, 0.9)
        picked, _ = self._pick(ans, ["Yes", "No", "Skip this question"], q)
        self.assertEqual(picked, "Yes")

    def test_contract_to_hire_still_yes(self):
        ans, _ = self._ans(
            "Contract to Hire position, are you interested?", "naukri"
        )
        self.assertEqual(ans, "Yes")

    # --- role category ------------------------------------------------------
    def test_role_category_answers_software_engineering(self):
        ans, conf = self._ans(
            "Which role category most closely matches your current or recent "
            "position?"
        )
        self.assertEqual(ans, "Software Engineering & Development")
        self.assertGreaterEqual(conf, 0.9)

    def test_role_category_picks_the_option(self):
        q = (
            "Which role category most closely matches your current or recent "
            "position?"
        )
        ans, _ = self._ans(q)
        picked, conf = self._pick(ans, ROLE_CATEGORY_OPTIONS, q, InputType.SELECT)
        self.assertEqual(picked, "Software Engineering & Development")
        self.assertGreaterEqual(conf, 0.9)

    def test_position_preference_still_backend(self):
        ans, _ = self._ans("Which role do you prefer, frontend or backend?")
        self.assertEqual(ans, "Backend")

    # --- neighbours the bullet guard must NOT steal -------------------------
    def test_java_years_not_stolen_by_bullet_guard(self):
        ans, _ = self._ans("How many years of experience do you have in Java?")
        self.assertEqual(ans, "4")

    def test_notice_period_not_stolen(self):
        ans, _ = self._ans("What is your notice period?")
        self.assertEqual(ans, "15")

    def test_explicit_proficiency_question_still_yes(self):
        ans, _ = self._ans("Are you proficient in Java?")
        self.assertEqual(ans, "Yes")

    def test_years_threshold_bullet_not_forced_yes(self):
        """A '6 years +' requirement bullet is a quantity, not a bare Yes/No."""
        ans, _ = self._ans("• 6 years + experience in JAVA Full Stack")
        self.assertNotEqual(ans, "Yes")

    def test_interview_availability_still_yes(self):
        ans, _ = self._ans(
            "Will you be available for interview next week?", "naukri"
        )
        self.assertEqual(ans, "Yes")

    # --- config-level locks -------------------------------------------------
    def test_c2h_group_owns_available_for_c2h(self):
        pats = [p.lower() for p in self.cfg["patterns"]["c2h_interest"]["patterns"]]
        self.assertIn("available for c2h", pats)
        self.assertIn("will you be available for c2h", pats)
        self.assertEqual(
            self.cfg["patterns"]["c2h_interest"]["input_type_defaults"]["radio"],
            "Yes",
        )

    def test_preference_available_for_excludes_c2h(self):
        neg = [
            p.lower()
            for p in self.cfg["patterns"]["preference_9273"].get(
                "negative_patterns", []
            )
        ]
        self.assertIn("c2h", neg)
        self.assertIn("contract to hire", neg)


if __name__ == "__main__":
    unittest.main()
