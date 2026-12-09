"""Regression tests for the 2026-12-10 ``qa_results.csv`` audit.

Every case below was replayed through the real pipeline
(``SentinelAgent._fuzzy_match_question`` followed by
``_match_answer_to_options``) and is a genuine mismatch found in the live log.
Neighbour questions are locked so a fix cannot steal an adjacent question.
"""

import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from io import StringIO
from pathlib import Path

from src.patterns.input_aware_resolver import InputType
from src.patterns.pattern_loader import load_patterns
from src.sentinel.agent import SentinelAgent

ROOT = Path(__file__).resolve().parents[3]
YES_NO = ["Yes", "No"]


class TestQACSVAuditDec10(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_patterns(str(ROOT / "config" / "qa_patterns.json"))
        cls.patterns = cls.cfg["patterns"]
        cls.agent = SentinelAgent()

    def _ans(self, question, platform="linkedin"):
        self.agent._current_platform = platform
        with redirect_stdout(StringIO()):
            return self.agent._fuzzy_match_question(question)

    def _pick(self, answer, options, question, input_type=InputType.RADIO):
        return self.agent._match_answer_to_options(
            answer or "", options, question, input_type
        )

    # --- join-window quantity vs Yes/No ------------------------------------
    def test_join_quantity_returns_days(self):
        ans, conf = self._ans("In how many day can you join?", "linkedin")
        self.assertEqual(ans, "15")
        self.assertGreaterEqual(conf, 0.9)

    def test_can_join_yes_no_unchanged(self):
        ans, _ = self._ans("Can you join in 30 days?", "linkedin")
        self.assertEqual(ans, "Yes")

    # --- location willingness ---------------------------------------------
    def test_ok_for_city_willingness_yes(self):
        q = "Are you ok for Hyderabad job location?"
        ans, _ = self._ans(q, "naukri")
        self.assertEqual(ans, "Yes")
        picked, _ = self._pick(ans, YES_NO, q)
        self.assertEqual(picked, "Yes")

    def test_current_location_unchanged(self):
        ans, _ = self._ans("What is your current location?", "naukri")
        self.assertEqual(ans, "Bengaluru")

    # --- role alignment is not a year count -------------------------------
    def test_role_alignment_not_years(self):
        ans, _ = self._ans("Which role would be more aligned to your experience", "hirist")
        self.assertNotEqual(ans, "4.5 Years")
        self.assertEqual(ans, "Backend")

    def test_experience_years_unchanged(self):
        ans, _ = self._ans("How many years of experience do you have?", "hirist")
        self.assertEqual(ans, "4.5 Years")

    # --- Okta administration is not claimed -------------------------------
    def test_okta_admin_no(self):
        q = "Have you worked on Okta administration, configuration and implementation?"
        ans, _ = self._ans(q, "hirist")
        self.assertEqual(ans, "No")

    def test_okta_certification_neighbour_unchanged(self):
        ans, _ = self._ans("Do you have Okta certifications?", "naukri")
        self.assertEqual(ans, "Yes")

    # --- last working day must be a date ----------------------------------
    def test_when_last_working_day_is_date(self):
        ans, _ = self._ans("When is your Last working day", "naukri")
        expected = datetime.now() + timedelta(days=15)
        self.assertIn(expected.strftime("%d %b %Y"), ans)
        self.assertNotEqual(ans, "15 days from now")

    def test_days_left_still_a_count(self):
        ans, _ = self._ans("How many days are left in your last working day?", "naukri")
        self.assertEqual(ans, "15")

    # --- LLM models question keeps an AI answer ---------------------------
    def test_llm_models_question_not_generic_summary(self):
        q = (
            "Which LLMs or Generative AI models have you worked with (OpenAI, "
            "Claude, Gemini, Hugging Face)? Explain how you used them in your projects."
        )
        ans, _ = self._ans(q, "naukri")
        self.assertIn("LangChain", ans)
        self.assertNotIn("professional full-stack software engineering experience", ans)

    # --- organisation category -------------------------------------------
    def test_org_category_resolves_to_product_option(self):
        q = "Which category best describes your current organisation?"
        opts = [
            "Top-tier Product-Based Company",
            "Bootstrapped Startup",
            "IT Services / Consulting Company",
            "Y Combinator (YC) Backed Startup",
            "Other VC-Backed Startup",
            "Other Product-Based Company",
        ]
        ans, _ = self._ans(q, "naukri")
        picked, _ = self._pick(ans, opts, q, InputType.CHECKBOX)
        self.assertEqual(picked, "Other Product-Based Company")

    def test_company_name_question_unchanged(self):
        ans, _ = self._ans("What is your current organisation?", "naukri")
        self.assertEqual(ans, "Everbridge")

    # --- application / production support --------------------------------
    def test_application_support_years(self):
        ans, _ = self._ans("Experience in Application support/Production support", "naukri")
        self.assertEqual(ans, "4.5 Years")

    def test_oncall_yes_no_unchanged(self):
        ans, _ = self._ans("Do you have on-call support experience?", "naukri")
        self.assertTrue(ans.startswith("Yes"), ans)

    # --- experience level -------------------------------------------------
    def test_experience_level_is_level(self):
        ans, _ = self._ans("Experience Level", "linkedin")
        self.assertEqual(ans, "Experienced")

    def test_java_years_unchanged_for_experience_level_negative(self):
        ans, _ = self._ans("How many years of experience do you have in Java?", "linkedin")
        self.assertEqual(ans, "4")

    # --- engineering teams count -----------------------------------------
    def test_engineering_teams_question_answered(self):
        ans, _ = self._ans(
            "How many engineering teams have adopted architecture or engineering standards you led?",
            "linkedin",
        )
        self.assertIn("pods of 6-10", ans)

    # --- technical initiative essay --------------------------------------
    def test_technical_initiative_essay_not_na(self):
        q = (
            "Tell me about a technical initiative you drove (migration, "
            "reliability, cost, standards). How did you get others aligned?"
        )
        ans, _ = self._ans(q, "linkedin")
        self.assertNotIn(ans, ("", "NA", "N/A"))
        self.assertIn("Everbridge", ans)

    def test_others_specify_still_na(self):
        ans, _ = self._ans("Others (please specify)", "naukri")
        self.assertEqual(ans, "NA")


class TestQACSVAuditDec10Groups(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.patterns = load_patterns(str(ROOT / "config" / "qa_patterns.json"))["patterns"]

    def test_new_groups_exist_with_expected_defaults(self):
        expected = {
            "application_support_experience": "4.5 Years",
            "experience_level_seniority": "Experienced",
            "technical_initiative_alignment_essay": None,
        }
        for gid, default in expected.items():
            self.assertIn(gid, self.patterns, gid)
            group = self.patterns[gid]
            self.assertIn("input_type_defaults", group, gid)
            self.assertTrue(group["patterns"], gid)
            if default is not None:
                self.assertEqual(group["default"], default, gid)

    def test_last_working_day_date_2_is_dynamic(self):
        group = self.patterns["last_working_day_date_2"]
        self.assertEqual(group["default"], "__DYNAMIC_LWD__")
        self.assertEqual(group["input_type_defaults"]["text"], "__DYNAMIC_LWD__")

    def test_others_specify_excludes_alignment(self):
        negs = self.patterns["others_specify"]["negative_patterns"]
        self.assertTrue(any("others aligned" in n for n in negs), negs)

    def test_experience_excludes_experience_level(self):
        negs = self.patterns["experience"]["negative_patterns"]
        self.assertIn("experience level", negs)

    def test_org_type_owns_category_question(self):
        pats = self.patterns["organization_type_product_service"]["patterns"]
        self.assertTrue(
            any("which category best describes your current organisation" in p for p in pats)
        )


if __name__ == "__main__":
    unittest.main()
