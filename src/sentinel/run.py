import asyncio
import atexit
import json
import random
import socket
import sys
import time
import datetime
import os
import shutil
import tempfile
import urllib.request
from pathlib import Path

# Add workspace root to Python path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from playwright.async_api import async_playwright
from src.core.config import CHROME_USER_DATA, CHROME_EXECUTABLE_PATH

_browser_counter = 0
_shared_playwright = None

# Capture the REAL system temp dir BEFORE we override TMPDIR below.
# Chrome's own temp files (.com.google.Chrome.*, chrome_chrome_url_fetcher_*)
# land here regardless of TMPDIR (it uses confstr/NSTemporaryDirectory on macOS),
# so we need the original path to sweep them.
_SYSTEM_TEMP = tempfile.gettempdir()

# Persistent profile location — reused across all tasks and cycles
SENTINEL_PROFILE_DIR = os.getenv(
    "SENTINEL_PROFILE_DIR",
    os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "profiles", "sentinel_profile")),
)

# Shared temp management — ONE wrapper dir per process run for OS temporary files.
_shared_tmp_root = None      # e.g. /var/folders/.../T/sentinel_<rand>
_shared_profile_dir = None   # kept for backward compatibility


def clean_lock_files(base_dir):
    """Remove stale Chrome lock files and broken symlinks."""
    import glob
    for sub in ["", "Default"]:
        target = os.path.join(base_dir, sub)
        for pattern in ["Singleton*", "lock", ".parentlock"]:
            for stale_file in glob.glob(os.path.join(target, pattern)):
                try:
                    if os.path.islink(stale_file) or os.path.exists(stale_file):
                        os.unlink(stale_file)
                except Exception:
                    pass


def copy_session_artifacts(src_dir, dst_dir):
    """Mirror essential session artifacts from source profile into persistent seeded profile."""
    import shutil
    import os

    src_default = os.path.join(src_dir, "Default") if os.path.exists(os.path.join(src_dir, "Default")) else src_dir
    dst_default = os.path.join(dst_dir, "Default")
    os.makedirs(dst_default, exist_ok=True)

    # 1. Local State at root
    src_local_state = os.path.join(src_dir, "Local State")
    if os.path.exists(src_local_state):
        try:
            shutil.copy2(src_local_state, os.path.join(dst_dir, "Local State"))
            print("  📁 Copied: Local State")
        except Exception as e:
            print(f"  ⚠️ Error copying Local State: {e}")

    # 2. Key session files in Default
    session_files = [
        "Cookies",
        "Cookies-journal",
        "Login Data",
        "Login Data-journal",
        "Network Persistent State",
        "Preferences",
        "Web Data",
        "Web Data-journal",
        "Device Bound Sessions",
        "Device Bound Sessions-journal",
    ]
    for name in session_files:
        sf = os.path.join(src_default, name)
        if os.path.exists(sf):
            try:
                shutil.copy2(sf, os.path.join(dst_default, name))
            except Exception as e:
                print(f"  ⚠️ Error copying {name}: {e}")

    # 3. Network folder (if present)
    src_network = os.path.join(src_default, "Network")
    if os.path.isdir(src_network):
        dst_network = os.path.join(dst_default, "Network")
        os.makedirs(dst_network, exist_ok=True)
        for item in os.listdir(src_network):
            s_item = os.path.join(src_network, item)
            if os.path.isfile(s_item):
                try:
                    shutil.copy2(s_item, os.path.join(dst_network, item))
                except Exception:
                    pass

    # 4. Storage folders: Local Storage, Session Storage, IndexedDB
    def ignore_cache(path, names):
        ignored = ['Cache', 'Code Cache', 'GPUCache', 'VideoDecodeStats', 'Crashpad', '.DS_Store', 'Singleton', 'lock', '.parentlock']
        return [n for n in names if any(p in n for p in ignored)]

    for folder in ("Local Storage", "Session Storage", "IndexedDB"):
        sf = os.path.join(src_default, folder)
        if os.path.isdir(sf):
            df = os.path.join(dst_default, folder)
            try:
                shutil.copytree(sf, df, dirs_exist_ok=True, ignore=ignore_cache)
            except Exception as e:
                print(f"  ⚠️ Error copying {folder}: {e}")


def patch_clean_exit(profile_dir):
    """Patch Preferences and Local State to suppress crash restore bubbles."""
    import json
    import os

    dst_default = os.path.join(profile_dir, "Default")
    prefs_file = os.path.join(dst_default, "Preferences")
    if os.path.exists(prefs_file):
        try:
            with open(prefs_file, 'r', encoding='utf-8') as pf:
                prefs_data = json.load(pf)
            if 'profile' not in prefs_data:
                prefs_data['profile'] = {}
            prefs_data['profile']['exit_type'] = 'Normal'
            prefs_data['profile']['exited_cleanly'] = True
            if 'session' in prefs_data:
                prefs_data['session']['restore_on_startup'] = 4
            with open(prefs_file, 'w', encoding='utf-8') as pf:
                json.dump(prefs_data, pf)
        except Exception:
            pass

    local_state_file = os.path.join(profile_dir, "Local State")
    if os.path.exists(local_state_file):
        try:
            with open(local_state_file, 'r', encoding='utf-8') as lsf:
                ls_data = json.load(lsf)
            if 'user_experience_metrics' in ls_data and 'stability' in ls_data['user_experience_metrics']:
                ls_data['user_experience_metrics']['stability']['exited_cleanly'] = True
            with open(local_state_file, 'w', encoding='utf-8') as lsf:
                json.dump(ls_data, lsf)
        except Exception:
            pass


def ensure_seeded_profile(target_dir=SENTINEL_PROFILE_DIR, source_dir=None, force=False):
    """Ensure persistent target_dir has a seeded Chrome profile.

    If target_dir already exists and has cookies (and force is False), reuses it.
    Otherwise, seeds it from source_dir (or auto-detected source).
    """
    cookies_path = os.path.join(target_dir, "Default", "Cookies")
    has_cookies = os.path.exists(cookies_path) and os.path.getsize(cookies_path) > 0

    if has_cookies and not force:
        print(f"📂 Reusing persistent seeded profile at: {target_dir}")
        return target_dir

    # Determine seed source
    candidates = [
        source_dir,
        os.getenv("CHROME_SEED_PROFILE"),
        CHROME_USER_DATA,
        os.path.expanduser("~/.naukrichampion/chrome_seed_profile"),
    ]
    src = None
    for cand in candidates:
        if cand and os.path.exists(cand):
            src = cand
            break

    if not src:
        if has_cookies:
            print(f"⚠️ Seed source not found; reusing existing profile at: {target_dir}")
            return target_dir
        print(f"⚠️ No seed profile found; launching with unseeded profile at: {target_dir}")
        os.makedirs(target_dir, exist_ok=True)
        return target_dir

    print(f"🔄 Seeding profile to {target_dir} from: {src}")
    os.makedirs(target_dir, exist_ok=True)
    copy_session_artifacts(src, target_dir)
    print("✅ Profile seeded successfully")
    return target_dir


def extract_chrome_cookies(chrome_user_data=CHROME_USER_DATA):
    """Extract and decrypt session cookies from Chrome profile using macOS Keychain key."""
    import subprocess
    import hashlib
    import sqlite3

    db_path = os.path.join(chrome_user_data, "Default", "Cookies")
    if not os.path.exists(db_path):
        return []

    try:
        res = subprocess.run(
            ['security', 'find-generic-password', '-w', '-s', 'Chrome Safe Storage', '-a', 'Chrome'],
            capture_output=True, text=True, timeout=3
        )
        if res.returncode != 0 or not res.stdout.strip():
            return []
        pw = res.stdout.strip().encode('utf-8')
        key = hashlib.pbkdf2_hmac('sha1', pw, b'saltysalt', 1003, dklen=16)
    except Exception:
        return []

    cookies = []
    same_site_map = {-1: 'None', 0: 'Lax', 1: 'Lax', 2: 'Strict'}
    target_domains = ['hirist', 'instahyre', 'naukri', 'linkedin', 'google', 'foundit', 'monsterindia']

    try:
        conn = sqlite3.connect(f'file:{db_path}?mode=ro', uri=True)
        c = conn.cursor()
        c.execute('SELECT name, value, encrypted_value, host_key, path, is_secure, is_httponly, samesite FROM cookies')
        rows = c.fetchall()
        conn.close()
    except Exception:
        return []

    for name, value, enc, host, path, secure, httponly, samesite in rows:
        if not host or not any(k in host for k in target_domains):
            continue
        val = value
        if not val and enc and len(enc) > 3:
            if enc[:3] == b'v10':
                try:
                    p = subprocess.Popen(
                        ['openssl', 'enc', '-d', '-aes-128-cbc', '-K', key.hex(), '-iv', '20202020202020202020202020202020'],
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
                    )
                    dec, _ = p.communicate(enc[3:], timeout=1)
                    if dec:
                        if len(dec) > 32 and (dec[32:].startswith(b'ey') or b'=' in dec[32:] or b'"' in dec[32:] or b'-' in dec[32:] or len(dec[32:]) > 10):
                            val = dec[32:].decode('utf-8', errors='ignore').rstrip('\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f\x10')
                        else:
                            val = dec.decode('utf-8', errors='ignore').rstrip('\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f\x10')
                except Exception:
                    pass
        if val and host:
            is_sec = bool(secure)
            ss = same_site_map.get(samesite, 'Lax')
            if ss == 'None' and not is_sec:
                ss = 'Lax'
            cookie = {
                'name': name,
                'value': val,
                'domain': host,
                'path': path or '/',
                'secure': is_sec,
                'httpOnly': bool(httponly),
                'sameSite': ss
            }
            cookies.append(cookie)
    return cookies


async def hydrate_context_session(context):
    """Hydrate browser context with decrypted cookies from the real Chrome profile or storage_state."""
    import json

    cookies = extract_chrome_cookies(CHROME_USER_DATA)
    if not cookies:
        state_path = os.path.expanduser('~/.naukrichampion/storage_state.json')
        if os.path.exists(state_path):
            try:
                with open(state_path, 'r', encoding='utf-8') as f:
                    state_data = json.load(f)
                for c in state_data.get('cookies', []):
                    if any(k in c.get('domain', '') for k in ['hirist', 'instahyre', 'naukri', 'linkedin', 'foundit', 'monsterindia']):
                        cookies.append({
                            'name': c['name'],
                            'value': c['value'],
                            'domain': c['domain'],
                            'path': c.get('path', '/'),
                            'secure': c.get('secure', False),
                            'httpOnly': c.get('httpOnly', False),
                            'sameSite': c.get('sameSite', 'Lax') if c.get('sameSite') in ['Strict', 'Lax', 'None'] else 'Lax'
                        })
            except Exception:
                pass

    if not cookies:
        return 0

    added = 0
    for c in cookies:
        try:
            await context.add_cookies([c])
            added += 1
        except Exception:
            pass
    if added:
        print(f"🍪 Hydrated session with {added} active cookies for Hirist, Instahyre, Naukri, LinkedIn & Foundit")
    return added


def _sweep_chrome_temp():
    """Remove stale Chrome temp artifacts from the system temp dir.

    Cleans up three categories of leaked files that Chrome leaves behind when
    force-killed (which our stop() does via SIGTERM/SIGKILL):
      - sentinel_*                         our wrapper dirs (from past runs)
      - com.google.Chrome.chrome_chrome_url_fetcher_*   download temp (AI model etc)
      - .com.google.Chrome.*               per-session temp files (~458 MB each)

    Called at startup and after every Browser.stop() to keep temp bounded.
    """
    import glob
    patterns = [
        "sentinel_*",
        "com.google.Chrome.chrome_chrome_url_fetcher_*",
        ".com.google.Chrome.*",
    ]
    swept = 0
    current_pid_marker = f"sentinel_profile_{os.getpid()}"
    active_paths = set()
    for root in (_shared_tmp_root, _shared_profile_dir, SENTINEL_PROFILE_DIR):
        if root:
            active_paths.add(root)
            active_paths.add(os.path.abspath(root))
            active_paths.add(os.path.realpath(root))

    for pattern in patterns:
        for path in glob.glob(os.path.join(_SYSTEM_TEMP, pattern)):
            real_p = os.path.realpath(path)
            abs_p = os.path.abspath(path)
            
            # Never delete active process temp wrapper or active profile (resolving symlinks)
            if any(p == real_p or real_p.startswith(p + os.sep) or p == abs_p or abs_p.startswith(p + os.sep) for p in active_paths):
                continue
            if current_pid_marker in path or current_pid_marker in real_p:
                continue
            # Also preserve very recently created sentinel directories (< 30 minutes old)
            try:
                mtime = os.path.getmtime(path)
                if time.time() - mtime < 1800 and "sentinel_" in os.path.basename(path):
                    continue
            except OSError:
                pass
            try:
                if os.path.isdir(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    os.unlink(path)
                swept += 1
            except OSError:
                pass
    if swept:
        print(f"🧹 Swept {swept} stale Chrome temp item(s) from {_SYSTEM_TEMP}")


def _ensure_tmp_root():
    """Lazily create the single shared temp wrapper.

    Sets TMPDIR once so subsequent tempfile calls stay under our wrapper.
    Returns the shared profile directory path.
    """
    global _shared_tmp_root, _shared_profile_dir
    if _shared_tmp_root is None or not os.path.exists(_shared_tmp_root):
        _shared_tmp_root = tempfile.mkdtemp(prefix="sentinel_")
        os.environ["TMPDIR"] = _shared_tmp_root
        _shared_profile_dir = SENTINEL_PROFILE_DIR
        print(f"🔧 Shared TMPDIR: {_shared_tmp_root}")
    return SENTINEL_PROFILE_DIR


def cleanup_tmp_root():
    """Delete the shared temp wrapper + sweep Chrome temp. Safe to call multiple times."""
    global _shared_tmp_root, _shared_profile_dir
    if _shared_tmp_root is not None:
        shutil.rmtree(_shared_tmp_root, ignore_errors=True)
        print(f"🧹 Cleaned up shared temp: {_shared_tmp_root}")
        _shared_tmp_root = None
    # Also sweep Chrome's own temp artifacts (session files, download dirs)
    _sweep_chrome_temp()


atexit.register(cleanup_tmp_root)

_PLAYWRIGHT_STOP_TIMEOUT = 5.0
_BROWSER_CLOSE_RPC_TIMEOUT = 5.0
_CDP_DETACH_TIMEOUT = 3.0


async def _await_cleanup(coro, timeout: float):
    """Await a cleanup coroutine up to *timeout* seconds, suppressing failures."""
    try:
        return True, await asyncio.wait_for(coro, timeout=timeout)
    except Exception:
        return False, None


async def _stop_playwright_instance(pw) -> bool:
    """Stop a Playwright instance with a timeout, force-killing a stuck driver."""
    ok, _ = await _await_cleanup(pw.stop(), timeout=_PLAYWRIGHT_STOP_TIMEOUT)
    if ok:
        return True
    proc = getattr(
        getattr(getattr(getattr(pw, "_impl_obj", None), "_connection", None), "_transport", None),
        "_proc",
        None,
    )
    if proc is not None and getattr(proc, "returncode", "NOT_NONE") is None:
        kill_fn = getattr(proc, "kill", None)
        if callable(kill_fn):
            try:
                kill_fn()
            except ProcessLookupError:
                pass
            except Exception:
                pass
    return False


async def get_shared_playwright():
    global _shared_playwright
    if _shared_playwright is None:
        _shared_playwright = await async_playwright().start()
        print("🔧 Shared Playwright instance started")
    return _shared_playwright

async def reset_shared_playwright():
    """Tear down and recreate the Playwright singleton.
    
    Called before a launch retry when the shared pipe may have gone stale
    (symptom: Chrome exits immediately with exitCode=0).
    """
    global _shared_playwright
    if _shared_playwright is not None:
        pw = _shared_playwright
        _shared_playwright = None
        await _stop_playwright_instance(pw)
    _shared_playwright = await async_playwright().start()
    print("🔧 Playwright singleton reset (fresh pipe)")
    return _shared_playwright

async def stop_shared_playwright():
    global _shared_playwright
    if _shared_playwright is not None:
        pw = _shared_playwright
        _shared_playwright = None
        if await _stop_playwright_instance(pw):
            print("🔧 Shared Playwright instance stopped")

_DEFAULT_CHROME_EXECUTABLE = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

# Disabled features: Sentinel AI-model/OptGuide downloads + Playwright stability flags
_DISABLED_CHROME_FEATURES = (
    "OptimizationGuideModelDownloading,OptimizationGuide,OptimizationGuideOnDeviceModel,"
    "PromptAPIForGeminiNano,LanguageDetectionModelDownloading,OptimizationHints,"
    "OptimizationHintsFetching,OptimizationTargetPrediction,Translate,MediaRouter,"
    "DialMediaRouteProvider,CalculateNativeWinOcclusion,InterestFeedContentSuggestions,"
    "PrivacySandboxSettings4,AvoidUnnecessaryBeforeUnloadCheckSync,"
    "BoundaryEventDispatchTracksNodeRemoval,DestroyProfileOnBrowserClose,"
    "PaintHolding,ThirdPartyStoragePartitioning,BlockOriginHeaderModificationOnRedirect,"
    "AutoDeElevate,LensOverlay,GlobalMediaControls,HttpsUpgrades"
)

_COMMON_CHROME_ARGS = [
    '--disable-blink-features=AutomationControlled',
    '--disable-infobars',
    '--disable-session-crashed-bubble',
    '--hide-crash-restore-bubble',
    '--no-restore-session-state',
    '--ignore-certificate-errors',
    '--ignore-ssl-errors',
    '--no-first-run',
    f'--disable-features={_DISABLED_CHROME_FEATURES}',
    '--disable-background-networking',
    '--disable-component-update',
    '--disable-sync',
    '--disable-default-apps',
    '--no-default-browser-check',
    '--disable-domain-reliability',
    '--disable-client-side-phishing-detection',
    '--disable-component-extensions-with-background-pages',
    '--metrics-recording-only',
    '--no-pings',
]

# Extra Playwright stability switches needed when launching Chrome directly (via `open -g` + CDP)
# instead of Playwright's spawn wrapper. Intentionally omits --use-mock-keychain, --password-store=basic,
# --enable-unsafe-swiftshader, --no-sandbox, and --disable-setuid-sandbox to match ignore_default_args.
_DIRECT_CDP_CHROME_SWITCHES = [
    '--disable-field-trial-config',
    '--disable-background-timer-throttling',
    '--disable-backgrounding-occluded-windows',
    '--disable-back-forward-cache',
    '--disable-breakpad',
    '--disable-dev-shm-usage',
    '--disable-extensions',
    '--enable-features=CDPScreenshotNewSurface',
    '--allow-pre-commit-input',
    '--disable-hang-monitor',
    '--disable-ipc-flooding-protection',
    '--disable-popup-blocking',
    '--disable-prompt-on-repost',
    '--disable-renderer-backgrounding',
    '--force-color-profile=srgb',
    '--no-service-autorun',
    '--disable-search-engine-choice-screen',
    '--unsafely-disable-devtools-self-xss-warnings',
]

# Strip popup window geometry features in background mode so `window.open(..., 'width=...')` opens
# a tab inside the existing background window instead of creating a foreground OS popup window.
_POPUP_FEATURE_STRIP_INIT_JS = """(() => {
  const origOpen = window.open;
  if (typeof origOpen !== 'function') return;
  window.open = function(url, target, features) {
    if (features && typeof features === 'string') {
      const kept = [];
      const lower = features.toLowerCase();
      if (lower.includes('noopener')) kept.push('noopener');
      if (lower.includes('noreferrer')) kept.push('noreferrer');
      return kept.length
        ? origOpen.call(this, url, target || '_blank', kept.join(','))
        : origOpen.call(this, url, target || '_blank');
    }
    return origOpen.apply(this, arguments);
  };
})();"""

# Initial launch position, kept fully offscreen so the window never flashes at a
# wrong position or steals focus. `_position_background_window` re-centers the
# window on the visible screen via CDP immediately after launch.
_TUCKED_OFFSCREEN_COORD = 5000
_TUCKED_INIT_WIDTH = 1280
_TUCKED_INIT_HEIGHT = 740


def _is_macos_background_mode(headless: bool) -> bool:
    """Return True when headed Chrome on macOS should launch centered in the background."""
    if sys.platform != "darwin" or headless:
        return False
    return os.getenv("SENTINEL_FOREGROUND_BROWSER", "").lower() not in ("1", "true", "yes")


def _resolve_app_bundle(executable_path: str):
    """Return the .app bundle path for a macOS app executable, or None."""
    if not executable_path:
        return None
    marker = ".app/Contents/MacOS/"
    idx = executable_path.find(marker)
    if idx == -1:
        return None
    bundle = executable_path[: idx + 4]
    return bundle if os.path.isdir(bundle) else None


def _find_free_port() -> int:
    """Allocate an ephemeral local TCP port for Chrome CDP."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _probe_cdp_sync(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=0.5) as resp:
            return resp.status == 200
    except Exception:
        return False


async def _wait_for_cdp_ready(port: int, timeout: float = 15.0) -> None:
    """Poll Chrome's local CDP endpoint until it accepts connections."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if await asyncio.to_thread(_probe_cdp_sync, port):
            return
        await asyncio.sleep(0.1)
    raise TimeoutError(f"Chrome CDP endpoint did not become ready on port {port} within {timeout}s")


def _build_chrome_args(background_mode: bool, port: int = None, user_data_dir: str = None):
    """Build Chromium CLI flags for either background CDP launch or standard Playwright launch."""
    args = list(_COMMON_CHROME_ARGS)
    if background_mode:
        args.extend(_DIRECT_CDP_CHROME_SWITCHES)
        args.extend([
            f'--window-position={_TUCKED_OFFSCREEN_COORD},{_TUCKED_OFFSCREEN_COORD}',
            f'--window-size={_TUCKED_INIT_WIDTH},{_TUCKED_INIT_HEIGHT}',
            '--no-startup-window',
        ])
        if port is not None:
            args.append(f'--remote-debugging-port={port}')
        if user_data_dir:
            args.append(f'--user-data-dir={user_data_dir}')
    else:
        args.extend([
            '--window-position=0,0',
            '--window-size=1920,1080',
            '--start-maximized',
        ])
    return args


class Browser:
    def __init__(self, executable_path=None, headless=False, user_data_dir=None, **kwargs):
        global _browser_counter
        _browser_counter += 1
        self._task_id = _browser_counter
        self.executable_path = executable_path
        self.headless = headless
        self.user_data_dir = user_data_dir
        self.playwright = None
        self.context = None
        self.browser = None
        self.background_mode = False
        self._cdp_launched = False
        self._cdp_port = None

    # Resource types to block for noise reduction.
    # NOTE: 'stylesheet' is intentionally NOT blocked — LinkedIn/Naukri use CSS
    # to toggle visibility of dropdowns/modals/hidden inputs; blocking CSS breaks
    # form UI. 'other' is NOT blocked — it can catch XHR/fetch form submissions.
    BLOCKED_RESOURCE_TYPES = [
        'image', 'font', 'media'
    ]
    
    # URL patterns to block (tracking, analytics, ads, heavy CDN media)
    BLOCKED_URL_PATTERNS = [
        # Ads, Trackers, Telemetry
        'ads.linkedin.com',
        'analytics',
        'tracking',
        'doubleclick',
        'google-analytics',
        'facebook.com/tr',
        'googleadservices',
        'googletagmanager',
        'hotjar',
        'segment.io',
        'mixpanel',
        'amplitude',
        'sentry.io',
        'tealium',
        'tiqcdn.com',
        # Media CDNs (Naukri & LinkedIn)
        '*.gif',
        '*.png',
        '*.jpg',
        '*.jpeg',
        '*.svg',
        '*.woff',
        '*.woff2',
        '*.ttf',
        '*.eot',
    ]
    
    async def start(self):
        # Reuse ONE shared temp wrapper per process run (created lazily).
        _ensure_tmp_root()

        self.playwright = await get_shared_playwright()
        self.background_mode = False
        self._cdp_launched = False
        self._cdp_port = None

        if not self.executable_path:
            if CHROME_EXECUTABLE_PATH and os.path.exists(CHROME_EXECUTABLE_PATH):
                self.executable_path = CHROME_EXECUTABLE_PATH
            else:
                self.executable_path = _DEFAULT_CHROME_EXECUTABLE

        target_dir = SENTINEL_PROFILE_DIR
        self._temp_dir = target_dir

        force_reseed = os.getenv("FORCE_RESEED", "").lower() in ("1", "true", "yes")
        final_user_data_dir = ensure_seeded_profile(
            target_dir=target_dir,
            source_dir=self.user_data_dir,
            force=force_reseed,
        )
        clean_lock_files(final_user_data_dir)
        patch_clean_exit(final_user_data_dir)

        app_bundle = _resolve_app_bundle(self.executable_path)
        use_bg_cdp = (
            _is_macos_background_mode(self.headless)
            and app_bundle is not None
            and bool(final_user_data_dir)
        )

        if final_user_data_dir and use_bg_cdp:
            print(f"🚀 Launching background centered Chrome with User Data: {final_user_data_dir}")

            async def _attempt_bg_launch():
                """Launch Chrome unactivated via `open -g -n` and attach via CDP."""
                self._kill_all_sentinel_chrome(extra_dir=final_user_data_dir)
                await asyncio.sleep(2)
                clean_lock_files(final_user_data_dir)
                port = _find_free_port()
                bg_args = _build_chrome_args(
                    background_mode=True,
                    port=port,
                    user_data_dir=final_user_data_dir,
                )
                proc = await asyncio.create_subprocess_exec(
                    "open", "-g", "-n", "-a", app_bundle, "--args", *bg_args,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.PIPE,
                )
                _, stderr_bytes = await proc.communicate()
                if proc.returncode != 0:
                    err_msg = (stderr_bytes or b"").decode(errors="ignore").strip()
                    raise RuntimeError(f"`open -g -n` failed (rc={proc.returncode}): {err_msg}")

                await _wait_for_cdp_ready(port, timeout=15.0)
                browser = await self.playwright.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
                if not browser.contexts:
                    raise RuntimeError("Connected Chrome CDP instance has no default context")
                ctx = browser.contexts[0]
                await ctx.add_init_script(_POPUP_FEATURE_STRIP_INIT_JS)

                cdp = await browser.new_browser_cdp_session()
                try:
                    await cdp.send("Target.createTarget", {
                        "url": "about:blank",
                        "newWindow": True,
                        "background": False,
                        "focus": False,
                        "left": _TUCKED_OFFSCREEN_COORD,
                        "top": _TUCKED_OFFSCREEN_COORD,
                        "width": _TUCKED_INIT_WIDTH,
                        "height": _TUCKED_INIT_HEIGHT,
                    })
                finally:
                    await _await_cleanup(cdp.detach(), timeout=_CDP_DETACH_TIMEOUT)

                for _ in range(100):
                    if ctx.pages:
                        break
                    await asyncio.sleep(0.05)

                self.browser = browser
                self._cdp_launched = True
                self._cdp_port = port
                self.background_mode = True
                return ctx

            retry_waits = (0, 8, 15, 25)
            last_err = None
            for attempt, wait_s in enumerate(retry_waits):
                if attempt > 0:
                    print(f"🔄 Retry {attempt}/3: waiting {wait_s}s, cleaning Chrome, resetting Playwright...")
                    self._kill_chrome_holding_dir(final_user_data_dir)
                    await asyncio.sleep(wait_s)
                    self.playwright = await reset_shared_playwright()
                try:
                    self.context = await _attempt_bg_launch()
                    if attempt > 0:
                        print(f"✅ Retry {attempt} succeeded with background centered Chrome!")
                    break
                except Exception as exc:
                    last_err = exc
                    print(f"⚠️ Failed to launch background Chrome (attempt {attempt + 1}/4): {exc}")
                    self._kill_chrome_holding_dir(final_user_data_dir)
            else:
                raise RuntimeError(
                    f"Background Chrome CDP launch failed after 3 retries. Error: {last_err}"
                )

        elif final_user_data_dir:
            args = _build_chrome_args(background_mode=False)
            print(f"🚀 Launching with User Data: {final_user_data_dir}")

            async def _attempt_launch():
                """Single launch attempt: kill ALL sentinel Chrome procs, clean locks, then launch."""
                # Kill any Chrome still running from a PREVIOUS task (different temp dir
                # but same PID marker) — macOS holds GPU/display handles even after
                # context.close(), causing 'Browser window not found' for the next launch.
                self._kill_all_sentinel_chrome(extra_dir=final_user_data_dir)
                await asyncio.sleep(4)  # Let macOS release GPU/display resources
                clean_lock_files(final_user_data_dir)
                return await self.playwright.chromium.launch_persistent_context(
                    user_data_dir=final_user_data_dir,
                    executable_path=self.executable_path,
                    headless=self.headless,
                    args=args,
                    ignore_default_args=[
                        "--use-mock-keychain",
                        "--password-store=basic",
                        "--enable-unsafe-swiftshader",
                        "--no-sandbox",
                        "--disable-setuid-sandbox",
                    ],
                    viewport=None,
                    handle_sigterm=False,
                    handle_sigint=False,
                )

            retry_waits = (0, 8, 15, 25)
            last_err = None
            for attempt, wait_s in enumerate(retry_waits):
                if attempt > 0:
                    print(f"🔄 Retry {attempt}/3: waiting {wait_s}s, killing stale Chrome, resetting Playwright pipe...")
                    await asyncio.sleep(wait_s)
                    self.playwright = await reset_shared_playwright()
                try:
                    self.context = await _attempt_launch()
                    if attempt > 0:
                        print(f"✅ Retry {attempt} succeeded with Chrome persistent context!")
                    break
                except Exception as exc:
                    last_err = exc
                    print(f"⚠️ Failed to launch persistent context with Chrome (attempt {attempt + 1}/4): {exc}")
            else:
                raise RuntimeError(
                    f"Chrome persistent context failed after 3 retries. Error: {last_err}"
                )
        else:
            args = _build_chrome_args(background_mode=False)
            self.browser = await self.playwright.chromium.launch(
                executable_path=self.executable_path,
                headless=self.headless,
                args=args,
                ignore_default_args=[
                    "--enable-unsafe-swiftshader",
                    "--no-sandbox",
                    "--disable-setuid-sandbox",
                ]
            )
            self.context = await self.browser.new_context(viewport=None)

        if self.context:
            # 0. Hydrate context with active decrypted cookies from the real Chrome profile
            await hydrate_context_session(self.context)

            # 1. Close extra pages if Chrome opened multiple tabs/windows from restored session
            if len(self.context.pages) > 1:
                for extra_p in list(self.context.pages[1:]):
                    try:
                        await extra_p.close()
                    except Exception:
                        pass

            # 2. Place initial window (centered in background mode, maximized otherwise)
            if self.context.pages:
                await self._maximize_page_window(self.context.pages[0])

            # 3. Auto-close unexpected popups/new windows created during automation (excluding job application flows)
            async def _auto_close_popup(new_page):
                try:
                    await asyncio.sleep(0.6)
                    u = (new_page.url or '').lower()
                    # Do not close legitimate application/screening flows
                    if any(allowed in u for allowed in ('smartapply', 'indeed.com', 'hirist', 'instahyre', 'naukri', 'linkedin', 'foundit', 'monsterindia')):
                        return
                    if self.context and len(self.context.pages) > 1 and new_page != self.context.pages[0]:
                        if not new_page.is_closed():
                            print(f"   🔒 Automatically closed popup window: {new_page.url or 'about:blank'}")
                            await new_page.close()
                except Exception:
                    pass

            self.context.on("page", lambda p: asyncio.create_task(_auto_close_popup(p)))

    @staticmethod
    async def _position_background_window(page):
        """Keep Chrome sized for desktop layouts while centered on screen behind other windows."""
        if not page:
            return
        try:
            cdp = await page.context.new_cdp_session(page)
            win_info = await cdp.send('Browser.getWindowForTarget')
            window_id = win_info.get('windowId')
            if window_id is not None:
                dim = await page.evaluate("""() => ({
                    w: window.screen.availWidth || window.screen.width || 1440,
                    h: window.screen.availHeight || window.screen.height || 900
                })""")
                avail_w = int(dim.get('w', 1440))
                avail_h = int(dim.get('h', 900))
                w = min(1440, max(1024, avail_w))
                # Height stays 45px under availHeight so the window fits comfortably
                # inside the usable area (menu bar + Dock already excluded).
                h = min(860, max(600, avail_h - 45))
                # Center within the usable screen area. setWindowBounds moves the
                # window without raising it, so Chrome stays behind whatever app
                # the user is working in.
                left = max(0, (avail_w - w) // 2)
                top = max(0, (avail_h - h) // 2)
                await cdp.send('Browser.setWindowBounds', {
                    'windowId': window_id,
                    'bounds': {
                        'left': left,
                        'top': top,
                        'width': w,
                        'height': h,
                        'windowState': 'normal'
                    }
                })
            await _await_cleanup(cdp.detach(), timeout=_CDP_DETACH_TIMEOUT)
        except Exception:
            pass

    async def _maximize_page_window(self, page):
        """Position the browser window (centered in background mode, maximized otherwise)."""
        if not page:
            return
        if getattr(self, 'background_mode', False):
            await self._position_background_window(page)
            return
        try:
            # 1. Native CDP window control
            cdp = await page.context.new_cdp_session(page)
            win_info = await cdp.send('Browser.getWindowForTarget')
            window_id = win_info.get('windowId')
            if window_id is not None:
                dim = await page.evaluate("""() => ({
                    w: window.screen.availWidth || window.screen.width || 1920,
                    h: window.screen.availHeight || window.screen.height || 1080
                })""")
                w = int(dim.get('w', 1920))
                h = int(dim.get('h', 1080))
                await cdp.send('Browser.setWindowBounds', {
                    'windowId': window_id,
                    'bounds': {
                        'left': 0,
                        'top': 0,
                        'width': w,
                        'height': h,
                        'windowState': 'normal'
                    }
                })
            await _await_cleanup(cdp.detach(), timeout=_CDP_DETACH_TIMEOUT)
        except Exception:
            pass

        try:
            # 2. JS resizeTo fallback
            await page.evaluate("""() => {
                if (window.screen) {
                    window.moveTo(0, 0);
                    window.resizeTo(screen.availWidth, screen.availHeight);
                }
            }""")
        except Exception:
            pass

    async def get_current_page(self):
        if self.context and self.context.pages:
            p = self.context.pages[0]
            await self._maximize_page_window(p)
            return p
        return None

    async def new_page(self):
        if not self.context:
            return None
        if getattr(self, 'background_mode', False) and self.browser:
            existing = {id(p) for p in self.context.pages}
            try:
                cdp = await self.browser.new_browser_cdp_session()
                try:
                    await cdp.send("Target.createTarget", {
                        "url": "about:blank",
                        "background": False,
                        "focus": False,
                    })
                finally:
                    await _await_cleanup(cdp.detach(), timeout=_CDP_DETACH_TIMEOUT)
                for _ in range(50):
                    for p in self.context.pages:
                        if id(p) not in existing:
                            return p
                    await asyncio.sleep(0.05)
            except Exception:
                pass
        page = await self.context.new_page()
        await self._maximize_page_window(page)
        # Context-level route blocking (set in start()) covers all pages,
        # so no per-page handler is needed here.
        return page
    
    async def _setup_context_resource_blocking(self, context):
        """Setup resource blocking across the entire browser context (all tabs).

        This is the primary network saver: it aborts requests for images,
        fonts, and media before they hit the network, and blocks known
        tracking/analytics URLs. Attached at the context level so it covers
        the persistent-context default page (which new_page() never sees)
        as well as any pages opened later.

        Also tracks request counts by resource type for diagnostics — call
        print_route_stats() at task end to see what was blocked vs allowed.
        """
        # Per-task counters for diagnostics
        self._route_stats = {
            'blocked_type': {},   # by resource_type (image/font/media)
            'blocked_url': 0,     # by URL pattern
            'allowed': {},        # by resource_type
            'total_blocked': 0,
            'total_allowed': 0,
        }

        async def handle_route(route, request):
            rtype = request.resource_type

            # Check if resource type should be blocked
            if rtype in self.BLOCKED_RESOURCE_TYPES:
                self._route_stats['blocked_type'][rtype] = self._route_stats['blocked_type'].get(rtype, 0) + 1
                self._route_stats['total_blocked'] += 1
                await route.abort()
                return

            # Check if URL matches blocked patterns (stripping query parameters for extension matching)
            url = request.url.lower()
            url_path = url.split('?')[0]
            for pattern in self.BLOCKED_URL_PATTERNS:
                pattern_lower = pattern.lower()
                if pattern_lower.startswith('*.'):
                    # Handle wildcard patterns like *.png (matching stripped path)
                    suffix = pattern_lower[1:]  # Remove the *
                    if url_path.endswith(suffix):
                        self._route_stats['blocked_url'] += 1
                        self._route_stats['total_blocked'] += 1
                        await route.abort()
                        return
                elif pattern_lower in url:
                    self._route_stats['blocked_url'] += 1
                    self._route_stats['total_blocked'] += 1
                    await route.abort()
                    return

            # Allow the request
            self._route_stats['allowed'][rtype] = self._route_stats['allowed'].get(rtype, 0) + 1
            self._route_stats['total_allowed'] += 1
            await route.continue_()

        # Apply the route handler to all requests across the whole context
        await context.route("**/*", handle_route)
        print("   🔇 Context-wide resource blocking enabled (images, fonts, media, trackers)")

    def print_route_stats(self):
        """Print a summary of blocked vs allowed requests for this task."""
        stats = getattr(self, '_route_stats', None)
        if not stats:
            return
        print(f"\n📊 Route stats: {stats['total_blocked']} blocked, {stats['total_allowed']} allowed")
        if stats['blocked_type']:
            print(f"   Blocked by type: {stats['blocked_type']}")
        if stats['blocked_url']:
            print(f"   Blocked by URL pattern: {stats['blocked_url']}")
        if stats['allowed']:
            # Sort by count descending for readability
            allowed_sorted = sorted(stats['allowed'].items(), key=lambda x: -x[1])
            print(f"   Allowed by type: {dict(allowed_sorted)}")

    async def _setup_resource_blocking(self, page):
        """Setup resource blocking on a single page (legacy, kept for compatibility).

        Prefer _setup_context_resource_blocking() which covers all tabs.
        """
        async def handle_route(route, request):
            # Check if resource type should be blocked
            if request.resource_type in self.BLOCKED_RESOURCE_TYPES:
                await route.abort()
                return
            
            # Check if URL matches blocked patterns (stripping query params)
            url = request.url.lower()
            url_path = url.split('?')[0]
            for pattern in self.BLOCKED_URL_PATTERNS:
                pattern_lower = pattern.lower()
                if pattern_lower.startswith('*.'):
                    suffix = pattern_lower[1:]
                    if url_path.endswith(suffix):
                        await route.abort()
                        return
                elif pattern_lower in url:
                    await route.abort()
                    return
            
            # Allow the request
            await route.continue_()
        
        # Apply the route handler to all requests
        await page.route("**/*", handle_route)
        print("   🔇 Resource blocking enabled (images, fonts, media, trackers)")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _kill_pids(pids: list, label: str, timeout: float = 5.0) -> None:
        """SIGTERM then SIGKILL a list of PIDs."""
        import signal
        import time
        import subprocess as sp
        if not pids:
            return
        print(f"   🔪 Killing {len(pids)} Chrome process(es): {label}")
        for pid in pids:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        deadline = time.monotonic() + timeout / 2
        while time.monotonic() < deadline:
            time.sleep(0.2)
            still = [p for p in pids if sp.run(
                ['kill', '-0', str(p)], capture_output=True
            ).returncode == 0]
            if not still:
                return
            pids = still
        for pid in pids:
            try:
                os.kill(pid, signal.SIGKILL)
                print(f"   💀 SIGKILL sent to pid {pid}")
            except ProcessLookupError:
                pass

    @staticmethod
    def _kill_chrome_holding_dir(path: str, timeout: float = 5.0) -> None:
        """Forcibly terminate any Chrome process whose cmdline contains *path*."""
        import subprocess
        if not path:
            return
        try:
            result = subprocess.run(['pgrep', '-f', path], capture_output=True, text=True)
            pids = [int(p) for p in result.stdout.split() if p.strip().isdigit()]
            if pids:
                Browser._kill_pids(pids, path, timeout)
        except Exception as e:
            print(f"   ⚠️ _kill_chrome_holding_dir error: {e}")

    @staticmethod
    def _kill_all_sentinel_chrome(timeout: float = 5.0, extra_dir: str = None) -> None:
        """Kill ALL Chrome processes spawned by Sentinel.

        Searches for any Chrome whose cmdline contains the profile dir or
        'sentinel_profile_<our_pid>'. This catches Chrome from ANY task, which is
        critical because macOS holds GPU/display handles across profile directories.
        """
        import subprocess
        markers = []
        for candidate in (extra_dir, SENTINEL_PROFILE_DIR, f"sentinel_profile_{os.getpid()}", "sentinel_profile"):
            if candidate and candidate not in markers:
                markers.append(candidate)
        for marker in markers:
            try:
                result = subprocess.run(['pgrep', '-f', marker], capture_output=True, text=True)
                pids = [int(p) for p in result.stdout.split() if p.strip().isdigit()]
                if pids:
                    Browser._kill_pids(pids, f"all sentinel ({marker})", timeout)
            except Exception as e:
                print(f"   ⚠️ _kill_all_sentinel_chrome error: {e}")

        # Also kill any lingering Chrome automation processes from previous runs
        # that may hold GPU/display handles even though they don't match our marker.
        try:
            result = subprocess.run(
                ['pgrep', '-f', 'Google Chrome.*--enable-automation'],
                capture_output=True, text=True
            )
            pids = [int(p) for p in result.stdout.split() if p.strip().isdigit()]
            if pids:
                Browser._kill_pids(pids, "stale automation Chrome", timeout)
        except Exception:
            pass

    async def stop(self, fast: bool = False):
        was_cdp = getattr(self, '_cdp_launched', False)
        rpc_timeout = 2.0 if fast else _BROWSER_CLOSE_RPC_TIMEOUT

        # 1. Close pages/browser cleanly
        if was_cdp and self.browser:
            # Do NOT call cdp.detach() after Browser.close: once Chrome tears down the
            # WebSocket, Playwright's CRSession.detach() can wait forever on an in-flight
            # Runtime.runIfWaitingForDebugger call whose child CRSession is not disposed.
            ok, cdp = await _await_cleanup(
                self.browser.new_browser_cdp_session(), timeout=rpc_timeout
            )
            if ok and cdp is not None:
                await _await_cleanup(cdp.send("Browser.close"), timeout=rpc_timeout)
            self.context = None
        else:
            if self.context:
                try:
                    pages = list(getattr(self.context, 'pages', []))
                except Exception:
                    pages = []
                for page in pages:
                    await _await_cleanup(page.close(), timeout=min(2.0, rpc_timeout))

                # 2. Close context
                await _await_cleanup(self.context.close(), timeout=rpc_timeout)
                self.context = None

        # 3. Close browser handle
        if self.browser:
            await _await_cleanup(self.browser.close(), timeout=rpc_timeout)
            self.browser = None

        self.background_mode = False
        self._cdp_launched = False
        self._cdp_port = None

        # 4. Do NOT stop Playwright here — it's a shared singleton managed separately

        # 5. Wait for Chrome processes with our temp profile to fully exit
        import subprocess
        profile_marker = f"sentinel_profile_{os.getpid()}"
        wait_marker = getattr(self, '_temp_dir', None) or profile_marker
        if fast:
            # Fast-path during shutdown: kill immediately without 10s wait loop
            self._kill_chrome_holding_dir(wait_marker)
        else:
            for attempt in range(20):
                try:
                    result = subprocess.run(
                        ['pgrep', '-f', wait_marker],
                        capture_output=True, text=True, timeout=5
                    )
                    if not result.stdout.strip():
                        if attempt > 0:
                            print(f"   ⏳ Chrome fully exited after {attempt * 0.5:.1f}s")
                        break
                    await asyncio.sleep(0.5)
                except (Exception, KeyboardInterrupt, asyncio.CancelledError):
                    break
            else:
                # Processes didn't exit cleanly — forcibly kill them so the next
                # task launch is not blocked by a profile lock.
                print("⚠️ Chrome still alive after 10s — force-killing...")
                self._kill_chrome_holding_dir(wait_marker)

        # 6. Sweep Chrome's temp artifacts from the system temp dir.
        try:
            _sweep_chrome_temp()
        except Exception:
            pass

from src.core.config import CHROME_USER_DATA
from src.sentinel.agent import create_agent
from src.sentinel import prompts

async def main():
    print("🛡️  SENTINEL REBORN - Infinite Loop Mode")
    
    # Define Tasks: (Task Name, Start URL, Prompt)
    tasks = [
        # Priority 1: Indeed + Hirist applications
        # Start on the Indeed homepage: the handler drives the real search UI
        # (type role -> type location -> Find jobs -> "Easily apply" filter) and
        # then applies to in-site jobs. Do NOT deep-link a pre-filtered search
        # URL — the "Easily apply" filter must be applied through the UI.
        # ("Indeed Application", "https://in.indeed.com/?from=gnav-jobsearch--indeedmobile", prompts.INDEED_JOB_APPLY_TASK),
        ("Hirist Application", "https://www.hirist.tech/jobfeed", prompts.HIRIST_JOB_APPLY_TASK),
        # Foundit in-app apply (one-click apply, optional screening questionnaire)
        ("Foundit Application", "https://www.foundit.in/home/user", prompts.FOUNDIT_JOB_APPLY_TASK),
        # Foundit Notice Period / LWD refresh (sets Serving Notice Period + Last Working Day)
        ("Foundit LWD +14", "https://www.foundit.in/seeker/profile", prompts.FOUNDIT_NOTICE_PERIOD_14_TASK),
        ("Foundit LWD +15", "https://www.foundit.in/seeker/profile", prompts.FOUNDIT_NOTICE_PERIOD_15_TASK),
        # Instahyre Inbox Questionnaire (Testing)
        ("Instahyre Inbox Questionnaire", "https://www.instahyre.com/candidate/inbox/", prompts.INSTAHYRE_INBOX_QUESTIONNAIRE_TASK),
        # Job applications
        ("Naukri Application", "https://www.naukri.com/mnjuser/recommendedjobs", prompts.NAUKRI_JOB_APPLY_TASK),
        ("LinkedIn Application", "https://www.linkedin.com/jobs/search-results/?currentJobId=4475096962&keywords=%22hiring%22%20AND%20%28%22Java%22%20OR%20%22JAVA%20FULL%20STACK%22%20OR%20%22React.js%22%20OR%20%22Software%20Engineer%22%20OR%20%22Backend%20Developer%22%20OR%20%22JAVA%20Backend%20Developer%22%20OR%20%22JAVA%20AI%20Developer%22%29%20AND%20India&origin=JOB_SEARCH_PAGE_JOB_FILTER&referralSearchId=fh2mUpxEErxKDOF%2Blfnn%2Fg%3D%3D&geoId=102713980&distance=-0.621371&f_TPR=r86400&f_AL=true&f_SAL=f_SA_id_227001%3A277001%24f_SA_id_226001%3A272015", prompts.LINKEDIN_JOB_APPLY_TASK),
        # Other tasks
        ("Instahyre Search", "https://www.instahyre.com/candidate/opportunities/?matching=true", prompts.INSTAHYRE_SEARCH_TASK),
        ("Naukri Employment LWD +15", "https://www.naukri.com/mnjuser/profile?id=&altresid", prompts.NAUKRI_EMPLOYMENT_LWD_15_TASK),
        ("Naukri Employment LWD +14", "https://www.naukri.com/mnjuser/profile?id=&altresid", prompts.NAUKRI_EMPLOYMENT_LWD_14_TASK),
        ("Naukri Profile Update", "https://www.naukri.com/mnjuser/profile?id=&altresid", prompts.NAUKRI_PROFILE_UPDATE_TASK),
        ("Naukri Early Access", "https://www.naukri.com/mnjuser/recommended-earjobs", prompts.NAUKRI_EARLY_ACCESS_TASK),
    ]
    
    cycle_count = 0
    max_cycles = max(0, int(os.getenv("SENTINEL_MAX_CYCLES", "0") or 0))
    linkedin_rate_limit_until = None  # Track rate limit at runner level
    naukri_rate_limit_until = None  # Track Naukri rate limit
    current_browser = None
    shutdown_requested = False
    
    async def _warmup_playwright_pipe():
        """Launch and immediately close a disposable NON-persistent Chrome to
        warm up the Playwright→Chrome connection on macOS. Using browser.launch()
        (not launch_persistent_context) exercises a different internal code path
        that is immune to the --remote-debugging-pipe race condition."""
        import subprocess
        pw = await get_shared_playwright()
        args = _build_chrome_args(background_mode=False)
        try:
            br = await pw.chromium.launch(
                executable_path=_DEFAULT_CHROME_EXECUTABLE,
                headless=False, args=args,
                ignore_default_args=[
                    "--enable-unsafe-swiftshader",
                    "--no-sandbox",
                    "--disable-setuid-sandbox",
                ],
            )
            await br.close()
            print("🔥 Playwright warm-up complete (non-persistent)")
        except (KeyboardInterrupt, asyncio.CancelledError):
            raise
        except Exception:
            await reset_shared_playwright()
            print("🔥 Playwright warm-up done (reset)")
        # Kill any Chrome that may linger after warm-up
        try:
            subprocess.run(['pkill', '-f', 'Google Chrome.*--enable-automation'],
                           capture_output=True, timeout=5)
        except Exception:
            pass
        await asyncio.sleep(3)
    
    try:
        if _is_macos_background_mode(headless=False):
            print("🌙 macOS background centered mode active (skipping pipe warm-up)")
        else:
            print("🔥 Warming up Playwright pipe...")
            await _warmup_playwright_pipe()
        
        # SINGLE agent instance reused across all tasks (P1a memory optimization).
        # Previously a new agent was created per task, reloading the 3.6 MB
        # qa_patterns.json and rebuilding pattern matchers/fingerprint caches
        # each time (~15-20 MB/task). Now we create once and reset per-task state.
        agent = create_agent()
        
        while not shutdown_requested:  # INFINITE LOOP
            cycle_count += 1
            print(f"\n\n{'#'*60}")
            print(f"🔄 CYCLE {cycle_count} STARTED")
            print(f"{'#'*60}")
            
            for i, (task_name, start_url, task_prompt) in enumerate(tasks):
                if shutdown_requested:
                    break

                # Check LinkedIn rate limit
                if task_name == "LinkedIn Application" and linkedin_rate_limit_until:
                    if datetime.datetime.now() < linkedin_rate_limit_until:
                        remaining = (linkedin_rate_limit_until - datetime.datetime.now()).seconds // 60
                        print(f"\n⏸️  Skipping LinkedIn (Rate Limited) - {remaining} mins remaining")
                        continue
                    else:
                        print("✅ LinkedIn rate limit expired, resuming...")
                        linkedin_rate_limit_until = None
                
                # Check Naukri rate limit
                if task_name == "Naukri Application" and naukri_rate_limit_until:
                    if datetime.datetime.now() < naukri_rate_limit_until:
                        remaining = (naukri_rate_limit_until - datetime.datetime.now()).seconds // 60
                        print(f"\n⏸️  Skipping Naukri (Rate Limited) - {remaining} mins remaining")
                        continue
                    else:
                        print("✅ Naukri rate limit expired, resuming...")
                        naukri_rate_limit_until = None
                
                print(f"\n\n{'='*50}")
                print(f"📜 [{cycle_count}] TASK {i+1}/{len(tasks)}: {task_name}")
                print(f"{'='*50}")
                
                # Init Browser for THIS task (Fresh instance)
                browser = Browser(
                    headless=False,
                    user_data_dir=CHROME_USER_DATA,
                )
                current_browser = browser
                
                # Reuse the shared agent, resetting per-task state (P1a).
                # This clears page/browser refs, counters, and injected-context
                # tracking while preserving pattern matchers and learned knowledge.
                agent.reset_per_task_state()
                
                try:
                    print("🌐 Launching Browser...")
                    await browser.start()
                    
                    page = await browser.get_current_page()
                    if not page:
                        page = await browser.new_page()
                        
                    print(f"🔗 Navigating to {start_url}...")
                    navigation_success = False
                    for nav_attempt in range(3):
                        try:
                            await page.goto(start_url, wait_until='domcontentloaded', timeout=30000)
                            await asyncio.sleep(5)
                            try:
                                title = await page.title()
                                print(f"📄 [{title}] at {page.url}")
                            except Exception:
                                pass
                            navigation_success = True
                            break
                        except (KeyboardInterrupt, asyncio.CancelledError):
                            raise
                        except Exception as e:
                            wait_time = 5 * (nav_attempt + 1)  # 5s, 10s, 15s
                            if nav_attempt < 2:
                                print(f"⚠️ Navigation error (attempt {nav_attempt + 1}/3): {e}")
                                print(f"   Retrying in {wait_time}s...")
                                await asyncio.sleep(wait_time)
                            else:
                                print(f"❌ Navigation failed after 3 attempts: {e}")
                    
                    if not navigation_success:
                        print(f"⏭️ Skipping task '{task_name}' due to navigation failure")
                        continue
                        
                    agent._page = page
                    agent.browser = browser
                    
                    print(f"▶️  Running Agent Task: {task_name}...")
                    success = await agent.run(task_description=task_prompt)
                    
                    # Check if agent detected rate limit
                    if hasattr(agent, 'linkedin_rate_limit_until') and agent.linkedin_rate_limit_until:
                        linkedin_rate_limit_until = agent.linkedin_rate_limit_until
                        print(f"⏸️  LinkedIn paused until {linkedin_rate_limit_until.strftime('%H:%M')}")
                    
                    # Check if agent detected Naukri rate limit
                    if hasattr(agent, 'naukri_rate_limit_until') and agent.naukri_rate_limit_until:
                        naukri_rate_limit_until = agent.naukri_rate_limit_until
                        print(f"⏸️  Naukri paused until {naukri_rate_limit_until.strftime('%H:%M')}")
                    
                    if success:
                        print(f"\n🎉 Task '{task_name}' Completed Successfully!")
                    else:
                        print(f"\n⚠️  Task '{task_name}' Incomplete.")
                        
                except (KeyboardInterrupt, asyncio.CancelledError):
                    shutdown_requested = True
                    raise
                except RuntimeError as e:
                    # Browser launch failures (profile locked, Playwright pipe stale, etc.)
                    # are recoverable — just skip this task and move on to the next one.
                    print(f"\n⚠️  Browser launch failed for '{task_name}': {e}")
                    print("   ⏭️  Skipping task and continuing to next...")
                except Exception as e:
                    print(f"\n❌ Unexpected error in '{task_name}': {e}")
                    import traceback
                    traceback.print_exc()
                    # Don't stop Playwright — let subsequent tasks attempt with the same instance.
                    # Only pause briefly so we don't spin-loop on a persistent error.
                    print("   ⏳ Pausing 60s before next task...")
                    await asyncio.sleep(60)
                finally:
                    if hasattr(agent, '_llm_client') and agent._llm_client:
                        try:
                            await agent._llm_client.close()
                        except Exception:
                            pass
                    print(f"🔒 Closing browser for '{task_name}'...")
                    await browser.stop(fast=shutdown_requested)
                    current_browser = None
                    if not shutdown_requested:
                        # Reset the Playwright pipe after every task — a stale pipe is the
                        # primary cause of 'Browser window not found' on the NEXT launch.
                        self_pw = await reset_shared_playwright()  # noqa: F841 — side-effect only
                        print("   🔄 Playwright pipe refreshed for next task")
                        await asyncio.sleep(10)  # Cooldown — let macOS release GPU/display handles
            
            if shutdown_requested:
                break

            # Cycle complete - stop here if bounded cycle count was requested
            if max_cycles > 0 and cycle_count >= max_cycles:
                print(f"\n\n{'#'*60}")
                print(f"✅ CYCLE {cycle_count} COMPLETE - All {len(tasks)} tasks done!")
                print(f"🏁 Reached SENTINEL_MAX_CYCLES={max_cycles}; exiting cleanly.")
                print(f"{'#'*60}")
                break

            # Cycle complete - run continuous INTERSESSION task during wait period
            wait_mins = random.uniform(5, 7)  # Random 5-7 minutes total wait
            deadline = time.time() + (wait_mins * 60)
            print(f"\n\n{'#'*60}")
            print(f"✅ CYCLE {cycle_count} COMPLETE - All {len(tasks)} tasks done!")
            print(f"⏳ INTERSESSION: Running continuous Instahyre during {wait_mins:.1f} min window...")
            print(f"{'#'*60}")
            
            intersession_iter = 0
            while time.time() < deadline and not shutdown_requested:
                intersession_iter += 1
                remaining_sec = deadline - time.time()
                remaining_mins = remaining_sec / 60.0

                # If less than 30s remaining, finish intersession and begin next cycle immediately (no long sleeps)
                if remaining_sec <= 30.0:
                    print(f"⏳ [INTERSESSION] Deadline reached ({remaining_sec:.0f}s remaining). Transitioning immediately to Cycle {cycle_count + 1}...")
                    break

                print(f"\n🔄 [INTERSESSION Pass #{intersession_iter}] Starting pass ({remaining_mins:.1f} min remaining until deadline)...")

                # 15s Chrome-exit cooldown on first pass; ~10s on subsequent passes
                cooldown_sec = 15 if intersession_iter == 1 else 10
                print(f"⏳ [INTERSESSION Pass #{intersession_iter}] Waiting {cooldown_sec}s Chrome cooldown...")
                try:
                    await asyncio.sleep(cooldown_sec)
                except (KeyboardInterrupt, asyncio.CancelledError):
                    shutdown_requested = True
                    break

                # Run Instahyre INTERSESSION task (reuse shared agent with reset state)
                agent.reset_per_task_state()
                intersession_browser = Browser(
                    headless=False,
                    user_data_dir=CHROME_USER_DATA,
                )
                current_browser = intersession_browser

                exhausted_instahyre = False
                apps_in_pass = 0
                try:
                    print(f"🌐 [INTERSESSION Pass #{intersession_iter}] Launching Browser...")
                    await intersession_browser.start()

                    page = await intersession_browser.get_current_page()
                    if not page:
                        page = await intersession_browser.new_page()

                    print(f"🔗 [INTERSESSION Pass #{intersession_iter}] Navigating to Instahyre...")
                    await page.goto("https://www.instahyre.com/candidate/opportunities/?matching=true", 
                                  wait_until='domcontentloaded', timeout=30000)
                    await asyncio.sleep(5)

                    agent._page = page
                    agent.browser = intersession_browser

                    print(f"▶️  [INTERSESSION Pass #{intersession_iter}] Running Instahyre task...")
                    await agent.run(task_description=prompts.INSTAHYRE_INTERSESSION_TASK)
                    print(f"🎉 [INTERSESSION Pass #{intersession_iter}] Instahyre task pass completed!")
                    apps_in_pass = agent.metrics.get('applications_submitted', 0)
                    if getattr(agent, '_last_instahyre_no_more_jobs', False):
                        print(f"📭 [INTERSESSION Pass #{intersession_iter}] Opportunities for this skill set exhausted.")
                        exhausted_instahyre = True

                except (KeyboardInterrupt, asyncio.CancelledError):
                    shutdown_requested = True
                    break
                except Exception as e:
                    print(f"⚠️  [INTERSESSION Pass #{intersession_iter}] Error: {e}")
                finally:
                    print(f"🔒 Closing browser for [INTERSESSION Pass #{intersession_iter}]...")
                    await intersession_browser.stop(fast=shutdown_requested)
                    if not shutdown_requested:
                        await reset_shared_playwright()
                        print("   🔄 Playwright pipe refreshed after intersession pass")
                    current_browser = None

                if apps_in_pass == 0 or exhausted_instahyre:
                    print(f"📭 [INTERSESSION Pass #{intersession_iter}] No applications this pass — continuing until the intersession deadline with fresh skills.")

                # Continuous mode: keep launching Instahyre passes with fresh skills
                # until the intersession deadline (no zero-pass limit).
                if not shutdown_requested:
                    remaining_after_pass = deadline - time.time()
                    if remaining_after_pass <= 30.0:
                        print(f"⏳ [INTERSESSION] Intersession window complete ({remaining_after_pass:.0f}s left). Transitioning to Cycle {cycle_count + 1}...")
                        break
                    print(f"⚡ [INTERSESSION] Continuous mode active — starting next pass with fresh skills ({remaining_after_pass/60:.1f} min remaining)...")

            if shutdown_requested:
                break

            print(f"\n🔄 Starting Cycle {cycle_count + 1}...")

    except (KeyboardInterrupt, asyncio.CancelledError):
        print("\n🛑 Stopped by User (Ctrl+C)")
    finally:
        if current_browser:
            try:
                await current_browser.stop(fast=True)
            except Exception:
                pass
            current_browser = None
        await stop_shared_playwright()
        cleanup_tmp_root()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
