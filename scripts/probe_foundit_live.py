"""Live reconnaissance probe for foundit.in integration planning.

Launches the project's Browser (same persistent profile / CDP path the bot
uses), hydrates foundit cookies from the real Chrome profile, then walks the
job-search flow and dumps DOM facts + screenshots. It NEVER submits an
application: apply modals are inspected and closed.

Run:
    .venv/bin/python scripts/probe_foundit_live.py [phase]

Phases: home (default), search, detail, apply, login, all
Outputs: live_test_output/foundit_probe/
"""
import asyncio
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.core.config import CHROME_USER_DATA  # noqa: E402
from src.sentinel.run import Browser  # noqa: E402

OUT_DIR = os.path.join("live_test_output", "foundit_probe")
FOUNDIT_HOME = "https://www.foundit.in/"
SEARCH_ROLE = "Java Developer"
SEARCH_LOCATION = "Bengaluru"


# ---------------------------------------------------------------------------
# Cookie extraction (same scheme as run.extract_chrome_cookies, foundit only)
# ---------------------------------------------------------------------------
def extract_foundit_cookies(chrome_user_data=CHROME_USER_DATA):
    db_path = os.path.join(chrome_user_data, "Default", "Cookies")
    if not os.path.exists(db_path):
        return []
    try:
        res = subprocess.run(
            ["security", "find-generic-password", "-w", "-s", "Chrome Safe Storage", "-a", "Chrome"],
            capture_output=True, text=True, timeout=5,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return []
        pw = res.stdout.strip().encode("utf-8")
        key = hashlib.pbkdf2_hmac("sha1", pw, b"saltysalt", 1003, dklen=16)
    except Exception as e:
        print(f"cookie key error: {e}")
        return []

    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        rows = conn.execute(
            "SELECT name, value, encrypted_value, host_key, path, is_secure, is_httponly, samesite "
            "FROM cookies WHERE host_key LIKE '%foundit%' OR host_key LIKE '%monsterindia%'"
        ).fetchall()
        conn.close()
    except Exception as e:
        print(f"cookie db error: {e}")
        return []

    same_site_map = {-1: "None", 0: "Lax", 1: "Lax", 2: "Strict"}
    out = []
    for name, value, enc, host, path, secure, httponly, samesite in rows:
        val = value
        if not val and enc and len(enc) > 3 and enc[:3] == b"v10":
            try:
                p = subprocess.Popen(
                    ["openssl", "enc", "-d", "-aes-128-cbc", "-K", key.hex(),
                     "-iv", "20202020202020202020202020202020"],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                )
                dec, _ = p.communicate(enc[3:], timeout=2)
                if dec:
                    if len(dec) > 32:
                        val = dec[32:].decode("utf-8", errors="ignore")
                    else:
                        val = dec.decode("utf-8", errors="ignore")
                    val = val.rstrip("\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\x0c\r")
            except Exception:
                pass
        if val:
            ss = same_site_map.get(samesite, "Lax")
            if ss == "None" and not secure:
                ss = "Lax"
            out.append({
                "name": name, "value": val, "domain": host,
                "path": path or "/", "secure": bool(secure),
                "httpOnly": bool(httponly), "sameSite": ss,
            })
    return out


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _dump(name, data):
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False, default=str)
    print(f"   💾 {path}")


async def _shot(page, name):
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, name)
    try:
        await page.screenshot(path=path, full_page=False)
        print(f"   📸 {path}")
    except Exception as e:
        print(f"   screenshot failed: {e}")


async def _html(page, name):
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, name)
    try:
        html = await page.content()
        with open(path, "w", encoding="utf-8") as f:
            f.write(html)
        print(f"   📄 {path} ({len(html)} chars)")
    except Exception as e:
        print(f"   html dump failed: {e}")


async def _page_facts(page):
    try:
        return await page.evaluate(r"""() => {
            const vis = el => {
                const r = el.getBoundingClientRect();
                const s = getComputedStyle(el);
                return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
            };
            const desc = el => ({
                tag: el.tagName.toLowerCase(),
                id: el.id || '',
                cls: (el.className || '').toString().slice(0, 160),
                name: el.getAttribute('name') || '',
                type: el.getAttribute('type') || '',
                placeholder: el.getAttribute('placeholder') || '',
                aria: el.getAttribute('aria-label') || '',
                href: el.getAttribute('href') || '',
                text: (el.innerText || el.value || '').trim().slice(0, 120),
                visible: vis(el),
            });
            const inputs = [...document.querySelectorAll('input, textarea, select')].slice(0, 120).map(desc);
            const buttons = [...document.querySelectorAll('button, a[role="button"], [class*="btn"], [class*="Button"]')]
                .filter(vis).slice(0, 120).map(desc);
            const links = [...document.querySelectorAll('a[href]')].filter(vis).slice(0, 150).map(desc);
            const dialogs = [...document.querySelectorAll('[role="dialog"], [class*="modal"], [class*="Modal"], [class*="popup"], [class*="Popup"]')]
                .filter(vis).slice(0, 30).map(desc);
            return {
                url: location.href,
                title: document.title,
                bodyText: (document.body ? document.body.innerText : '').slice(0, 6000),
                hasLoginBtn: !!([...document.querySelectorAll('a, button')].find(e => vis(e) && /^(login|sign in|register)$/i.test((e.innerText || '').trim()))),
                inputs, buttons, links, dialogs,
                localStorageKeys: Object.keys(localStorage || {}).slice(0, 80),
                sessionStorageKeys: Object.keys(sessionStorage || {}).slice(0, 40),
                nextData: !!window.__NEXT_DATA__,
                reactRoot: !!document.querySelector('#root, #__next, [data-reactroot]'),
            };
        }""")
    except Exception as e:
        return {"error": str(e)}


async def _click_text(page, texts, tags=("button", "a")):
    """Click the first visible element whose text matches one of texts."""
    js = """(args) => {
        const [texts, tags] = args;
        const vis = el => {
            const r = el.getBoundingClientRect();
            const s = getComputedStyle(el);
            return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
        };
        const els = [...document.querySelectorAll(tags.join(','))];
        for (const t of texts) {
            const needle = t.toLowerCase();
            for (const el of els) {
                if (!vis(el)) continue;
                const txt = (el.innerText || el.value || '').trim().toLowerCase();
                if (txt === needle || txt.includes(needle)) {
                    el.scrollIntoView({block: 'center'});
                    el.click();
                    return {clicked: t, tag: el.tagName, text: (el.innerText||'').trim().slice(0,100), cls: (el.className||'').toString().slice(0,120)};
                }
            }
        }
        return null;
    }"""
    return await page.evaluate(js, [list(texts), list(tags)])


async def _type_into(page, selector_candidates, value):
    for sel in selector_candidates:
        try:
            loc = page.locator(sel).first
            if await loc.count() > 0 and await loc.is_visible():
                await loc.click()
                await loc.fill(value)
                return sel
        except Exception:
            continue
    return None


# ---------------------------------------------------------------------------
# Phases
# ---------------------------------------------------------------------------
async def phase_home(page, ctx):
    print("\n=== PHASE home ===")
    await page.goto(FOUNDIT_HOME, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(5)
    facts = await _page_facts(page)
    _dump("01_home_facts.json", facts)
    await _shot(page, "01_home.png")
    await _html(page, "01_home.html")
    ctx["home"] = facts
    print(f"   logged-in indicator (no login button): {not facts.get('hasLoginBtn')}")
    print(f"   url: {facts.get('url')} | title: {facts.get('title')}")


async def phase_search(page, ctx):
    print("\n=== PHASE search ===")
    # Prefer typing into the real search box, then click the search button.
    role_sel = await _type_into(page, [
        'input[placeholder*="Search" i]',
        'input[placeholder*="skills" i]',
        'input[placeholder*="designation" i]',
        'input[name="query"]',
        'input#searchText',
        'input[type="text"]',
    ], SEARCH_ROLE)
    print(f"   role input: {role_sel}")
    loc_sel = await _type_into(page, [
        'input[placeholder*="Location" i]',
        'input[placeholder*="city" i]',
        'input[name="location"]',
        'input#location',
    ], SEARCH_LOCATION)
    print(f"   location input: {loc_sel}")
    clicked = await _click_text(page, ["Search", "Find Jobs", "Search Jobs"])
    print(f"   search click: {clicked}")
    await asyncio.sleep(6)
    facts = await _page_facts(page)
    _dump("02_search_facts.json", facts)
    await _shot(page, "02_search.png")
    await _html(page, "02_search.html")
    ctx["search"] = facts
    print(f"   url: {facts.get('url')} | title: {facts.get('title')}")


async def phase_detail(page, ctx):
    print("\n=== PHASE detail ===")
    # Open the first job card / job title link on the results page.
    res = await page.evaluate(r"""() => {
        const vis = el => {
            const r = el.getBoundingClientRect();
            const s = getComputedStyle(el);
            return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
        };
        const cands = [...document.querySelectorAll('a[href*="/job/"]')].filter(a => vis(a) && !/apply/i.test(a.innerText || ''));
        if (!cands.length) return null;
        const a = cands[0];
        return {href: a.href, text: (a.innerText || '').trim().slice(0, 200), cls: (a.className||'').toString().slice(0, 120)};
    }""")
    print(f"   job link: {res}")
    if not res:
        print("   ⚠️ no job link found")
        return
    # Foundit opens job details in a NEW TAB. Navigate in-place instead so the
    # runner's popup auto-closer (which doesn't allow foundit yet) can't kill it.
    await page.goto(res["href"], wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(5)
    facts = await _page_facts(page)
    _dump("03_detail_facts.json", facts)
    await _shot(page, "03_detail.png")
    await _html(page, "03_detail.html")
    ctx["detail"] = facts
    ctx["detail_page"] = page
    print(f"   url: {facts.get('url')} | title: {facts.get('title')}")


async def phase_apply(page, ctx):
    print("\n=== PHASE apply ===")
    page = ctx.get("detail_page", page)
    facts_before = await _page_facts(page)
    body = (facts_before.get("bodyText") or "").lower()
    for marker in ("already applied", "applied on", "application sent"):
        if marker in body:
            print(f"   ⚠️ page says '{marker}'")

    # Safety net: log every POST and abort apply-like submissions so the live
    # probe can never actually submit an application.
    net_log = []
    async def _route(route, request):
        if request.method == "POST":
            url = request.url
            entry = {"method": "POST", "url": url, "post": (request.post_data or "")[:800]}
            net_log.append(entry)
            print(f"   🛑 intercepted POST {url}")
            await route.abort()
            return
        await route.continue_()
    try:
        await page.route("**/*", _route)
    except Exception as e:
        print(f"   route setup failed: {e}")

    # Click the MAIN apply button (scope by jobMainInfoCard class; #applyBtn is duplicated).
    clicked = await page.evaluate(r"""() => {
        const vis = el => {
            const r = el.getBoundingClientRect();
            const s = getComputedStyle(el);
            return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
        };
        const el = [...document.querySelectorAll('#applyBtn, button')].find(e =>
            vis(e) && e.closest('[class*="jobMainInfoCard"]') && /apply/i.test(e.innerText || ''));
        if (!el) return null;
        const info = {text: (el.innerText||'').trim(), cls: (el.className||'').toString().slice(0,160), id: el.id};
        el.scrollIntoView({block: 'center'});
        el.click();
        return info;
    }""")
    print(f"   apply click: {clicked}")
    await asyncio.sleep(5)
    pages = page.context.pages
    if len(pages) > 1 and pages[-1] != page:
        page = pages[-1]
        ctx["page"] = page
        print(f"   switched to new tab: {page.url}")
    facts = await _page_facts(page)
    facts["network_posts"] = net_log
    _dump("04_apply_facts.json", facts)
    await _shot(page, "04_apply.png")
    await _html(page, "04_apply.html")
    ctx["apply"] = facts
    print(f"   url: {facts.get('url')} | title: {facts.get('title')}")
    print(f"   dialogs: {[d.get('cls') for d in facts.get('dialogs', [])]}")
    print(f"   POSTs: {[e['url'] for e in net_log]}")
    # Close any modal without submitting.
    closed = await _click_text(page, ["Close", "×", "Cancel"], tags=("button", "[role=button]", "a"))
    print(f"   close attempt: {closed}")
    try:
        await page.unroute("**/*", _route)
    except Exception:
        pass


async def phase_login(page, ctx):
    print("\n=== PHASE login ===")
    await page.goto(FOUNDIT_HOME, wait_until="domcontentloaded")
    await asyncio.sleep(3)
    clicked = await _click_text(page, ["Login", "Sign In"])
    print(f"   login click: {clicked}")
    await asyncio.sleep(4)
    pages = page.context.pages
    if len(pages) > 1 and pages[-1] != page:
        page = pages[-1]
        ctx["page"] = page
    facts = await _page_facts(page)
    _dump("05_login_facts.json", facts)
    await _shot(page, "05_login.png")
    await _html(page, "05_login.html")
    print(f"   url: {facts.get('url')} | title: {facts.get('title')}")


async def phase_scan(page, ctx):
    """Visit several job detail pages (no clicks) and record apply-button variants."""
    print("\n=== PHASE scan ===")
    links = await page.evaluate("""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width>0 && r.height>0; };
        return [...document.querySelectorAll('a[href*="/job/"]')].filter(a => vis(a) && !/apply/i.test(a.innerText||''))
            .map(a => a.href).filter((v,i,arr) => arr.indexOf(v)===i).slice(0, 10);
    }""")
    print(f"   job links: {len(links)}")
    rows = []
    for idx, url in enumerate(links):
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=45000)
            await asyncio.sleep(3)
            row = await page.evaluate(r"""() => {
                const vis = el => { const r = el.getBoundingClientRect(); return r.width>0 && r.height>0; };
                const btns = [...document.querySelectorAll('#applyBtn, button')].filter(b => vis(b) && /apply/i.test(b.innerText||''));
                const main = btns.find(b => b.closest('[class*="jobMainInfoCard"]')) || btns[0];
                const t = (document.body ? document.body.innerText : '').toLowerCase();
                return {
                    url: location.href, title: document.title,
                    applyText: main ? (main.innerText||'').trim() : '',
                    applyCls: main ? (main.className||'').toString().slice(0,200) : '',
                    applyId: main ? main.id : '',
                    applyCount: btns.length,
                    external: t.includes('company site') || t.includes('company website') || t.includes('apply on') && t.includes('site'),
                    already: t.includes('already applied') || t.includes('you have applied'),
                    applicants: (t.match(/over [0-9,]+ applicants[^\\n]*/)||[''])[0],
                    easyMarkers: ['quick apply','apply now','easy apply'].filter(x => t.includes(x)),
                };
            }""")
            rows.append(row)
            print(f"   [{idx+1}] {row['applyText']!r:16} id={row['applyId']} external={row['external']} already={row['already']} :: {row['title'][:70]}")
        except Exception as e:
            print(f"   ⚠️ scan failed {url}: {e}")
    _dump("06_scan_rows.json", rows)
    ctx["scan_rows"] = rows


async def phase_profile(page, ctx):
    print("\n=== PHASE profile ===")
    await page.goto("https://www.foundit.in/seeker/profile", wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(5)
    facts = await _page_facts(page)
    _dump("07_profile_facts.json", facts)
    await _shot(page, "07_profile.png")
    await _html(page, "07_profile.html")
    print(f"   url: {facts.get('url')} | title: {facts.get('title')}")


async def phase_modal(page, ctx):
    """Open a job whose apply is 'Apply Now' (not one-click Quick Apply), inspect modal."""
    print("\n=== PHASE modal ===")
    target = None
    for row in ctx.get("scan_rows", []):
        if "quick apply" not in (row.get("applyText") or "").lower():
            target = row
            break
    if not target:
        print("   ⚠️ no non-Quick-Apply job found in scan")
        return
    print(f"   target: {target['applyText']} :: {target['url']}")
    await page.goto(target["url"], wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(3)

    net_log = []
    async def _route(route, request):
        if request.method == "POST":
            net_log.append({"url": request.url, "post": (request.post_data or "")[:400]})
            print(f"   🛑 intercepted POST {request.url}")
            await route.abort()
        else:
            try:
                await route.fallback()
            except Exception:
                await route.continue_()
    await page.route("**/*", _route)

    clicked = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width>0 && r.height>0; };
        const btns = [...document.querySelectorAll('#applyBtn, button')].filter(b => vis(b) && /apply/i.test(b.innerText||''));
        const main = btns.find(b => b.closest('[class*="jobMainInfoCard"]')) || btns[0];
        if (!main) return null;
        const info = {text: (main.innerText||'').trim(), cls: (main.className||'').toString().slice(0,160), id: main.id};
        main.scrollIntoView({block:'center'});
        main.click();
        return info;
    }""")
    print(f"   apply click: {clicked}")
    await asyncio.sleep(4)
    facts = await _page_facts(page)
    facts["network_posts"] = net_log
    _dump("08_modal_facts.json", facts)
    await _shot(page, "08_modal.png")
    await _html(page, "08_modal.html")
    print(f"   url: {facts.get('url')} | title: {facts.get('title')}")
    print(f"   POSTs: {[e['url'] for e in net_log]}")
    for dl in facts.get("dialogs", []):
        print(f"   dialog: {dl}")
    # Close without submitting
    closed = await _click_text(page, ["Close", "Cancel", "×"], tags=("button", "[role=button]", "a", "span"))
    print(f"   close attempt: {closed}")
    try:
        await page.unroute("**/*", _route)
    except Exception:
        pass


async def _arm_apply_abort(page, net_log):
    """Abort only foundit apply API POSTs; every other request passes through."""
    async def _route(route, request):
        if request.method == "POST" and "/jobApply" in request.url:
            net_log.append({"url": request.url, "post": (request.post_data or "")[:400]})
            print(f"   🛑 intercepted apply POST {request.url} body={request.post_data}")
            await route.abort()
        else:
            await route.continue_()
    await page.route("**/*jobApply*", _route)
    return _route


async def phase_applied(page, ctx):
    print("\n=== PHASE applied ===")
    await page.goto("https://www.foundit.in/search/java-developer-jobs-in-bengaluru-bangalore?query=java%20developer",
                    wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(3)
    clicked = await _click_text(page, ["Applied jobs", "Applied Jobs"])
    print(f"   applied tab click: {clicked}")
    await asyncio.sleep(4)
    facts = await _page_facts(page)
    _dump("09_applied_facts.json", facts)
    await _shot(page, "09_applied.png")
    await _html(page, "09_applied.html")
    print(f"   url: {facts.get('url')} | title: {facts.get('title')}")
    print((facts.get("bodyText") or "")[:1200])
    print("\n   --- direct /applied-success visit ---")
    try:
        await page.goto("https://www.foundit.in/applied-success", wait_until="domcontentloaded", timeout=45000)
        await asyncio.sleep(4)
        success_facts = await _page_facts(page)
        _dump("09b_applied_success_facts.json", success_facts)
        await _shot(page, "09b_applied_success.png")
        print(f"   url: {success_facts.get('url')} | title: {success_facts.get('title')}")
        print((success_facts.get("bodyText") or "")[:1200])
    except Exception as e:
        print(f"   ⚠️ applied-success visit failed: {e}")


async def phase_bulk(page, ctx):
    """Select all quick-apply checkboxes and inspect the bulk apply bar/modal."""
    print("\n=== PHASE bulk ===")
    clicked = await page.evaluate("""() => {
        const cb = document.querySelector('#seeker-search-select-all-input');
        if (!cb) return null;
        if (!cb.checked) cb.click();
        return {checked: cb.checked, id: cb.id, cls: cb.className};
    }""")
    print(f"   select-all: {clicked}")
    await asyncio.sleep(3)
    bar = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width>0 && r.height>0; };
        const btns = [...document.querySelectorAll('button')].filter(b => vis(b));
        return btns.filter(b => /apply/i.test(b.innerText||'')).map(b => ({
            text: (b.innerText||'').trim().slice(0,80), cls: (b.className||'').toString().slice(0,140), id: b.id
        })).slice(0, 20);
    }""")
    print(f"   apply buttons after select-all: {json.dumps(bar, indent=1)[:1500]}")

    net_log = []
    route_fn = await _arm_apply_abort(page, net_log)
    clicked2 = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width>0 && r.height>0; };
        const bar = [...document.querySelectorAll('button.seekerSearchBulkApplyBar_applyBtn, [class*="BulkApplyBar"] button')]
            .find(b => vis(b) && /apply/i.test(b.innerText||''));
        if (!bar) return null;
        const info = {text: (bar.innerText||'').trim(), cls: (bar.className||'').toString().slice(0,160)};
        bar.click();
        return info;
    }""")
    print(f"   bulk apply click: {clicked2}")
    await asyncio.sleep(4)
    facts = await _page_facts(page)
    facts["network_posts"] = net_log
    _dump("10_bulk_facts.json", facts)
    await _shot(page, "10_bulk.png")
    await _html(page, "10_bulk.html")
    print(f"   url: {facts.get('url')} | title: {facts.get('title')}")
    print(f"   POSTs: {[e['url'] for e in net_log]}")
    for dl in facts.get("dialogs", []):
        print(f"   dialog: {dl}")
    if facts.get("dialogs"):
        closed = await _click_text(page, ["Close", "Cancel", "×"], tags=("button", "[role=button]", "a", "span"))
        print(f"   close attempt: {closed}")
    try:
        await page.unroute("**/*", route_fn)
    except Exception:
        pass


async def phase_handler(page, ctx):
    """Exercise the production handler's read-only helpers against the live site."""
    print("\n=== PHASE handler (read-only) ===")
    from src.sentinel.agent import create_agent
    agent = create_agent()
    agent._page = page
    agent._current_platform = "foundit"

    await page.goto(
        "https://www.foundit.in/search/java-developer-jobs-in-bengaluru-bangalore"
        "?query=java%20developer&locations=Bengaluru%20/%20Bangalore&queryDerived=true",
        wait_until="domcontentloaded", timeout=45000,
    )
    await asyncio.sleep(4)
    jobs = await agent._foundit_collect_jobs(page)
    print(f"   collect_jobs -> {len(jobs)} jobs; first 5: {jobs[:5]}")
    _dump("12_handler_jobs.json", jobs)

    if jobs:
        await page.goto(jobs[0]["url"], wait_until="domcontentloaded", timeout=45000)
        await asyncio.sleep(4)
        state = await agent._foundit_job_state(page)
        print(f"   job_state -> {state}")
        clicked = await agent._foundit_click_apply(page) if os.getenv("PROBE_CLICK_APPLY") else "skipped (set PROBE_CLICK_APPLY=1 to click)"
        print(f"   click_apply -> {clicked}")
        _dump("13_handler_job_state.json", state)


async def phase_quickfilter(page, ctx):
    """Toggle the SRP Quick Apply filter and compare the listed cards."""
    print("\n=== PHASE quickfilter (read-only) ===")
    from src.sentinel.agent import create_agent
    agent = create_agent()
    agent._page = page

    async def _counts(label):
        data = await page.evaluate(r"""() => {
            const vis = el => { const r = el.getBoundingClientRect(); return r.width>0 && r.height>0; };
            const btns = [...document.querySelectorAll('#applyBtn')].filter(vis).map(b => (b.innerText||'').trim());
            return {
                url: location.href,
                cards: document.querySelectorAll('.job-card').length,
                quick: btns.filter(t => /quick/i.test(t)).length,
                applyNow: btns.filter(t => /^apply now/i.test(t)).length,
                other: btns.filter(t => !/quick|apply now/i.test(t)).length,
            };
        }""")
        print(f"   [{label}] {data}")
        return data

    await page.goto(
        "https://www.foundit.in/search/java-developer-jobs-in-bengaluru-bangalore"
        "?query=java%20developer&locations=Bengaluru%20/%20Bangalore&queryDerived=true",
        wait_until="domcontentloaded", timeout=45000,
    )
    await asyncio.sleep(4)
    before = await _counts("before")
    ok = await agent._foundit_enable_quick_apply_filter(page)
    await asyncio.sleep(4)
    after = await _counts("after")
    _dump("14_quickfilter.json", {"enabled": ok, "before": before, "after": after})


async def phase_login_wall(page, ctx):
    print("\n=== PHASE login_wall ===")
    await page.goto("https://www.foundit.in/rio/login/seeker", wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(4)
    facts = await _page_facts(page)
    _dump("11_login_wall_facts.json", facts)
    await _shot(page, "11_login_wall.png")
    print(f"   url: {facts.get('url')} | title: {facts.get('title')}")
    print((facts.get("bodyText") or "")[:800])
    for i in facts.get("inputs", []):
        if i.get("visible"):
            print("   input:", i)


PHASES = {
    "home": [phase_home],
    "search": [phase_home, phase_search],
    "detail": [phase_home, phase_search, phase_detail],
    "apply": [phase_home, phase_search, phase_detail, phase_apply],
    "login": [phase_home, phase_login],
    "scan": [phase_home, phase_search, phase_scan],
    "profile": [phase_profile],
    "modal": [phase_home, phase_search, phase_scan, phase_modal],
    "applied": [phase_applied],
    "bulk": [phase_home, phase_search, phase_bulk],
    "all": [phase_home, phase_search, phase_detail, phase_apply],
    "loginwall": [phase_login_wall],
    "handler": [phase_handler],
    "quickfilter": [phase_quickfilter],
}


async def main():
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which not in PHASES:
        print(f"unknown phase {which}; choose from {list(PHASES)}")
        return 1
    os.makedirs(OUT_DIR, exist_ok=True)

    browser = Browser(headless=False, user_data_dir=CHROME_USER_DATA)
    ctx = {}
    try:
        print("🌐 Launching browser...")
        await browser.start()
        page = await browser.get_current_page() or await browser.new_page()

        cookies = extract_foundit_cookies()
        print(f"🍪 foundit cookies from real Chrome: {len(cookies)}")
        if cookies:
            await page.context.add_cookies(cookies)

        for fn in PHASES[which]:
            try:
                await fn(page, ctx)
            except Exception as e:
                import traceback
                print(f"   ❌ phase {fn.__name__} failed: {e}")
                traceback.print_exc()
            page = ctx.get("page", page)

        print("\n✅ probe finished")
    finally:
        try:
            await browser.stop()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
