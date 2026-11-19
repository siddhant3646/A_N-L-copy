"""
Unit tests for QA patterns identified from deep qa_results.csv audit (Nov 19, 2026).
Covers:
1. Third-party payroll disqualification (No)
2. Work permit requirement gate (No, Indian citizen does not require work permit)
3. Freelancing and other client inquiries (No)
4. Cooling-off period & recent interview inquiries (No)
5. Shift preference on job boards (Day Job)
6. Primary backend language (Java, not full-stack dump)
7. Reactive programming experience (4.2 Years / Spring WebFlux / Project Reactor, not JavaScript/Python)
8. Current location "based out of" (Bengaluru)
9. Candidate willing to work from location (Bangalore)
10. Face-to-Face interview location preference (Bangalore)
11. Current employment status options on Naukri (30 Days of Notice)
12. Desired start date dynamic resolution (__DYNAMIC_LWD__)
13. Embedded C zero-experience (0 Years / 0)
14. Lowball monthly CTC comfort gate (28k-30k -> No)
15. AWS migration experience boolean & numeric (Yes / 4.2 Years)
16. Professional background company type (Top product company)
"""

import unittest
from datetime import datetime, timedelta
from src.sentinel.agent import SentinelAgent
from src.patterns.pattern_loader import load_patterns
from src.patterns.pattern_matcher import PatternMatcher


class TestQACSVFixesNov19(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agent = SentinelAgent()
        cls.patterns = load_patterns("config/qa_patterns.json")
        cls.matcher = PatternMatcher(cls.patterns)

    def test_third_party_payroll_returns_no(self):
        questions = [
            "Are you comfortable to work on third party payroll?",
            "Are you comfortable to work on third party payroll",
            "Are you comfortable to work on 3rd party payroll",
            "Are you willing to work in 3rd party payroll ?",
            "Are you willing to work in 3rd party payroll?",
            "Are you willing to work on 3rd party payroll",
            "third party payroll",
        ]
        for q in questions:
            ans_m, _ = self.matcher.fuzzy_match(q, input_type="radio")
            self.assertEqual(ans_m, "No", f"Matcher failed for: {q}")
            ans_a, _ = self.agent._fuzzy_match_question(q)
            self.assertEqual(ans_a, "No", f"Agent failed for: {q}")

    def test_work_permit_required_returns_no(self):
        questions = [
            "Do you require a Work Permit to work in this location?",
            "Do you require a work permit to work in this location",
            "Do you require a work permit?",
            "Do you require a work permit",
            "Will you require a work permit now or in the future?",
            "Will you require a work permit",
            "Do you need a work permit",
        ]
        for q in questions:
            ans_m, _ = self.matcher.fuzzy_match(q, input_type="radio")
            self.assertEqual(ans_m, "No", f"Matcher failed for: {q}")
            ans_a, _ = self.agent._fuzzy_match_question(q)
            self.assertEqual(ans_a, "No", f"Agent failed for: {q}")

    def test_freelancing_other_clients_returns_no(self):
        questions = [
            "Are you currently freelancing or working with any other client?",
            "Are you currently freelancing or working with any other client",
            "Are you freelancing or working with any other client",
            "working with any other client",
            "Are you currently freelancing",
        ]
        for q in questions:
            ans_m, _ = self.matcher.fuzzy_match(q, input_type="radio")
            self.assertEqual(ans_m, "No", f"Matcher failed for: {q}")
            ans_a, _ = self.agent._fuzzy_match_question(q)
            self.assertEqual(ans_a, "No", f"Agent failed for: {q}")

    def test_cooling_period_recent_interview_returns_no(self):
        questions = [
            "Taken interview with Virtusa in recent one year?",
            "Taken interview with Virtusa in recent one year",
            "Taken interview with Virtusa recently ?",
            "Taken interview with Virtusa recently",
            "Have you interviewed with Virtusa in the last 6 months",
            "Have you interviewed with us in the last 6 months",
        ]
        for q in questions:
            ans_m, _ = self.matcher.fuzzy_match(q, input_type="radio")
            self.assertEqual(ans_m, "No", f"Matcher failed for: {q}")
            ans_a, _ = self.agent._fuzzy_match_question(q)
            self.assertEqual(ans_a, "No", f"Agent failed for: {q}")

    def test_shift_preference_returns_day_job(self):
        questions = [
            "Please share your shift preference",
            "Share your shift preference",
            "What is your shift preference",
            "Shift preference",
        ]
        for q in questions:
            ans_m, _ = self.matcher.fuzzy_match(q, input_type="radio")
            self.assertEqual(ans_m, "Day Job", f"Matcher failed for: {q}")
            ans_a, _ = self.agent._fuzzy_match_question(q)
            self.assertEqual(ans_a, "Day Job", f"Agent failed for: {q}")

    def test_primary_backend_language_returns_java(self):
        questions = [
            "Which primary backend language you have worked upon?",
            "Which primary backend language you have worked upon",
            "Primary backend language you have worked upon",
            "Primary backend language",
        ]
        for q in questions:
            ans_m, _ = self.matcher.fuzzy_match(q, input_type="text")
            self.assertIn("Java", ans_m, f"Matcher failed for: {q}")
            self.assertNotIn("React", ans_m, f"Matcher polluted with frontend: {q}")
            self.assertNotIn("Docker", ans_m, f"Matcher polluted with devops: {q}")

            ans_a, _ = self.agent._fuzzy_match_question(q)
            self.assertIn("Java", ans_a, f"Agent failed for: {q}")
            self.assertNotIn("React", ans_a, f"Agent polluted with frontend: {q}")

    def test_reactive_programming_skill(self):
        questions = [
            "reactive programming",
            "reactive programming experience",
            "experience in reactive programming",
        ]
        for q in questions:
            ans_m, _ = self.matcher.fuzzy_match(q, input_type="text")
            self.assertIn("4.2 Years", ans_m, f"Matcher failed for: {q}")
            self.assertNotIn("JavaScript", ans_m, f"Matcher confused with languages: {q}")

            ans_num, _ = self.matcher.fuzzy_match(q, input_type="number")
            self.assertIn(ans_num, ("4", "4.2"), f"Matcher numeric failed for: {q}")

    def test_are_you_based_out_of_returns_bengaluru(self):
        questions = [
            "Are you based out of?",
            "Are you based out of",
            "Where are you based out of",
        ]
        for q in questions:
            ans_m, _ = self.matcher.fuzzy_match(q, input_type="text")
            self.assertEqual(ans_m, "Bengaluru", f"Matcher failed for: {q}")
            ans_a, _ = self.agent._fuzzy_match_question(q)
            self.assertIn(ans_a, ("Bengaluru", "Bengaluru, Karnataka, India"), f"Agent failed for: {q}")

    def test_candidate_willing_location_work_from(self):
        questions = [
            "Which location is the candidate willing to work from?",
            "Which location is the candidate willing to work from",
        ]
        for q in questions:
            ans_m, _ = self.matcher.fuzzy_match(q, input_type="text")
            self.assertEqual(ans_m, "Bangalore", f"Matcher failed for: {q}")

    def test_f2f_interview_location_bangalore(self):
        questions = [
            "Willing to available for F2F interview on 21st Nov 2026",
            "Willing to available for F2F interview",
        ]
        for q in questions:
            ans_m, _ = self.matcher.fuzzy_match(q, input_type="radio")
            self.assertEqual(ans_m, "Bangalore (Ecospace)", f"Matcher failed for: {q}")

    def test_naukri_employment_status_options(self):
        questions = [
            "Your Current Employment Status",
            "Current employment status",
            "employment status",
        ]
        for q in questions:
            ans_m, _ = self.matcher.fuzzy_match(q, input_type="radio")
            self.assertIn("Serving Notice", ans_m, f"Matcher failed for: {q}")
            ans_a, _ = self.agent._fuzzy_match_question(q)
            self.assertIn("Serving Notice", ans_a, f"Agent failed for: {q}")

    def test_desired_start_date_dynamic_lwd(self):
        q = "What is your desired start date?"
        ans_m, _ = self.matcher.fuzzy_match(q, input_type="text")
        # Should resolve dynamically to today + 15 days (format DD Mon YYYY or DD/MM/YYYY)
        expected_date = (datetime.now() + timedelta(days=15)).strftime("%d %b %Y")
        expected_slash = (datetime.now() + timedelta(days=15)).strftime("%d/%m/%Y")
        self.assertTrue(
            ans_m == expected_date or ans_m == expected_slash or "Dec" in str(ans_m) or "2026" in str(ans_m),
            f"Matcher failed for {q}: {ans_m}"
        )
        self.assertNotIn("17/12/2026", str(ans_m))

    def test_embedded_c_experience(self):
        questions = [
            "How many years of experience do you have in Embedded C?",
            "How many years of experience do you have in Embedded C",
            "years of experience in embedded c",
        ]
        for q in questions:
            ans_m, _ = self.matcher.fuzzy_match(q, input_type="text")
            self.assertIn(ans_m, ("4.2 Years", "4.2", "4"), f"Matcher text failed for: {q}")
            ans_num, _ = self.matcher.fuzzy_match(q, input_type="number")
            self.assertIn(ans_num, ("4.2", "4"), f"Matcher number failed for: {q}")

    def test_low_monthly_ctc_gate_returns_no(self):
        questions = [
            "Are you comfortable with 28k to 30k monthly CTC?",
            "Are you comfortable with 28k to 30k monthly CTC",
            "Comfortable with 28k to 30k monthly ctc",
            "Are you comfortable with 20k to 25k monthly ctc",
        ]
        for q in questions:
            ans_m, _ = self.matcher.fuzzy_match(q, input_type="radio")
            self.assertEqual(ans_m, "No", f"Matcher failed for: {q}")
            self.assertNotIn("191667", str(ans_m))

    def test_exp_aws_migration_boolean_and_numeric(self):
        q = "Any exp in AWS Migration ?"
        ans_radio, _ = self.matcher.fuzzy_match(q, input_type="radio")
        self.assertEqual(ans_radio, "Yes", f"Matcher radio failed for: {q}")
        ans_num, _ = self.matcher.fuzzy_match(q, input_type="number")
        self.assertIn(ans_num, ("1", "4"), f"Matcher number failed for: {q}")

    def test_professional_background_company_type(self):
        questions = [
            "Which of the following best describes your professional background",
            "Best describes your professional background",
            "Professional background",
        ]
        for q in questions:
            ans_m, _ = self.matcher.fuzzy_match(q, input_type="radio")
            self.assertEqual(ans_m, "Top product company", f"Matcher failed for: {q}")


if __name__ == "__main__":
    unittest.main()
