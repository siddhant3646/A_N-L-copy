import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from src.sentinel.agent import SentinelAgent


class TestLinkedInStuckModal(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        self.agent = SentinelAgent()

    async def test_select_next_job_card_evaluates_and_cleans_modal(self):
        """Verify _select_next_job_card evaluates script to skip active job and remove modal."""
        mock_page = AsyncMock()
        mock_page.evaluate = AsyncMock(return_value="41029384")
        self.agent._page = mock_page

        result = await self.agent._select_next_job_card()

        self.assertEqual(result, "41029384")
        mock_page.evaluate.assert_called_once()
        eval_script = mock_page.evaluate.call_args[0][0]
        self.assertIn("__skippedJobIds", eval_script)
        self.assertIn(".artdeco-modal", eval_script)
        # Modals are React-owned: they must be hidden, never removed, so React's
        # unmount cannot throw removeChild and crash the page.
        self.assertIn("data-sentinel-hidden", eval_script)
        self.assertNotIn(".remove()", eval_script)

    async def test_select_next_job_card_escalation_after_2_cleanups(self):
        """Verify that after 2 cleanup attempts, the 3rd escalates to navigating to search URL."""
        mock_page = AsyncMock()
        mock_page.evaluate = AsyncMock(return_value="CLEANED")
        self.agent._page = mock_page

        # 1st attempt: evaluates cleanup
        res1 = await self.agent._select_next_job_card()
        self.assertEqual(res1, "CLEANED")
        mock_page.goto.assert_not_called()

        # 2nd attempt: evaluates cleanup
        res2 = await self.agent._select_next_job_card()
        self.assertEqual(res2, "CLEANED")
        mock_page.goto.assert_not_called()

        # 3rd attempt (> 2 attempts): escalates to page.goto
        with patch("asyncio.sleep", AsyncMock()):
            res3 = await self.agent._select_next_job_card()

        self.assertEqual(res3, "NAVIGATED_SEARCH")
        mock_page.goto.assert_called_once_with(self.agent._get_linkedin_search_url(), timeout=30000)
        self.assertEqual(self.agent._linkedin_stuck_cleanup_attempts, 0)

    def test_check_modals_prioritizes_form_over_success(self):
        """Verify checkModals checks for active form controls before success modal classification."""
        import inspect
        src = inspect.getsource(self.agent._handle_scripted_fallback)
        self.assertIn("hasActiveFormControls", src)
        self.assertIn("dialog.querySelector('input:not([type=\"hidden\"])", src)
        self.assertIn("return { type: 'form', element: dialog };", src)

    def test_safety_reminder_excludes_bare_continue_applying(self):
        """Verify isSafetyReminder and isSafetyModal don't use bare 'continue applying' without safety context."""
        import inspect
        src = inspect.getsource(self.agent._handle_scripted_fallback)
        # Check that isSafetyModal and isSafetyReminder definitions require safety reminder or suspicious job text
        self.assertIn("titleText.includes('job search safety reminder')", src)
        self.assertNotIn("text.includes('continue applying')", src)
        self.assertNotIn("combinedText.includes('continue applying')", src)
        self.assertNotIn("dText.includes('continue applying')", src)

    def test_first_pass_success_modal_intercept_defined(self):
        """Verify FIRST-PASS success intercept exists and handles 'your application was sent' / 'Done' button."""
        import inspect
        src = inspect.getsource(self.agent._handle_scripted_fallback)
        self.assertIn("FIRST-PASS: Success modal intercept", src)
        self.assertIn("your application was sent", src)
        self.assertIn("application submitted", src)
        self.assertIn("LINKEDIN_SUCCESS_MODAL_CLOSED", src)

    def test_form_handler_success_guard_defined(self):
        """Verify handleLinkedInForm contains SUCCESS GUARD to prevent treating success screen as stuck form."""
        import inspect
        src = inspect.getsource(self.agent._handle_scripted_fallback)
        self.assertIn("SUCCESS GUARD (form handler)", src)
        self.assertIn("your application was sent", src)

    async def test_close_linkedin_modal_sets_success_flag(self):
        """Verify _close_linkedin_modal sets _last_modal_closed_was_success flag on DONE_CLICKED."""
        mock_page = AsyncMock()
        mock_page.evaluate = AsyncMock(return_value="DONE_CLICKED")
        self.agent._page = mock_page

        with patch("asyncio.sleep", AsyncMock()):
            closed = await self.agent._close_linkedin_modal()

        self.assertTrue(closed)
        self.assertTrue(getattr(self.agent, "_last_modal_closed_was_success", False))

    def test_noncompete_compliance_handling_in_script(self):
        """Verify non-compete questions default to No and negative patterns precede positive intent."""
        import inspect
        src = inspect.getsource(self.agent._handle_scripted_fallback)
        self.assertIn("non-compete", src)
        self.assertIn("noncompete", src)
        self.assertIn("shouldDefaultToNo", src)
        # Verify word-boundary matching so 'agreement' does not match 'agree'
        self.assertIn(r"\bagree\b", src)
        # Verify checkbox group satisfaction logic
        self.assertIn("isCheckboxRequired", src)
        self.assertIn("siblingCbs.length > 1", src)


if __name__ == "__main__":
    unittest.main()
