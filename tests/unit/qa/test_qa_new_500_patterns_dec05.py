"""
Spot checks for the Dec 2026 "500 new patterns" batch added to qa_patterns.json.

Covers the real missing_pattern rows observed in qa_results.csv plus a few
high-friction form controls. No logic changes - pattern-only additions.
"""

import unittest
from pathlib import Path

from src.patterns.pattern_loader import load_patterns
from src.patterns.pattern_matcher import PatternMatcher


ROOT = Path(__file__).resolve().parents[3]


class TestNew500PatternsDec05(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.patterns = load_patterns(str(ROOT / "config" / "qa_patterns.json"))
        cls.matcher = PatternMatcher(cls.patterns)

    def answer(self, question, input_type="text"):
        ans, conf = self.matcher.fuzzy_match(question, input_type=input_type)
        return ans, conf

    # --- real missing_pattern rows from qa_results.csv ---------------------

    def test_bullet_java_backend_experience_radio(self):
        ans, conf = self.answer("• 3-6 years of JAVA Backend Development experience", "radio")
        self.assertIsNotNone(ans)
        self.assertGreaterEqual(conf, 0.60)
        self.assertIn(str(ans).lower(), ("yes", "4.5", "4"))

    def test_bullet_spring_boot_microservices_radio(self):
        ans, conf = self.answer(
            "• Experience in Designing, developing, and maintaining Java-based microservices using Spring Boot.",
            "radio",
        )
        self.assertEqual(ans, "Yes")
        self.assertGreaterEqual(conf, 0.60)

    def test_bullet_cloud_native_distributed_radio(self):
        ans, conf = self.answer(
            "• Experience in Developing cloud-native and distributed systems following microservices architecture.",
            "radio",
        )
        self.assertEqual(ans, "Yes")
        self.assertGreaterEqual(conf, 0.60)

    def test_bullet_databases_radio(self):
        ans, conf = self.answer(
            "• Experience in Working with databases such as PostgreSQL, MySQL, Oracle, or MongoDB.",
            "radio",
        )
        self.assertEqual(ans, "Yes")
        self.assertGreaterEqual(conf, 0.60)

    def test_bullet_kafka_radio(self):
        ans, conf = self.answer("• Experience in Integrating messaging solutions like Kafka.", "radio")
        self.assertEqual(ans, "Yes")
        self.assertGreaterEqual(conf, 0.60)

    def test_currently_work_here_checkbox(self):
        ans, conf = self.answer("I currently work here", "checkbox")
        self.assertIsNotNone(ans)
        self.assertGreaterEqual(conf, 0.60)
        # acceptable checkbox/radio answers depending on existing pattern
        self.assertIn(str(ans).lower(), ("yes", "true", "present", "checked"))

    def test_marketing_newsletter_optin(self):
        ans, conf = self.answer(
            "Email me about other job openings within the Booking Holding’s entities and recruitment-related newsletters",
            "radio",
        )
        self.assertIsNotNone(ans)
        self.assertGreaterEqual(conf, 0.60)

    def test_how_know_employee_conditional(self):
        ans, conf = self.answer("If yes, please indicate how you know the employee?", "select")
        self.assertIsNotNone(ans)
        self.assertGreaterEqual(conf, 0.60)

    def test_quoted_react_years(self):
        ans, conf = self.answer('"How many years of work experience do you have with React?', "text")
        self.assertIsNotNone(ans)
        self.assertTrue(any(x in str(ans) for x in ["4", "4.5"]))

    def test_quoted_js_ts_years(self):
        ans, conf = self.answer('"How many years of work experience do you have with JavaScript/TypeScript?', "text")
        self.assertIsNotNone(ans)
        self.assertTrue(any(x in str(ans) for x in ["4", "4.5"]))

    def test_quoted_aws_azure_gcp_years(self):
        ans, conf = self.answer('"How many years of work experience do you have with AWS/Azure/GCP)?', "text")
        self.assertIsNotNone(ans)
        self.assertTrue(any(x in str(ans) for x in ["3", "4", "4.5"]))

    # --- decision-confirming spot checks ----------------------------------

    def test_join_immediate_days_numeric(self):
        ans, conf = self.answer("How immediate you can join?(in days)", "text")
        self.assertIsNotNone(ans)
        self.assertIn("15", str(ans))

    def test_pan_number_as_is(self):
        ans, conf = self.answer("PAN number", "text")
        self.assertEqual(ans, "MTKPS1941P")

    def test_us_sponsorship_pattern_added(self):
        # Pattern-data check (logic may override final answer; user asked not to change logic).
        top = self.matcher.get_all_matches("Do you require sponsorship to work in the US?")
        self.assertTrue(any(pid == "auth_require_sponsorship_us" and ans == "Yes" for pid, ans, _ in top[:3]))

    def test_living_in_pune_yes_per_user_decision(self):
        ans, conf = self.answer("Are you currently living in Pune?", "radio")
        self.assertIsNotNone(ans)
        self.assertEqual(str(ans).lower()[:3], "yes")
