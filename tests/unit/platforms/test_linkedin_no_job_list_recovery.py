"""Regression tests for LinkedIn "no job list" recovery.

After a real submit the loop can land on a standalone ``/jobs/view/<id>/`` page
— sometimes LinkedIn's full-page "Something went wrong" error — which has no
job sidebar. The injected JS then reports ``No jobs found (Legacy)`` forever and
the pagination fallback has nothing to click, so the loop spun to the step cap.
The loop must detect the missing list and re-navigate to the LinkedIn search URL.
"""

import asyncio  # noqa: F401  (patched in tests, kept for parity with siblings)
import inspect
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from src.sentinel.agent import SentinelAgent

_SEARCH_RESULTS = "https://www.linkedin.com/jobs/search-results/?keywords=java&f_AL=true"
_STANDALONE_VIEW = "https://www.linkedin.com/jobs/view/4498116310/?refId=abc"


class TestLinkedInNoJobListRecovery(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        self.agent = SentinelAgent()

    # ── result classification ─────────────────────────────────────────────

    def test_legacy_no_jobs_is_flagged(self):
        self.assertTrue(self.agent._linkedin_no_job_list_result(
            "LINKEDIN_SCROLLED: No jobs found (Legacy)"))

    def test_non_legacy_no_jobs_is_not_flagged(self):
        """A search page that scrolled to its end still has a sidebar."""
        self.assertFalse(self.agent._linkedin_no_job_list_result(
            "LINKEDIN_SCROLLED: No jobs found"))

    def test_other_or_empty_results_are_not_flagged(self):
        for r in ("LINKEDIN_JOB_SELECTED", "LINKEDIN_EASY_APPLY_CLICKED",
                  "LINKEDIN_SCROLLED: All candidates skipped", "", None):
            self.assertFalse(self.agent._linkedin_no_job_list_result(r))

    # ── url classification ────────────────────────────────────────────────

    def test_search_results_url_has_job_list(self):
        self.assertTrue(self.agent._linkedin_url_is_job_list_page(_SEARCH_RESULTS))

    def test_search_url_with_selected_job_has_job_list(self):
        self.assertTrue(self.agent._linkedin_url_is_job_list_page(
            "https://www.linkedin.com/jobs/search/?currentJobId=123&keywords=java"))

    def test_collections_url_has_job_list(self):
        self.assertTrue(self.agent._linkedin_url_is_job_list_page(
            "https://www.linkedin.com/jobs/collections/recommended/"))

    def test_standalone_view_url_has_no_job_list(self):
        self.assertFalse(self.agent._linkedin_url_is_job_list_page(_STANDALONE_VIEW))

    def test_non_linkedin_and_empty_urls_have_no_job_list(self):
        self.assertFalse(self.agent._linkedin_url_is_job_list_page("https://www.naukri.com/"))
        self.assertFalse(self.agent._linkedin_url_is_job_list_page(""))

    # ── recovery navigation ───────────────────────────────────────────────

    async def test_recovery_navigates_from_standalone_view_page(self):
        page = MagicMock()
        page.url = _STANDALONE_VIEW
        page.goto = AsyncMock()
        self.agent._page = page
        with patch("asyncio.sleep", new=AsyncMock()):
            recovered = await self.agent._recover_linkedin_no_job_list()
        self.assertTrue(recovered)
        page.goto.assert_awaited_once()
        self.assertIn("linkedin.com/jobs", page.goto.await_args.args[0])
        self.assertEqual(self.agent._linkedin_no_job_list_recoveries, 1)
        self.assertEqual(self.agent._linkedin_no_jobs_scroll_count, 0)

    async def test_recovery_skips_when_already_on_search_results(self):
        """Never reload a genuine search page — pagination handles its end."""
        page = MagicMock()
        page.url = _SEARCH_RESULTS
        page.goto = AsyncMock()
        self.agent._page = page
        recovered = await self.agent._recover_linkedin_no_job_list()
        self.assertFalse(recovered)
        page.goto.assert_not_awaited()

    async def test_recovery_noop_without_page(self):
        self.agent._page = None
        self.assertFalse(await self.agent._recover_linkedin_no_job_list())

    async def test_recovery_uses_task_search_url(self):
        url = "https://www.linkedin.com/jobs/search/?keywords=custom&f_AL=true"
        self.agent._task_description = f"Apply to jobs. Navigate to {url} immediately."
        page = MagicMock()
        page.url = _STANDALONE_VIEW
        page.goto = AsyncMock()
        self.agent._page = page
        with patch("asyncio.sleep", new=AsyncMock()):
            await self.agent._recover_linkedin_no_job_list()
        self.assertEqual(page.goto.await_args.args[0], url)

    async def test_recovery_failure_is_reported(self):
        page = MagicMock()
        page.url = _STANDALONE_VIEW
        page.goto = AsyncMock(side_effect=RuntimeError("net::ERR_ABORTED"))
        self.agent._page = page
        self.assertFalse(await self.agent._recover_linkedin_no_job_list())
        self.assertEqual(self.agent._linkedin_no_job_list_recoveries, 0)

    def test_reset_per_task_state_clears_recovery_counters(self):
        self.agent._linkedin_no_job_list_streak = 5
        self.agent._linkedin_no_job_list_recoveries = 2
        self.agent.reset_per_task_state()
        self.assertEqual(self.agent._linkedin_no_job_list_streak, 0)
        self.assertEqual(self.agent._linkedin_no_job_list_recoveries, 0)

    # ── budget restores on genuine progress ────────────────────────────────

    def test_genuine_submit_restores_recovery_budget(self):
        """A real submit is progress, so an earlier error page must not spend the
        recovery budget for the rest of the task."""
        page = MagicMock()
        page.url = _STANDALONE_VIEW
        self.agent._page = page
        self.agent._linkedin_no_job_list_streak = 2
        self.agent._linkedin_no_job_list_recoveries = 3  # budget exhausted
        self.assertTrue(self.agent._count_linkedin_success(source="t"))
        self.assertEqual(self.agent._linkedin_no_job_list_streak, 0)
        self.assertEqual(self.agent._linkedin_no_job_list_recoveries, 0)

    def test_ignored_duplicate_does_not_restore_recovery_budget(self):
        """A stale re-detected success is not progress; don't refill the budget."""
        page = MagicMock()
        page.url = _STANDALONE_VIEW
        self.agent._page = page
        self.agent._count_linkedin_success(source="first")
        self.agent._linkedin_no_job_list_streak = 2
        self.agent._linkedin_no_job_list_recoveries = 2
        self.assertFalse(self.agent._count_linkedin_success(source="stale"))
        self.assertEqual(self.agent._linkedin_no_job_list_streak, 2)
        self.assertEqual(self.agent._linkedin_no_job_list_recoveries, 2)

    # ── loop wiring ───────────────────────────────────────────────────────

    def test_run_loop_calls_recovery_and_honours_the_cap(self):
        src = inspect.getsource(self.agent.run)
        self.assertIn("_recover_linkedin_no_job_list", src)
        self.assertIn("LINKEDIN_NO_JOB_LIST_RECOVERY_LIMIT", src)
        self.assertIn("_linkedin_no_job_list_result", src)


if __name__ == "__main__":
    unittest.main()
