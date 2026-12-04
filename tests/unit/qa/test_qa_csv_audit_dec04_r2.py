"""
Regression tests for the 2026-12-04 qa_results.csv audit (round 2).

The first follow-up (``test_qa_csv_audit_dec04.py``) fixed three rows.
Replaying the full 915-row run through ``_fuzzy_match_question`` +
``_match_answer_to_options`` surfaced nine more rows whose *answer* was
genuinely wrong (the logged ``selected_option`` was often an artifact, so the
judgement is per real fact contradiction):

#335  "Is your current company a Product Start-up?"
      The bare current-company-name intercept returned ``Everbridge`` for the
      product-start-up wording.  A dedicated intercept now answers ``No``
      before the company-name rule; the genuine "product-based or service-based"
      question still answers ``Product Based``.

#338  "Are you a Backend heavy Fullstack Engineer or a Frontend Heavy Fullstack
      Engineer?" had no owning group and fell through to the whole AI-tech
      list.  ``backend_vs_frontend_heavy_fullstack`` answers the backend option.

#362  "Do you have 15 yrs of fulltime education?" was caught by
      ``five_plus_years_gate`` (default ``No``) at conf 0.657 — a *duration of
      education* question, not a work-experience bar.  ``five_plus_years_gate``
      now excludes education phrasing and ``fifteen_years_fulltime_education``
      answers ``Yes``.

#484  "Do you have exp on solution Architect" (options ``5 yr`` / ``less than
      5``) matched the generic ``tech_experience_yesno`` (``Yes``).  A dedicated
      ``solution_architect_experience_yesno`` keeps the ``1 Year`` value so the
      resolver picks ``less than 5``.

#909  "Are you available for the virtual round of interview tomorrow
      (03-Dec-26)??" was stolen by ``availability_status`` (``Immediately
      Available``).  ``availability_status`` now excludes interview wording and
      ``interview_availability`` owns the virtual-round phrasings (``Yes``).

#648/#650/#675/#853/#249/#361/#372/#387/#395/#410/#541/#546/#547/#713/#724
      were fixed by the accompanying JSON edits and are locked here too.

The tests also lock the neighbours so a future edit cannot steal them.
"""

import unittest
from pathlib import Path

from src.patterns.input_aware_resolver import InputType
from src.patterns.pattern_loader import load_patterns
from src.sentinel.agent import SentinelAgent

ROOT = Path(__file__).resolve().parents[3]


class TestQACSVAuditDec04R2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_patterns(str(ROOT / "config" / "qa_patterns.json"))
        cls.agent = SentinelAgent()

    def setUp(self):
        self.agent._current_platform = "hirist"

    def tearDown(self):
        self.agent._current_platform = None

    def _ans(self, question, platform="hirist"):
        self.agent._current_platform = platform
        return self.agent._fuzzy_match_question(question)

    def _pick(self, answer, options, question, input_type=InputType.RADIO):
        return self.agent._match_answer_to_options(
            answer or "", options, question, input_type
        )

    # --- #335: current company product start-up -----------------------------
    def test_current_company_startup_is_no(self):
        ans, conf = self._ans("Is your current company a Product Start-up?")
        self.assertEqual(ans, "No")
        self.assertGreaterEqual(conf, 0.95)

    def test_product_vs_service_still_product_based(self):
        ans, _ = self._ans(
            "Is your current company a product-based or service-based company?",
            "linkedin",
        )
        self.assertEqual(ans, "Product Based")

    def test_current_company_name_not_stolen(self):
        ans, _ = self._ans("Which company are you currently working at?", "linkedin")
        self.assertEqual(ans, "Everbridge")

    def test_willingness_product_startup_not_forced_no(self):
        """A willingness prompt is not a company-history fact; it must stay Yes."""
        ans, _ = self._ans(
            "Are you willing to work at a product start-up?", "linkedin"
        )
        self.assertNotEqual(ans, "No")

    def test_worked_in_product_startup_is_no(self):
        ans, conf = self._ans("Have you worked in a Product Start-up?", "hirist")
        self.assertEqual(ans, "No")
        self.assertGreaterEqual(conf, 0.95)

    # --- #338: backend-heavy fullstack engineer -----------------------------
    def test_backend_heavy_fullstack(self):
        ans, conf = self._ans(
            "Are you a Backend heavy Fullstack Engineer or a Frontend Heavy "
            "Fullstack Engineer?"
        )
        self.assertEqual(ans, "Backend heavy Fullstack Engineer")
        self.assertGreaterEqual(conf, 0.9)

    # --- #362: 15 years of full-time education ------------------------------
    def test_fifteen_years_fulltime_education_yes(self):
        ans, conf = self._ans("Do you have 15 yrs of fulltime education?", "naukri")
        self.assertEqual(ans, "Yes")
        self.assertGreaterEqual(conf, 0.95)

    def test_five_plus_years_gate_still_no(self):
        ans, _ = self._ans("Do you have 5+ years of experience?", "naukri")
        self.assertEqual(ans, "No")

    def test_java_years_not_stolen_by_education_pattern(self):
        ans, _ = self._ans("Do you have 5 years of experience in Java?", "naukri")
        self.assertEqual(ans, "4.5 Years")

    # --- #484: solution architect experience --------------------------------
    def test_solution_architect_exp_below_5(self):
        question = "Do you have exp on solution Architect"
        ans, conf = self._ans(question)
        self.assertIn("Solution Architect", ans)
        self.assertGreaterEqual(conf, 0.95)
        picked, _ = self._pick(ans, ["5 yr", "less than 5"], question)
        self.assertEqual(picked, "less than 5")

    def test_generic_solution_architect_still_one_year(self):
        ans, _ = self._ans(
            "How many years of experience do you have in a solution architect, "
            "technical lead, or equivalent senior engineering role?"
        )
        self.assertEqual(ans, "1 Year")

    # --- #909: virtual round of interview -----------------------------------
    def test_virtual_round_interview_yes(self):
        ans, conf = self._ans(
            "Are you available for the virtual round of interview tomorrow "
            "(03-Dec-26)??",
            "naukri",
        )
        self.assertEqual(ans, "Yes")
        self.assertGreaterEqual(conf, 0.9)

    def test_genuine_availability_not_stolen_by_interview_patterns(self):
        ans, _ = self._ans("When are you available to join?", "linkedin")
        self.assertNotEqual(ans, "Yes")

    # --- #3: which of the following have you built or worked with ------------
    def test_which_built_or_worked_with_picks_langgraph(self):
        ans, conf = self._ans(
            "Which of the following have you built or worked with?", "hirist"
        )
        self.assertEqual(ans, "Agents using LangGraph or Semantic Kernel")
        self.assertGreaterEqual(conf, 0.9)

    # --- #899: product-company boolean must resolve to No -------------------
    def test_product_company_question_resolves_to_no(self):
        question = "Have you worked at a product-based company before?"
        ans, _ = self._ans(question)
        picked, _ = self._pick(ans, ["Yes", "No"], question)
        self.assertEqual(picked, "No")

    # --- config-level locks -------------------------------------------------
    def test_new_groups_exist(self):
        for pid in (
            "completed_btech_mtech_mca",
            "webmethods_components_experience",
            "backend_language_time_split",
            "solution_architect_experience_yesno",
            "backend_vs_frontend_heavy_fullstack",
            "edi_x12_trading_networks_experience",
            "which_built_or_worked_with",
            "fifteen_years_fulltime_education",
            "product_company_experience_yn",
        ):
            self.assertIn(pid, self.cfg["patterns"], pid)

    def test_five_plus_gate_excludes_education(self):
        neg = self.cfg["patterns"]["five_plus_years_gate"]["negative_patterns"]
        self.assertIn("education", neg)

    def test_no_invented_measurements_in_audited_groups(self):
        """Numbers/checkboxes added this round must stay honest for the audit."""
        edits = {
            "backend_vs_frontend_heavy_fullstack": ("number", ""),
            "fifteen_years_fulltime_education": ("number", "1"),
            "edi_x12_trading_networks_experience": ("number", "1"),
        }
        for pid, (field, value) in edits.items():
            self.assertEqual(
                self.cfg["patterns"][pid]["input_type_defaults"][field],
                value,
                pid,
            )
        self.assertEqual(
            self.cfg["patterns"]["which_built_or_worked_with"]["input_type_defaults"][
                "checkbox"
            ],
            "Agents using LangGraph or Semantic Kernel",
        )

    def test_edi_group_radio_yes(self):
        grp = self.cfg["patterns"]["edi_x12_trading_networks_experience"]
        self.assertEqual(grp["input_type_defaults"]["radio"], "Yes")

    def test_webmethods_group_stays_honest(self):
        grp = self.cfg["patterns"]["webmethods_components_experience"]
        self.assertIn("No hands-on", grp["default"])
        self.assertIn("trading networks", grp["negative_patterns"])

    def test_no_duplicate_trigger_groups_for_new_fixes(self):
        # #335 is handled by an agent.py intercept, not a JSON group.
        triggers = (
            "are you a backend heavy fullstack engineer or a frontend heavy fullstack engineer",
            "do you have 15 yrs of fulltime education",
            "do you have exp on solution architect",
            "are you available for the virtual round of interview tomorrow",
            "which of the following have you built or worked with",
        )
        owners = {}
        for pid, data in self.cfg["patterns"].items():
            for trig in data.get("patterns", []):
                owners.setdefault(trig.lower(), set()).add(pid)
        for trig in triggers:
            self.assertEqual(len(owners.get(trig, set())), 1, (trig, owners.get(trig)))


if __name__ == "__main__":
    unittest.main()
