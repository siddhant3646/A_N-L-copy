"""Read-only live audit for foundit.in.

Phases:
  search   - compare search query / location variants (job counts, quick-apply
             counts) to decide what else the Foundit task should search for.
  profile  - dump the seeker profile, every edit control and the form fields
             behind them (notice period / last working day discovery for the
             new LWD task).
  otp      - inspect the mobile-verification state and whether an apply still
             triggers the OTP modal. The final /jobApply POST is aborted so the
             probe can never submit an application.

Nothing is saved or submitted: modals are dumped and closed.

Run:
    PYTHONUNBUFFERED=1 .venv/bin/python -u scripts/probe_foundit_audit.py search
    PYTHONUNBUFFERED=1 .venv/bin/python -u scripts/probe_foundit_audit.py profile
    PYTHONUNBUFFERED=1 .venv/bin/python -u scripts/probe_foundit_audit.py otp
"""
import asyncio
import json
import os
import re
import sys
from urllib.parse import quote

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.core.config import CHROME_USER_DATA  # noqa: E402
from src.sentinel.run import Browser  # noqa: E402
from probe_foundit_live import extract_foundit_cookies  # noqa: E402

OUT_DIR = os.path.join("live_test_output", "foundit_audit")
HOME = "https://www.foundit.in/home/user"
PROFILE = "https://www.foundit.in/seeker/profile"

VIS = r"""
const vis = el => {
    const r = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
};
"""


def slug(text):
    return re.sub(r'[^a-z0-9]+', '-', (text or '').lower()).strip('-')


def search_url(query, location):
    if location:
        return (f"https://www.foundit.in/search/{slug(query)}-jobs-in-{slug(location)}"
                f"?query={quote(query)}&locations={quote(location)}&queryDerived=true")
    return f"https://www.foundit.in/search/{slug(query)}-jobs?query={quote(query)}"


def dump(name, data):
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False, default=str)
    print(f"   💾 {path}")


async def shot(page, name):
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, name)
    try:
        await page.screenshot(path=path)
        print(f"   📸 {path}")
    except Exception as e:
        print(f"   screenshot failed: {e}")


async def srp_summary(page):
    return await page.evaluate(r"""() => {
        const vis = el => {
            const r = el.getBoundingClientRect();
            return r.width > 0 && r.height > 0;
        };
        const text = (document.body ? document.body.innerText : '') || '';
        const total = (text.match(/Any \(([\d.,k]+) Jobs?\)/i) || [])[1] || '';
        const showing = (text.match(/Showing ([\d,]+) Results/i) || [])[1] || '';
        const btns = [...document.querySelectorAll('#applyBtn')].filter(vis).map(b => (b.innerText || '').trim());
        const cards = [...document.querySelectorAll('.job-card')].map(c => {
            const t = c.querySelector('h2.jobCardTitle a, h2 a');
            return {title: t ? (t.innerText || '').trim().slice(0, 80) : '',
                    href: t ? t.href : ''};
        });
        const filters = [...document.querySelectorAll('[class*="filter"], [class*="Filter"]')]
            .filter(vis).map(e => (e.innerText || '').trim().slice(0, 120)).filter(Boolean).slice(0, 12);
        return {
            url: location.href, title: document.title,
            total, showing, cards: cards.length,
            hrefs: cards.map(c => c.href).filter(Boolean),
            quick: btns.filter(t => /quick/i.test(t)).length,
            applyNow: btns.filter(t => /^apply now/i.test(t)).length,
            other: btns.filter(t => !/quick|apply now/i.test(t)).length,
            firstCards: cards.slice(0, 5),
            filters,
        };
    }""")


async def phase_search(page):
    print("\n=== PHASE search variants ===")
    variants = [
        ("baseline java developer / Bengaluru", "java developer", "Bengaluru / Bangalore"),
        ("java / Bengaluru", "java", "Bengaluru / Bangalore"),
        ("java developer / ALL INDIA", "java developer", ""),
        ("react developer / Bengaluru", "react developer", "Bengaluru / Bangalore"),
        ("full stack developer / Bengaluru", "full stack developer", "Bengaluru / Bangalore"),
        ("software engineer / Bengaluru", "software engineer", "Bengaluru / Bangalore"),
        ("backend developer / Bengaluru", "backend developer", "Bengaluru / Bangalore"),
        ("spring boot / Bengaluru", "spring boot", "Bengaluru / Bangalore"),
        ("node js developer / Bengaluru", "node js developer", "Bengaluru / Bangalore"),
        ("mern stack developer / Bengaluru", "mern stack developer", "Bengaluru / Bangalore"),
        ("java developer react (space) / Bengaluru", "java developer react", "Bengaluru / Bangalore"),
        ("java developer, react developer (comma) / Bengaluru", "java developer, react developer", "Bengaluru / Bangalore"),
        ("java developer OR react developer / Bengaluru", "java developer OR react developer", "Bengaluru / Bangalore"),
        ("java developer, backend developer (comma) / Bengaluru", "java developer, backend developer", "Bengaluru / Bangalore"),
        ("java developer OR backend developer / Bengaluru", "java developer OR backend developer", "Bengaluru / Bangalore"),
        ("java developer backend developer (space) / Bengaluru", "java developer backend developer", "Bengaluru / Bangalore"),
        ("java developer, backend developer, full stack developer (comma) / Bengaluru", "java developer, backend developer, full stack developer", "Bengaluru / Bangalore"),
        ("java developer / Bengaluru+Pune", "java developer", "Bengaluru / Bangalore, Pune"),
    ]
    rows = []
    for label, query, loc in variants:
        url = search_url(query, loc)
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=45000)
            await asyncio.sleep(4.5)
            row = await srp_summary(page)
        except Exception as e:
            row = {"error": str(e), "url": url}
        row.update({"label": label, "query": query, "location": loc})
        rows.append(row)
        print(f"   [{label}] total={row.get('total')} showing={row.get('showing')} "
              f"cards={row.get('cards')} quick={row.get('quick')} applyNow={row.get('applyNow')} other={row.get('other')}")
    dump("search_variants.json", rows)


EDIT_COLLECT_JS = r"""() => {
    const vis = el => {
        const r = el.getBoundingClientRect();
        const s = getComputedStyle(el);
        return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
    };
    const isEdit = el => {
        const cls = (el.className || '').toString();
        const aria = (el.getAttribute('aria-label') || '') + ' ' + (el.getAttribute('title') || '');
        const txt = (el.innerText || '').trim();
        return /edit|pencil|update/i.test(cls + ' ' + aria) || /^(edit|update)$/i.test(txt);
    };
    const all = [...document.querySelectorAll('span, button, a, i, div, svg')].filter(e => vis(e) && isEdit(e));
    // Keep only the innermost matching element for each subtree.
    const kept = all.filter(e => !all.some(o => o !== e && e.contains(o)));
    return kept.slice(0, 30).map((e, i) => {
        let section = '';
        let p = e;
        for (let d = 0; d < 8 && p; d++, p = p.parentElement) {
            const t = (p.innerText || '').trim();
            if (t.length > 3 && t.length < 300) { section = t.slice(0, 160); break; }
        }
        return {i, tag: e.tagName.toLowerCase(), cls: (e.className || '').toString().slice(0, 120),
                aria: e.getAttribute('aria-label') || '', title: e.getAttribute('title') || '',
                text: (e.innerText || '').trim().slice(0, 60), section};
    });
}"""

CLICK_EDIT_JS = r"""(idx) => {
    const vis = el => {
        const r = el.getBoundingClientRect();
        const s = getComputedStyle(el);
        return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
    };
    const isEdit = el => {
        const cls = (el.className || '').toString();
        const aria = (el.getAttribute('aria-label') || '') + ' ' + (el.getAttribute('title') || '');
        const txt = (el.innerText || '').trim();
        return /edit|pencil|update/i.test(cls + ' ' + aria) || /^(edit|update)$/i.test(txt);
    };
    const all = [...document.querySelectorAll('span, button, a, i, div, svg')].filter(e => vis(e) && isEdit(e));
    const kept = all.filter(e => !all.some(o => o !== e && e.contains(o)));
    const el = kept[idx];
    if (!el) return null;
    el.scrollIntoView({block: 'center'});
    el.click();
    return {idx, cls: (el.className || '').toString().slice(0, 120), text: (el.innerText || '').trim().slice(0, 60)};
}"""

MODAL_DUMP_JS = r"""() => {
    const vis = el => {
        const r = el.getBoundingClientRect();
        const s = getComputedStyle(el);
        return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
    };
    const roots = [...document.querySelectorAll('[role="dialog"], [class*="modal"], [class*="Modal"], [class*="drawer"], [class*="Drawer"], [class*="popup"], [class*="Popup"]')]
        .filter(vis);
    if (!roots.length) return {none: true};
    const root = roots.sort((a, b) => ((b.innerText || '').length) - ((a.innerText || '').length))[0];
    const fields = [...root.querySelectorAll('input, select, textarea')].filter(vis).map(f => {
        const lbl = f.closest('label') || (f.id ? document.querySelector('label[for="' + f.id + '"]') : null);
        return {
            tag: f.tagName.toLowerCase(), type: f.type || '', id: f.id || '', name: f.name || '',
            placeholder: f.placeholder || '', value: f.value || '',
            maxLength: f.maxLength,
            label: lbl ? (lbl.innerText || '').trim().slice(0, 200) : '',
            options: f.tagName === 'SELECT' ? [...f.options].map(o => ({v: o.value, t: (o.text || '').trim()})) : undefined,
        };
    });
    const buttons = [...root.querySelectorAll('button, a[role="button"], input[type="submit"]')].filter(vis)
        .map(b => ({text: (b.innerText || b.value || '').trim().slice(0, 60), cls: (b.className || '').toString().slice(0, 120),
                    id: b.id || '', disabled: !!b.disabled}));
    return {
        cls: (root.className || '').toString().slice(0, 200),
        text: (root.innerText || '').trim().slice(0, 4000),
        html: root.outerHTML.slice(0, 12000),
        fields, buttons,
    };
}"""

CLOSE_MODAL_JS = r"""() => {
    const vis = el => {
        const r = el.getBoundingClientRect();
        const s = getComputedStyle(el);
        return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
    };
    const roots = [...document.querySelectorAll('[role="dialog"], [class*="modal"], [class*="Modal"], [class*="drawer"], [class*="Drawer"]')].filter(vis);
    for (const root of roots) {
        const btn = [...root.querySelectorAll('button, [role="button"], span, a, svg')].find(b => {
            if (!vis(b)) return false;
            const t = (b.innerText || '').trim();
            const aria = (b.getAttribute('aria-label') || '') + ' ' + (b.getAttribute('title') || '');
            const cls = (b.className || '').toString();
            return /^(close|cancel|×|x)$/i.test(t) || /close|cancel/i.test(aria) || /close/i.test(cls);
        });
        if (btn) { btn.click(); return {closed: true}; }
    }
    const esc = new KeyboardEvent('keydown', {key: 'Escape', code: 'Escape', keyCode: 27, bubbles: true});
    document.dispatchEvent(esc);
    return {closed: false, escape: true};
}"""


async def phase_profile(page):
    print("\n=== PHASE profile audit ===")
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(5)
    facts = await page.evaluate(r"""() => {
        const text = (document.body ? document.body.innerText : '') || '';
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const interesting = [...text.matchAll(/.{0,120}(notice period|last working|lwd|joining|salary|verified|verify).{0,160}/gi)]
            .map(m => m[0].replace(/\s+/g, ' ')).slice(0, 40);
        return {
            url: location.href, title: document.title,
            bodyText: text.slice(0, 8000),
            interesting,
            localStorageKeys: Object.keys(localStorage || {}),
            sessionStorageKeys: Object.keys(sessionStorage || {}),
        };
    }""")
    dump("profile_facts.json", facts)
    print(f"   url: {facts.get('url')}")
    print("   interesting:", json.dumps(facts.get("interesting"), indent=1)[:3000])

    edits = await page.evaluate(EDIT_COLLECT_JS)
    dump("profile_edit_controls.json", edits)
    print(f"   edit controls: {len(edits)}")
    for e in edits[:15]:
        print(f"     [{e['i']}] {e['tag']} cls={e['cls'][:60]!r} aria={e['aria']!r} text={e['text']!r} section={e['section'][:80]!r}")

    # Open each edit control, dump the form, close. Cap at 12 to stay quick.
    modals = []
    for idx in range(min(len(edits), 12)):
        clicked = await page.evaluate(CLICK_EDIT_JS, idx)
        if not clicked:
            continue
        await asyncio.sleep(2.5)
        modal = await page.evaluate(MODAL_DUMP_JS)
        modal["_edit"] = clicked
        modal["_index"] = idx
        modals.append(modal)
        fields_desc = [(f.get('tag'), f.get('type'), f.get('label') or f.get('placeholder') or f.get('name'))
                       for f in modal.get('fields', [])]
        print(f"   [{idx}] opened {clicked.get('text')!r} ({clicked.get('cls','')[:50]}) -> "
              f"none={modal.get('none')} fields={fields_desc[:10]}")
        await shot(page, f"profile_modal_{idx}.png")
        await page.evaluate(CLOSE_MODAL_JS)
        await asyncio.sleep(1.2)
    dump("profile_modals.json", modals)


async def phase_profile_deep(page):
    """Hover the work-experience card, dump edit controls incl. hidden ones."""
    print("\n=== PHASE profile deep ===")
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(5)
    try:
        html = await page.content()
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(os.path.join(OUT_DIR, "profile_page.html"), "w", encoding="utf-8") as f:
            f.write(html)
        print(f"   💾 profile_page.html ({len(html)} chars)")
    except Exception as e:
        print(f"   html dump failed: {e}")

    before = await page.evaluate(r"""() => {
        const out = [];
        const all = [...document.querySelectorAll('*')];
        for (const el of all) {
            const cls = (el.className || '').toString();
            const aria = (el.getAttribute('aria-label') || '') + ' ' + (el.getAttribute('title') || '');
            if (!/edit|pencil|update/i.test(cls + ' ' + aria)) continue;
            const r = el.getBoundingClientRect();
            out.push({tag: el.tagName.toLowerCase(), cls: cls.slice(0,140), aria,
                      text: (el.innerText || '').trim().slice(0,80),
                      w: Math.round(r.width), h: Math.round(r.height),
                      display: getComputedStyle(el).display, opacity: getComputedStyle(el).opacity,
                      parentText: (el.parentElement ? el.parentElement.innerText : '').trim().slice(0,120)});
        }
        return out.slice(0, 40);
    }""")
    dump("profile_deep_edit_elements_before_hover.json", before)
    print(f"   edit-ish elements before hover: {len(before)}")
    for e in before[:15]:
        print(f"     {e['tag']} cls={e['cls'][:60]!r} aria={e['aria']!r} w={e['w']} h={e['h']} disp={e['display']} op={e['opacity']} parent={e['parentText'][:60]!r}")

    # Hover the EverBridge work-experience card.
    hovered = await page.evaluate(r"""() => {
        const els = [...document.querySelectorAll('*')].filter(e =>
            (e.innerText || '').includes('Notice Period') && e.children.length && e.innerText.length < 4000);
        const card = els[els.length - 1] || els[0];
        if (!card) return null;
        card.scrollIntoView({block: 'center'});
        for (const type of ['mouseover', 'mouseenter', 'mousemove']) {
            card.dispatchEvent(new MouseEvent(type, {bubbles: true, view: window}));
        }
        return {tag: card.tagName, cls: (card.className || '').toString().slice(0, 160),
                text: (card.innerText || '').slice(0, 200)};
    }""")
    print(f"   hover target: {hovered}")
    await asyncio.sleep(2.5)

    after = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        return [...document.querySelectorAll('*')].filter(e => {
            const cls = (e.className || '').toString();
            const aria = (e.getAttribute('aria-label') || '') + ' ' + (e.getAttribute('title') || '');
            return /edit|pencil|update/i.test(cls + ' ' + aria) && vis(e);
        }).slice(0, 30).map(e => ({tag: e.tagName.toLowerCase(), cls: (e.className || '').toString().slice(0,140),
                                  aria: e.getAttribute('aria-label') || '', text: (e.innerText || '').trim().slice(0,80),
                                  parentText: (e.parentElement ? e.parentElement.innerText : '').trim().slice(0,120)}));
    }""")
    dump("profile_deep_edit_elements_after_hover.json", after)
    print(f"   visible edit-ish elements after hover: {len(after)}")
    for e in after[:15]:
        print(f"     {e['tag']} cls={e['cls'][:60]!r} aria={e['aria']!r} text={e['text']!r} parent={e['parentText'][:60]!r}")

    # Dump the notice-period card subtree.
    subtree = await page.evaluate(r"""() => {
        const el = [...document.querySelectorAll('*')].find(e =>
            (e.innerText || '').includes('Notice Period: 30 days') && e.children.length < 8);
        if (!el) return null;
        let root = el;
        for (let i = 0; i < 6 && root.parentElement; i++) root = root.parentElement;
        return {text: (root.innerText || '').slice(0, 1500), html: root.outerHTML.slice(0, 20000)};
    }""")
    dump("profile_notice_subtree.json", subtree)


SECTION_EDIT_JS = r"""() => {
    const vis = el => {
        const r = el.getBoundingClientRect();
        const s = getComputedStyle(el);
        return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
    };
    const btns = [...document.querySelectorAll('button[id^="SECTION_EDIT"], [id*="SECTION_EDIT"]')].filter(vis);
    return btns.map((b, i) => {
        let root = b;
        for (let d = 0; d < 10 && root.parentElement; d++) {
            root = root.parentElement;
            const t = (root.innerText || '').trim();
            if (t.length > 20) break;
        }
        return {i, id: b.id, text: (b.innerText || '').trim().slice(0, 40),
                section: ((root.innerText || '').trim().slice(0, 180))};
    });
}"""

CLICK_SECTION_EDIT_JS = r"""(idx) => {
    const vis = el => {
        const r = el.getBoundingClientRect();
        const s = getComputedStyle(el);
        return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
    };
    const btns = [...document.querySelectorAll('button[id^="SECTION_EDIT"], [id*="SECTION_EDIT"]')].filter(vis);
    const b = btns[idx];
    if (!b) return null;
    b.scrollIntoView({block: 'center'});
    b.click();
    return {idx, id: b.id};
}"""


async def phase_profile_sections(page):
    print("\n=== PHASE profile sections ===")
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(5)
    current = await page.evaluate(r"""() => {
        const text = (document.body ? document.body.innerText : '') || '';
        return {url: location.href, title: document.title, bodyText: text};
    }""")
    dump("profile_current_text.json", current)
    btns = await page.evaluate(SECTION_EDIT_JS)
    dump("profile_section_edit_buttons.json", btns)
    print(f"   section edit buttons: {len(btns)}")
    for b in btns:
        print(f"     [{b['i']}] id={b['id']} section={b['section'][:100]!r}")

    results = []
    for idx in range(len(btns)):
        clicked = await page.evaluate(CLICK_SECTION_EDIT_JS, idx)
        if not clicked:
            continue
        await asyncio.sleep(3)
        modal = await page.evaluate(MODAL_DUMP_JS)
        modal["_clicked"] = clicked
        modal["_index"] = idx
        results.append(modal)
        fields = [(f.get('tag'), f.get('type'), f.get('label') or f.get('placeholder') or f.get('name'), f.get('value'))
                  for f in modal.get('fields', [])]
        print(f"\n   --- section [{idx}] ---")
        print(f"   modal text: {(modal.get('text') or '')[:800]!r}")
        print(f"   fields: {fields[:30]}")
        print(f"   buttons: {modal.get('buttons')}")
        await shot(page, f"section_modal_{idx}.png")
        await page.evaluate(CLOSE_MODAL_JS)
        await asyncio.sleep(1.5)
    dump("profile_section_modals.json", results)


async def phase_notice_options(page):
    """Open the EverBridge work-experience edit modal and inspect Notice Period."""
    print("\n=== PHASE notice options ===")
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(5)
    btns = await page.evaluate(SECTION_EDIT_JS)
    # Find the edit button whose section text is the current EverBridge entry.
    target = None
    for b in btns:
        s = (b.get("section") or "")
        if "EverBridge" in s and "Notice Period" in s:
            target = b
            break
    if not target:
        print("   ⚠️ EverBridge edit button not found")
        return
    print(f"   opening section [{target['i']}]: {target['section'][:120]!r}")
    await page.evaluate(CLICK_SECTION_EDIT_JS, target["i"])
    await asyncio.sleep(3)

    info = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const inputs = [...document.querySelectorAll('input')].filter(vis);
        const np = inputs.find(i => /notice/i.test((i.placeholder||'') + (i.name||'') + (i.id||'') +
            (i.getAttribute('aria-label')||'') + ((i.closest('label')||{}).innerText||'')));
        if (!np) return {found: false, inputs: inputs.map(i => ({ph: i.placeholder, name: i.name, id: i.id, val: i.value}))};
        const info = {
            found: true, id: np.id, name: np.name, placeholder: np.placeholder,
            value: np.value, readOnly: np.readOnly, disabled: np.disabled,
            aria: np.getAttribute('aria-label'), role: np.getAttribute('role'),
            autocomplete: np.getAttribute('autocomplete'),
            parentHtml: np.closest('div') ? np.closest('div').outerHTML.slice(0, 3000) : np.outerHTML,
        };
        np.scrollIntoView({block: 'center'});
        const chev = np.parentElement ? np.parentElement.querySelector('.cursor-pointer, svg') : null;
        if (chev) chev.click(); else np.click();
        return info;
    }""")
    print(f"   notice input: {json.dumps({k: v for k, v in info.items() if k != 'parentHtml'}, indent=1)}")
    await asyncio.sleep(1.5)

    options = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const out = [];
        const push = t => { t = (t || '').trim(); if (t && t.length < 80 && !out.includes(t)) out.push(t); };
        for (const el of [...document.querySelectorAll('li, [role="option"], [class*="option"], [class*="Option"], [class*="dropdown"], [class*="Dropdown"], [class*="menu"], [class*="Menu"]')].filter(vis)) {
            const t = (el.innerText || '').trim();
            if (t && t.length < 80) push(t);
        }
        // Anything that looks like a notice-period choice anywhere in the DOM.
        for (const el of [...document.querySelectorAll('body *')].filter(vis)) {
            const t = (el.innerText || '').trim();
            if (/^(immediate|serving notice|\d+\s*(day|days|week|weeks|month|months))$/i.test(t)) push(t);
        }
        return out.slice(0, 120);
    }""")
    dump("notice_period_options.json", {"input": info, "options": options})
    print(f"   options: {options}")

    dom = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const labels = ['15 days', '30 days', 'Serving Notice Period', 'Immediately available'];
        const hits = [];
        for (const label of labels) {
            const el = [...document.querySelectorAll('body *')].find(e => vis(e) &&
                (e.innerText || '').trim() === label && e.children.length === 0);
            if (!el) continue;
            const chain = [];
            let p = el;
            for (let i = 0; i < 4 && p; i++, p = p.parentElement) {
                chain.push({tag: p.tagName.toLowerCase(), cls: (p.className || '').toString().slice(0, 120),
                            role: p.getAttribute('role') || '', text: (p.innerText || '').trim().slice(0, 120)});
            }
            hits.push({label, chain});
        }
        // Common ancestor container of the option elements.
        const optionEls = [...document.querySelectorAll('body *')].filter(e => vis(e) &&
            /^(immediate(ly)? available|serving notice period|\d+ (day|days|month|months))$/i.test((e.innerText || '').trim()) &&
            e.children.length === 0);
        let containerHtml = '';
        if (optionEls.length) {
            let anc = optionEls[0].parentElement;
            for (let i = 0; i < 5 && anc; i++, anc = anc.parentElement) {
                if (optionEls.every(o => anc.contains(o))) break;
            }
            if (anc) containerHtml = anc.outerHTML.slice(0, 15000);
        }
        return {hits, containerHtml, optionCount: optionEls.length};
    }""")
    dump("notice_period_dropdown_dom.json", dom)
    print(f"   dropdown option elements: {dom.get('optionCount')}")
    for h in dom.get("hits", []):
        print(f"     {h['label']}: " + " <- ".join(f"{c['tag']}.{c['cls'][:40]}" for c in h["chain"]))

    await shot(page, "notice_period_dropdown.png")
    await page.evaluate(CLOSE_MODAL_JS)


async def _pick_lwd_date(page, target):
    """Navigate the foundit LWD calendar to target date and click the day."""
    import calendar as _cal
    from datetime import date
    for _ in range(4):
        shown = await page.evaluate("() => (document.querySelector('#current-month') || {}).innerText || ''")
        if not shown:
            return {"ok": False, "reason": "no month label"}
        try:
            mon_name, year_s = shown.strip().split()
            month_num = list(_cal.month_name).index(mon_name)
            shown_ym = (int(year_s), month_num)
        except Exception:
            return {"ok": False, "reason": f"bad month label {shown!r}"}
        target_ym = (target.year, target.month)
        if shown_ym == target_ym:
            break
        sel = '.next-month' if shown_ym < target_ym else '.prev-month'
        rect = await page.evaluate("""(sel) => {
            const el = document.querySelector(sel);
            if (!el) return null;
            const r = el.getBoundingClientRect();
            return {x: r.x + r.width / 2, y: r.y + r.height / 2};
        }""", sel)
        if not rect:
            return {"ok": False, "reason": f"no {sel}"}
        await page.mouse.click(rect['x'], rect['y'])
        await asyncio.sleep(0.7)
    cell = await page.evaluate("""(day) => {
        const tds = [...document.querySelectorAll('#calendar-body td')];
        const hit = tds.find(td => (td.innerText || '').trim() === String(day) &&
            !/pointer-events-none/.test(td.className || '') && !/!opacity-0/.test(td.className || ''));
        if (!hit) return null;
        const r = hit.getBoundingClientRect();
        return {x: r.x + r.width / 2, y: r.y + r.height / 2, cls: (hit.className || '').toString().slice(0, 120)};
    }""", target.day)
    if not cell:
        return {"ok": False, "reason": f"day {target.day} not selectable"}
    at_point = await page.evaluate("""([x, y]) => {
        const el = document.elementFromPoint(x, y);
        if (!el) return null;
        return {tag: el.tagName.toLowerCase(), text: (el.innerText || '').trim().slice(0, 40),
                cls: (el.className || '').toString().slice(0, 120)};
    }""", [cell['x'], cell['y']])
    await page.mouse.click(cell['x'], cell['y'])
    await asyncio.sleep(0.8)
    value = await page.evaluate("""() => {
        const inp = [...document.querySelectorAll('input')].find(i => /last working/i.test(i.placeholder || ''));
        const cal = document.querySelector('#current-month');
        return {input: inp ? inp.value : null, calendarOpen: !!cal,
                hidden: [...document.querySelectorAll('input[type="hidden"]')].map(i => ({n: i.name, v: i.value})).slice(0, 10)};
    }""")
    return {"ok": True, "date": target.isoformat(), "cell": cell, "elementAtPoint": at_point, "after": value}


async def phase_notice_mouse_test(page):
    """Open the notice dropdown and pick an option with a trusted mouse click."""
    print("\n=== PHASE notice mouse test ===")
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(5)
    btns = await page.evaluate(SECTION_EDIT_JS)
    target = next((b for b in btns if "EverBridge" in (b.get("section") or "") and "Notice Period" in (b.get("section") or "")), None)
    if not target:
        print("   ⚠️ EverBridge edit button not found")
        return
    await page.evaluate(CLICK_SECTION_EDIT_JS, target["i"])
    await asyncio.sleep(3)
    await page.evaluate("(v) => { window.__PROBE_NOTICE__ = v; }",
                        os.getenv('PROBE_NOTICE_OPTION', 'Serving Notice Period'))
    opened = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const np = [...document.querySelectorAll('input#notice')].find(vis);
        if (!np) return {ok: false};
        (np.parentElement.querySelector('.cursor-pointer, svg') || np).click();
        return {ok: true, current: np.value};
    }""")
    print(f"   dropdown open: {opened}")
    await asyncio.sleep(1.2)
    rect = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const want = (window.__PROBE_NOTICE__ || 'Serving Notice Period');
        const li = [...document.querySelectorAll('li')].find(e => vis(e) && (e.innerText || '').trim() === want);
        if (!li) return null;
        const r = li.getBoundingClientRect();
        return {x: r.x + r.width / 2, y: r.y + r.height / 2, w: r.width, h: r.height, want};
    }""")
    print(f"   option rect: {rect}")
    if rect:
        await page.mouse.click(rect["x"], rect["y"])
        await asyncio.sleep(1.5)
    after = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const np = [...document.querySelectorAll('input#notice')].find(vis);
        return {value: np ? np.value : null};
    }""")
    print(f"   notice input after mouse click: {after}")

    fields = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        return [...document.querySelectorAll('input, select, textarea')].filter(vis).map(f => {
            const lbl = f.closest('label') || (f.id ? document.querySelector('label[for="' + f.id + '"]') : null);
            let groupLabel = '';
            let p = f.parentElement;
            for (let i = 0; i < 5 && p; i++, p = p.parentElement) {
                const t = (p.innerText || '').trim();
                if (t && t.length < 200) { groupLabel = t.replace(/\s+/g, ' ').slice(0, 160); break; }
            }
            return {
                tag: f.tagName.toLowerCase(), type: f.type || '', id: f.id || '', name: f.name || '',
                placeholder: f.placeholder || '', value: f.value || '', readOnly: f.readOnly,
                maxLength: f.maxLength, label: lbl ? (lbl.innerText || '').trim().slice(0, 160) : '',
                groupLabel,
                options: f.tagName === 'SELECT' ? [...f.options].map(o => ({v: o.value, t: (o.text || '').trim()})) : undefined,
                html: f.outerHTML.slice(0, 800),
            };
        });
    }""")
    dump("lwd_modal_fields.json", fields)
    for f in fields:
        print(f"   field: {f['tag']} type={f['type']!r} id={f['id']!r} name={f['name']!r} ph={f['placeholder']!r} val={f['value']!r} ro={f['readOnly']} label={f['label']!r} group={f['groupLabel'][:70]!r} opts={f.get('options')}")

    lwd_open = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const inp = [...document.querySelectorAll('input')].find(i => vis(i) && /last working/i.test(i.placeholder || ''));
        if (!inp) return {found: false};
        inp.scrollIntoView({block: 'center'});
        const chev = inp.parentElement.querySelector('.cursor-pointer, svg');
        const fire = el => {
            if (!el) return;
            if (typeof el.click === 'function') el.click();
            else el.dispatchEvent(new MouseEvent('click', {bubbles: true, view: window}));
        };
        fire(inp);
        if (chev) fire(chev);
        return {found: true, html: inp.parentElement.outerHTML.slice(0, 2000)};
    }""")
    print(f"   LWD input: {lwd_open}")
    await asyncio.sleep(1.5)
    cal = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const header = [...document.querySelectorAll('body *')].find(e => vis(e) &&
            /^(January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}$/i.test((e.innerText || '').trim()));
        if (!header) return {found: false};
        let root = header;
        let best = null;
        for (let i = 0; i < 8 && root.parentElement; i++) {
            root = root.parentElement;
            const days = [...root.querySelectorAll('*')].filter(e => vis(e) && e.children.length === 0 && /^\d{1,2}$/.test((e.innerText || '').trim()));
            if (days.length >= 20) { best = {root, days}; break; }
        }
        if (!best) return {found: false, header: (header.innerText || '').trim()};
        const {root: r, days} = best;
        const cells = days.map(e => {
            const b = e.closest('button, [role="button"], [class*="day"], [class*="Day"]') || e;
            const r2 = b.getBoundingClientRect();
            const cls = (b.className || '').toString();
            return {d: (e.innerText || '').trim(), tag: b.tagName.toLowerCase(), cls: cls.slice(0, 120),
                    aria: b.getAttribute('aria-label') || '', disabled: /disabled/i.test(cls) || b.getAttribute('aria-disabled') === 'true' || b.disabled === true,
                    x: r2.x + r2.width / 2, y: r2.y + r2.height / 2};
        });
        return {found: true, cls: (r.className || '').toString().slice(0, 200), text: (r.innerText || '').slice(0, 600),
                html: r.outerHTML.slice(0, 12000), cells};
    }""")
    dump("lwd_datepicker_dom.json", cal)
    print(f"   datepicker found={cal.get('found')} cls={cal.get('cls')!r}")
    print(f"   text: {(cal.get('text') or '')[:400]!r}")
    print(f"   cells: {[(c['d'], 'x' if c['disabled'] else '', c['tag'], c['x'], c['y']) for c in cal.get('cells', [])][:42]}")

    from datetime import date, timedelta
    js_pick = await page.evaluate("""(day) => {
        const td = [...document.querySelectorAll('#calendar-body td')].find(td =>
            (td.innerText || '').trim() === String(day) &&
            !/pointer-events-none/.test(td.className || '') && !/!opacity-0/.test(td.className || ''));
        if (!td) return {ok: false};
        td.click();
        const inp = [...document.querySelectorAll('input')].find(i => /last working/i.test(i.placeholder || ''));
        return {ok: true, input: inp ? inp.value : null, calendarOpen: !!document.querySelector('#current-month')};
    }""", (date.today() + timedelta(days=14)).day)
    print(f"   LWD JS click test: {js_pick}")
    lwd_pick = await _pick_lwd_date(page, date.today() + timedelta(days=14))
    print(f"   LWD pick (+14): {lwd_pick}")

    save_rect = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const btns = [...document.querySelectorAll('button')].filter(b => vis(b) && /^save$/i.test((b.innerText || '').trim()));
        if (!btns.length) return null;
        const b = btns[btns.length - 1];
        b.scrollIntoView({block: 'center'});
        const r = b.getBoundingClientRect();
        return {x: r.x + r.width / 2, y: r.y + r.height / 2, text: (b.innerText || '').trim()};
    }""")
    print(f"   save rect: {save_rect}")
    if save_rect:
        await page.mouse.click(save_rect["x"], save_rect["y"])
    await asyncio.sleep(4)
    verify = await page.evaluate(r"""() => {
        const text = (document.body ? document.body.innerText : '') || '';
        const m = text.match(/Notice Period:\s*([^\n•]+)/i) || text.match(/Notice period\s*\n\s*([^\n]+)/i);
        const modal = [...document.querySelectorAll('[role="dialog"], [class*="modal"], [class*="Modal"]')]
            .filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; });
        const snippets = [...text.matchAll(/.{0,60}notice.{0,100}/gi)].map(x => x[0].replace(/\s+/g, ' ')).slice(0, 10);
        return {noticeText: m ? m[1].trim() : '', modalOpen: modal.length, snippets,
                modalText: modal.map(e => (e.innerText || '').trim().slice(0, 300)).filter(Boolean).slice(0, 2)};
    }""")
    print(f"   after mouse save: {json.dumps(verify, indent=1)[:1500]}")
    dump("notice_mouse_test.json", {"opened": opened, "rect": rect, "after": after,
                                   "save_rect": save_rect, "verify": verify})
    await page.evaluate(CLOSE_MODAL_JS)


async def phase_notice_set_test(page):
    """Open the EverBridge edit modal, pick '15 days', intercept Save."""
    print("\n=== PHASE notice set test (save aborted) ===")
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(5)
    btns = await page.evaluate(SECTION_EDIT_JS)
    target = next((b for b in btns if "EverBridge" in (b.get("section") or "") and "Notice Period" in (b.get("section") or "")), None)
    if not target:
        print("   ⚠️ EverBridge edit button not found")
        return
    await page.evaluate(CLICK_SECTION_EDIT_JS, target["i"])
    await asyncio.sleep(3)

    payloads = []
    responses = []

    async def _route(route, request):
        if request.method in ("POST", "PUT", "PATCH"):
            entry = {"method": request.method, "url": request.url, "post": (request.post_data or "")[:3000]}
            payloads.append(entry)
            print(f"   🛑 intercepted {request.method} {request.url}")
            print(f"      body: {entry['post'][:900]}")
            await route.abort()
            return
        await route.continue_()

    await page.route("**/*", _route)
    try:
        before = await page.evaluate(r"""() => {
            const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
            const np = [...document.querySelectorAll('input#notice')].find(vis);
            return np ? {value: np.value, readOnly: np.readOnly} : null;
        }""")
        print(f"   notice before: {before}")
        opened = await page.evaluate(r"""() => {
            const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
            const np = [...document.querySelectorAll('input#notice')].find(vis);
            if (!np) return {ok: false};
            (np.parentElement.querySelector('.cursor-pointer, svg') || np).click();
            return {ok: true};
        }""")
        print(f"   dropdown open: {opened}")
        await asyncio.sleep(1.2)
        picked = await page.evaluate(r"""() => {
            const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
            const li = [...document.querySelectorAll('li')].find(e => vis(e) && (e.innerText || '').trim() === '15 days');
            if (!li) return {ok: false};
            li.scrollIntoView({block: 'center'});
            li.click();
            const np = [...document.querySelectorAll('input#notice')].find(vis);
            return {ok: true, inputAfter: np ? np.value : null};
        }""")
        print(f"   pick 15 days: {picked}")
        await asyncio.sleep(1.0)
        after = await page.evaluate(r"""() => {
            const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
            const np = [...document.querySelectorAll('input#notice')].find(vis);
            return np ? np.value : null;
        }""")
        print(f"   notice input after pick: {after!r}")

        save = await page.evaluate(r"""() => {
            const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
            const btns = [...document.querySelectorAll('button')].filter(b => vis(b) && /^save$/i.test((b.innerText || '').trim()));
            if (!btns.length) return null;
            const info = btns.map(b => ({text: (b.innerText||'').trim(), disabled: !!b.disabled, cls: (b.className||'').toString().slice(0,100)}));
            btns[btns.length - 1].scrollIntoView({block: 'center'});
            btns[btns.length - 1].click();
            return {clicked: true, buttons: info};
        }""")
        print(f"   save click: {save}")
        await asyncio.sleep(4)
        state = await page.evaluate(r"""() => {
            const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
            const text = (document.body ? document.body.innerText : '') || '';
            const modal = [...document.querySelectorAll('[role="dialog"], [class*="modal"], [class*="Modal"]')].filter(vis);
            return {
                modalOpen: modal.length,
                modalText: modal.map(m => (m.innerText || '').trim().slice(0, 500)).filter(Boolean).slice(0, 3),
                errors: [...text.matchAll(/.{0,80}(required|invalid|error|went wrong).{0,100}/gi)].map(m => m[0].replace(/\s+/g, ' ')).slice(0, 10),
                noticeText: (text.match(/Notice Period:\s*([^\n•]+)/i) || [])[1] || '',
            };
        }""")
        print(f"   post-save state: {json.dumps(state, indent=1)[:2500]}")
    finally:
        try:
            await page.unroute("**/*", _route)
        except Exception:
            pass
        dump("notice_set_test_payloads.json", payloads)
        await page.evaluate(CLOSE_MODAL_JS)


async def phase_notice_read(page):
    """Open the current employment edit modal and read notice + LWD values."""
    print("\n=== PHASE notice read ===")
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(5)
    btns = await page.evaluate(SECTION_EDIT_JS)
    target = next((b for b in btns if "EverBridge" in (b.get("section") or "") and "Notice Period" in (b.get("section") or "")), None)
    if not target:
        print("   ⚠️ EverBridge edit button not found")
        return
    await page.evaluate(CLICK_SECTION_EDIT_JS, target["i"])
    await asyncio.sleep(3)
    vals = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const ins = [...document.querySelectorAll('input')].filter(vis);
        const pick = re => ins.filter(i => re.test((i.placeholder||'') + ' ' + (i.id||'') + ' ' + (i.name||'')))
            .map(i => ({ph: i.placeholder, id: i.id, name: i.name, value: i.value, ro: i.readOnly}));
        return {notice: pick(/notice/i), lwd: pick(/last working/i)};
    }""")
    dump("notice_read.json", vals)
    print(f"   values: {json.dumps(vals, indent=1)}")
    await page.evaluate(CLOSE_MODAL_JS)


async def phase_notice_task(page):
    """Run the real notice-period handler live for +14 then +15."""
    print("\n=== PHASE notice task (real handler) ===")
    from src.sentinel.agent import create_agent
    from src.sentinel import prompts
    agent = create_agent()
    agent._page = page
    agent._current_platform = "foundit"
    results = {}
    for label, prompt in (("14", prompts.FOUNDIT_NOTICE_PERIOD_14_TASK),
                          ("15", prompts.FOUNDIT_NOTICE_PERIOD_15_TASK)):
        agent._task_description = prompt
        print(f"\n--- running Foundit notice task +{label} ---")
        try:
            ok = await agent._handle_foundit_notice_period_task()
        except Exception as e:
            print(f"   handler error: {e}")
            ok = False
        results[label] = ok
        await asyncio.sleep(2)
    dump("notice_task_results.json", results)
    print(f"\n   notice task results: {results}")


async def _modal_count(page):
    return await page.evaluate(r"""() => [...document.querySelectorAll('[role="dialog"], [class*="modal"], [class*="Modal"]')]
        .filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; }).length""")


async def _ensure_no_modal(page):
    for _ in range(3):
        if await _modal_count(page) == 0:
            return
        await page.evaluate(CLOSE_MODAL_JS)
        await asyncio.sleep(1)
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(5)


async def _open_section(page, match_substrings):
    """Click the edit button whose section text is the smallest match."""
    fresh = await page.evaluate(SECTION_EDIT_JS)
    cands = [b for b in fresh
             if all(m.lower() in (b.get("section") or "").lower() for m in match_substrings)]
    cands.sort(key=lambda b: len(b.get("section") or ""))
    if not cands:
        return None
    await page.evaluate(CLICK_SECTION_EDIT_JS, cands[0]["i"])
    await asyncio.sleep(2.5)
    return cands[0]


async def _open_dropdown(page, placeholder_re):
    """Click the chevron of a select-like input and dump every option shape."""
    clicked = await page.evaluate(r"""([re]) => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const rx = new RegExp(re, 'i');
        const inp = [...document.querySelectorAll('input')].find(i => vis(i) &&
            rx.test((i.placeholder || '') + ' ' + (i.id || '') + ' ' + (i.name || '')));
        if (!inp) return {ok: false};
        const chev = inp.parentElement ? inp.parentElement.querySelector('.cursor-pointer, svg') : null;
        const fire = el => {
            if (!el) return;
            if (typeof el.click === 'function') el.click();
            else el.dispatchEvent(new MouseEvent('click', {bubbles: true, view: window}));
        };
        fire(chev || inp);
        return {ok: true, value: inp.value, placeholder: inp.placeholder, readOnly: inp.readOnly,
                parentHtml: (inp.parentElement ? inp.parentElement.outerHTML : inp.outerHTML).slice(0, 2500)};
    }""", [placeholder_re])
    await asyncio.sleep(1.2)
    opts = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const collect = sel => [...document.querySelectorAll(sel)].filter(vis)
            .map(e => (e.innerText || '').trim()).filter(t => t && t.length < 60);
        const uniq = arr => [...new Set(arr)].slice(0, 100);
        return {
            li: uniq(collect('li')),
            roleOption: uniq(collect('[role="option"]')),
            optionClass: uniq(collect('[class*="option"], [class*="Option"]')),
            checkboxLabels: uniq(collect('label')),
        };
    }""")
    return {"clicked": clicked, "options": opts}


async def phase_edit_options(page):
    """Open each section I need to edit and dump its dropdown options (read-only)."""
    print("\n=== PHASE edit options ===")
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(5)
    report = {}

    # --- B.Tech education ---
    await _ensure_no_modal(page)
    if await _open_section(page, ["Bachelor Of Technology"]):
        report['btech'] = {}
        report['btech']['specialization'] = await _open_dropdown(page, 'specialization')
        await _ensure_no_modal(page)
        await _open_section(page, ["Bachelor Of Technology"])
        report['btech']['university'] = await _open_dropdown(page, 'University')
        await _ensure_no_modal(page)

    # --- Job preferences locations ---
    if await _open_section(page, ["Job preferences"]):
        report['job_prefs'] = {'locations': await _open_dropdown(page, 'preferred locations')}
        await _ensure_no_modal(page)

    # --- Social link modal ---
    if await _open_section(page, ["Social Links"]):
        modal = await page.evaluate(MODAL_DUMP_JS)
        report['social_link'] = {'fields': modal.get('fields'), 'buttons': modal.get('buttons'),
                                 'text': modal.get('text')}
        await _ensure_no_modal(page)

    # --- Language modal ---
    if await _open_section(page, ["Add language"]):
        report['language'] = {'language': await _open_dropdown(page, 'Select value')}
        await _ensure_no_modal(page)

    # --- Fiserv work experience ---
    if await _open_section(page, ["Fiserv"]):
        report['fiserv'] = {'industry': await _open_dropdown(page, 'Industry')}
        await _ensure_no_modal(page)

    dump("edit_options.json", report)
    for k, v in report.items():
        print(f"\n--- {k} ---")
        print(json.dumps(v, indent=1)[:3500])


async def phase_edit_dom(page):
    """Dump full modal HTML + suggestion lists after typing (read-only)."""
    print("\n=== PHASE edit dom ===")
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(5)
    report = {}

    async def capture(name, section_match, action_js, action_arg=None):
        await _ensure_no_modal(page)
        if not await _open_section(page, section_match):
            report[name] = {"error": "section not found"}
            return
        try:
            res = await page.evaluate(action_js, action_arg) if action_arg is not None else await page.evaluate(action_js)
        except Exception as e:
            res = {"error": str(e)}
        await asyncio.sleep(1.5)
        modal = await page.evaluate(r"""() => {
            const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
            const roots = [...document.querySelectorAll('[role="dialog"], [class*="modal"], [class*="Modal"]')].filter(vis);
            const root = roots.sort((a, b) => ((b.innerText || '').length) - ((a.innerText || '').length))[0];
            if (!root) return {none: true};
            return {text: (root.innerText || '').slice(0, 3000), html: root.outerHTML.slice(0, 30000)};
        }""")
        report[name] = {"action": res, "modal": modal}
        await _ensure_no_modal(page)

    TYPE_JS = r"""([ph_re, text]) => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const rx = new RegExp(ph_re, 'i');
        const inp = [...document.querySelectorAll('input')].find(i => vis(i) && rx.test((i.placeholder || '') + ' ' + (i.id || '') + ' ' + (i.name || '')));
        if (!inp) return {ok: false};
        inp.focus();
        inp.click();
        const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value')?.set;
        if (setter) setter.call(inp, text); else inp.value = text;
        inp.dispatchEvent(new Event('input', {bubbles: true}));
        inp.dispatchEvent(new Event('change', {bubbles: true}));
        return {ok: true, value: inp.value};
    }"""

    await capture("btech_specialization", ["Bachelor Of Technology"], TYPE_JS, ["specialization", "computer"])
    await capture("btech_university", ["Bachelor Of Technology"], TYPE_JS, ["University", "Bhopal"])
    await capture("job_prefs_location", ["Job preferences"], TYPE_JS, ["preferred locations", "Delhi"])
    await capture("language", ["Add language"], TYPE_JS, ["Select value", "English"])
    await capture("fiserv_industry", ["Fiserv"], TYPE_JS, ["Industry", "Fintech"])
    await capture("social", ["Social Links"], r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        return [...document.querySelectorAll('input, button, [role="button"]')].filter(vis)
            .map(e => ({tag: e.tagName.toLowerCase(), id: e.id, ph: e.placeholder || '', text: (e.innerText || '').trim().slice(0, 40), cls: (e.className || '').toString().slice(0, 100)}));
    }""")

    dump("edit_dom.json", report)
    for k, v in report.items():
        print(f"\n--- {k} ---")
        print("action:", json.dumps(v.get("action"))[:500])
        print("text:", ((v.get("modal") or {}).get("text") or v.get("error") or "")[:500])


async def phase_location_probe(page):
    print("\n=== PHASE location probe ===")
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(5)
    await _ensure_no_modal(page)
    if not await _open_section(page, ["Job preferences"]):
        print("   ⚠️ job preferences not found")
        return
    rect = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const inp = [...document.querySelectorAll('input#locations')].find(vis);
        if (!inp) return null;
        inp.scrollIntoView({block: 'center'});
        const r = inp.getBoundingClientRect();
        return {x: r.x + r.width / 2, y: r.y + r.height / 2, w: r.width, h: r.height};
    }""")
    print(f"   location input rect: {rect}")
    if rect:
        await page.mouse.click(rect['x'], rect['y'])
    await asyncio.sleep(1.5)
    state = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const lists = [...document.querySelectorAll('ul, [role="listbox"], [role="option"], [class*="dropdown"], [class*="Dropdown"], [class*="select"], [class*="Select"], [class*="option"], [class*="Option"]')]
            .filter(vis).map(e => ({tag: e.tagName.toLowerCase(), cls: (e.className || '').toString().slice(0, 100),
                                    text: (e.innerText || '').trim().slice(0, 200)})).slice(0, 30);
        const cityish = [...document.querySelectorAll('body *')].filter(e => vis(e) && e.children.length === 0 &&
            /^(bengaluru|bangalore|delhi|new delhi|metro manila|ncr|hyderabad|pune|noida|mumbai)(\s*\/.*)?$/i.test((e.innerText || '').trim()))
            .map(e => ({tag: e.tagName.toLowerCase(), cls: (e.className || '').toString().slice(0, 100), text: (e.innerText || '').trim()})).slice(0, 30);
        return {lists, cityish};
    }""")
    dump("location_probe.json", {"rect": rect, "state": state})
    print(json.dumps(state, indent=1)[:2000])
    await _ensure_no_modal(page)


TYPE_JS = r"""([ph_re, text]) => {
    const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
    const rx = new RegExp(ph_re, 'i');
    const inp = [...document.querySelectorAll('input')].find(i => vis(i) && rx.test((i.placeholder || '') + ' ' + (i.id || '') + ' ' + (i.name || '')));
    if (!inp) return {ok: false};
    inp.focus();
    inp.click();
    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value')?.set;
    if (setter) setter.call(inp, text); else inp.value = text;
    inp.dispatchEvent(new Event('input', {bubbles: true}));
    inp.dispatchEvent(new Event('change', {bubbles: true}));
    return {ok: true, value: inp.value};
}"""


async def _rect_of(page, js, arg=None):
    return await page.evaluate(js, arg) if arg is not None else await page.evaluate(js)


async def _type_into(page, placeholder_re, text):
    return await page.evaluate(TYPE_JS, [placeholder_re, text])


async def _pick_li(page, text):
    rect = await page.evaluate(r"""(text) => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const norm = t => (t || '').replace(/\s+/g, ' ').trim().toLowerCase();
        const li = [...document.querySelectorAll('li')].find(e => vis(e) && norm(e.innerText) === norm(text));
        if (!li) return null;
        li.scrollIntoView({block: 'center'});
        const r = li.getBoundingClientRect();
        return {x: r.x + r.width / 2, y: r.y + r.height / 2, text: (li.innerText || '').trim()};
    }""", text)
    if rect:
        await page.mouse.click(rect['x'], rect['y'])
    return rect


async def _save_modal(page):
    rect = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const btns = [...document.querySelectorAll('button')].filter(b => vis(b) && /^save$/i.test((b.innerText || '').trim()));
        if (!btns.length) return null;
        const b = btns[btns.length - 1];
        b.scrollIntoView({block: 'center'});
        const r = b.getBoundingClientRect();
        return {x: r.x + r.width / 2, y: r.y + r.height / 2, text: (b.innerText || '').trim()};
    }""")
    if rect:
        await page.mouse.click(rect['x'], rect['y'])
    return rect


async def _read_modal_inputs(page):
    return await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        return [...document.querySelectorAll('input, textarea')].filter(vis)
            .map(i => ({ph: i.placeholder || '', id: i.id || '', name: i.name || '', value: i.value || '', type: i.type || ''}));
    }""")


async def phase_fix_education(page):
    """Fix B.Tech specialization + university on the live foundit profile."""
    print("\n=== PHASE fix education ===")
    out = {}
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(5)

    async def edit_btech():
        await _ensure_no_modal(page)
        if not await _open_section(page, ["Bachelor Of Technology"]):
            return False
        await asyncio.sleep(1)
        return True

    # --- specialization ---
    try:
        if await edit_btech():
            typed = await _type_into(page, 'specialization', 'computer')
            print(f"   typed specialization: {typed}")
            await asyncio.sleep(1.2)
            picked = await _pick_li(page, 'Computers')
            print(f"   picked specialization: {picked}")
            # Education type may be required.
            et = await page.evaluate(r"""() => {
                const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
                const btns = [...document.querySelectorAll('button')].filter(b => vis(b) && /^(full time|part time|correspondence)$/i.test((b.innerText || '').trim()));
                const selected = btns.find(b => /select/.test((b.className || '').toString()));
                const full = btns.find(b => /^full time$/i.test((b.innerText || '').trim()));
                if (!selected && full) { full.click(); return {clicked: 'Full time'}; }
                return {selected: selected ? (selected.innerText || '').trim() : null};
            }""")
            print(f"   education type: {et}")
            saved = await _save_modal(page)
            print(f"   save: {saved}")
            await asyncio.sleep(3)
            out['specialization'] = {'typed': typed, 'picked': picked, 'saved': saved}
    except Exception as e:
        print(f"   ⚠️ specialization error: {e}")
        out['specialization'] = {'error': str(e)}

    # --- university ---
    try:
        if await edit_btech():
            vals = await _read_modal_inputs(page)
            print(f"   btech inputs: {vals}")
            typed = await _type_into(page, 'University', 'Bhopal')
            print(f"   typed university: {typed}")
            await asyncio.sleep(1.2)
            picked = await _pick_li(page, 'VIT Bhopal University')
            print(f"   picked university: {picked}")
            saved = await _save_modal(page)
            print(f"   save: {saved}")
            await asyncio.sleep(3)
            out['university'] = {'typed': typed, 'picked': picked, 'saved': saved}
    except Exception as e:
        print(f"   ⚠️ university error: {e}")
        out['university'] = {'error': str(e)}

    # verify by reopening
    try:
        if await edit_btech():
            out['verify'] = await _read_modal_inputs(page)
            print(f"   verify: {out['verify']}")
            await _ensure_no_modal(page)
    except Exception as e:
        out['verify'] = {'error': str(e)}

    dump("fix_education.json", out)


async def phase_fix_prefs_social(page):
    """Replace Metro Manila with Delhi/NCR and add GitHub + portfolio links."""
    print("\n=== PHASE fix prefs + social ===")
    out = {}
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(5)

    # --- Job preferences: remove Metro Manila, add Delhi/NCR ---
    try:
        await _ensure_no_modal(page)
        if await _open_section(page, ["Job preferences"]):
            removed = await page.evaluate(r"""() => {
                const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
                const b = [...document.querySelectorAll('button')].find(e => vis(e) && (e.innerText || '').trim() === 'Metro Manila / NCR');
                if (!b) return null;
                b.scrollIntoView({block: 'center'});
                const r = b.getBoundingClientRect();
                return {x: r.x + r.width / 2, y: r.y + r.height / 2};
            }""")
            print(f"   manila pill: {removed}")
            if removed:
                await page.mouse.click(removed['x'], removed['y'])
                await asyncio.sleep(1.2)
            loc = await page.evaluate(r"""() => {
                const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
                const inp = [...document.querySelectorAll('input#locations')].find(vis);
                if (!inp) return null;
                inp.scrollIntoView({block: 'center'});
                const r = inp.getBoundingClientRect();
                return {x: r.x + r.width / 2, y: r.y + r.height / 2};
            }""")
            print(f"   locations input: {loc}")
            if loc:
                await page.mouse.click(loc['x'], loc['y'])
                await asyncio.sleep(1.5)
            cands = await page.evaluate(r"""() => {
                const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
                const words = /delhi|ncr|gurgaon|gurugram|noida|new delhi/i;
                return [...document.querySelectorAll('li, div, span, label, p, button')].filter(e => vis(e) &&
                    e.children.length === 0 && words.test((e.innerText || '').trim()) && (e.innerText || '').trim().length < 50)
                    .map(e => {
                        const r = e.getBoundingClientRect();
                        return {tag: e.tagName.toLowerCase(), text: (e.innerText || '').trim(),
                                cls: (e.className || '').toString().slice(0, 100), x: r.x + r.width / 2, y: r.y + r.height / 2};
                    }).slice(0, 20);
            }""")
            print(f"   delhi candidates: {json.dumps(cands)[:1200]}")
            pick = next((c for c in cands if c['text'].lower() in ('delhi / ncr', 'delhi/ncr', 'delhi')), None) or (cands[0] if cands else None)
            if pick:
                await page.mouse.click(pick['x'], pick['y'])
                await asyncio.sleep(1)
                print(f"   picked location: {pick}")
            saved = await _save_modal(page)
            print(f"   save: {saved}")
            await asyncio.sleep(3)
            out['job_prefs'] = {'removed': removed, 'candidates': cands, 'picked': pick, 'saved': saved}
    except Exception as e:
        print(f"   ⚠️ job prefs error: {e}")
        out['job_prefs'] = {'error': str(e)}
    await _ensure_no_modal(page)

    # --- Social links: add GitHub and portfolio ---
    links = ["https://github.com/siddhant3646", "https://siddhant3646.github.io/Portfolio/"]
    out['social'] = []
    for url in links:
        try:
            await _ensure_no_modal(page)
            if not await _open_section(page, ["Social Links"]):
                out['social'].append({'url': url, 'error': 'section not found'})
                continue
            typed = await page.evaluate(r"""([url]) => {
                const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
                const inp = [...document.querySelectorAll('input')].find(i => vis(i) && (i.id === 'url' || i.type === 'url'));
                if (!inp) return {ok: false};
                const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value')?.set;
                if (setter) setter.call(inp, url); else inp.value = url;
                inp.dispatchEvent(new Event('input', {bubbles: true}));
                inp.dispatchEvent(new Event('change', {bubbles: true}));
                return {ok: true, value: inp.value};
            }""", [url])
            saved = await _save_modal(page)
            print(f"   social {url}: typed={typed} saved={saved}")
            await asyncio.sleep(3)
            out['social'].append({'url': url, 'typed': typed, 'saved': saved})
        except Exception as e:
            out['social'].append({'url': url, 'error': str(e)})

    # verify
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(4)
    out['profile_check'] = await page.evaluate(r"""() => {
        const text = (document.body ? document.body.innerText : '') || '';
        const idx = text.indexOf('Job preferences');
        const socialIdx = text.indexOf('Social Links');
        return {
            hasManila: /Metro Manila/i.test(text),
            hasDelhi: /Delhi/i.test(text),
            prefsSnippet: idx >= 0 ? text.slice(idx, idx + 300) : '',
            socialSnippet: socialIdx >= 0 ? text.slice(socialIdx, socialIdx + 300) : '',
            hasGithub: /github\.com\/siddhant3646/i.test(text),
            hasPortfolio: /siddhant3646\.github\.io/i.test(text),
        };
    }""")
    print(f"   profile check: {json.dumps(out['profile_check'], indent=1)}")
    dump("fix_prefs_social.json", out)


async def phase_profile_quick(page):
    """Print the current Job preferences / Social links / Languages sections."""
    print("\n=== PHASE profile quick ===")
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(5)
    data = await page.evaluate(r"""() => {
        const text = (document.body ? document.body.innerText : '') || '';
        const cut = (start, end) => {
            const i = text.indexOf(start);
            if (i < 0) return '';
            const j = end ? text.indexOf(end, i + start.length) : -1;
            return text.slice(i, j > i ? j : i + 400);
        };
        return {
            jobPrefs: cut('Job preferences\nPreferred Job Title', 'Personal details'),
            social: cut('Social Links', 'Browse Jobs by'),
            languages: cut('Languages', 'Browse Jobs by'),
            summaryHead: cut('Siddhant Singh\n\nSDE II', 'Profile summary'),
        };
    }""")
    dump("profile_quick.json", data)
    for k, v in data.items():
        print(f"\n--- {k} ---\n{v}")


async def phase_debug_widgets(page):
    print("\n=== PHASE debug widgets ===")
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(5)
    await _ensure_no_modal(page)
    await _open_section(page, ["Job preferences"])
    await asyncio.sleep(1)

    # 1. Remove Metro Manila through its X icon.
    x_rect = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const pill = [...document.querySelectorAll('button')].find(e => vis(e) && (e.innerText || '').trim() === 'Metro Manila / NCR');
        if (!pill) return null;
        const x = pill.querySelector('.pill-icon, svg');
        if (!x) return null;
        x.scrollIntoView({block: 'center'});
        const r = x.getBoundingClientRect();
        return {x: r.x + r.width / 2, y: r.y + r.height / 2};
    }""")
    print(f"   manila X icon: {x_rect}")
    if x_rect:
        await page.mouse.click(x_rect['x'], x_rect['y'])
        await asyncio.sleep(2)
    pills = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        return [...document.querySelectorAll('button')].filter(e => vis(e) && /selected-pill/.test((e.className || '').toString()))
            .map(e => (e.innerText || '').trim());
    }""")
    print(f"   pills after X click: {pills}")

    # 2. Open the locations dropdown after freeing a slot.
    loc = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const inp = [...document.querySelectorAll('input#locations')].find(vis);
        if (!inp) return null;
        const r = inp.getBoundingClientRect();
        const at = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
        return {x: r.x + r.width / 2, y: r.y + r.height / 2,
                atPoint: at ? {tag: at.tagName.toLowerCase(), cls: (at.className || '').toString().slice(0, 80)} : null};
    }""")
    print(f"   locations input: {loc}")
    if loc:
        await page.mouse.click(loc['x'], loc['y'])
        await asyncio.sleep(1.5)
    menu = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const needles = /^(bengaluru|bangalore|delhi|new delhi|metro manila|hyderabad|pune|noida|mumbai|gurgaon|gurugram|chennai)(\s*\/.*)?$/i;
        return [...document.querySelectorAll('body *')].filter(e => vis(e) && e.children.length === 0 &&
            needles.test((e.innerText || '').trim()))
            .map(e => ({tag: e.tagName.toLowerCase(), text: (e.innerText || '').trim(), cls: (e.className || '').toString().slice(0, 80)})).slice(0, 30);
    }""")
    print(f"   city leaves visible: {json.dumps(menu)[:1200]}")
    await _ensure_no_modal(page)

    # 3. Social link with a native fill.
    social = {}
    try:
        if await _open_section(page, ["Social Links"]):
            await page.locator('#url').fill("https://github.com/siddhant3646")
            social['filled'] = await page.locator('#url').input_value()
            save = await _save_modal(page)
            social['save'] = save
            await asyncio.sleep(3)
            social['modal_open_after'] = await _modal_count(page)
            social['profile_has_github'] = await page.evaluate(
                "() => /github\\.com\\/siddhant3646/i.test((document.body ? document.body.innerText : '') || '')")
    except Exception as e:
        social['error'] = str(e)
    print(f"   social: {json.dumps(social, indent=1)[:1200]}")
    await _ensure_no_modal(page)
    dump("debug_widgets2.json", {"x_rect": x_rect, "pills": pills, "loc": loc, "menu": menu, "social": social})


async def phase_fix_prefs_social2(page):
    print("\n=== PHASE fix prefs + social 2 ===")
    out = {}
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(5)
    await _ensure_no_modal(page)

    # --- Job preferences: ensure Manila is gone, add Delhi, save ---
    try:
        if await _open_section(page, ["Job preferences"]):
            await asyncio.sleep(1)
            x_rect = await page.evaluate(r"""() => {
                const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
                const pill = [...document.querySelectorAll('button')].find(e => vis(e) && (e.innerText || '').trim() === 'Metro Manila / NCR');
                if (!pill) return null;
                const x = pill.querySelector('.pill-icon, svg');
                if (!x) return null;
                const r = x.getBoundingClientRect();
                return {x: r.x + r.width / 2, y: r.y + r.height / 2};
            }""")
            if x_rect:
                await page.mouse.click(x_rect['x'], x_rect['y'])
                await asyncio.sleep(1.5)
            loc = await page.evaluate(r"""() => {
                const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
                const inp = [...document.querySelectorAll('input#locations')].find(vis);
                if (!inp) return null;
                const r = inp.getBoundingClientRect();
                return {x: r.x + r.width / 2, y: r.y + r.height / 2};
            }""")
            if loc:
                await page.mouse.click(loc['x'], loc['y'])
                await asyncio.sleep(1.5)
            delhi = await page.evaluate(r"""() => {
                const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
                const isPill = el => !!el.closest('button.selected-pill');
                const opts = [...document.querySelectorAll('p.display-name, li')].filter(e => vis(e) && !isPill(e))
                    .map(e => ({el: e, text: (e.innerText || '').trim()}))
                    .filter(o => /^delhi/i.test(o.text));
                if (!opts.length) return null;
                const o = opts.sort((a, b) => a.text.length - b.text.length)[0];
                o.el.scrollIntoView({block: 'center'});
                const r = o.el.getBoundingClientRect();
                return {text: o.text, x: r.x + r.width / 2, y: r.y + r.height / 2};
            }""")
            print(f"   delhi option: {delhi}")
            if delhi:
                await page.mouse.click(delhi['x'], delhi['y'])
                await asyncio.sleep(1.2)
            pills = await page.evaluate(r"""() => {
                const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
                return [...document.querySelectorAll('button.selected-pill')].filter(vis).map(e => (e.innerText || '').trim());
            }""")
            print(f"   pills before save: {pills}")
            saved = await _save_modal(page)
            print(f"   save: {saved}")
            await asyncio.sleep(3)
            out['job_prefs'] = {'delhi': delhi, 'pills': pills, 'saved': saved}
    except Exception as e:
        print(f"   ⚠️ job prefs error: {e}")
        out['job_prefs'] = {'error': str(e)}
    await _ensure_no_modal(page)

    # --- Social links: add the portfolio URL ---
    try:
        if await _open_section(page, ["Social Links"]):
            await page.locator('#url').fill("https://siddhant3646.github.io/Portfolio/")
            saved = await _save_modal(page)
            print(f"   portfolio save: {saved}")
            await asyncio.sleep(3)
            out['portfolio'] = {'saved': saved}
    except Exception as e:
        print(f"   ⚠️ portfolio error: {e}")
        out['portfolio'] = {'error': str(e)}

    # --- Verify ---
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(4)
    out['verify'] = await page.evaluate(r"""() => {
        const text = (document.body ? document.body.innerText : '') || '';
        const prefs = text.slice(text.indexOf('Job preferences\nPreferred'), text.indexOf('Personal details'));
        const social = text.slice(text.indexOf('Social Links'), text.indexOf('Browse Jobs by'));
        return {prefs, social,
                hasManila: /Metro Manila/i.test(text),
                hasDelhi: /Delhi/i.test(prefs),
                hasPortfolio: /siddhant3646\.github\.io/i.test(text)};
    }""")
    print(f"   verify: {json.dumps(out['verify'], indent=1)[:1200]}")
    dump("fix_prefs_social2.json", out)


async def phase_fix_lang_fiserv(page):
    print("\n=== PHASE fix languages + fiserv ===")
    out = {}
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(5)

    async def add_language(lang, pref_order):
        await _ensure_no_modal(page)
        if not await _open_section(page, ["Languages"]):
            return {'error': 'languages section not found'}
        await asyncio.sleep(1)
        res = {}
        typed = await _type_into(page, 'Select value', lang)
        res['typed_language'] = typed
        await asyncio.sleep(1.2)
        picked_lang = await _pick_li(page, lang)
        res['picked_language'] = picked_lang
        if not picked_lang:
            await _ensure_no_modal(page)
            return res
        await asyncio.sleep(0.8)
        # Proficiency: the remaining 'Select value' input.
        prof_inp = await page.evaluate(r"""() => {
            const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
            const ins = [...document.querySelectorAll('input')].filter(i => vis(i) && /select value/i.test(i.placeholder || ''));
            const inp = ins[ins.length - 1];
            if (!inp) return null;
            const chev = inp.parentElement ? inp.parentElement.querySelector('.cursor-pointer, svg') : null;
            const fire = el => { if (!el) return; if (typeof el.click === 'function') el.click(); else el.dispatchEvent(new MouseEvent('click', {bubbles: true, view: window})); };
            fire(chev || inp);
            const r = inp.getBoundingClientRect();
            return {x: r.x + r.width / 2, y: r.y + r.height / 2};
        }""")
        await asyncio.sleep(1.2)
        prof_opts = await page.evaluate(r"""() => {
            const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
            return [...document.querySelectorAll('li')].filter(vis).map(li => (li.innerText || '').trim())
                .filter(t => t && t.length < 80 && !/jobs by/i.test(t));
        }""")
        res['proficiency_options'] = prof_opts
        chosen = None
        for want in pref_order:
            chosen = next((o for o in prof_opts if o.lower() == want.lower()), None)
            if chosen:
                break
        if not chosen and prof_opts:
            chosen = prof_opts[-1]
        res['proficiency_chosen'] = chosen
        if chosen:
            res['picked_proficiency'] = await _pick_li(page, chosen)
        await asyncio.sleep(0.8)
        # Read / write / speak checkboxes via trusted clicks.
        cbs = await page.evaluate(r"""() => {
            const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
            const out = [];
            for (const label of ['Read', 'Write', 'Speak']) {
                const el = [...document.querySelectorAll('label, span, div')].find(e => vis(e) &&
                    (e.innerText || '').trim() === label && e.querySelector('input[type="checkbox"]')) ||
                    [...document.querySelectorAll('label')].find(e => vis(e) && (e.innerText || '').trim() === label);
                if (el) {
                    el.scrollIntoView({block: 'center'});
                    const r = el.getBoundingClientRect();
                    out.push({label, x: r.x + r.width / 2, y: r.y + r.height / 2});
                }
            }
            return out;
        }""")
        for cb in cbs:
            await page.mouse.click(cb['x'], cb['y'])
            await asyncio.sleep(0.2)
        res['checkboxes'] = cbs
        res['save'] = await _save_modal(page)
        await asyncio.sleep(3)
        return res

    try:
        out['english'] = await add_language('English', ['Full Professional Proficiency', 'Professional Working Proficiency', 'Native or Bilingual Proficiency', 'Fluent', 'Advanced'])
        print(f"   english: {json.dumps(out['english'], indent=1)[:1200]}")
    except Exception as e:
        out['english'] = {'error': str(e)}
    try:
        out['hindi'] = await add_language('Hindi', ['Native or Bilingual Proficiency', 'Full Professional Proficiency', 'Professional Working Proficiency', 'Fluent'])
        print(f"   hindi: {json.dumps(out['hindi'], indent=1)[:1200]}")
    except Exception as e:
        out['hindi'] = {'error': str(e)}

    # --- Fiserv work experience ---
    try:
        await _ensure_no_modal(page)
        if await _open_section(page, ["Software Engineer - 2"]):
            await asyncio.sleep(1)
            salary = await page.evaluate(r"""() => {
                const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
                const inp = [...document.querySelectorAll('input')].find(i => vis(i) && /enter salary/i.test(i.placeholder || ''));
                if (!inp) return null;
                inp.scrollIntoView({block: 'center'});
                const r = inp.getBoundingClientRect();
                return {x: r.x + r.width / 2, y: r.y + r.height / 2};
            }""")
            if salary:
                await page.mouse.click(salary['x'], salary['y'])
                await page.keyboard.type('1350000')
                await asyncio.sleep(0.5)
            sal_value = await page.evaluate(r"""() => {
                const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
                const inp = [...document.querySelectorAll('input')].find(i => vis(i) && /enter salary/i.test(i.placeholder || ''));
                return inp ? inp.value : null;
            }""")
            industry_typed = await _type_into(page, 'Industry', 'fintech')
            await asyncio.sleep(1.5)
            industry_opts = await page.evaluate(r"""() => {
                const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
                return [...document.querySelectorAll('li')].filter(vis).map(li => (li.innerText || '').trim())
                    .filter(t => t && t.length < 80 && !/jobs by/i.test(t)).slice(0, 40);
            }""")
            print(f"   industry options: {industry_opts}")
            industry_pick = None
            for want in ('Financial Services', 'Fintech', 'Banking', 'Finance'):
                industry_pick = next((o for o in industry_opts if o.lower() == want.lower()), None)
                if industry_pick:
                    break
            if not industry_pick:
                industry_pick = next((o for o in industry_opts if re.search(r'financ|bank|fintech', o, re.I)), None)
            industry_clicked = await _pick_li(page, industry_pick) if industry_pick else None

            # End month: second 'Months' input -> June.
            end_month = await page.evaluate(r"""() => {
                const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
                const months = [...document.querySelectorAll('input')].filter(i => vis(i) && /months/i.test(i.placeholder || ''));
                const inp = months[1] || months[0];
                if (!inp) return null;
                inp.scrollIntoView({block: 'center'});
                const chev = inp.parentElement ? inp.parentElement.querySelector('.cursor-pointer, svg') : null;
                const fire = el => { if (!el) return; if (typeof el.click === 'function') el.click(); else el.dispatchEvent(new MouseEvent('click', {bubbles: true, view: window})); };
                fire(chev || inp);
                return {value: inp.value};
            }""")
            await asyncio.sleep(1.2)
            june = await _pick_li(page, 'June')
            print(f"   salary={sal_value} industry={industry_pick}/{industry_clicked} end_month={end_month} june={june}")
            saved = await _save_modal(page)
            print(f"   fiserv save: {saved}")
            await asyncio.sleep(3)
            out['fiserv'] = {'salary': sal_value, 'industry_typed': industry_typed,
                             'industry_options': industry_opts, 'industry_pick': industry_pick,
                             'end_month': end_month, 'june': june, 'saved': saved}
    except Exception as e:
        print(f"   ⚠️ fiserv error: {e}")
        out['fiserv'] = {'error': str(e)}

    # --- Verify ---
    await _ensure_no_modal(page)
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(4)
    out['verify'] = await page.evaluate(r"""() => {
        const text = (document.body ? document.body.innerText : '') || '';
        const langIdx = text.indexOf('Languages');
        const fiservIdx = text.indexOf('Fiserv');
        return {
            languages: text.slice(langIdx, langIdx + 120),
            fiservSnippet: fiservIdx >= 0 ? text.slice(fiservIdx, fiservIdx + 320) : '',
            hasEnglish: /\bEnglish\b/.test(text), hasHindi: /\bHindi\b/.test(text),
        };
    }""")
    print(f"   verify: {json.dumps(out['verify'], indent=1)[:1200]}")
    dump("fix_lang_fiserv.json", out)


async def phase_language_probe(page):
    print("\n=== PHASE language probe ===")
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(5)
    data = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const heads = [...document.querySelectorAll('h1,h2,h3,h4,h5,div,span,p,a')]
            .filter(e => vis(e) && (e.innerText || '').trim() === 'Languages' &&
                         !e.closest('#NAVIGATION_BAR') && !e.closest('nav'));
        if (!heads.length) return {found: false};
        let root = heads[heads.length - 1];
        for (let i = 0; i < 8 && root.parentElement; i++) {
            root = root.parentElement;
            if (root.querySelector('button')) break;
        }
        const buttons = [...root.querySelectorAll('button, a')].filter(vis).map(b => ({
            tag: b.tagName.toLowerCase(), id: b.id, text: (b.innerText || '').trim().slice(0, 80),
            aria: b.getAttribute('aria-label') || '', cls: (b.className || '').toString().slice(0, 140),
            html: b.outerHTML.slice(0, 600),
        }));
        return {found: true, rootText: (root.innerText || '').slice(0, 400),
                rootHtml: root.outerHTML.slice(0, 6000), buttons};
    }""")
    dump("language_probe.json", data)
    print(f"   found={data.get('found')} buttons={json.dumps(data.get('buttons'), indent=1)[:2500]}")
    print(f"   root html: {(data.get('rootHtml') or '')[:3000]}")


async def _open_language_modal(page):
    rect = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const heads = [...document.querySelectorAll('div, span, h3, h4, p')].filter(e => vis(e) &&
            (e.innerText || '').trim() === 'Languages' && !e.closest('#NAVIGATION_BAR'));
        for (const h of heads.reverse()) {
            const root = h.parentElement;
            const b = root ? root.querySelector('button[id^="SECTION_EDIT"]') : null;
            if (b) {
                b.scrollIntoView({block: 'center'});
                const r = b.getBoundingClientRect();
                return {x: r.x + r.width / 2, y: r.y + r.height / 2};
            }
        }
        return null;
    }""")
    if not rect:
        return False
    await page.mouse.click(rect['x'], rect['y'])
    await asyncio.sleep(2.5)
    return True


async def _add_language(page, lang, pref_order):
    await _ensure_no_modal(page)
    if not await _open_language_modal(page):
        return {'error': 'language modal not opened'}
    res = {}
    res['typed_language'] = await _type_into(page, 'Select value', lang)
    await asyncio.sleep(1.2)
    res['picked_language'] = await _pick_li(page, lang)
    if not res['picked_language']:
        await _ensure_no_modal(page)
        return res
    await asyncio.sleep(0.8)
    await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const ins = [...document.querySelectorAll('input')].filter(i => vis(i) && /select value/i.test(i.placeholder || ''));
        const inp = ins[ins.length - 1];
        if (!inp) return;
        const chev = inp.parentElement ? inp.parentElement.querySelector('.cursor-pointer, svg') : null;
        const fire = el => { if (!el) return; if (typeof el.click === 'function') el.click(); else el.dispatchEvent(new MouseEvent('click', {bubbles: true, view: window})); };
        fire(chev || inp);
    }""")
    await asyncio.sleep(1.2)
    prof_opts = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        return [...document.querySelectorAll('li')].filter(vis).map(li => (li.innerText || '').trim())
            .filter(t => t && t.length < 80 && !/jobs by/i.test(t));
    }""")
    res['proficiency_options'] = prof_opts
    chosen = None
    for want in pref_order:
        chosen = next((o for o in prof_opts if o.lower() == want.lower()), None)
        if chosen:
            break
    if not chosen and prof_opts:
        chosen = prof_opts[-1]
    res['proficiency_chosen'] = chosen
    if chosen:
        res['picked_proficiency'] = await _pick_li(page, chosen)
    await asyncio.sleep(0.8)
    cbs = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const out = [];
        for (const label of ['Read', 'Write', 'Speak']) {
            const els = [...document.querySelectorAll('label, span, div')].filter(e => vis(e) &&
                (e.innerText || '').trim() === label);
            const el = els.find(e => e.querySelector('input[type="checkbox"]')) || els[0];
            if (el) {
                el.scrollIntoView({block: 'center'});
                const r = el.getBoundingClientRect();
                out.push({label, x: r.x + r.width / 2, y: r.y + r.height / 2});
            }
        }
        return out;
    }""")
    for cb in cbs:
        await page.mouse.click(cb['x'], cb['y'])
        await asyncio.sleep(0.2)
    res['checkboxes'] = cbs
    res['save'] = await _save_modal(page)
    await asyncio.sleep(3)
    return res


async def phase_fix_languages(page):
    print("\n=== PHASE fix languages ===")
    out = {}
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(5)
    out['english'] = await _add_language(page, 'English', [
        'Full Professional Proficiency', 'Professional Working Proficiency',
        'Native or Bilingual Proficiency', 'Fluent', 'Advanced'])
    print(f"   english: {json.dumps(out['english'], indent=1)[:1200]}")
    out['hindi'] = await _add_language(page, 'Hindi', [
        'Native or Bilingual Proficiency', 'Full Professional Proficiency',
        'Professional Working Proficiency', 'Fluent'])
    print(f"   hindi: {json.dumps(out['hindi'], indent=1)[:1200]}")
    await _ensure_no_modal(page)
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(4)
    out['verify'] = await page.evaluate(r"""() => {
        const text = (document.body ? document.body.innerText : '') || '';
        const i = text.indexOf('Languages');
        return {snippet: text.slice(i, i + 200), hasEnglish: /\bEnglish\b/.test(text), hasHindi: /\bHindi\b/.test(text)};
    }""")
    print(f"   verify: {json.dumps(out['verify'], indent=1)[:800]}")
    dump("fix_languages.json", out)


async def _submit_state(page):
    return await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const btns = [...document.querySelectorAll('.applyJobLogic__actions button, .applyJobLogic__actions a')].filter(vis);
        return btns.map(b => ({text: (b.innerText || '').trim(), disabled: !!b.disabled,
                               cls: (b.className || '').toString().slice(0, 140)}));
    }""")


async def _new_fill_question(page, index, answer, qtype):
    """Playwright-native fill (trusted events) for one questionnaire row."""
    row = page.locator('.applyJobLogic__questionRow').nth(index)
    target = (answer or '').strip()
    if not target:
        return {'ok': False, 'reason': 'empty answer'}
    inputs = row.locator('input[type="radio"], input[type="checkbox"]')
    n = await inputs.count()
    if n:
        match_idx = await row.evaluate(r"""(row, target) => {
            const norm = t => (t || '').replace(/\s+/g, ' ').trim().toLowerCase();
            const want = norm(target);
            const ins = [...row.querySelectorAll('input[type="radio"], input[type="checkbox"]')];
            for (let i = 0; i < ins.length; i++) {
                const lbl = ins[i].closest('label') || ins[i].parentElement;
                const t = norm(lbl ? lbl.innerText : ins[i].value);
                if (t === want || (t && (t.includes(want) || want.includes(t)))) return i;
            }
            return -1;
        }""", target)
        if match_idx < 0:
            return {'ok': False, 'reason': 'no matching option'}
        try:
            await inputs.nth(match_idx).check()
            return {'ok': True, 'kind': 'choice', 'index': match_idx}
        except Exception as e:
            return {'ok': False, 'reason': str(e)[:200]}
    sel = row.locator('select').first
    if await sel.count():
        try:
            await sel.select_option(label=target)
            return {'ok': True, 'kind': 'select'}
        except Exception:
            try:
                await sel.select_option(value=target)
                return {'ok': True, 'kind': 'select-value'}
            except Exception as e:
                return {'ok': False, 'reason': str(e)[:200]}
    field = row.locator('textarea, input[type="text"], input[type="number"], input:not([type])').first
    if await field.count():
        try:
            await field.fill(target)
            return {'ok': True, 'kind': 'text'}
        except Exception as e:
            return {'ok': False, 'reason': str(e)[:200]}
    return {'ok': False, 'reason': 'no control'}


async def phase_questionnaire(page):
    """Reproduce the disabled-Submit issue and compare old vs trusted filling."""
    print("\n=== PHASE questionnaire ===")
    from src.sentinel.agent import create_agent
    agent = create_agent()
    agent._page = page
    agent._current_platform = "foundit"
    agent._current_job_url = ""

    await page.goto(search_url("java developer", "Bengaluru / Bangalore"),
                    wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(4)
    await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const toggle = [...document.querySelectorAll('input[aria-label="Quick Apply filter"], .seekerSearchJobsListToolbar_toggleInput')]
            .find(i => vis(i) || i.closest('label'));
        if (toggle && !toggle.checked) (toggle.closest('label') || toggle).click();
    }""")
    await asyncio.sleep(4)
    jobs = await agent._foundit_collect_jobs(page)
    print(f"   jobs: {len(jobs)}")
    known = [
        "https://www.foundit.in/job/virtual-scheduled-interview-aem-eds-developer-31st-oct-saturday-cognizant-technology-solutions-india-pvt-ltd-delhi-ncr-69527393",
        "https://www.foundit.in/job/senior-java-fullstack-developer-react-or-angular-with-gcp-srihire-consulting-services-private-limited-pune-59645772",
        "https://www.foundit.in/job/pricefx-creeno-solutions-private-limited-bengaluru-bangalore-69907931",
        "https://www.foundit.in/job/java-fullstack-srinav-info-systems-private-limited-bengaluru-bangalore-69607862",
        "https://www.foundit.in/job/full-stack-engineer-java-react-talentrouters-private-limited-remote-69859853",
    ]
    seen = set()
    targets = []
    for u in known + [j.get('url') for j in jobs]:
        if u and u not in seen:
            seen.add(u)
            targets.append(u)
    print(f"   targets: {len(targets)}")

    result = None
    for url in targets[:24]:
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            await asyncio.sleep(2.5)
            state = await agent._foundit_job_state(page)
            if state.get('applied') or state.get('external') or state.get('login_wall'):
                continue
            label = (state.get('applyLabel') or '').lower()
            if label and 'apply' not in label:
                continue
            if not await agent._foundit_click_apply(page):
                continue
            await asyncio.sleep(2.5)
            popup = await agent._foundit_detect_popup(page)
            kind = popup.get('kind')
            print(f"   {url.split('/job/')[-1][:60]!r}: popup={kind}")
            if kind != 'questionnaire':
                await page.evaluate(CLOSE_MODAL_JS)
                await asyncio.sleep(1)
                continue
            agent._current_job_url = url
            questions = popup.get('questions') or []
            before = await _submit_state(page)
            old_fill = None
            new_fills = []
            if questions:
                q0 = questions[0]
                ans0, _ = agent._fuzzy_match_question(q0.get('text') or '')
                if q0.get('options') and ans0:
                    ans0 = agent._foundit_pick_option(ans0, q0['options'], q0.get('text') or '') or ans0
                if ans0:
                    old_fill = await agent._foundit_fill_question(page, 0, str(ans0))
                await asyncio.sleep(1)
                after_old = await _submit_state(page)
                # Now fill every row with trusted input.
                for q in questions:
                    ans, _ = agent._fuzzy_match_question(q.get('text') or '')
                    if q.get('options') and ans:
                        ans = agent._foundit_pick_option(ans, q['options'], q.get('text') or '') or ans
                    new_fills.append({'q': (q.get('text') or '')[:80], 'answer': ans,
                                      'res': await _new_fill_question(page, q.get('index', 0), str(ans or ''), q.get('type'))})
                    await asyncio.sleep(0.4)
                await asyncio.sleep(1)
                after_new = await _submit_state(page)
                detail = await page.evaluate(r"""() => {
                    const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
                    const row = document.querySelector('.applyJobLogic__questionRow');
                    const actions = document.querySelector('.applyJobLogic__actions');
                    const logic = document.querySelector('.applyJobLogic') || (row && row.closest('[class*="applyJobLogic"]'));
                    const btn = actions ? actions.querySelector('button') : null;
                    const reactProps = el => {
                        if (!el) return null;
                        const k = Object.keys(el).find(k => k.startsWith('__reactProps'));
                        if (!k) return {none: true, keys: Object.keys(el).slice(0, 10)};
                        const p = el[k];
                        return {key: k, propKeys: Object.keys(p),
                                onClick: p.onClick ? String(p.onClick).slice(0, 300) : null,
                                onChange: p.onChange ? String(p.onChange).slice(0, 300) : null,
                                disabled: p.disabled, checked: p.checked, value: p.value};
                    };
                    return {
                        modalText: ([...document.querySelectorAll('[role="dialog"], [class*="modal"], [class*="Modal"]')]
                            .filter(vis).map(m => (m.innerText || '').trim()).filter(Boolean).join(' || ')).slice(0, 1200),
                        row: row ? row.outerHTML.slice(0, 9000) : '',
                        actions: actions ? actions.outerHTML.slice(0, 4000) : '',
                        logic: logic ? logic.outerHTML.slice(0, 20000) : '',
                        rows: [...document.querySelectorAll('.applyJobLogic__questionRow')].map(r => (r.innerText || '').trim().slice(0, 300)),
                        btnReact: reactProps(btn),
                        radioReact: reactProps(document.querySelector('.applyJobLogic__questionRow input[type="radio"]')),
                        inputs: [...document.querySelectorAll('.applyJobLogic__questionRow input, .applyJobLogic__questionRow select, .applyJobLogic__questionRow textarea')]
                            .map(i => ({tag: i.tagName.toLowerCase(), type: i.type, checked: i.checked, value: i.value,
                                        disabled: i.disabled, cls: (i.className || '').toString().slice(0, 100),
                                        outer: i.outerHTML.slice(0, 300)})),
                    };
                }""")
                attempts = []

                async def _react_state():
                    return await page.evaluate(r"""() => {
                        const r = document.querySelector('.applyJobLogic__questionRow input[type="radio"]');
                        const rk = r ? Object.keys(r).find(k => k.startsWith('__reactProps')) : null;
                        const btn = document.querySelector('.applyJobLogic__actions button');
                        return {domChecked: r ? r.checked : null,
                                reactChecked: rk ? r[rk].checked : null,
                                submitDisabled: btn ? btn.disabled : null};
                    }""")

                for name, fn in [
                    ('locator.click', lambda: page.locator('#yes-0').click()),
                    ('label.click', lambda: page.locator('label[for="yes-0"]').click()),
                    ('dispatch click', lambda: page.evaluate(
                        "() => document.querySelector('#yes-0').dispatchEvent(new MouseEvent('click', {bubbles:true}))")),
                ]:
                    try:
                        await fn()
                    except Exception as e:
                        attempts.append({'name': name, 'error': str(e)[:150]})
                        continue
                    await asyncio.sleep(0.8)
                    attempts.append({'name': name, 'state': await _react_state()})
                print(f"   interaction attempts: {json.dumps(attempts, indent=1)[:1500]}")
                after_label = await _submit_state(page)
            else:
                after_old = after_new = after_label = detail = None
            result = {'url': url, 'questions': questions, 'submit_before': before,
                      'old_fill': old_fill, 'submit_after_old': after_old,
                      'new_fills': new_fills, 'submit_after_new': after_new,
                      'attempts': attempts if questions else None,
                      'submit_after_label_click': after_label,
                      'detail': detail}
            await shot(page, "questionnaire_state.png")
            await page.evaluate(CLOSE_MODAL_JS)
            break
        except Exception as e:
            print(f"   ⚠️ job error: {str(e)[:160]}")
            continue
    dump("questionnaire_probe.json", result)
    if result:
        print(f"   submit before: {result['submit_before']}")
        print(f"   submit after old fill: {result['submit_after_old']}")
        print(f"   submit after trusted fill: {result['submit_after_new']}")
        print(f"   new fills: {json.dumps(result['new_fills'], indent=1)[:1500]}")


async def phase_questionnaire_fix(page):
    """Verify the new production fill + submit-click on a live questionnaire."""
    print("\n=== PHASE questionnaire fix ===")
    from src.sentinel.agent import create_agent
    agent = create_agent()
    agent._page = page
    agent._current_platform = "foundit"
    url = os.getenv("PROBE_JOB_URL") or ("https://www.foundit.in/job/senior-java-fullstack-developer-react-or-angular-with-gcp-"
           "srihire-consulting-services-private-limited-pune-59645772")
    await page.goto(url, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(3)
    state = await agent._foundit_job_state(page)
    print(f"   job state: {{'applied': {state.get('applied')}, 'external': {state.get('external')}, 'label': {state.get('applyLabel')!r}}}")
    if not await agent._foundit_click_apply(page):
        print("   ⚠️ apply click failed")
        return
    await asyncio.sleep(3)
    popup = await agent._foundit_detect_popup(page)
    print(f"   popup: {popup.get('kind')}")
    if popup.get('kind') != 'questionnaire':
        await page.evaluate(CLOSE_MODAL_JS)
        return
    questions = popup.get('questions') or []
    fills = []
    for q in questions:
        ans, conf = agent._fuzzy_match_question(q.get('text') or '')
        if q.get('options') and ans:
            ans = agent._foundit_pick_option(ans, q['options'], q.get('text') or '') or ans
        ok = await agent._foundit_fill_question(page, q.get('index', 0), str(ans or ''))
        fills.append({'q': (q.get('text') or '')[:80], 'ans': ans, 'ok': ok})
        await asyncio.sleep(0.4)
    await asyncio.sleep(1)
    submit_state = await _submit_state(page)
    print(f"   fills: {fills}")
    print(f"   submit state after production fill: {submit_state}")

    posts = []

    async def _route(route, request):
        if request.method == "POST" and "/jobApply" in request.url:
            posts.append(request.url)
            print(f"   🛑 aborting submit POST {request.url}")
            await route.abort()
            return
        await route.continue_()

    await page.route("**/*", _route)
    try:
        clicked = await agent._foundit_click_popup_apply(page)
        print(f"   submit click: {clicked}")
        await asyncio.sleep(2)
    finally:
        try:
            await page.unroute("**/*", _route)
        except Exception:
            pass
    print(f"   jobApply POSTs attempted: {posts}")
    dump("questionnaire_fix.json", {"url": url, "questions": questions, "fills": fills,
                                    "submit_state": submit_state, "submit_click": clicked,
                                    "posts": posts})
    await page.evaluate(CLOSE_MODAL_JS)


async def phase_otp(page):
    print("\n=== PHASE otp / phone verification state ===")
    await page.goto(PROFILE, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(4)
    markers = await page.evaluate(r"""() => {
        const text = (document.body ? document.body.innerText : '') || '';
        const phone = (text.match(/\+?\d[\d\s-]{8,}/g) || []).slice(0, 10);
        return {
            phone,
            verifyText: [...text.matchAll(/.{0,100}(verify|verified|unverified|otp).{0,120}/gi)]
                .map(m => m[0].replace(/\s+/g, ' ')).slice(0, 20),
        };
    }""")
    dump("otp_state_markers.json", markers)
    print("   markers:", json.dumps(markers, indent=1)[:1500])

    # Open a Quick Apply job and click apply for real, watching for the OTP
    # modal. If the mobile number is verified, this submits ONE application
    # (which is what the bot is for); if not, the OTP modal appears and is
    # closed without entering anything.
    await page.goto(search_url("java developer", "Bengaluru / Bangalore"),
                    wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(4)
    await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const toggle = [...document.querySelectorAll('input[aria-label="Quick Apply filter"], .seekerSearchJobsListToolbar_toggleInput')]
            .find(i => vis(i) || i.closest('label'));
        if (toggle && !toggle.checked) (toggle.closest('label') || toggle).click();
    }""")
    await asyncio.sleep(4)
    links = []
    try:
        from src.sentinel.agent import create_agent
        _agent = create_agent()
        _agent._page = page
        links = await _agent._foundit_collect_jobs(page)
        print(f"   collector url: {page.url}")
        print(f"   card count: {await page.evaluate('() => document.querySelectorAll(\".job-card\").length')}")
    except Exception as e:
        print(f"   collect failed: {e}")
    dump("otp_candidate_links.json", links)
    diag = await page.evaluate(r"""() => ({
        url: location.href, title: document.title,
        body: ((document.body ? document.body.innerText : '') || '').slice(0, 800),
        cards: document.querySelectorAll('.job-card').length,
        ldjson: document.querySelectorAll('script[type="application/ld+json"]').length,
    })""")
    dump("otp_srp_diag.json", diag)
    print(f"   SRP diag: title={diag.get('title')!r} cards={diag.get('cards')} ldjson={diag.get('ldjson')}")
    print(f"   body: {(diag.get('body') or '')[:400]!r}")
    print(f"   candidate links: {len(links)}")

    target = None
    for job in links[:10]:
        try:
            await page.goto(job["url"], wait_until="domcontentloaded", timeout=30000)
            await asyncio.sleep(2.5)
        except Exception as e:
            print(f"   ⚠️ goto failed {job['url'][:80]}: {str(e)[:120]}")
            continue
        state = await page.evaluate(r"""() => {
            const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
            const cands = [...document.querySelectorAll('#applyBtn, button, a[role="button"]')]
                .filter(b => vis(b) && /apply/i.test(b.innerText || ''));
            const main = cands.find(b => b.closest('[class*="jobMainInfoCard"]')) || cands[0];
            const text = (document.body ? document.body.innerText : '').toLowerCase();
            return {label: main ? (main.innerText || '').trim() : '',
                    applied: text.includes('already applied'),
                    external: text.includes('posted on the external site') || text.includes('company website')};
        }""")
        print(f"   {state['label']!r:16} applied={state['applied']} external={state['external']} :: {job['title'][:60]}")
        if state["label"] and "apply" in state["label"].lower() and not state["applied"] and not state["external"]:
            target = job
            break
    if not target:
        print("   ⚠️ no Quick Apply target found")
        return

    print(f"   🎯 applying to {target['title']!r} ({target['url']})")
    clicks = await page.evaluate(r"""() => {
        const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const cands = [...document.querySelectorAll('#applyBtn, button, a[role="button"]')]
            .filter(b => vis(b) && /apply/i.test(b.innerText || ''));
        const main = cands.find(b => b.closest('[class*="jobMainInfoCard"]')) || cands[0];
        if (!main) return null;
        main.scrollIntoView({block: 'center'});
        main.click();
        return {text: (main.innerText || '').trim(), cls: (main.className || '').toString().slice(0, 120)};
    }""")
    print(f"   apply click: {clicks}")
    otp_seen = False
    for i in range(20):
        state = await page.evaluate(r"""() => {
            const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
            const text = (document.body ? document.body.innerText : '') || '';
            const otpInputs = [...document.querySelectorAll('input')].filter(i => vis(i) && (
                i.maxLength === 1 || /otp|verification/i.test((i.id||'')+(i.name||'')+(i.placeholder||''))));
            const modalText = [...document.querySelectorAll('[role="dialog"], [class*="modal"], [class*="Modal"]')]
                .filter(vis).map(m => (m.innerText||'').trim()).filter(Boolean).join(' || ').slice(0, 500);
            return {otpInputs: otpInputs.length,
                    hasOtpText: /otp|verify (your )?number|verification code/i.test(text),
                    modalText};
        }""")
        if state["otpInputs"] or "otp" in (state["modalText"] or "").lower() or "verify your number" in (state["modalText"] or "").lower():
            otp_seen = True
            print(f"   🔐 OTP modal still appears at t+{i}s: otpInputs={state['otpInputs']} modal={state['modalText'][:200]!r}")
            dump("otp_result.json", {"otp_seen": True, "state": state, "target": target})
            await shot(page, "otp_still_required.png")
            await page.evaluate(CLOSE_MODAL_JS)
            break
        await asyncio.sleep(1)
    if not otp_seen:
        print("   ✅ No OTP modal appeared - the mobile number is verified.")
        await asyncio.sleep(2)
        verified = await page.evaluate(r"""() => {
            const text = (document.body ? document.body.innerText : '') || '';
            const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
            const main = [...document.querySelectorAll('#applyBtn, button')]
                .filter(b => vis(b) && /apply/i.test(b.innerText || ''))
                .find(b => b.closest('[class*="jobMainInfoCard"]'));
            return {applyLabel: main ? (main.innerText || '').trim() : '',
                    applied: /applied|application sent/i.test(text) || /applied-success/.test(location.href),
                    url: location.href};
        }""")
        print(f"   post-apply state: {verified}")
        dump("otp_result.json", {"otp_seen": False, "state": verified, "target": target})


async def main():
    phase = (sys.argv[1] if len(sys.argv) > 1 else "search").lower()
    # Never disturb a concurrently running Sentinel runner: this probe uses its
    # own profile (SENTINEL_PROFILE_DIR), so skip the cross-instance Chrome kill.
    try:
        from src.sentinel.run import Browser as _Browser
        _Browser._kill_all_sentinel_chrome = staticmethod(lambda *args, **kwargs: None)
    except Exception as e:
        print(f"   ⚠️ could not patch chrome kill: {e}")
    browser = Browser(headless=False, user_data_dir=CHROME_USER_DATA)
    try:
        await browser.start()
        page = await browser.get_current_page() or await browser.new_page()
        cookies = extract_foundit_cookies()
        print(f"🍪 foundit cookies from real Chrome: {len(cookies)}")
        if cookies:
            await page.context.add_cookies(cookies)
        if phase == "search":
            await phase_search(page)
        elif phase == "profile":
            await phase_profile(page)
        elif phase == "profile_deep":
            await phase_profile_deep(page)
        elif phase == "profile_sections":
            await phase_profile_sections(page)
        elif phase == "edit_options":
            await phase_edit_options(page)
        elif phase == "edit_dom":
            await phase_edit_dom(page)
        elif phase == "location_probe":
            await phase_location_probe(page)
        elif phase == "fix_education":
            await phase_fix_education(page)
        elif phase == "questionnaire_fix":
            await phase_questionnaire_fix(page)
        elif phase == "questionnaire":
            await phase_questionnaire(page)
        elif phase == "fix_languages":
            await phase_fix_languages(page)
        elif phase == "language_probe":
            await phase_language_probe(page)
        elif phase == "fix_lang_fiserv":
            await phase_fix_lang_fiserv(page)
        elif phase == "fix_prefs_social2":
            await phase_fix_prefs_social2(page)
        elif phase == "debug_widgets":
            await phase_debug_widgets(page)
        elif phase == "profile_quick":
            await phase_profile_quick(page)
        elif phase == "fix_prefs_social":
            await phase_fix_prefs_social(page)
        elif phase == "notice_options":
            await phase_notice_options(page)
        elif phase == "notice_task":
            await phase_notice_task(page)
        elif phase == "notice_read":
            await phase_notice_read(page)
        elif phase == "notice_set_test":
            await phase_notice_set_test(page)
        elif phase == "notice_mouse_test":
            await phase_notice_mouse_test(page)
        elif phase == "otp":
            await phase_otp(page)
        else:
            print(f"unknown phase {phase!r}")
    finally:
        try:
            await asyncio.wait_for(browser.stop(), timeout=60)
        except Exception:
            pass


if __name__ == "__main__":
    asyncio.run(main())
