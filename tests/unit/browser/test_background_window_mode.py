"""Unit tests for macOS background centered browser launch and window behavior."""

import asyncio
import os
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))

from src.sentinel import run as run_mod
from src.sentinel.agent import SentinelAgent


class TestBackgroundModeHelpers:
    """Tests for platform/env detection and Chrome CLI builder helpers."""

    def test_is_macos_background_mode_defaults_true_on_darwin_headed(self, monkeypatch):
        monkeypatch.setattr(run_mod.sys, "platform", "darwin")
        monkeypatch.delenv("SENTINEL_FOREGROUND_BROWSER", raising=False)
        assert run_mod._is_macos_background_mode(headless=False) is True

    def test_is_macos_background_mode_false_when_headless_or_opt_out_or_linux(self, monkeypatch):
        monkeypatch.setattr(run_mod.sys, "platform", "darwin")
        monkeypatch.delenv("SENTINEL_FOREGROUND_BROWSER", raising=False)
        assert run_mod._is_macos_background_mode(headless=True) is False

        monkeypatch.setenv("SENTINEL_FOREGROUND_BROWSER", "1")
        assert run_mod._is_macos_background_mode(headless=False) is False

        monkeypatch.delenv("SENTINEL_FOREGROUND_BROWSER", raising=False)
        monkeypatch.setattr(run_mod.sys, "platform", "linux")
        assert run_mod._is_macos_background_mode(headless=False) is False

    def test_resolve_app_bundle(self, tmp_path):
        app_bundle = tmp_path / "Google Chrome.app"
        exec_path = app_bundle / "Contents" / "MacOS" / "Google Chrome"
        exec_path.parent.mkdir(parents=True)
        exec_path.write_text("")

        assert run_mod._resolve_app_bundle(str(exec_path)) == str(app_bundle)
        assert run_mod._resolve_app_bundle("/usr/bin/chromium-browser") is None
        assert run_mod._resolve_app_bundle(None) is None

    def test_build_chrome_args_background_vs_foreground(self):
        bg_args = run_mod._build_chrome_args(
            background_mode=True, port=9333, user_data_dir="/tmp/prof"
        )
        assert "--no-startup-window" in bg_args
        assert "--remote-debugging-port=9333" in bg_args
        assert "--user-data-dir=/tmp/prof" in bg_args
        assert "--window-position=5000,5000" in bg_args
        assert "--start-maximized" not in bg_args
        assert "--window-position=0,0" not in bg_args
        assert "--use-mock-keychain" not in bg_args
        assert "--password-store=basic" not in bg_args

        fg_args = run_mod._build_chrome_args(background_mode=False)
        assert "--start-maximized" in fg_args
        assert "--window-position=0,0" in fg_args
        assert "--no-startup-window" not in fg_args


@pytest.mark.asyncio
class TestBackgroundBrowserLifecycle:
    """Tests for Browser.start(), window positioning, new_page(), and stop()."""

    async def test_browser_start_macos_background_cdp_flow(self, tmp_path, monkeypatch):
        profile_dir = tmp_path / "sentinel_profile"
        monkeypatch.setattr(run_mod, "SENTINEL_PROFILE_DIR", str(profile_dir))
        monkeypatch.setattr(run_mod.sys, "platform", "darwin")
        monkeypatch.delenv("SENTINEL_FOREGROUND_BROWSER", raising=False)

        app_exec = tmp_path / "Google Chrome.app" / "Contents" / "MacOS" / "Google Chrome"
        app_exec.parent.mkdir(parents=True)
        app_exec.write_text("")

        page_cdp = AsyncMock()
        page_cdp.send = AsyncMock(side_effect=[{"windowId": 42}, {}])
        page_cdp.detach = AsyncMock()

        mock_page = AsyncMock()
        mock_page.url = "about:blank"
        mock_page.evaluate = AsyncMock(return_value={"w": 1470, "h": 923})

        mock_context = MagicMock()
        mock_context.pages = [mock_page]
        mock_context.add_init_script = AsyncMock()
        mock_context.new_cdp_session = AsyncMock(return_value=page_cdp)
        mock_context.on = MagicMock()
        mock_page.context = mock_context

        browser_cdp = AsyncMock()
        browser_cdp.send = AsyncMock(return_value={"targetId": "t1"})
        browser_cdp.detach = AsyncMock()

        mock_browser = AsyncMock()
        mock_browser.contexts = [mock_context]
        mock_browser.new_browser_cdp_session = AsyncMock(return_value=browser_cdp)
        mock_browser.close = AsyncMock()

        mock_pw = MagicMock()
        mock_pw.chromium = MagicMock()
        mock_pw.chromium.connect_over_cdp = AsyncMock(return_value=mock_browser)
        mock_pw.chromium.launch_persistent_context = AsyncMock()

        mock_proc = MagicMock()
        mock_proc.returncode = 0
        mock_proc.communicate = AsyncMock(return_value=(b"", b""))

        with patch.object(run_mod, "get_shared_playwright", AsyncMock(return_value=mock_pw)), \
             patch.object(run_mod, "_ensure_tmp_root"), \
             patch.object(run_mod, "ensure_seeded_profile", return_value=str(profile_dir)), \
             patch.object(run_mod, "clean_lock_files"), \
             patch.object(run_mod, "patch_clean_exit"), \
             patch.object(run_mod, "hydrate_context_session", AsyncMock(return_value=0)), \
             patch.object(run_mod, "_find_free_port", return_value=45678), \
             patch.object(run_mod, "_wait_for_cdp_ready", AsyncMock()), \
             patch.object(run_mod.Browser, "_kill_all_sentinel_chrome"), \
             patch.object(run_mod.Browser, "_kill_chrome_holding_dir"), \
             patch.object(run_mod.asyncio, "sleep", AsyncMock()), \
             patch.object(run_mod.asyncio, "create_subprocess_exec", AsyncMock(return_value=mock_proc)) as exec_mock, \
             patch("subprocess.run", return_value=MagicMock(stdout="", returncode=0)):

            b = run_mod.Browser(executable_path=str(app_exec), headless=False)
            await b.start()

            # Launched unactivated via `open -g -n`
            exec_args = exec_mock.call_args[0]
            assert exec_args[:5] == ("open", "-g", "-n", "-a", str(tmp_path / "Google Chrome.app"))
            assert "--no-startup-window" in exec_args
            assert "--remote-debugging-port=45678" in exec_args
            mock_pw.chromium.launch_persistent_context.assert_not_called()

            # Init script stripped window.open popup features
            mock_context.add_init_script.assert_awaited_once()
            assert "window.open" in mock_context.add_init_script.call_args[0][0]

            # Initial window created unfocused offscreen, then re-centered by
            # _position_background_window right after launch
            browser_cdp.send.assert_any_await(
                "Target.createTarget",
                {
                    "url": "about:blank",
                    "newWindow": True,
                    "background": False,
                    "focus": False,
                    "left": run_mod._TUCKED_OFFSCREEN_COORD,
                    "top": run_mod._TUCKED_OFFSCREEN_COORD,
                    "width": run_mod._TUCKED_INIT_WIDTH,
                    "height": run_mod._TUCKED_INIT_HEIGHT,
                },
            )
            assert b.background_mode is True
            assert b._cdp_launched is True

            # _position_background_window centers the window on the mocked 1470x923 screen:
            # w = min(1440, max(1024, 1470)) = 1440, h = min(860, 923 - 45) = 860
            set_bounds_call = page_cdp.send.await_args_list[1]
            assert set_bounds_call[0][0] == "Browser.setWindowBounds"
            bounds = set_bounds_call[0][1]["bounds"]
            assert bounds["left"] == (1470 - 1440) // 2
            assert bounds["top"] == (923 - 860) // 2
            assert bounds["width"] == 1440
            assert bounds["height"] == 860
            assert bounds["windowState"] == "normal"

            # new_page() opens a background-unfocused tab via CDP rather than context.new_page()
            new_tab = AsyncMock()
            browser_cdp.send.reset_mock()

            async def _append_tab(*args, **kwargs):
                mock_context.pages.append(new_tab)
                return {"targetId": "t2"}

            browser_cdp.send.side_effect = _append_tab
            mock_context.new_page = AsyncMock()
            p2 = await b.new_page()
            assert p2 is new_tab
            browser_cdp.send.assert_awaited_once_with(
                "Target.createTarget",
                {"url": "about:blank", "background": False, "focus": False},
            )
            mock_context.new_page.assert_not_called()

            # stop() sends CDP Browser.close before closing browser handle
            browser_cdp.send.reset_mock()
            browser_cdp.send.side_effect = None
            browser_cdp.send.return_value = {}
            await b.stop(fast=False)
            browser_cdp.send.assert_awaited_once_with("Browser.close")
            mock_browser.close.assert_awaited_once()
            assert b.background_mode is False
            assert b._cdp_launched is False

    async def test_browser_start_foreground_override_uses_launch_persistent_context(self, tmp_path, monkeypatch):
        profile_dir = tmp_path / "sentinel_profile"
        monkeypatch.setattr(run_mod, "SENTINEL_PROFILE_DIR", str(profile_dir))
        monkeypatch.setattr(run_mod.sys, "platform", "darwin")
        monkeypatch.setenv("SENTINEL_FOREGROUND_BROWSER", "1")

        mock_context = MagicMock()
        mock_context.pages = []
        mock_context.on = MagicMock()

        mock_pw = MagicMock()
        mock_pw.chromium = MagicMock()
        mock_pw.chromium.launch_persistent_context = AsyncMock(return_value=mock_context)

        with patch.object(run_mod, "get_shared_playwright", AsyncMock(return_value=mock_pw)), \
             patch.object(run_mod, "_ensure_tmp_root"), \
             patch.object(run_mod, "ensure_seeded_profile", return_value=str(profile_dir)), \
             patch.object(run_mod, "clean_lock_files"), \
             patch.object(run_mod, "patch_clean_exit"), \
             patch.object(run_mod, "hydrate_context_session", AsyncMock(return_value=0)), \
             patch.object(run_mod.Browser, "_kill_all_sentinel_chrome"), \
             patch.object(run_mod.asyncio, "sleep", AsyncMock()):

            b = run_mod.Browser(headless=False)
            await b.start()

            mock_pw.chromium.launch_persistent_context.assert_awaited_once()
            assert b.background_mode is False
            assert b._cdp_launched is False

    async def test_browser_stop_cdp_skips_detach_after_browser_close(self, tmp_path):
        """Regression test: stop() must not hang on cdp.detach() after Browser.close."""
        never = asyncio.Event()

        async def _hang(*args, **kwargs):
            await never.wait()

        browser_cdp = AsyncMock()
        browser_cdp.send = AsyncMock(return_value={})
        browser_cdp.detach = AsyncMock(side_effect=_hang)

        mock_browser = AsyncMock()
        mock_browser.new_browser_cdp_session = AsyncMock(return_value=browser_cdp)
        mock_browser.close = AsyncMock()

        b = run_mod.Browser(headless=False)
        b.browser = mock_browser
        b.context = MagicMock()
        b._cdp_launched = True
        b.background_mode = True
        b._cdp_port = 45678
        b._temp_dir = str(tmp_path / "sentinel_profile")

        with patch("subprocess.run", return_value=MagicMock(stdout="", returncode=0)), \
             patch.object(run_mod, "_sweep_chrome_temp"):
            await asyncio.wait_for(b.stop(fast=False), timeout=1.0)

        browser_cdp.send.assert_awaited_once_with("Browser.close")
        browser_cdp.detach.assert_not_awaited()
        mock_browser.close.assert_awaited_once()
        assert b.browser is None
        assert b.context is None
        assert b._cdp_launched is False
        assert b.background_mode is False

    async def test_browser_stop_times_out_stalled_close_rpcs(self, tmp_path, monkeypatch):
        """Regression test: hung CDP/browser.close RPCs must time out rather than freeze."""
        never = asyncio.Event()
        monkeypatch.setattr(run_mod, "_BROWSER_CLOSE_RPC_TIMEOUT", 0.05)

        async def _hang(*args, **kwargs):
            await never.wait()

        browser_cdp = AsyncMock()
        browser_cdp.send = AsyncMock(side_effect=_hang)

        mock_browser = AsyncMock()
        mock_browser.new_browser_cdp_session = AsyncMock(return_value=browser_cdp)
        mock_browser.close = AsyncMock(side_effect=_hang)

        b = run_mod.Browser(headless=False)
        b.browser = mock_browser
        b.context = MagicMock()
        b._cdp_launched = True
        b.background_mode = True
        b._temp_dir = str(tmp_path / "sentinel_profile")

        with patch("subprocess.run", return_value=MagicMock(stdout="", returncode=0)), \
             patch.object(run_mod, "_sweep_chrome_temp"):
            await asyncio.wait_for(b.stop(fast=False), timeout=1.0)

        assert b.browser is None
        assert b.context is None
        assert b._cdp_launched is False
        assert b.background_mode is False

    async def test_reset_shared_playwright_recovers_from_hung_stop(self, monkeypatch):
        """Regression test: hung Playwright stop() must time out and kill stuck driver."""
        never = asyncio.Event()
        monkeypatch.setattr(run_mod, "_PLAYWRIGHT_STOP_TIMEOUT", 0.05)

        async def _hang(*args, **kwargs):
            await never.wait()

        stuck_proc = MagicMock()
        stuck_proc.returncode = None
        stuck_proc.kill = MagicMock()

        stuck_pw = MagicMock()
        stuck_pw.stop = AsyncMock(side_effect=_hang)
        stuck_pw._impl_obj = MagicMock()
        stuck_pw._impl_obj._connection._transport._proc = stuck_proc

        fresh_pw = MagicMock()
        fresh_starter = MagicMock()
        fresh_starter.start = AsyncMock(return_value=fresh_pw)

        monkeypatch.setattr(run_mod, "_shared_playwright", stuck_pw)
        with patch.object(run_mod, "async_playwright", return_value=fresh_starter):
            result = await asyncio.wait_for(run_mod.reset_shared_playwright(), timeout=1.0)

        assert result is fresh_pw
        assert run_mod._shared_playwright is fresh_pw
        stuck_proc.kill.assert_called_once()
        monkeypatch.setattr(run_mod, "_shared_playwright", None)


class TestAgentBringToFrontGuard:
    """Verify agent skips bring_to_front() when browser runs in background mode."""

    def test_indeed_skips_bring_to_front_in_background_mode(self):
        agent = SentinelAgent()
        mock_browser = MagicMock()
        mock_browser.background_mode = True
        agent.browser = mock_browser

        mock_ctx = MagicMock()
        mock_page = MagicMock()
        mock_page.url = "https://smartapply.indeed.com/beta/indeedapply/form/contact-info"
        mock_page.context = mock_ctx
        mock_page.frames = [mock_page]
        mock_page.main_frame = mock_page
        mock_page.bring_to_front = AsyncMock()
        mock_page.evaluate = AsyncMock(return_value={})
        mock_page.is_closed = MagicMock(return_value=False)
        mock_ctx.pages = [mock_page]
        agent._page = mock_page

        with patch.object(agent, "_indeed_click_apply_control", AsyncMock(return_value=True)), \
             patch.object(agent, "_indeed_dismiss_smartapply_cookies", AsyncMock()), \
             patch.object(agent, "_indeed_apply_stealth", AsyncMock()), \
             patch.object(agent, "_indeed_is_submitted", AsyncMock(return_value=True)), \
             patch("src.sentinel.agent.asyncio.sleep", AsyncMock()):
            result = asyncio.run(agent._indeed_run_apply_flow(mock_page))

        assert result is True
        mock_page.bring_to_front.assert_not_called()
