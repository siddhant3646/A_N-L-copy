"""Regression tests for the LinkedIn safety-reminder modal CTA and the
Easy Apply daily-limit (fuse) dialog detection.

Bug 1: the "Job search safety reminder" dialog renders "Continue applying" as
a LINK (<a> / role="link"), but every matcher used to scan only buttons — so
the CTA was never found and the fallback clicked Dismiss, killing the flow.

Bug 2: the fuse dialog wording "You've reached the Easy Apply application
limit for today" didn't match the old phrase list ('easy apply limit',
'you reached today'), so quota exhaustion was never detected and the task
never paused for 3 hours.

These tests statically assert the embedded JS / Python sources contain the
hardened matchers, so future refactors can't silently drop them.
"""
import inspect
import unittest

from src.sentinel.agent import SentinelAgent


class TestLinkedInSafetyModalCTA(unittest.TestCase):

    def setUp(self):
        self.agent = SentinelAgent()
        self.src = inspect.getsource(self.agent._handle_scripted_fallback)

    def test_safety_cta_selector_covers_links(self):
        """The safety CTA is a link — the shared scan selector must cover
        anchors and role attributes, not just buttons."""
        self.assertIn("SAFETY_CTA_SELECTOR", self.src)
        self.assertIn("'button, a, span[role=\"button\"], [role=\"button\"], [role=\"link\"]'", self.src)

    def test_shared_safety_cta_finder_defined(self):
        """A shared CTA finder exists and is used by every safety path."""
        self.assertIn("const findSafetyContinueCta", self.src)
        # handleLinkedInForm guard + INTERCEPT 2 + checkModals safety handler
        self.assertGreaterEqual(self.src.count("findSafetyContinueCta("), 3)

    def test_destructive_control_guard(self):
        """The fallback must never pick a dismiss/close control (clicking it
        kills the application and loops back into the safety dialog)."""
        self.assertIn("const isDestructiveControl", self.src)
        for word in ["'dismiss'", "'close'", "'not now'", "'got it'", "'discard'"]:
            self.assertIn(word, self.src)

    def test_safety_paths_click_via_shared_clicker(self):
        """All safety paths use the shared click routine instead of ad-hoc
        dispatch chains."""
        self.assertIn("const clickSafetyContinueCta", self.src)
        self.assertGreaterEqual(self.src.count("clickSafetyContinueCta("), 2)

    def test_first_pass_intercept_matches_aria_label(self):
        """FIRST-PASS safety intercept must match on innerText OR aria-label."""
        self.assertIn("(btn.innerText || '') + ' ' + (btn.getAttribute('aria-label') || '')", self.src)
        self.assertIn("continue to apply", self.src)


class TestEasyApplyLimitDetection(unittest.TestCase):

    def setUp(self):
        self.agent = SentinelAgent()
        self.src = inspect.getsource(self.agent._handle_scripted_fallback)

    def test_js_limit_helper_defined(self):
        """The shared JS helper exists and strips apostrophes so real wording
        like "you've reached today's Easy Apply limit" matches."""
        self.assertIn("const looksLikeEasyApplyLimit", self.src)
        self.assertIn("replace(/[\u2019'`]/g, '')", self.src)

    def test_js_limit_helper_phrases(self):
        """All known 2026 fuse-dialog wording variants are covered."""
        for phrase in [
            "'easy apply limit'",
            "'easy apply application limit'",
            "'application limit'",
            "'daily submissions'",
            "'reached today'",
            "'come back tomorrow'",
            "'continue applying tomorrow'",
            "'apply tomorrow'",
        ]:
            self.assertIn(phrase, self.src)

    def test_js_helper_used_in_all_detection_layers(self):
        """checkModals classification, INTERCEPT 2 scan and INTERCEPT 1 all
        use the shared helper (no per-site phrase lists to drift apart)."""
        self.assertGreaterEqual(self.src.count("looksLikeEasyApplyLimit("), 3)

    def test_alertdialog_role_scanned(self):
        """The fuse dialog can use role="alertdialog" — dialog scans must
        include it."""
        self.assertIn('[role="alertdialog"]', self.src)

    def test_sdui_root_attribute_checked_with_matches(self):
        """Root-level data-sdui-screen attrs are checked via matches() because
        querySelector only searches descendants."""
        self.assertIn('dialog.matches && dialog.matches(\'[data-testid="dialog-content"]', self.src)
        self.assertIn('[data-sdui-screen*="EasyApplyFuse"]', self.src)

    def test_python_quota_check_scoped_to_dialogs(self):
        """The Python-side autopilot quota check must NOT scan document.body
        (a job description saying "apply by tomorrow" caused false 3-hour
        pauses); it scans visible dialogs only."""
        run_src = inspect.getsource(self.agent.run)
        # Locate the rate_limited evaluate block
        idx = run_src.find("rate_limited = await self._page.evaluate")
        self.assertNotEqual(idx, -1, "rate_limited evaluate block missing")
        block = run_src[idx:idx + 3500]
        self.assertIn("isLimitText", block)
        self.assertIn("isLimitText(", block)
        self.assertNotIn("document.body.innerText", block)
        # Dialog scoping present
        for sel in ["'[role=\"dialog\"]'", "'[role=\"alertdialog\"]'", "'.artdeco-modal'"]:
            self.assertIn(sel, block)

    def test_silent_quota_guard_exists(self):
        """Consecutive 'No Easy Apply' skips escalate to a fuse-text probe and
        a 3-hour pause — the fuse dialog is otherwise invisible when the bot
        skips past quota-dead jobs."""
        run_src = inspect.getsource(self.agent.run)
        self.assertIn("_linkedin_no_easy_apply_streak", run_src)
        idx = run_src.find("self._linkedin_no_easy_apply_streak >= 12")
        self.assertNotEqual(idx, -1, "silent-quota escalation threshold missing")
        block = run_src[idx:idx + 2500]
        self.assertIn("fuse_probe", block)
        self.assertIn("linkedin_rate_limit_until", block)


if __name__ == "__main__":
    unittest.main()
