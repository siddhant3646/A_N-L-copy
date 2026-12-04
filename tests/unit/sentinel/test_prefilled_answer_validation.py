"""Tests for prefilled-answer validation across platforms.

A prefilled control (from the platform profile or a previous application) is
not automatically correct. Sentinel now replays the question through the real
Q&A pipeline, then overwrites + logs a ``wrong`` prefill and leaves ``correct``
or ``unjudgeable`` prefills untouched.
"""

import inspect
import unittest
from unittest.mock import AsyncMock, MagicMock

from src.sentinel.agent import SentinelAgent


class TestPrefillValidator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agent = SentinelAgent()

    def test_wrong_hirist_ctc_is_detected(self):
        verdict, expected, _ = self.agent._validate_prefilled_answer(
            "What is your current CTC in Lacs per annum? 0 /500",
            "5", "textarea", [], "hirist",
        )
        self.assertEqual(verdict, "wrong")
        self.assertEqual(expected, "23")

    def test_wrong_hirist_expected_ctc_is_detected(self):
        verdict, expected, _ = self.agent._validate_prefilled_answer(
            "What is your expected CTC in Lacs per annum? 0 /500",
            "5", "textarea", [], "hirist",
        )
        self.assertEqual(verdict, "wrong")
        self.assertEqual(expected, "30")

    def test_correct_prefill_is_accepted(self):
        verdict, expected, _ = self.agent._validate_prefilled_answer(
            "What is your current CTC in Lacs per annum? 0 /500",
            "23", "textarea", [], "hirist",
        )
        self.assertEqual(verdict, "correct")
        self.assertEqual(expected, "23")

    def test_raw_inr_display_variant_is_compatible(self):
        verdict, _, _ = self.agent._validate_prefilled_answer(
            "What is your current CTC?", "2300000", "text", [], "linkedin"
        )
        self.assertEqual(verdict, "correct")

    def test_bare_skill_label_is_unjudgeable(self):
        verdict, _, reason = self.agent._validate_prefilled_answer(
            "Java", "java", "radio", ["java", "java"], "linkedin"
        )
        self.assertEqual(verdict, "unjudgeable")
        self.assertIn("label", reason)

    def test_location_label_is_unjudgeable(self):
        verdict, _, _ = self.agent._validate_prefilled_answer(
            "Location (city)", "Bengaluru, Karnataka, India", "text", [], "linkedin"
        )
        self.assertEqual(verdict, "unjudgeable")

    def test_visa_status_is_unjudgeable(self):
        verdict, _, _ = self.agent._validate_prefilled_answer(
            "Visa Status: Select 1", "Will require a visa", "select",
            ["Will require a visa", "Saudi National"], "linkedin",
        )
        self.assertEqual(verdict, "unjudgeable")

    def test_country_question_is_judgeable_despite_country_code_option(self):
        verdict, expected, _ = self.agent._validate_prefilled_answer(
            "In which country/region are you currently based?*", "India", "select",
            ["Andorra (+376)", "India", "China"], "linkedin",
        )
        self.assertEqual(verdict, "correct")
        self.assertEqual(expected, "India")

    def test_phone_country_code_is_unjudgeable(self):
        verdict, _, _ = self.agent._validate_prefilled_answer(
            "What is your phone country code?", "+91", "select", ["+1", "+91"], "linkedin"
        )
        self.assertEqual(verdict, "unjudgeable")

    def test_on_optgroup_is_unjudgeable(self):
        verdict, _, reason = self.agent._validate_prefilled_answer(
            "Do you agree to the terms?", "on", "checkbox", ["on", "on"], "linkedin"
        )
        self.assertEqual(verdict, "unjudgeable")
        self.assertIn("optgroup", reason)


class TestPrefillCorrectionHirist(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.agent = SentinelAgent()
        self.agent.log_qa_result = MagicMock()
        self.page = MagicMock()
        self.page.url = "https://www.hirist.tech/j/example"

    async def test_wrong_text_prefill_is_overwritten_and_logged(self):
        self.agent._hirist_fill_text = AsyncMock(return_value=True)
        questions = [{
            "qid": "sntlq_pref_1",
            "question": "What is your current CTC in Lacs per annum?",
            "kind": "text",
            "options": [],
            "hasTextarea": True,
            "prefilled": True,
            "prefilledValue": "5",
            "maxChars": 50,
        }]
        answered = await self.agent._hirist_fill_questionnaire(self.page, questions)
        self.assertEqual(answered, 1)
        self.agent._hirist_fill_text.assert_awaited_once()
        self.assertEqual(self.agent._hirist_fill_text.await_args.args[2], "23")
        row = self.agent.log_qa_result.call_args.kwargs
        self.assertEqual(row["status"], "validation_error")
        self.assertEqual(row["answer"], "23")
        self.assertIn("prefill='5'", row["error_message"])
        self.assertEqual(row["source"], "prefill_validation")

    async def test_wrong_choice_prefill_is_overwritten_and_logged(self):
        self.agent._hirist_click_option = AsyncMock(return_value=True)
        self.agent._hirist_pick_option = MagicMock(side_effect=lambda a, o, q: a)
        questions = [{
            "qid": "sntlq_pref_2",
            "question": "Are you open to working in shifts?",
            "kind": "single",
            "options": [{"text": "Yes"}, {"text": "No"}],
            "hasTextarea": False,
            "prefilled": True,
            "prefilledValue": "No",
            "maxChars": 0,
        }]
        answered = await self.agent._hirist_fill_questionnaire(self.page, questions)
        self.assertEqual(answered, 1)
        self.agent._hirist_click_option.assert_awaited_once()
        self.assertEqual(self.agent._hirist_click_option.await_args.args[2], "Yes")
        row = self.agent.log_qa_result.call_args.kwargs
        self.assertEqual(row["status"], "validation_error")
        self.assertEqual(row["answer"], "Yes")
        self.assertIn("prefill='No'", row["error_message"])

    async def test_artifact_prefill_is_left_untouched(self):
        self.agent._hirist_fill_text = AsyncMock(return_value=True)
        questions = [{
            "qid": "sntlq_pref_3",
            "question": "Java",
            "kind": "text",
            "options": [],
            "hasTextarea": False,
            "prefilled": True,
            "prefilledValue": "java",
            "maxChars": 20,
        }]
        answered = await self.agent._hirist_fill_questionnaire(self.page, questions)
        self.assertEqual(answered, 0)
        self.agent._hirist_fill_text.assert_not_awaited()
        row = self.agent.log_qa_result.call_args.kwargs
        self.assertEqual(row["status"], "prefilled")
        self.assertEqual(row["answer"], "java")


class TestPrefillLoggingAcrossPlatforms(unittest.TestCase):
    def test_linkedin_js_payload_wrong_prefill_is_validation_error(self):
        agent = SentinelAgent()
        agent._log_qa_result = MagicMock()
        entries = [{
            "question": "What is your current CTC in Lacs per annum?",
            "answer": "5",
            "inputType": "textarea",
            "prefilled": True,
        }]
        agent._log_qa_entries(entries, platform="linkedin")
        row = agent._log_qa_result.call_args.kwargs
        self.assertEqual(row["status"], "validation_error")
        self.assertIn("prefill='5'", row["error_message"])

    def test_instahyre_annotates_prefill(self):
        import inspect
        src = inspect.getsource(SentinelAgent._answer_instahyre_questionnaire)
        self.assertIn("_validate_prefilled_answer(", src)
        self.assertIn("_log_prefilled_answer_check(", src)

    def test_indeed_scans_prefilled_values(self):
        import inspect
        src = inspect.getsource(SentinelAgent._indeed_answer_questions)
        self.assertIn("prefilledValue", src)
        self.assertIn("_validate_prefilled_answer(", src)

    def test_linkedin_js_retriggers_disagreeing_prefill(self):
        src = inspect.getsource(SentinelAgent._handle_scripted_fallback)
        self.assertIn("prefMismatch", src)
        self.assertIn("isContextualPf", src)
        self.assertIn("isBarePfLabel", src)


if __name__ == "__main__":
    unittest.main()
