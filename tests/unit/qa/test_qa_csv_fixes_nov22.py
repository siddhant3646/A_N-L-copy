"""Nov 22 CSV fixes: prefilled status, cross-path dedupe, and per-platform capture.

Covers four audit findings from the qa_results.csv review of 1,830 rows:

1. Entries pushed by the page scripts with ``prefilled: true`` were written with
   ``status='submitted'`` — they now default to ``status='prefilled'``.
2. The run()-loop logged every ``MARKER|JSON`` payload twice: once through the
   ``_handle_scripted_fallback`` drain (platform='linkedin') and once through
   ``_log_all_questions`` (platform='LinkedIn_Form'). 291 of 298 LinkedIn
   questions were double-logged. ``_log_all_questions`` now routes through
   ``_log_qa_entries`` so the per-job dedupe key collapses the pair.
3. LinkedIn radio groups / checkboxes / selects that were already answered were
   skipped silently — the injected JS now pushes a prefilled row instead.
4. Hirist and Instahyre scans detect already-answered choice controls so the
   fill step records the existing value instead of silently re-answering.
"""

import asyncio
import csv
import inspect
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from src.sentinel.agent import SentinelAgent

LINKEDIN_URL = "https://www.linkedin.com/jobs/view/4400000000/"
HIRIST_URL = "https://www.hirist.tech/job/senior-backend-engineer-12345"


class _FakePage:
    def __init__(self, url=LINKEDIN_URL, qa_entries=None):
        self.url = url
        self.qa_entries = list(qa_entries or [])

    async def evaluate(self, script, arg=None):
        if isinstance(script, str) and "window[globalName]" in script:
            entries, self.qa_entries = self.qa_entries, []
            return entries
        return "NO_ACTION"


class PrefilledStatusTest(unittest.TestCase):
    def setUp(self):
        self.agent = SentinelAgent()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.agent.SCREENSHOT_DIR = self.tmp.name
        self.agent.QA_RESULTS_CSV = os.path.join(self.tmp.name, "qa_results.csv")
        self.agent._qa_log_job_key = None
        self.agent._qa_logged_keys = set()
        self.agent._all_logged_questions = set()
        self.agent._page = _FakePage(url=LINKEDIN_URL)
        self.agent._current_job_url = LINKEDIN_URL

    def rows(self):
        with open(self.agent.QA_RESULTS_CSV, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def test_prefilled_entry_gets_prefilled_status(self):
        written = self.agent._log_qa_entries(
            [{"question": "What is your current CTC?", "answer": "23 LPA",
              "inputType": "select", "prefilled": True}],
            platform="linkedin", url=LINKEDIN_URL)
        self.assertEqual(written, 1)
        row = self.rows()[0]
        self.assertEqual(row["status"], "prefilled")
        self.assertEqual(row["source"], "profile_prefilled")

    def test_explicit_status_wins_over_prefilled_flag(self):
        self.agent._log_qa_entries(
            [{"question": "q", "answer": "a", "inputType": "text",
              "prefilled": True, "status": "validation_error"}],
            platform="linkedin", url=LINKEDIN_URL)
        self.assertEqual(self.rows()[0]["status"], "validation_error")

    def test_blank_prefilled_entry_stays_prefilled_not_unknown(self):
        self.agent._log_qa_entries(
            [{"question": "Nationality", "answer": "", "inputType": "checkbox",
              "prefilled": True}],
            platform="linkedin", url=LINKEDIN_URL)
        self.assertEqual(self.rows()[0]["status"], "prefilled")


class CrossPathDedupeTest(unittest.TestCase):
    """The drain path and the _log_all_questions path must collapse into one row."""

    def setUp(self):
        self.agent = SentinelAgent()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.agent.SCREENSHOT_DIR = self.tmp.name
        self.agent.QA_RESULTS_CSV = os.path.join(self.tmp.name, "qa_results.csv")
        self.agent._qa_log_job_key = None
        self.agent._qa_logged_keys = set()
        self.agent._all_logged_questions = set()
        self.agent._page = _FakePage(url=LINKEDIN_URL)
        self.agent._current_job_url = LINKEDIN_URL

    def rows(self):
        with open(self.agent.QA_RESULTS_CSV, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def test_submitted_row_is_logged_once_across_paths(self):
        self.agent._log_qa_entries(
            [{"question": "How many years of experience?", "answer": "4",
              "inputType": "radio"}],
            platform="linkedin", url=LINKEDIN_URL)
        self.agent._log_all_questions("How many years of experience?", "4",
                                      context="LinkedIn_Form", input_type="radio")
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.rows()[0]["platform"], "linkedin")

    def test_prefilled_row_is_logged_once_across_paths(self):
        self.agent._log_qa_entries(
            [{"question": "What is your current CTC?", "answer": "23 LPA",
              "inputType": "select", "prefilled": True}],
            platform="linkedin", url=LINKEDIN_URL)
        self.agent._log_all_questions("What is your current CTC?", "23 LPA",
                                      context="LinkedIn_Form", input_type="select",
                                      prefilled=True)
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "prefilled")
        self.assertEqual(rows[0]["platform"], "linkedin")

    def test_all_questions_alone_writes_exactly_one_row(self):
        self.agent._log_all_questions("Are you authorized to work in India?", "Yes",
                                      context="LinkedIn_Form", input_type="radio")
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "submitted")
        self.assertEqual(rows[0]["answer"], "Yes")

    def test_status_change_creates_a_second_row(self):
        # Over-deduping must not hide a later rejected attempt at the same control.
        self.agent._log_qa_entries(
            [{"question": "q", "answer": "a", "inputType": "text"}],
            platform="linkedin", url=LINKEDIN_URL)
        self.agent._log_qa_entries(
            [{"question": "q", "answer": "a", "inputType": "text",
              "status": "validation_error"}],
            platform="linkedin", url=LINKEDIN_URL)
        self.assertEqual([r["status"] for r in self.rows()],
                         ["submitted", "validation_error"])

    def test_metrics_increment_only_for_written_rows(self):
        before = self.agent.metrics.get("questions_answered", 0)
        self.agent._log_all_questions("q1?", "a1", context="LinkedIn_Form",
                                      input_type="text")
        self.agent._log_all_questions("q1?", "a1", context="LinkedIn_Form",
                                      input_type="text")
        self.assertEqual(self.agent.metrics["questions_answered"], before + 1)


class HiristPrefilledChoiceTest(unittest.TestCase):
    """An already-answered choice question is recorded, not silently re-answered."""

    def setUp(self):
        self.agent = SentinelAgent()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.agent.SCREENSHOT_DIR = self.tmp.name
        self.agent.QA_RESULTS_CSV = os.path.join(self.tmp.name, "qa_results.csv")
        self.agent._qa_log_job_key = None
        self.agent._qa_logged_keys = set()
        self.agent._current_job_url = HIRIST_URL
        self.agent._page = _FakePage(url=HIRIST_URL)

    def rows(self):
        with open(self.agent.QA_RESULTS_CSV, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def test_prefilled_choice_question_is_logged_and_not_reanswered(self):
        scanned = [{
            "qid": "sntlq_0",
            "question": "How many years of Java experience do you have?",
            "kind": "single",
            "choiceType": "radio",
            "options": [{"text": "1-3 years"}, {"text": "3-5 years"}, {"text": "5+ years"}],
            "prefilled": True,
            "prefilledValue": "3-5 years",
        }]
        picked = []
        with patch.object(SentinelAgent, "_fuzzy_match_question",
                          return_value=("", 0.0)), \
             patch.object(SentinelAgent, "_hirist_pick_option",
                          side_effect=lambda a, opts, q: picked.append(q) or ""), \
             patch.object(SentinelAgent, "_get_llm_client", return_value=None):
            answered = asyncio.run(self.agent._hirist_fill_questionnaire(
                _FakePage(url=HIRIST_URL), scanned, seen_questions=set()))
        self.assertEqual(answered, 0)
        self.assertEqual(picked, [])
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["platform"], "hirist")
        self.assertEqual(row["status"], "prefilled")
        self.assertEqual(row["source"], "profile_prefilled")
        self.assertEqual(row["answer"], "3-5 years")
        self.assertEqual(row["selected_option"], "3-5 years")
        self.assertEqual(row["input_type"], "radio")
        self.assertEqual(row["options"], "1-3 years, 3-5 years, 5+ years")

    def test_unprefilled_choice_question_still_follows_normal_flow(self):
        scanned = [{
            "qid": "sntlq_0",
            "question": "How many years of Java experience do you have?",
            "kind": "single",
            "choiceType": "radio",
            "options": [{"text": "1-3 years"}, {"text": "3-5 years"}],
            "prefilled": False,
            "prefilledValue": "",
        }]
        with patch.object(SentinelAgent, "_fuzzy_match_question",
                          return_value=("4.5 Years", 0.9)), \
             patch.object(SentinelAgent, "_hirist_pick_option",
                          return_value="3-5 years"), \
             patch.object(SentinelAgent, "_hirist_click_option",
                          new=AsyncMock(return_value=True)), \
             patch.object(SentinelAgent, "_get_llm_client", return_value=None):
            answered = asyncio.run(self.agent._hirist_fill_questionnaire(
                _FakePage(url=HIRIST_URL), scanned, seen_questions=set()))
        self.assertEqual(answered, 1)
        row = self.rows()[0]
        self.assertEqual(row["status"], "submitted")


class PlatformCaptureSourceTest(unittest.TestCase):
    """Static guards: every platform's JS/scan pushes already-answered controls."""

    def test_linkedin_js_captures_prefilled_radio_groups(self):
        source = inspect.getsource(SentinelAgent._handle_scripted_fallback)
        self.assertIn("window.__SENTINEL_SELF_TOUCHED__", source)
        self.assertIn("Pre-filled radio captured", source)
        self.assertIn("prefilled: true", source)

    def test_linkedin_js_captures_prefilled_selects_without_labels(self):
        source = inspect.getsource(SentinelAgent._handle_scripted_fallback)
        self.assertIn("Pre-filled select captured", source)
        self.assertIn("Pre-filled sub-form select captured", source)
        self.assertIn("(unlabeled pre-selected dropdown)", source)

    def test_linkedin_js_captures_prefilled_checkbox_groups(self):
        source = inspect.getsource(SentinelAgent._handle_scripted_fallback)
        # Fully-answered group: fieldset-level audit before the skip
        self.assertIn("Fully-answered group (pre-checked from profile or filled on an", source)
        self.assertIn("Pre-filled checkbox group captured", source)
        # Partially-answered group: per-option audit instead of silent skip
        self.assertIn("Pre-filled group checkbox captured", source)

    def test_linkedin_js_captures_prefilled_question_checkboxes(self):
        source = inspect.getsource(SentinelAgent._handle_scripted_fallback)
        # Phase 2 singleton capture no longer excludes question-shaped labels
        # when the checkbox is already checked (log-only, nothing clicked).
        self.assertIn("already-CHECKED question checkbox", source)
        self.assertIn("Pre-filled checkbox captured", source)

    def test_linkedin_click_input_tracks_self_touched_checkboxes(self):
        source = inspect.getsource(SentinelAgent._handle_scripted_fallback)
        # Bot-initiated checkbox clicks are recorded so re-run passes do not
        # mislabel them as profile-prefilled.
        self.assertIn("selfTouchedRadios.add('cb:' + (input.id || input.name", source)

    def test_hirist_scan_detects_answered_choice_controls(self):
        source = inspect.getsource(SentinelAgent._hirist_scan_questionnaire)
        self.assertIn("choicePrefilled", source)
        self.assertIn("input[type=\"radio\"]:checked", source)

    def test_hirist_fill_records_prefilled_choice_rows(self):
        source = inspect.getsource(SentinelAgent._hirist_fill_questionnaire)
        self.assertIn("status='prefilled'", source)
        self.assertIn("source='profile_prefilled'", source)

    def test_instahyre_scan_exposes_already_answered_questions(self):
        source = inspect.getsource(SentinelAgent)
        self.assertIn("alreadyAnswered", source)
        self.assertIn("existingAnswer", source)

    def test_naukri_dropdown_payload_reaches_the_csv(self):
        self.agent = SentinelAgent()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.agent.SCREENSHOT_DIR = tmp.name
        self.agent.QA_RESULTS_CSV = os.path.join(tmp.name, "qa_results.csv")
        self.agent._qa_log_job_key = None
        self.agent._qa_logged_keys = set()
        self.agent._page = _FakePage(url="https://www.naukri.com/job/111")
        self.agent._current_job_url = "https://www.naukri.com/job/111"
        self.agent._pattern_matcher = None
        payload = {"q": "Which location are you applying for?", "a": "Bangalore",
                   "t": "select", "s": "Bangalore", "options": ["Bangalore", "Pune"]}
        self.agent._log_naukri_chatbot_result(
            "CHATBOT_DROPDOWN_SELECTED_AND_SAVED|" + json.dumps(payload), payload)
        row = list(csv.DictReader(open(self.agent.QA_RESULTS_CSV)))[0]
        self.assertEqual(row["platform"], "naukri")
        self.assertEqual(row["input_type"], "select")
        self.assertEqual(row["answer"], "Bangalore")
        self.assertEqual(row["status"], "submitted")


if __name__ == "__main__":
    unittest.main()
