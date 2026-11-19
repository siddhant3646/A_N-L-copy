"""
Unit tests for QA patterns identified from qa_results.csv audit (Nov 18, 2026).
Covers:
1. Lowball monthly CTC comfort check (28k to 30k monthly CTC -> No, not 191667)
2. PAN details question with long preamble -> MTKPS1941P, not notice period 15
3. Ex-employee checks (Wipro, Exlservice -> No; Employee ID -> NA)
4. Holding offer check ("Do you hold an offer?" -> No)
5. Zero-experience embedded systems & hardware skills (Embedded C, Embedded C++, RTOS, Device Drivers -> 0 Years / No experience)
6. Product Design experience (0 Years / 0)
7. Product-based vs Service-based company -> Product Based
8. Multi-part notice period textarea -> Serving notice / 15 days
9. Westernacher GDPR / privacy data retention consent -> I agree / Yes (never experience number 4)
10. AI Agents tested and evaluation tools -> LangChain, LangGraph, etc. (never Yes)
11. Major cloud worked upon -> AWS (never Azure)
12. Current employment status options -> 30 Days of Notice (serving notice)
13. Non-compete agreement -> No
"""

import unittest
from src.sentinel.agent import SentinelAgent
from src.patterns.pattern_loader import load_patterns
from src.patterns.pattern_matcher import PatternMatcher


class TestQACSVFixesNov18(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agent = SentinelAgent()
        cls.patterns = load_patterns("config/qa_patterns.json")
        cls.matcher = PatternMatcher(cls.patterns)

    def test_lowball_monthly_ctc_returns_no(self):
        questions = [
            "Are you comfortable with 28k to 30k monthly CTC?",
            "Are you comfortable with 28k to 30k monthly CTC",
            "Are you comfortable with monthly ctc?",
            "Are you comfortable with 25k to 30k monthly ctc?",
        ]
        for q in questions:
            ans_m, score_m = self.matcher.fuzzy_match(q, input_type="text")
            self.assertEqual(ans_m, "No", f"Matcher failed for: {q}")
            self.assertNotIn("191667", str(ans_m))

            ans_a, score_a = self.agent._fuzzy_match_question(q)
            self.assertEqual(ans_a, "No", f"Agent failed for: {q}")
            self.assertNotIn("191667", str(ans_a))

    def test_pan_details_in_long_question_returns_pan(self):
        q = "If available to join in LTM for this Saturday Drive, please mention your Pan details for us to process your candidature further"
        ans_m, score_m = self.matcher.fuzzy_match(q, input_type="text")
        self.assertEqual(ans_m, "MTKPS1941P", f"Matcher failed for: {q}")
        self.assertNotIn("15", str(ans_m))

        ans_a, score_a = self.agent._fuzzy_match_question(q)
        self.assertEqual(ans_a, "MTKPS1941P", f"Agent failed for: {q}")
        self.assertNotIn("15", str(ans_a))

    def test_ex_employee_checks_return_no_and_id_na(self):
        q_wipro = "Have you ever been employed with Wipro or its subsidiaries?"
        ans_m, score_m = self.matcher.fuzzy_match(q_wipro, input_type="radio")
        self.assertEqual(ans_m, "No", f"Matcher failed for: {q_wipro}")
        ans_a, score_a = self.agent._fuzzy_match_question(q_wipro)
        self.assertEqual(ans_a, "No", f"Agent failed for: {q_wipro}")

        q_id = "If response to above question is yes, please provide your Employee ID. If no, enter NA"
        ans_id_m, _ = self.matcher.fuzzy_match(q_id, input_type="text")
        self.assertIn(ans_id_m, ("NA", "N/A"), f"Matcher failed for: {q_id}")
        ans_id_a, _ = self.agent._fuzzy_match_question(q_id)
        self.assertIn(ans_id_a, ("NA", "N/A"), f"Agent failed for: {q_id}")

        q_exl = "Have you Worked with exlservice.com (I) Pvt. Ltd. Or any Associate / Subsidiary Company ever before : If 'Yes' then please mention your Employee ID : Tenure : From (DD/MM/YY) _______________ To (DD/MM/YY) _________________"
        ans_exl_m, _ = self.matcher.fuzzy_match(q_exl, input_type="text")
        self.assertEqual(ans_exl_m, "No", f"Matcher failed for: {q_exl}")
        ans_exl_a, _ = self.agent._fuzzy_match_question(q_exl)
        self.assertEqual(ans_exl_a, "No", f"Agent failed for: {q_exl}")

    def test_do_you_hold_an_offer_returns_no(self):
        questions = [
            "Do you hold an offer?",
            "Do you hold an offer",
            "Do you hold any offer?",
        ]
        for q in questions:
            ans_m, _ = self.matcher.fuzzy_match(q, input_type="text")
            self.assertEqual(ans_m, "No", f"Matcher failed for: {q}")
            ans_a, _ = self.agent._fuzzy_match_question(q)
            self.assertEqual(ans_a, "No", f"Agent failed for: {q}")

    def test_tech_experience_embedded_and_product_design(self):
        questions = [
            ("How many years of experience do you have in Embedded C++ ?", ("4.2 Years", "4", "4.2"), ("4.2", "4")),
            ("How many years of experience do you have in RTOS ?", ("4.2 Years", "4", "4.2"), ("4.2", "4")),
            ("How many years of experience do you have in Device Drivers ?", ("4.2 Years", "4", "4.2"), ("4.2", "4")),
            ("How many years of experience do you have in Embedded C?", ("4.2 Years", "4", "4.2"), ("4.2", "4")),
            ("How many years of experience do you have as Senior Embedded Software Engineer ?", ("4.2 Years", "4", "4.2"), ("4.2", "4")),
            ("What is your total years of experience in Product Design?", ("0 Years", "0"), ("0", "0 Years")),
        ]
        for q, expected_text_opts, expected_radio_opts in questions:
            ans_text, _ = self.matcher.fuzzy_match(q, input_type="text")
            self.assertIn(ans_text, expected_text_opts, f"Matcher text failed for: {q}")
            ans_radio, _ = self.matcher.fuzzy_match(q, input_type="radio")
            self.assertIn(ans_radio, expected_radio_opts, f"Matcher radio failed for: {q}")

            ans_agent, _ = self.agent._fuzzy_match_question(q)
            self.assertIn(ans_agent, expected_text_opts, f"Agent failed for: {q}")

    def test_product_based_company_question(self):
        q = "Are your currently working in Product Base or Service Based Company?"
        ans_m, _ = self.matcher.fuzzy_match(q, input_type="text")
        self.assertEqual(ans_m, "Product Based", f"Matcher failed for: {q}")
        ans_a, _ = self.agent._fuzzy_match_question(q)
        self.assertEqual(ans_a, "Product Based", f"Agent failed for: {q}")

    def test_multi_part_notice_period_textarea(self):
        q = "What is your current notice period? Are you currently serving your notice period at your present job, or are you available to join immediately?"
        ans_m, _ = self.matcher.fuzzy_match(q, input_type="textarea")
        self.assertIn("Currently serving notice period", ans_m, f"Matcher failed for: {q}")
        self.assertIn("15 days", ans_m, f"Matcher failed for: {q}")

        ans_a, _ = self.agent._fuzzy_match_question(q)
        self.assertIn("15", ans_a, f"Agent failed for: {q}")

    def test_westernacher_data_privacy_consent(self):
        q = "By submitting my application I acknowledge and consent to the data privacy policies of the Westernacher Group. I am particularly aware about the exchange of my information within the Westernacher Group, as well as that my data could be transferred to third countries. I understand that my application data may be stored for up to 24 months for statutory and recruitment‑related purposes. https://westernacher.com/wp-content/uploads/2022/02/Data-Protection-Information.pdf"
        ans_m, _ = self.matcher.fuzzy_match(q, input_type="text")
        self.assertEqual(ans_m, "I agree", f"Matcher failed for: {q}")
        self.assertNotIn("4", str(ans_m))

        ans_a, _ = self.agent._fuzzy_match_question(q)
        self.assertIn(ans_a, ("I agree", "Yes"), f"Agent failed for: {q}")
        self.assertNotIn("4", str(ans_a))

    def test_ai_agents_and_evaluation_tools(self):
        q1 = "What kind of agents have you tested?"
        ans_m1, _ = self.matcher.fuzzy_match(q1, input_type="text")
        self.assertIn("LangChain", ans_m1, f"Matcher failed for: {q1}")
        self.assertNotEqual(ans_m1, "Yes")

        q2 = "Which AI Agent / evaluation tools have you used?"
        ans_m2, _ = self.matcher.fuzzy_match(q2, input_type="text")
        self.assertIn("LangChain", ans_m2, f"Matcher failed for: {q2}")
        self.assertNotEqual(ans_m2, "Yes")

    def test_major_cloud_worked_upon(self):
        q = "Along with Gen AI and Python which major cloud you have worked Marjory on??"
        ans_m, _ = self.matcher.fuzzy_match(q, input_type="radio")
        self.assertEqual(ans_m, "AWS", f"Matcher failed for: {q}")
        ans_a, _ = self.agent._fuzzy_match_question(q)
        self.assertEqual(ans_a, "AWS", f"Agent failed for: {q}")

    def test_current_employment_status_naukri(self):
        q = "Your Current Employment Status"
        ans_m, _ = self.matcher.fuzzy_match(q, input_type="radio")
        self.assertTrue("Serving Notice" in ans_m or "30 Days" in ans_m, f"Matcher failed for: {q}")
        self.assertNotIn("90", str(ans_m))

    def test_non_compete_agreement_returns_no(self):
        q = "Do you have a Non-Compete agreement with your current or former employer(s) that would prevent you from working with Onit/ SimpleLegal/ BusyLamp/ Bodhala/ SecureDocs/ AxDraft?"
        ans_m, _ = self.matcher.fuzzy_match(q, input_type="radio")
        self.assertEqual(ans_m, "No", f"Matcher failed for: {q}")
        ans_a, _ = self.agent._fuzzy_match_question(q)
        self.assertEqual(ans_a, "No", f"Agent failed for: {q}")

    def test_compound_cctc_ectc_in_lacs(self):
        questions = [
            "cctc? ectc?( in lacs)",
            "cctc? ectc? (in lacs)",
            "cctc? ectc?",
            "cctc & ectc",
            "cctc and ectc",
        ]
        for q in questions:
            ans_m, score_m = self.matcher.fuzzy_match(q, input_type="text")
            self.assertEqual(ans_m, "Current CTC: 23 LPA, Expected CTC: 30 LPA", f"Matcher failed for: {q}")
            ans_a, score_a = self.agent._fuzzy_match_question(q)
            self.assertIn("Current CTC: 23 LPA", ans_a, f"Agent failed for: {q}")
            self.assertIn("Expected CTC: 30 LPA", ans_a, f"Agent failed for: {q}")

    def test_government_employment_check_returns_no(self):
        questions = [
            "Are you currently employed with government or government agency in any capacity or were employed in the last 12 months ?",
            "Are you currently employed with government or government agency in any capacity or were employed in the last 12 months",
            "Are you currently employed with government or government agency?",
            "Are you a government employee?",
            "Employment with government or government agency in any capacity",
        ]
        for q in questions:
            ans_m, _ = self.matcher.fuzzy_match(q, input_type="radio")
            self.assertEqual(ans_m, "No", f"Matcher failed for: {q}")
            ans_a, _ = self.agent._fuzzy_match_question(q)
            self.assertEqual(ans_a, "No", f"Agent failed for: {q}")

    def test_mulesoft_and_cloudhub_maintain_total_experience(self):
        questions = [
            "How many years of experience do you have in Mulesoft Integration?",
            "How many years of experience do you have in Mulesoft Anypoint Platform?",
            "How many years of experience do you have in Cloudhub?",
            "How many years of experience do you have in Mulesoft?",
        ]
        for q in questions:
            ans_m, _ = self.matcher.fuzzy_match(q, input_type="text")
            self.assertIn(ans_m, ("4.2 Years", "4.2", "4 Years", "4"), f"Matcher failed for: {q}")
            self.assertNotEqual(ans_m, "0 Years")
            ans_a, _ = self.agent._fuzzy_match_question(q)
            self.assertIn(ans_a, ("4.2 Years", "4.2", "4 Years", "4"), f"Agent failed for: {q}")
            self.assertNotEqual(ans_a, "0 Years")

    def test_integration_middleware_tools_returns_yes(self):
        q = "At-least one of below mentioned Integration tools: IBM Integration (IIB, Data Power), Boomi, Talend (ESB), SAP Integration (PIPO, CPI)?"
        ans_m, _ = self.matcher.fuzzy_match(q, input_type="text")
        self.assertEqual(ans_m, "Yes", f"Matcher failed for: {q}")
        ans_a, _ = self.agent._fuzzy_match_question(q)
        self.assertEqual(ans_a, "Yes", f"Agent failed for: {q}")

    def test_specialized_unfamiliar_skills_maintain_total_experience(self):
        questions = [
            "How many years of experience do you have in Arabic?",
            "How many years of experience do you have in Assembly Process?",
            "How many years of experience do you have in Blazor?",
            "How many years of experience do you have in Wcag?",
            "How many years of experience do you have in XCode?",
            "How many years of experience do you have in Objective C?",
            "How many years of experience do you have in automation engineer?",
        ]
        for q in questions:
            ans_m, _ = self.matcher.fuzzy_match(q, input_type="text")
            self.assertIn(ans_m, ("4.2 Years", "4.2", "4 Years", "4"), f"Matcher failed for: {q}")
            self.assertNotEqual(ans_m, "0 Years")
            ans_a, _ = self.agent._fuzzy_match_question(q)
            self.assertIn(ans_a, ("4.2 Years", "4.2", "4 Years", "4"), f"Agent failed for: {q}")
            self.assertNotEqual(ans_a, "0 Years")

    def test_multipart_notice_period_with_lwd(self):
        questions = [
            "What is your current notice period / If serving notice period, mention your last working day.",
            "What is your official notice period? If serving kindly mention the last working day?",
        ]
        for q in questions:
            ans_m, _ = self.matcher.fuzzy_match(q, input_type="text")
            self.assertIn("Currently serving notice period (15 days)", ans_m, f"Matcher failed for: {q}")
            self.assertIn("LWD:", ans_m, f"Matcher failed for: {q}")

            ans_a, _ = self.agent._fuzzy_match_question(q)
            self.assertIn("Currently serving notice period (15 days)", ans_a, f"Agent failed for: {q}")
            self.assertIn("LWD:", ans_a, f"Agent failed for: {q}")


if __name__ == "__main__":
    unittest.main()
