"""Regression tests: bare-'oracle' skill-map fix (qa_results.csv 2026-11-27).

The RDBMS years question ("...working with RDBMS (SQL Server, Oracle, MySQL,
PostgreSQL, etc.)?") was answered '0' on LinkedIn because bare ``"oracle": 0.0``
in SKILL_EXPERIENCE_YEARS / ZERO_EXPERIENCE_OVERRIDES hijacked the skill pick.
Oracle (the RDBMS) is in the candidate's stack (resume: Oracle SQL, Oracle SQL
Developer); the Oracle ERP/Fusion/EBS application suite stays zero via
multi-word overrides that win by longest-match.
"""
import unittest

from src.sentinel.agent import (
    KNOWN_SKILL_WORDS,
    SKILL_EXPERIENCE_YEARS,
    SentinelAgent,
    ZERO_EXPERIENCE_OVERRIDES,
)


RDBMS_YEARS_QUESTION = (
    "How many years of experience do you have working with RDBMS "
    "(SQL Server, Oracle, MySQL, PostgreSQL, etc.)?"
)


class OracleSkillMapFixTests(unittest.TestCase):
    def setUp(self):
        self.agent = SentinelAgent(browser=None)

    # -- constants ----------------------------------------------------------

    def test_bare_oracle_resolves_to_total_experience(self):
        self.assertEqual(SKILL_EXPERIENCE_YEARS["oracle"], 4.5)

    def test_bare_oracle_removed_from_zero_overrides(self):
        self.assertNotIn("oracle", ZERO_EXPERIENCE_OVERRIDES)

    def test_rdbms_is_a_known_stack_skill(self):
        self.assertEqual(SKILL_EXPERIENCE_YEARS["rdbms"], 4.5)

    def test_oracle_erp_suite_stays_zero(self):
        for phrase in ("oracle erp", "oracle fusion", "oracle ebs",
                       "oracle apps", "oracle financials", "oracle hcm",
                       "oracle siebel"):
            self.assertIn(phrase, ZERO_EXPERIENCE_OVERRIDES)

    def test_erp_words_count_as_known_skill_words(self):
        # The unknown-tech guard must not treat ERP-suite questions as
        # unknown tech (that would answer total experience instead of 0).
        for word in ("erp", "fusion", "ebs", "siebel"):
            self.assertIn(word, KNOWN_SKILL_WORDS)

    # -- python skill resolver ----------------------------------------------

    def test_rdbms_example_list_answers_total_experience(self):
        question = RDBMS_YEARS_QUESTION.lower()
        resolved = self.agent._resolve_skill_experience_years(question)
        self.assertIsNotNone(resolved)
        skill, years = resolved
        self.assertEqual(years, 4.5)
        self.assertNotEqual(skill, "oracle")  # max pick, never the weakest

    def test_oracle_database_years_answers_total_experience(self):
        resolved = self.agent._resolve_skill_experience_years(
            "how many years of experience do you have with oracle database?")
        self.assertEqual(resolved, ("oracle", 4.5))

    def test_oracle_erp_years_answers_zero(self):
        resolved = self.agent._resolve_skill_experience_years(
            "how many years of experience do you have with oracle erp?")
        self.assertEqual(resolved, ("oracle erp", 0.0))

    # -- end-to-end matching -------------------------------------------------

    def test_oracle_database_yes_no_answers_yes(self):
        answer, _ = self.agent._fuzzy_match_question(
            "Do you have experience working with Oracle database?")
        self.assertEqual(answer, "Yes")

    def test_oracle_erp_yes_no_answers_no(self):
        answer, _ = self.agent._fuzzy_match_question(
            "Do you have experience with Oracle ERP?")
        self.assertEqual(answer, "No")

    def test_rdbms_years_question_answers_total_experience(self):
        answer, confidence = self.agent._fuzzy_match_question(RDBMS_YEARS_QUESTION)
        self.assertEqual(answer, "4.5 Years")
        self.assertGreaterEqual(confidence, 0.9)

    def test_rdbms_years_question_linkedin_truncates_to_4(self):
        self.agent._current_platform = "linkedin"
        try:
            answer, _ = self.agent._fuzzy_match_question(RDBMS_YEARS_QUESTION)
        finally:
            self.agent._current_platform = None
        self.assertEqual(answer, "4")

    # -- unrelated zero overrides stay intact --------------------------------

    def test_sap_zero_override_unaffected(self):
        answer, _ = self.agent._fuzzy_match_question(
            "How many years of experience do you have in SAP?")
        self.assertEqual(answer, "0 Years")

    def test_sap_integration_stays_total_experience(self):
        resolved = self.agent._resolve_skill_experience_years(
            "how many years of experience do you have with sap integration?")
        self.assertEqual(resolved, ("sap integration", 4.5))


if __name__ == "__main__":
    unittest.main()
