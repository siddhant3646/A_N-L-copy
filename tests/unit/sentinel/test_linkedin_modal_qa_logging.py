"""Tests for LinkedIn Modal QA Logging and Unmapped Question Auditing.

Verifies that unanswered, unmapped, and error questions on LinkedIn Easy Apply modals
are properly captured into qa_results.csv with their question text, input_type,
available options, and validation status.
"""

import asyncio
import csv
import inspect
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from src.sentinel.agent import SentinelAgent

LINKEDIN_URL = "https://www.linkedin.com/jobs/view/4500000000/"


class _FakePage:
    """Mock page to simulate Playwright page evaluate and QA drain."""

    def __init__(self, url=LINKEDIN_URL, qa_entries=None):
        self.url = url
        self.qa_entries = list(qa_entries or [])
        self.evaluate_calls = []

    async def evaluate(self, script, arg=None):
        self.evaluate_calls.append((script, arg))
        if isinstance(script, str) and "window[globalName]" in script:
            entries, self.qa_entries = self.qa_entries, []
            return entries
        return "NO_ACTION"


class LinkedInModalQaLoggingTest(unittest.TestCase):
    def setUp(self):
        self.agent = SentinelAgent()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.agent.SCREENSHOT_DIR = self.tmp.name
        self.agent.QA_RESULTS_CSV = os.path.join(self.tmp.name, "qa_results.csv")
        self.agent._qa_log_job_key = None
        self.agent._qa_logged_keys = set()
        self.agent._current_job_url = LINKEDIN_URL

    def rows(self):
        if not os.path.exists(self.agent.QA_RESULTS_CSV):
            return []
        with open(self.agent.QA_RESULTS_CSV, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def test_unanswered_text_input_logged_as_unknown(self):
        """Unanswered text question on modal must be logged with inputType='text' and status='unknown'."""
        entry = {
            "question": "What is your GitHub profile link?",
            "answer": "",
            "inputType": "text",
            "options": [],
            "selectedOption": "",
            "status": "unknown",
            "source": "missing_pattern"
        }
        self.agent._log_qa_entries([entry], platform="linkedin", url=LINKEDIN_URL)
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual(r["platform"], "linkedin")
        self.assertEqual(r["question"], "What is your GitHub profile link?")
        self.assertEqual(r["answer"], "")
        self.assertEqual(r["input_type"], "text")
        self.assertEqual(r["options"], "")
        self.assertEqual(r["status"], "unknown")
        self.assertEqual(r["source"], "missing_pattern")
        self.assertEqual(r["job_id_or_url"], LINKEDIN_URL)

    def test_unanswered_select_dropdown_logged_with_options(self):
        """Unanswered select dropdown must capture all available options in the CSV."""
        options = ["0-1 Years", "1-3 Years", "3-5 Years", "5+ Years"]
        entry = {
            "question": "How many years of experience do you have with Kubernetes?",
            "answer": "",
            "inputType": "select",
            "options": options,
            "selectedOption": "",
            "status": "unknown",
            "source": "missing_pattern"
        }
        self.agent._log_qa_entries([entry], platform="linkedin", url=LINKEDIN_URL)
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual(r["question"], "How many years of experience do you have with Kubernetes?")
        self.assertEqual(r["input_type"], "select")
        self.assertEqual(r["options"], "0-1 Years, 1-3 Years, 3-5 Years, 5+ Years")
        self.assertEqual(r["status"], "unknown")

    def test_unanswered_radio_group_logged_with_options(self):
        """Unanswered radio group must capture radio labels as options in the CSV."""
        options = ["Yes", "No", "Require Sponsorship"]
        entry = {
            "question": "Do you currently hold an active security clearance?",
            "answer": "",
            "inputType": "radio",
            "options": options,
            "selectedOption": "",
            "status": "unknown",
            "source": "missing_pattern"
        }
        self.agent._log_qa_entries([entry], platform="linkedin", url=LINKEDIN_URL)
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual(r["question"], "Do you currently hold an active security clearance?")
        self.assertEqual(r["input_type"], "radio")
        self.assertEqual(r["options"], "Yes, No, Require Sponsorship")
        self.assertEqual(r["status"], "unknown")

    def test_validation_error_question_logged_with_error_message(self):
        """Field with validation error must be logged with status='validation_error' and error_message."""
        entry = {
            "question": "Please specify your notice period in days",
            "answer": "Yes",
            "inputType": "number",
            "options": [],
            "selectedOption": "Yes",
            "status": "validation_error",
            "error": "Please enter a valid whole number",
            "source": "modal_error_scan"
        }
        self.agent._log_qa_entries([entry], platform="linkedin", url=LINKEDIN_URL)
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual(r["question"], "Please specify your notice period in days")
        self.assertEqual(r["answer"], "Yes")
        self.assertEqual(r["input_type"], "number")
        self.assertEqual(r["status"], "validation_error")
        self.assertEqual(r["error_message"], "Please enter a valid whole number")
        self.assertEqual(r["source"], "modal_error_scan")

    def test_deduplication_prevents_duplicate_unknown_rows_per_job(self):
        """Repeated stuck iterations on the same job URL must not duplicate CSV rows."""
        entry = {
            "question": "What is your target work mode?",
            "answer": "",
            "inputType": "select",
            "options": ["On-site", "Hybrid", "Remote"],
            "status": "unknown"
        }
        self.agent._log_qa_entries([entry], platform="linkedin", url=LINKEDIN_URL)
        self.agent._log_qa_entries([entry], platform="linkedin", url=LINKEDIN_URL)
        self.agent._log_qa_entries([entry], platform="linkedin", url=LINKEDIN_URL)
        self.assertEqual(len(self.rows()), 1)

    def test_audit_and_log_stuck_linkedin_modal_drains_entries(self):
        """_audit_and_log_stuck_linkedin_modal flushes pending unmapped questions to CSV."""
        page = _FakePage(url=LINKEDIN_URL, qa_entries=[
            {
                "question": "Are you comfortable commuting to Bangalore?",
                "answer": "",
                "inputType": "radio",
                "options": ["Yes", "No"],
                "status": "unknown",
                "source": "missing_pattern"
            }
        ])
        self.agent._page = page
        drained = asyncio.run(self.agent._audit_and_log_stuck_linkedin_modal())
        self.assertEqual(drained, 1)
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["question"], "Are you comfortable commuting to Bangalore?")
        self.assertEqual(rows[0]["status"], "unknown")
        self.assertEqual(rows[0]["options"], "Yes, No")

    def test_script_contains_audit_modal_questions(self):
        """SentinelAgent._handle_scripted_fallback source must contain auditModalQuestions definition and invocation."""
        source = inspect.getsource(SentinelAgent._handle_scripted_fallback)
        self.assertIn("const auditModalQuestions = (modalRoot, resultsArr) => {", source)
        self.assertIn("auditModalQuestions(modal, formResults);", source)
        self.assertIn("missing_pattern", source)
        self.assertIn("modal_error_scan", source)


if __name__ == '__main__':
    unittest.main()
