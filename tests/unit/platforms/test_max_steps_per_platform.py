import os
import sys
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from src.sentinel.agent import SentinelAgent
from src.sentinel import prompts


class TestMaxStepsPerPlatform(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.agent = SentinelAgent()
        self.mock_page = AsyncMock()
        self.mock_page.url = "https://www.instahyre.com/candidate/opportunities/?matching=true"
        self.mock_page.on = MagicMock()
        self.mock_page.is_closed = MagicMock(return_value=False)
        self.mock_page.keyboard = AsyncMock()
        self.mock_page.evaluate = AsyncMock(return_value=True)
        self.mock_page.context = MagicMock()
        self.mock_page.context.pages = [self.mock_page]
        self.agent._page = self.mock_page

    def test_max_steps_constants(self):
        self.assertEqual(SentinelAgent.MAX_STEPS_INSTAHYRE, 50)
        self.assertEqual(SentinelAgent.MAX_STEPS_LINKEDIN, 120)
        self.assertEqual(SentinelAgent.MAX_STEPS_DEFAULT, 120)

    def test_get_max_steps_returns_50_for_all_instahyre_tasks(self):
        cases = [
            ("https://www.instahyre.com/candidate/opportunities/?matching=true", prompts.INSTAHYRE_SEARCH_TASK),
            ("https://www.instahyre.com/candidate/opportunities/?matching=true", prompts.INSTAHYRE_INTERSESSION_TASK),
            ("https://www.instahyre.com/candidate/inbox/", prompts.INSTAHYRE_INBOX_QUESTIONNAIRE_TASK),
            ("https://www.instahyre.com/candidate/opportunities/?matching=true", ""),
            ("about:blank", prompts.INSTAHYRE_SEARCH_TASK),
            ("about:blank", "Instahyre Search"),
        ]
        for url, task_desc in cases:
            with self.subTest(url=url, task_desc=task_desc[:30]):
                self.agent.reset_per_task_state()
                self.mock_page.url = url
                self.agent._page = self.mock_page
                self.agent._task_description = task_desc
                self.assertEqual(self.agent._get_max_steps(), 50)

    def test_get_max_steps_handles_none_or_mock_page_for_instahyre(self):
        self.agent.reset_per_task_state()
        self.agent._page = None
        self.agent._task_description = prompts.INSTAHYRE_INTERSESSION_TASK
        self.assertEqual(self.agent._get_max_steps(), 50)

        self.agent.reset_per_task_state()
        mock_untyped_page = MagicMock()  # .url is a MagicMock, not a str
        self.agent._page = mock_untyped_page
        self.agent._task_description = prompts.INSTAHYRE_SEARCH_TASK
        self.assertEqual(self.agent._get_max_steps(), 50)

        self.agent.reset_per_task_state()
        self.agent._page = None
        self.agent._current_platform = "instahyre"
        self.assertEqual(self.agent._get_max_steps(), 50)

    def test_get_max_steps_returns_120_for_all_other_tasks(self):
        cases = [
            (
                "https://www.linkedin.com/jobs/search-results/?keywords=java",
                prompts.LINKEDIN_JOB_APPLY_TASK,
            ),
            (
                "https://www.naukri.com/mnjuser/recommendedjobs",
                prompts.NAUKRI_JOB_APPLY_TASK,
            ),
            (
                "https://www.naukri.com/mnjuser/profile?id=&altresid",
                prompts.NAUKRI_PROFILE_UPDATE_TASK,
            ),
            (
                "https://www.naukri.com/mnjuser/profile?id=&altresid",
                prompts.NAUKRI_EMPLOYMENT_LWD_15_TASK,
            ),
            (
                "https://www.naukri.com/mnjuser/recommended-earjobs",
                prompts.NAUKRI_EARLY_ACCESS_TASK,
            ),
            (
                "https://www.hirist.tech/jobfeed",
                prompts.HIRIST_JOB_APPLY_TASK,
            ),
            (
                "https://in.indeed.com/?from=gnav-jobsearch--indeedmobile",
                prompts.INDEED_JOB_APPLY_TASK,
            ),
            ("about:blank", ""),
        ]
        for url, task_desc in cases:
            with self.subTest(url=url, task_desc=task_desc[:30]):
                self.agent.reset_per_task_state()
                self.mock_page.url = url
                self.agent._page = self.mock_page
                self.agent._task_description = task_desc
                self.assertEqual(self.agent._get_max_steps(), 120)

    def _run_loop_patches(self):
        return (
            patch.object(self.agent, '_check_page_health', new=AsyncMock(return_value=True)),
            patch.object(self.agent, '_check_login_state', new=AsyncMock(return_value=True)),
            patch.object(self.agent, '_dismiss_browser_dialogs', new=AsyncMock()),
            patch.object(self.agent, '_human_mouse_move', new=AsyncMock()),
            patch.object(self.agent, '_human_scroll', new=AsyncMock()),
            patch.object(self.agent._session_manager, 'check_health', new=AsyncMock(return_value={"healthy": True})),
            patch.object(self.agent._rate_limiter, 'wait_if_needed', new=AsyncMock()),
            patch.object(self.agent._form_validator, 'snapshot', new=AsyncMock(return_value={})),
            patch('asyncio.sleep', new=AsyncMock()),
        )

    async def test_instahyre_search_stops_after_50_steps(self):
        self.mock_page.url = "https://www.instahyre.com/candidate/opportunities/?matching=true"
        fallback = AsyncMock(return_value='INSTAHYRE_MODAL_CLOSED')
        patches = self._run_loop_patches()
        with patch.object(self.agent, '_handle_scripted_fallback', new=fallback), \
             patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7], patches[8]:
            completed = await self.agent.run(task_description=prompts.INSTAHYRE_SEARCH_TASK)

        self.assertFalse(completed)
        self.assertEqual(self.agent.state.step_count, 50)
        self.assertEqual(self.agent.metrics['steps_taken'], 50)
        self.assertEqual(fallback.await_count, 50)

    async def test_instahyre_intersession_stops_after_50_steps(self):
        self.mock_page.url = "https://www.instahyre.com/candidate/opportunities/?matching=true"
        fallback = AsyncMock(return_value='INSTAHYRE_MODAL_CLOSED')
        patches = self._run_loop_patches()
        with patch.object(self.agent, '_handle_scripted_fallback', new=fallback), \
             patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7], patches[8]:
            completed = await self.agent.run(task_description=prompts.INSTAHYRE_INTERSESSION_TASK)

        self.assertFalse(completed)
        self.assertEqual(self.agent.state.step_count, 50)
        self.assertEqual(self.agent.metrics['steps_taken'], 50)
        self.assertEqual(fallback.await_count, 50)

    async def test_naukri_task_runs_for_120_steps(self):
        self.mock_page.url = "https://www.naukri.com/mnjuser/recommendedjobs"
        fallback = AsyncMock(return_value='NAUKRI_NEXT_STEP')
        patches = self._run_loop_patches()
        with patch.object(self.agent, '_handle_scripted_fallback', new=fallback), \
             patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7], patches[8]:
            completed = await self.agent.run(task_description=prompts.NAUKRI_JOB_APPLY_TASK)

        self.assertFalse(completed)
        self.assertEqual(self.agent.state.step_count, 120)
        self.assertEqual(self.agent.metrics['steps_taken'], 120)
        self.assertEqual(fallback.await_count, 120)

    async def test_linkedin_task_runs_for_120_steps(self):
        self.mock_page.url = "https://www.linkedin.com/jobs/search-results/?keywords=java"
        fallback = AsyncMock(return_value='LINKEDIN_NEXT_STEP')
        patches = self._run_loop_patches()
        with patch.object(self.agent, '_handle_scripted_fallback', new=fallback), \
             patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7], patches[8]:
            completed = await self.agent.run(task_description=prompts.LINKEDIN_JOB_APPLY_TASK)

        self.assertFalse(completed)
        self.assertEqual(self.agent.state.step_count, 120)
        self.assertEqual(self.agent.metrics['steps_taken'], 120)
        self.assertEqual(fallback.await_count, 120)

    def test_reset_per_task_state_clears_instahyre_counts_and_task_description(self):
        self.agent._task_description = prompts.INSTAHYRE_SEARCH_TASK
        self.agent._instahyre_apply_count = 4
        self.agent._instahyre_consecutive_views = 2
        self.agent._instahyre_consecutive_skips = 1
        self.agent._current_platform = "instahyre"

        self.agent.reset_per_task_state()

        self.assertEqual(self.agent._task_description, "")
        self.assertEqual(self.agent._instahyre_apply_count, 0)
        self.assertEqual(self.agent._instahyre_consecutive_views, 0)
        self.assertEqual(self.agent._instahyre_consecutive_skips, 0)
        self.assertEqual(self.agent._get_max_steps(), 120)


if __name__ == '__main__':
    unittest.main()
