"""Unit tests for the Foundit (foundit.in) apply handler.

The live DOM is exercised by scripts/probe_foundit_live.py; these tests pin the
control flow: application cap, skip rules, popup ordering and questionnaire
logging.
"""

import asyncio
import os
import sys
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from src.sentinel.agent import SentinelAgent
from src.sentinel import prompts

JOB = lambda i: {'id': str(i), 'url': f'https://www.foundit.in/job/test-job-{i}', 'title': f'Job {i}'}


class _FakePage:
    url = "https://www.foundit.in/search/java-developer-jobs-in-bengaluru-bangalore"

    async def goto(self, *args, **kwargs):
        return None


class TestFounditApplyFlow(unittest.TestCase):
    def setUp(self):
        self._old_cap = os.environ.get('FOUNDIT_MAX_APPLICATIONS')
        os.environ['FOUNDIT_MAX_APPLICATIONS'] = '3'
        self.agent = SentinelAgent()
        self.agent._page = _FakePage()

    def tearDown(self):
        if self._old_cap is None:
            os.environ.pop('FOUNDIT_MAX_APPLICATIONS', None)
        else:
            os.environ['FOUNDIT_MAX_APPLICATIONS'] = self._old_cap

    def _prime(self, n_jobs=10):
        self.agent._foundit_collect_jobs = AsyncMock(return_value=[JOB(i) for i in range(n_jobs)])
        self.agent._foundit_job_state = AsyncMock(return_value={'applied': False, 'external': False, 'login_wall': False})
        self.agent._foundit_click_apply = AsyncMock(return_value=True)
        self.agent._foundit_handle_apply_popups = AsyncMock(return_value=False)
        self.agent._foundit_verify_applied = AsyncMock(return_value=False)
        self.agent._foundit_next_page = AsyncMock(return_value=False)

    def test_apply_cap_holds_when_verification_fails(self):
        """Never click Apply more than the cap, even if nothing verifies."""
        self._prime()
        with patch('src.sentinel.agent.asyncio.sleep', AsyncMock()):
            asyncio.run(self.agent._handle_foundit_apply_task())
        self.assertEqual(self.agent._foundit_click_apply.await_count, 3)
        self.assertEqual(self.agent.metrics['applications_submitted'], 0)

    def test_stops_after_confirmed_applications(self):
        self._prime()
        self.agent._foundit_handle_apply_popups = AsyncMock(return_value=True)
        with patch('src.sentinel.agent.asyncio.sleep', AsyncMock()):
            success = asyncio.run(self.agent._handle_foundit_apply_task())
        self.assertTrue(success)
        self.assertEqual(self.agent.metrics['applications_submitted'], 3)
        self.assertEqual(self.agent._foundit_click_apply.await_count, 3)

    def test_skips_applied_and_external_jobs(self):
        self._prime(n_jobs=4)

        async def _state(page):
            # first job already applied, second external, rest clean
            idx = _state.calls = getattr(_state, 'calls', 0) + 1
            if idx == 1:
                return {'applied': True}
            if idx == 2:
                return {'external': True}
            return {'applied': False, 'external': False, 'login_wall': False}

        self.agent._foundit_job_state = AsyncMock(side_effect=_state)
        self.agent._foundit_handle_apply_popups = AsyncMock(return_value=True)
        with patch('src.sentinel.agent.asyncio.sleep', AsyncMock()):
            asyncio.run(self.agent._handle_foundit_apply_task())
        self.assertEqual(self.agent._foundit_click_apply.await_count, 2)
        self.assertEqual(self.agent.metrics['applications_submitted'], 2)

    def test_login_wall_stops_task(self):
        self._prime()
        self.agent._foundit_job_state = AsyncMock(return_value={'login_wall': True})
        with patch('src.sentinel.agent.asyncio.sleep', AsyncMock()):
            asyncio.run(self.agent._handle_foundit_apply_task())
        self.assertEqual(self.agent._foundit_click_apply.await_count, 0)

    def test_duplicate_jobs_are_only_scanned_once(self):
        self._prime()
        dup = JOB(1)
        self.agent._foundit_collect_jobs = AsyncMock(return_value=[dup, dict(dup), JOB(2)])
        self.agent._foundit_handle_apply_popups = AsyncMock(return_value=True)
        with patch('src.sentinel.agent.asyncio.sleep', AsyncMock()):
            asyncio.run(self.agent._handle_foundit_apply_task())
        self.assertEqual(self.agent._foundit_click_apply.await_count, 2)

    def test_api_response_counts_as_success(self):
        """A 200 from the jobApply API is authoritative when the JD button never flips."""
        self._prime(n_jobs=1)
        self.agent._foundit_handle_apply_popups = AsyncMock(return_value=False)
        self.agent._foundit_verify_applied = AsyncMock(return_value=False)

        class _Resp:
            url = 'https://www.foundit.in/job-detail/api/jobApply?utm_source=x'
            status = 200
            request = type('Req', (), {'method': 'POST'})()

        page = self.agent._page
        page.on = lambda event, cb: cb(_Resp()) if event == 'response' else None
        page.remove_listener = lambda *a: None
        with patch('src.sentinel.agent.asyncio.sleep', AsyncMock()):
            asyncio.run(self.agent._handle_foundit_apply_task())
        self.assertEqual(self.agent.metrics['applications_submitted'], 1)

    def test_non_quick_apply_job_is_skipped(self):
        """Only Quick Apply jobs are applied to; 'Apply Now' jobs are skipped."""
        self._prime(n_jobs=2)
        self.agent._foundit_job_state = AsyncMock(return_value={
            'applied': False, 'external': False, 'login_wall': False, 'applyLabel': 'Apply Now',
        })
        with patch('src.sentinel.agent.asyncio.sleep', AsyncMock()):
            asyncio.run(self.agent._handle_foundit_apply_task())
        self.agent._foundit_click_apply.assert_not_awaited()

    def test_quick_apply_job_is_applied(self):
        self._prime(n_jobs=1)
        self.agent._foundit_job_state = AsyncMock(return_value={
            'applied': False, 'external': False, 'login_wall': False, 'applyLabel': 'Quick Apply',
        })
        self.agent._foundit_handle_apply_popups = AsyncMock(return_value=True)
        with patch('src.sentinel.agent.asyncio.sleep', AsyncMock()):
            asyncio.run(self.agent._handle_foundit_apply_task())
        self.agent._foundit_click_apply.assert_awaited_once()
        self.assertEqual(self.agent.metrics['applications_submitted'], 1)

    def test_external_redirect_response_is_not_counted(self):
        """An apply response with redirectUrl means external ATS -> not counted."""
        self._prime(n_jobs=1)
        self.agent._foundit_handle_apply_popups = AsyncMock(return_value=True)

        class _RedirectResp:
            url = 'https://www.foundit.in/job-detail/api/jobApply'
            status = 200
            request = type('Req', (), {'method': 'POST'})()

            async def text(self):
                return '{"data":{"redirectUrl":"https://company.example/apply"}}'

        page = self.agent._page
        page.on = lambda event, cb: cb(_RedirectResp()) if event == 'response' else None
        page.remove_listener = lambda *a: None
        with patch('src.sentinel.agent.asyncio.sleep', AsyncMock()):
            asyncio.run(self.agent._handle_foundit_apply_task())
        self.assertEqual(self.agent.metrics['applications_submitted'], 0)

    def test_null_redirect_url_is_counted(self):
        self._prime(n_jobs=1)
        self.agent._foundit_handle_apply_popups = AsyncMock(return_value=True)

        class _OkResp:
            url = 'https://www.foundit.in/job-detail/api/jobApply'
            status = 200
            request = type('Req', (), {'method': 'POST'})()

            async def text(self):
                return '{"data":{"redirectUrl":null}}'

        page = self.agent._page
        page.on = lambda event, cb: cb(_OkResp()) if event == 'response' else None
        page.remove_listener = lambda *a: None
        with patch('src.sentinel.agent.asyncio.sleep', AsyncMock()):
            asyncio.run(self.agent._handle_foundit_apply_task())
        self.assertEqual(self.agent.metrics['applications_submitted'], 1)

    def test_returns_to_srp_before_paginating(self):
        self._prime(n_jobs=1)
        self.agent._foundit_next_page = AsyncMock(return_value=False)
        page = self.agent._page
        urls = []

        async def _goto(url, **kwargs):
            urls.append(url)
            page.url = url

        page.goto = _goto
        with patch('src.sentinel.agent.asyncio.sleep', AsyncMock()):
            asyncio.run(self.agent._handle_foundit_apply_task())
        self.assertTrue(any('/search/' in u for u in urls), f"expected an SRP return goto, got {urls}")

    def test_platform_detection(self):
        page = MagicMock()
        page.url = 'https://www.foundit.in/job/java-developer-acme-123'
        self.agent._page = page
        self.assertEqual(self.agent._detect_platform(), 'foundit')
        page.url = 'https://apiv2.monsterindia.com/x'
        self.assertEqual(self.agent._detect_platform(), 'foundit')

    def test_job_id_extraction(self):
        self.assertEqual(
            self.agent._foundit_job_id('https://www.foundit.in/job/java-developer-grid-dynamics-bengaluru-bangalore-70150336'),
            '70150336',
        )
        self.assertEqual(self.agent._foundit_job_id('https://www.foundit.in/job/x-12?utm=1'), '12')

    def test_max_steps_uses_default_for_foundit(self):
        self.agent.reset_per_task_state()
        self.agent._task_description = prompts.FOUNDIT_JOB_APPLY_TASK
        self.assertEqual(self.agent._get_max_steps(), SentinelAgent.MAX_STEPS_DEFAULT)


class TestFounditPickOption(unittest.TestCase):
    def setUp(self):
        self.agent = SentinelAgent()

    def test_exact_match(self):
        self.assertEqual(self.agent._foundit_pick_option('Yes', ['No', 'Yes']), 'Yes')

    def test_substring_match(self):
        self.assertEqual(
            self.agent._foundit_pick_option('Yes', ['No', 'Yes, I am authorized to work']),
            'Yes, I am authorized to work',
        )

    def test_yes_no_prefix(self):
        self.assertEqual(
            self.agent._foundit_pick_option('yes', ['Yes - immediate joiner', 'No']),
            'Yes - immediate joiner',
        )

    def test_no_options(self):
        self.assertIsNone(self.agent._foundit_pick_option('Yes', []))


class TestFounditQuestionnairePopup(unittest.TestCase):
    def setUp(self):
        self.agent = SentinelAgent()
        self.agent._page = _FakePage()
        self.agent._current_job_url = 'https://www.foundit.in/job/x-1'

    def test_incomplete_questionnaire_closes_popup(self):
        self.agent._foundit_detect_popup = AsyncMock(return_value={
            'kind': 'questionnaire',
            'questions': [{'index': 0, 'text': 'Notice period?', 'type': 'text', 'options': []}],
        })
        self.agent._foundit_answer_questionnaire = AsyncMock(return_value=0)
        self.agent._foundit_close_popup = AsyncMock()
        self.agent._foundit_click_popup_apply = AsyncMock(return_value={'clicked': True})
        with patch('src.sentinel.agent.asyncio.sleep', AsyncMock()):
            ok = asyncio.run(self.agent._foundit_handle_apply_popups(self.agent._page))
        self.assertFalse(ok)
        self.agent._foundit_close_popup.assert_awaited_once()
        self.agent._foundit_click_popup_apply.assert_not_awaited()

    def test_manage_profile_then_verify(self):
        self.agent._foundit_detect_popup = AsyncMock(side_effect=[
            {'kind': 'manage_profile'},
            {'kind': 'none'},
        ])
        self.agent._foundit_select_single_profile = AsyncMock(return_value=True)
        self.agent._foundit_click_popup_apply = AsyncMock(return_value={'clicked': True})
        self.agent._foundit_verify_applied = AsyncMock(return_value=True)
        with patch('src.sentinel.agent.asyncio.sleep', AsyncMock()):
            ok = asyncio.run(self.agent._foundit_handle_apply_popups(self.agent._page))
        self.assertTrue(ok)
        self.agent._foundit_select_single_profile.assert_awaited_once()

    def test_profile_not_found_skips_job(self):
        self.agent._foundit_detect_popup = AsyncMock(return_value={'kind': 'profile_not_found'})
        self.agent._foundit_close_popup = AsyncMock()
        self.agent._foundit_verify_applied = AsyncMock(return_value=False)
        ok = asyncio.run(self.agent._foundit_handle_apply_popups(self.agent._page))
        self.assertFalse(ok)

    def test_questionnaire_logs_answers(self):
        page = MagicMock()
        page.url = 'https://www.foundit.in/job/x-1'
        self.agent._page = page
        self.agent._fuzzy_match_question = MagicMock(side_effect=[
            ('15 days', 0.9),
            ('Yes', 0.9),
        ])
        self.agent._foundit_fill_question = AsyncMock(return_value=True)
        self.agent._get_llm_client = MagicMock(return_value=None)
        with patch.object(self.agent, 'log_qa_result') as log_mock, \
             patch('src.sentinel.agent.asyncio.sleep', AsyncMock()):
            answered = asyncio.run(self.agent._foundit_answer_questionnaire(page, [
                {'index': 0, 'text': 'What is your notice period?', 'type': 'text', 'options': []},
                {'index': 1, 'text': 'Are you willing to relocate?', 'type': 'radio', 'options': ['Yes', 'No']},
            ]))
        self.assertEqual(answered, 2)
        self.assertEqual(log_mock.call_count, 2)
        self.assertEqual(log_mock.call_args.kwargs['platform'], 'foundit')
        self.assertEqual(log_mock.call_args.kwargs['status'], 'submitted')

    def _otp_detect(self):
        self.agent._foundit_detect_popup = AsyncMock(side_effect=[
            {'kind': 'otp', 'inputs': 7},
            {'kind': 'none'},
            {'kind': 'none'},
        ])
        self.agent._foundit_close_popup = AsyncMock()
        self.agent._foundit_verify_applied = AsyncMock(return_value=False)

    def test_otp_popup_skipped_without_wait(self):
        """Default: OTP wall -> close popup, skip job, never count as applied."""
        self._otp_detect()
        self.agent._foundit_wait_for_otp = AsyncMock(return_value=True)
        with patch.dict(os.environ, {'FOUNDIT_OTP_WAIT_SECONDS': '0'}):
            ok = asyncio.run(self.agent._foundit_handle_apply_popups(self.agent._page))
        self.assertFalse(ok)
        self.agent._foundit_close_popup.assert_awaited_once()
        self.agent._foundit_wait_for_otp.assert_not_awaited()

    def test_otp_popup_waits_then_continues(self):
        """With a wait window, an entered OTP lets the apply continue."""
        self._otp_detect()
        self.agent._foundit_wait_for_otp = AsyncMock(return_value=True)
        self.agent._foundit_verify_applied = AsyncMock(return_value=True)
        with patch.dict(os.environ, {'FOUNDIT_OTP_WAIT_SECONDS': '30'}), \
             patch('src.sentinel.agent.asyncio.sleep', AsyncMock()):
            ok = asyncio.run(self.agent._foundit_handle_apply_popups(self.agent._page))
        self.assertTrue(ok)
        self.agent._foundit_wait_for_otp.assert_awaited_once()
        self.agent._foundit_close_popup.assert_not_awaited()

    def test_otp_popup_wait_timeout_skips(self):
        self._otp_detect()
        self.agent._foundit_wait_for_otp = AsyncMock(return_value=False)
        with patch.dict(os.environ, {'FOUNDIT_OTP_WAIT_SECONDS': '30'}), \
             patch('src.sentinel.agent.asyncio.sleep', AsyncMock()):
            ok = asyncio.run(self.agent._foundit_handle_apply_popups(self.agent._page))
        self.assertFalse(ok)
        self.agent._foundit_close_popup.assert_awaited_once()


class TestFounditDispatch(unittest.TestCase):
    def test_run_dispatches_foundit_handler(self):
        agent = SentinelAgent()
        page = AsyncMock()
        page.url = 'https://www.foundit.in/home/user'
        page.on = MagicMock()
        page.is_closed = MagicMock(return_value=False)
        page.keyboard = AsyncMock()
        page.evaluate = AsyncMock(return_value=True)
        page.context = MagicMock()
        page.context.pages = [page]
        agent._page = page
        handler = AsyncMock(return_value=True)
        with patch.object(agent, '_handle_foundit_apply_task', handler), \
             patch.object(agent, '_check_page_health', AsyncMock(return_value=True)), \
             patch.object(agent, '_check_login_state', AsyncMock(return_value=True)), \
             patch.object(agent, '_dismiss_browser_dialogs', AsyncMock()), \
             patch.object(agent, '_human_mouse_move', AsyncMock()), \
             patch.object(agent, '_human_scroll', AsyncMock()), \
             patch.object(agent._session_manager, 'check_health', AsyncMock(return_value={'healthy': True})), \
             patch.object(agent._rate_limiter, 'wait_if_needed', AsyncMock()), \
             patch('src.sentinel.agent.asyncio.sleep', AsyncMock()):
            asyncio.run(agent.run(task_description=prompts.FOUNDIT_JOB_APPLY_TASK))
        handler.assert_awaited_once()


if __name__ == '__main__':
    unittest.main()
