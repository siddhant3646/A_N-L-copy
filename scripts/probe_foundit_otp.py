"""Live OTP hunt on foundit.in.

Polls the page every second while walking: home -> login URL -> search ->
job detail -> apply click. Records every state change (OTP text/inputs,
modals, network calls with otp/login/verify/msso in the URL) and captures
screenshots so the states can be inspected visually.

Run:
    PYTHONUNBUFFERED=1 .venv/bin/python -u scripts/probe_foundit_otp.py
"""
import asyncio
import json
import os
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.core.config import CHROME_USER_DATA
from src.sentinel.run import Browser
from src.sentinel.agent import create_agent
from probe_foundit_live import extract_foundit_cookies

OUT_DIR = os.path.join("live_test_output", "foundit_otp")
FOUNDIT_HOME = "https://www.foundit.in/home/user"
LOGIN_URL = "https://www.foundit.in/rio/login/seeker"
SEARCH_URL = (
    "https://www.foundit.in/search/java-developer-jobs-in-bengaluru-bangalore"
    "?query=java%20developer&locations=Bengaluru%20/%20Bangalore&queryDerived=true"
)

SNAPSHOT_JS = r"""() => {
    const vis = el => {
        const r = el.getBoundingClientRect();
        return r.width > 0 && r.height > 0;
    };
    const text = (document.body ? document.body.innerText : '') || '';
    const otpRe = /otp|one[-\s]?time|verification code|verify/i;
    const otpInputs = [...document.querySelectorAll('input')].filter(i => vis(i) && (
        otpRe.test((i.name||'') + (i.id||'') + (i.placeholder||'') + (i.className||'')) ||
        (i.maxLength >= 4 && i.maxLength <= 8 && /number|tel|text/.test(i.type || ''))
    )).map(i => ({id: i.id, name: i.name, type: i.type, placeholder: i.placeholder, maxLength: i.maxLength}));
    const otpText = [...text.matchAll(/.{0,80}(otp|one[-\s]?time|verification code).{0,140}/gi)]
        .map(m => m[0].replace(/\s+/g, ' ')).slice(0, 8);
    const modals = [...document.querySelectorAll('[role="dialog"], [class*="modal"], [class*="Modal"], [class*="popup"], [class*="Popup"], [class*="drawer"]')]
        .filter(vis).map(e => ({cls: (e.className || '').toString().slice(0, 120), text: (e.innerText || '').trim().slice(0, 400)})).slice(0, 8);
    const buttons = [...document.querySelectorAll('button, a')].filter(vis)
        .map(b => (b.innerText || '').trim()).filter(Boolean).slice(0, 40);
    return {
        url: location.href,
        title: document.title,
        otpInputs: otpInputs,
        otpText: otpText,
        modals: modals,
        buttons: buttons,
        bodySnippet: text.slice(0, 800),
    };
}"""


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def save_state(label, state):
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, "states.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"label": label, "ts": time.time(), **state}, ensure_ascii=False) + "\n")


async def snap(page, label):
    try:
        return await page.evaluate(SNAPSHOT_JS)
    except Exception as e:
        return {"error": str(e), "url": getattr(page, "url", None)}


async def shot(page, name):
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, name)
    try:
        await page.screenshot(path=path)
        log(f"📸 {path}")
        return path
    except Exception as e:
        log(f"screenshot failed: {e}")
        return None


def is_otp_state(state):
    if not state:
        return False
    return bool(state.get("otpInputs") or state.get("otpText"))


async def monitor(page, seconds, label, net_log):
    """Poll every second; record changes and OTP appearances."""
    log(f"👀 monitoring for {seconds}s ({label})")
    last_key = None
    otp_seen = False
    start = time.time()
    while time.time() - start < seconds:
        state = await snap(page, label)
        key = (state.get("url"), tuple(tuple(sorted(i.items())) for i in state.get("otpInputs") or []),
               tuple(state.get("otpText") or []), tuple(m.get("cls") for m in state.get("modals") or []))
        if key != last_key:
            last_key = key
            save_state(label, state)
            log(f"  change @ {time.time() - start:.0f}s url={state.get('url')} "
                f"otpInputs={len(state.get('otpInputs') or [])} otpText={state.get('otpText')}")
            await shot(page, f"{int(time.time())}_{label.replace(' ', '_')[:40]}.png")
        if is_otp_state(state) and not otp_seen:
            otp_seen = True
            log(f"  🚨 OTP UI DETECTED: {json.dumps(state, ensure_ascii=False)[:800]}")
        await asyncio.sleep(1)
    if net_log:
        interesting = [n for n in net_log if any(k in n["url"].lower() for k in
                       ("otp", "verify", "authenticate", "login", "msso", "sendcode", "send-code"))]
        if interesting:
            log(f"  🌐 auth/OTP network calls: {json.dumps(interesting[-12:], indent=1)[:2000]}")
    return otp_seen


async def main():
    browser = Browser(headless=False, user_data_dir=CHROME_USER_DATA)
    agent = create_agent()
    net_log = []
    try:
        await browser.start()
        page = await browser.get_current_page() or await browser.new_page()

        def _on_request(req):
            try:
                net_log.append({"method": req.method, "url": req.url[:300], "resource": req.resource_type})
            except Exception:
                pass

        def _on_response(resp):
            try:
                u = resp.url.lower()
                if any(k in u for k in ("otp", "verify", "authenticate", "login", "msso", "sendcode")):
                    net_log.append({"method": resp.request.method, "url": resp.url[:300], "status": resp.status})
            except Exception:
                pass

        page.on("request", _on_request)
        page.on("response", _on_response)

        cookies = extract_foundit_cookies()
        log(f"🍪 foundit cookies from real Chrome: {len(cookies)}")
        if cookies:
            await page.context.add_cookies(cookies)

        log("🏠 opening foundit home")
        await page.goto(FOUNDIT_HOME, wait_until="domcontentloaded", timeout=45000)
        await asyncio.sleep(4)
        await monitor(page, 8, "home", net_log)

        log("🔐 opening login URL (redirects when already authenticated)")
        await page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=45000)
        await asyncio.sleep(3)
        await monitor(page, 10, "login_url", net_log)

        log("🔎 opening search")
        await page.goto(SEARCH_URL, wait_until="domcontentloaded", timeout=45000)
        await asyncio.sleep(3)
        agent._page = page
        await monitor(page, 5, "search", net_log)

        jobs = []
        try:
            jobs = await agent._foundit_collect_jobs(page)
        except Exception as e:
            log(f"collect failed: {e}")
        log(f"jobs collected: {len(jobs)}")

        target = None
        for job in jobs[:6]:
            await page.goto(job["url"], wait_until="domcontentloaded", timeout=45000)
            await asyncio.sleep(2.5)
            state = {}
            try:
                state = await agent._foundit_job_state(page)
            except Exception:
                pass
            log(f"candidate {job.get('id')} state={ {k: state.get(k) for k in ('applied', 'external', 'login_wall', 'applyLabel')} }")
            if not state.get("applied") and not state.get("external"):
                target = job
                break

        if target:
            log(f"🎯 applying to {target.get('title')} ({target.get('url')}) and watching for OTP")
            clicked = False
            try:
                clicked = await agent._foundit_click_apply(page)
            except Exception as e:
                log(f"click failed: {e}")
            log(f"apply clicked: {clicked}")
            otp = await monitor(page, 75, "after_apply", net_log)
            log(f"OTP seen after apply: {otp}")
        else:
            log("⚠️ no applicable job found; monitoring search page")
            await monitor(page, 15, "no_target", net_log)

        log("✅ probe done")
    finally:
        try:
            await browser.stop()
        except Exception:
            pass


if __name__ == "__main__":
    asyncio.run(main())
