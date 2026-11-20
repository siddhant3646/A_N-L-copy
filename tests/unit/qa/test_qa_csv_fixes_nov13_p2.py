"""
Unit tests for QA patterns identified from qa_results.csv analysis Part 2 (Nov 13, 2026).
Covers:
1. Holding any offer / Offered CTC intercept (No, never salary numbers like 3000000)
2. 10th, 12th, and Graduation passed out year and percentage / CGPA distinction
3. Current professional category (Experienced, not Fresher)
4. Primary area of expertise (Back End, not Front End)
5. Additional months of experience (2, not 0)
6. Lowball offered CTC / budget check (No, candidate earns 23 LPA ask 30 LPA)
7. Mainframes / Mainframe zero experience (0 Years / 0, not 4.5)
8. Serving notice period with Yes: LWD template
"""

import unittest
from src.sentinel.agent import SentinelAgent
from src.patterns.pattern_loader import load_patterns
from src.patterns.pattern_matcher import PatternMatcher


class TestQACSVFixesNov13Part2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agent = SentinelAgent()
        cls.patterns = load_patterns("config/qa_patterns.json")
        cls.matcher = PatternMatcher(cls.patterns)

    def test_holding_offer_offered_ctc_returns_no(self):
        questions = [
            "Are you holding any Offer? If Yes, Please mention the Offered CTC",
            "Are you holding any Offer? If Yes, Please mention the Offered CTC.",
            "Are you holding any offer?",
            "Any competing offer in hand?",
            "Do you have any counter offer?",
            "Current offers in hand",
        ]
        for q in questions:
            ans_m, score_m = self.matcher.fuzzy_match(q, input_type="text")
            self.assertEqual(ans_m, "No", f"Matcher failed for: {q}")
            self.assertNotIn("3000000", str(ans_m))
            self.assertNotIn("2300000", str(ans_m))

            ans_a, score_a = self.agent._fuzzy_match_question(q)
            self.assertEqual(ans_a, "No", f"Agent failed for: {q}")
            self.assertNotIn("3000000", str(ans_a))

    def test_education_passed_out_year_and_percentage(self):
        # 10th
        q_10th = "10th passed out year and percentage"
        q_10th_alt = "10th - percentage / cgpa & year of passing"
        for q in [q_10th, q_10th_alt]:
            ans_m, score_m = self.matcher.fuzzy_match(q, input_type="text")
            self.assertEqual(ans_m, "10th - 2015 to 2016 - 88%", f"Matcher failed for: {q}")
            ans_a, score_a = self.agent._fuzzy_match_question(q)
            self.assertEqual(ans_a, "10th - 2015 to 2016 - 88%", f"Agent failed for: {q}")

        # 12th
        q_12th = "12th passed out year and percentage"
        q_12th_alt = "12th / diploma - percentage / cgpa & year of passing"
        for q in [q_12th, q_12th_alt]:
            ans_m, score_m = self.matcher.fuzzy_match(q, input_type="text")
            self.assertEqual(ans_m, "12th - 2017 to 2018 - 85%", f"Matcher failed for: {q}")
            ans_a, score_a = self.agent._fuzzy_match_question(q)
            self.assertEqual(ans_a, "12th - 2017 to 2018 - 85%", f"Agent failed for: {q}")

        # Graduation
        q_grad = "Graduation passed out year and percentage"
        q_grad_alt = "highest educational qualification - percentage / cgpa & year of passing"
        for q in [q_grad, q_grad_alt]:
            ans_m, score_m = self.matcher.fuzzy_match(q, input_type="text")
            self.assertEqual(ans_m, "B.Tech - 2018 to 2022 - 8.51 CGPA", f"Matcher failed for: {q}")
            ans_a, score_a = self.agent._fuzzy_match_question(q)
            self.assertEqual(ans_a, "B.Tech - 2018 to 2022 - 8.51 CGPA", f"Agent failed for: {q}")

    def test_education_passing_years_distinction(self):
        # Graduation passing year must be 2022 and must not steal 10th/12th
        q_grad = "Graduation passing year"
        ans_grad, _ = self.matcher.fuzzy_match(q_grad, input_type="text")
        self.assertEqual(ans_grad, "2022")

        q_12th = "12th passing year"
        ans_12th, _ = self.matcher.fuzzy_match(q_12th, input_type="text")
        self.assertEqual(ans_12th, "2018")

        q_10th = "10th passing year"
        ans_10th, _ = self.matcher.fuzzy_match(q_10th, input_type="text")
        self.assertEqual(ans_10th, "2016")

    def test_current_professional_category(self):
        questions = [
            "Please select your current professional category",
            "current professional category",
            "professional category",
        ]
        for q in questions:
            ans_m, _ = self.matcher.fuzzy_match(q, input_type="select")
            self.assertEqual(ans_m, "Experienced", f"Matcher failed for: {q}")

    def test_primary_area_of_expertise(self):
        questions = [
            "What is your primary area of expertise?",
            "primary area of expertise",
            "primary area of technical expertise",
        ]
        for q in questions:
            ans_m_sel, _ = self.matcher.fuzzy_match(q, input_type="select")
            self.assertEqual(ans_m_sel, "Back End 100%", f"Matcher select failed for: {q}")
            ans_m_rad, _ = self.matcher.fuzzy_match(q, input_type="radio")
            self.assertEqual(ans_m_rad, "Back End", f"Matcher radio failed for: {q}")

    def test_additional_months_of_experience(self):
        questions = [
            "Please select your total additional months of experience:",
            "additional months of experience",
            "additional months of experience:",
            "remaining months of experience",
        ]
        for q in questions:
            ans_m, _ = self.matcher.fuzzy_match(q, input_type="select")
            self.assertEqual(ans_m, "2 months", f"Matcher select failed for: {q}")
            ans_m_num, _ = self.matcher.fuzzy_match(q, input_type="number")
            self.assertEqual(ans_m_num, "2", f"Matcher number failed for: {q}")

            ans_a, _ = self.agent._fuzzy_match_question(q)
            self.assertEqual(ans_a, "2", f"Agent failed for: {q}")

    def test_lowball_offered_ctc_comfort(self):
        questions = [
            "Are you comfortable with the offered CTC of up to ₹9 LPA?",
            "Are you comfortable with the offered CTC of up to 10 LPA?",
            "Are you comfortable with the offered CTC of up to 12 LPA?",
            "Are you comfortable with the offered CTC of up to 15 LPA?",
        ]
        for q in questions:
            ans_m, _ = self.matcher.fuzzy_match(q, input_type="radio")
            self.assertEqual(ans_m, "No", f"Matcher failed for: {q}")

            ans_a, _ = self.agent._fuzzy_match_question(q)
            self.assertEqual(ans_a, "No", f"Agent failed for: {q}")

    def test_mainframes_tech_experience(self):
        questions = [
            "How many years of experience do you have in Mainframes?",
            "How many years of experience do you have in Mainframe?",
            "Years of experience in mainframes",
            "Years of experience in mainframe",
            "Mainframes experience",
        ]
        for q in questions:
            ans_m, _ = self.matcher.fuzzy_match(q, input_type="text")
            self.assertIn(ans_m, ("4.5 Years", "4.5", "4"), f"Matcher failed for: {q}")
            ans_m_num, _ = self.matcher.fuzzy_match(q, input_type="number")
            self.assertIn(ans_m_num, ("4.5", "4"), f"Matcher number failed for: {q}")

            ans_a, _ = self.agent._fuzzy_match_question(q)
            self.assertIn(ans_a, ("4.5 Years", "4.5", "4"), f"Agent failed for: {q}")

    def test_serving_notice_period_yes_lwd_template(self):
        q = "Serving Notice Period? (Yes/No) * Yes: Last Working Day(LWD) ________* No: Official Notice Period ________"
        ans_m, score_m = self.matcher.fuzzy_match(q, input_type="text")
        self.assertGreaterEqual(score_m, 0.8)
        self.assertTrue(ans_m.startswith("Yes:"), f"Expected answer to start with 'Yes:', got: {ans_m}")
        self.assertNotIn("No", ans_m[:4])


if __name__ == "__main__":
    unittest.main()
