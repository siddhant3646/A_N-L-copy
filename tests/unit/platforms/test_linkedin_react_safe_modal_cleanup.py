"""Regression tests: LinkedIn modal cleanup must HIDE React-owned nodes, not remove them.

Removing a node that React owns (``.artdeco-modal``, ``.artdeco-modal-overlay``,
``[role=dialog]`` …) makes React's later unmount throw::

    NotFoundError: Failed to execute 'removeChild' on 'Node':
    The node to be removed is not a child of this node.

That error crashed the SPA into LinkedIn's full-page "Something went wrong"
screen. Observed live on 2026-12-03 immediately after every Easy Apply submit;
after the second submit it left an error page carrying no job list, so the loop
stalled on ``No jobs found (Legacy)`` until the step cap.

Fix: click the real close/done button, let React unmount, and merely *hide*
(``display:none`` + ``aria-hidden`` + ``data-sentinel-hidden``) whatever React
leaves behind. A hidden node is still a real child, so React's removeChild never
throws.
"""

import inspect
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from src.sentinel.agent import SentinelAgent


class TestLinkedInReactSafeModalCleanup(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        self.agent = SentinelAgent()

    def _src(self, name):
        return inspect.getsource(getattr(self.agent, name))

    # ── source guards: no React-owned node is ever removed ────────────────

    def test_close_modal_hides_instead_of_removing(self):
        src = self._src("_close_linkedin_modal")
        self.assertIn("data-sentinel-hidden", src)
        self.assertNotIn(".remove()", src)

    def test_post_submit_cleanup_hides_instead_of_removing(self):
        src = self._src("_cleanup_linkedin_post_submit_dialog")
        self.assertIn("data-sentinel-hidden", src)
        self.assertNotIn(".remove()", src)

    def test_select_next_job_card_hides_instead_of_removing(self):
        src = self._src("_select_next_job_card")
        self.assertIn("data-sentinel-hidden", src)
        self.assertNotIn(".remove()", src)

    def test_injected_scripted_fallback_hides_instead_of_removing(self):
        # The big injected JS literal contains the success-close and
        # stuck-modal auto-skip cleanup paths.
        src = self._src("_handle_scripted_fallback")
        self.assertIn("data-sentinel-hidden", src)
        self.assertNotIn(".remove()", src)

    def test_no_linkedin_overlay_sweep_removes_nodes(self):
        src = inspect.getsource(SentinelAgent)
        # The two historical overlay-sweep spellings must be gone.
        self.assertNotIn(".artdeco-modal-overlay').forEach(o => o.remove())", src)
        self.assertNotIn(
            ".artdeco-modal-overlay').forEach(o => { try { o.remove(); } catch (e) {} })",
            src,
        )

    # ── functional guard: every script _close_linkedin_modal sends hides ──

    async def test_close_modal_never_sends_a_removal_script(self):
        async def _evaluate(script, *args, **kwargs):
            if "window[globalName]" in script:  # _drain_js_qa_log
                return []
            return "NO_DONE"

        page = MagicMock()
        page.evaluate = AsyncMock(side_effect=_evaluate)
        page.url = "https://www.linkedin.com/jobs/view/4498116310/"
        self.agent._page = page

        with patch("asyncio.sleep", new=AsyncMock()):
            closed = await self.agent._close_linkedin_modal()

        self.assertTrue(closed)
        scripts = [c.args[0] for c in page.evaluate.call_args_list]
        for script in scripts:
            self.assertNotIn(".remove()", script)
        self.assertTrue(
            any("data-sentinel-hidden" in s for s in scripts),
            "force-cleanup path should hide, not remove",
        )


if __name__ == "__main__":
    unittest.main()
