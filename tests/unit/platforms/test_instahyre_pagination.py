import unittest
import os
import sys
import inspect
from pathlib import Path
from unittest.mock import MagicMock, AsyncMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from src.sentinel.agent import SentinelAgent
from src.sentinel import prompts


class TestInstahyrePagination(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.agent = SentinelAgent()
        self.mock_page = AsyncMock()
        self.mock_page.url = "https://www.instahyre.com/candidate/opportunities/?matching=true"
        self.mock_page.is_closed = MagicMock(return_value=False)
        self.mock_page.keyboard = AsyncMock()
        self.mock_page.evaluate = AsyncMock(return_value=True)
        self.mock_page.context = MagicMock()
        self.mock_page.context.pages = [self.mock_page]
        self.agent._page = self.mock_page

    async def test_next_page_clicked_continues_until_no_more_jobs(self):
        """INSTAHYRE_NEXT_PAGE_CLICKED must not end the task; the task only
        completes when a later INSTAHYRE_NO_MORE_JOBS arrives (last page)."""
        with patch.object(self.agent, '_handle_scripted_fallback', new=AsyncMock(side_effect=[
            'INSTAHYRE_NEXT_PAGE_CLICKED',
            'INSTAHYRE_NEXT_PAGE_LOADING',
            'INSTAHYRE_NEXT_PAGE_LOADING',
            'INSTAHYRE_NO_MORE_JOBS',
        ])), patch.object(self.agent, '_check_page_health', new=AsyncMock(return_value=True)), \
           patch.object(self.agent, '_check_login_state', new=AsyncMock(return_value=True)), \
           patch.object(self.agent._session_manager, 'check_health', new=AsyncMock(return_value={"healthy": True})), \
           patch.object(self.agent, '_get_max_steps', return_value=120), \
           patch('asyncio.sleep', new=AsyncMock()):

            await self.agent.run(task_description=prompts.INSTAHYRE_SEARCH_TASK)

            self.assertTrue(self.agent.state.task_complete)
            self.assertTrue(self.agent._last_instahyre_no_more_jobs)
            self.assertEqual(self.agent.state.step_count, 4)
            self.assertEqual(self.agent._instahyre_wait_count, 0)
            self.assertEqual(self.agent._instahyre_consecutive_scrolls, 0)

    async def test_next_page_loading_does_not_trip_wait_cap(self):
        """Repeated INSTAHYRE_NEXT_PAGE_LOADING results keep the task alive
        (the 5-strike INSTAHYRE_WAITING_FOR_RESULTS cap must not fire)."""
        with patch.object(self.agent, '_handle_scripted_fallback', new=AsyncMock(side_effect=[
            'INSTAHYRE_NEXT_PAGE_CLICKED',
            'INSTAHYRE_NEXT_PAGE_LOADING',
            'INSTAHYRE_NEXT_PAGE_LOADING',
            'INSTAHYRE_NEXT_PAGE_LOADING',
            'INSTAHYRE_NEXT_PAGE_LOADING',
            'INSTAHYRE_NEXT_PAGE_LOADING',
            'INSTAHYRE_NEXT_PAGE_LOADING',
            'INSTAHYRE_NO_MORE_JOBS',
        ])), patch.object(self.agent, '_check_page_health', new=AsyncMock(return_value=True)), \
           patch.object(self.agent, '_check_login_state', new=AsyncMock(return_value=True)), \
           patch.object(self.agent._session_manager, 'check_health', new=AsyncMock(return_value={"healthy": True})), \
           patch.object(self.agent, '_get_max_steps', return_value=120), \
           patch('asyncio.sleep', new=AsyncMock()):

            await self.agent.run(task_description=prompts.INSTAHYRE_SEARCH_TASK)

            self.assertTrue(self.agent.state.task_complete)
            self.assertEqual(self.agent.state.step_count, 8)

    def test_js_fallback_contains_instahyre_pagination_handling(self):
        """The injected JS must advance via the live-verified Next control
        (.pagination li[ng-click="nextPage()"]) with a load-pending guard."""
        src = inspect.getsource(self.agent._handle_scripted_fallback)
        self.assertIn('.pagination li[ng-click="nextPage()"]', src)
        self.assertIn("INSTAHYRE_NEXT_PAGE_CLICKED", src)
        self.assertIn("INSTAHYRE_NEXT_PAGE_LOADING", src)
        self.assertIn("INSTAHYRE_NEXT_PAGE_LOADED", src)
        self.assertIn("instahyre_page_advance_ts", src)
        self.assertIn("instahyre_page_advance_from", src)
        self.assertIn("morePagesByCount", src)

    def test_next_page_loaded_is_returned_on_page_change(self):
        """On the invocation that detects a page change, the JS must return
        INSTAHYRE_NEXT_PAGE_LOADED instead of immediately clicking Next again
        (which could skip a page whose cards have not rendered yet)."""
        src = inspect.getsource(self.agent._handle_scripted_fallback)
        change_idx = src.find("showingKey !== pageAdvanceFrom")
        self.assertGreaterEqual(change_idx, 0)
        window = src[change_idx:change_idx + 2000]
        loaded_idx = window.find("INSTAHYRE_NEXT_PAGE_LOADED")
        click_idx = window.find("INSTAHYRE_NEXT_PAGE_CLICKED")
        self.assertGreaterEqual(loaded_idx, 0)
        # The page-change branch returns LOADED before the Next click branch
        self.assertLess(loaded_idx, click_idx if click_idx >= 0 else len(window))


class TestIntersessionNoZeroPassLimit(unittest.TestCase):
    def test_run_py_has_no_consecutive_zero_pass_limit(self):
        """Intersession passes must keep launching until the deadline —
        no 3-zero-pass cutoff that rests away the remaining window."""
        run_src = Path(__file__).resolve().parents[3] / "src" / "sentinel" / "run.py"
        src = run_src.read_text()
        self.assertNotIn("consecutive_zero_passes", src)
        self.assertNotIn("Resting remaining window", src)
        self.assertIn("Continuous mode active", src)


if __name__ == '__main__':
    unittest.main()
