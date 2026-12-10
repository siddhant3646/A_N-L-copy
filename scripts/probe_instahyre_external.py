"""Live probe: why does Instahyre Search mark every job as external/ATS?

Read-only: searches with a few skills, opens the first N job modals and dumps
the apply buttons + the exact condition that classifies them as external.
Never submits an application.
"""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.core.config import CHROME_USER_DATA
from src.sentinel.run import Browser, reset_shared_playwright

URL = "https://www.instahyre.com/candidate/opportunities/?matching=true"
N_JOBS = 6

SEARCH_JS = r"""() => {
  const host = document.getElementById('skills-drop-select-job-search');
  const sz = host ? (host.selectize || (window.$ && window.$(host).data('selectize'))) : null;
  const res = [];
  if (sz) {
    for (const name of ['Java', 'React', 'Spring', 'AWS', 'Python']) {
      if (sz.options && sz.options[name]) { sz.addItem(name); res.push('added:' + name); }
      else if (typeof sz.createItem === 'function') { sz.createItem(name); res.push('created:' + name); }
      else res.push('no-add:' + name);
    }
  } else res.push('no-selectize');
  const btn = document.querySelector('button.skills-search-btn');
  let clicked = null;
  if (btn && btn.offsetParent !== null) { btn.scrollIntoView({block:'center'}); btn.click(); clicked = 'clicked'; }
  return { res, clicked };
}
"""

COMPANY_JS = r"""() => {
  const labels = [...document.querySelectorAll('label.ui-checkbox')];
  const lbl = labels.find(l => /large/i.test(l.innerText || ''));
  if (!lbl) return 'large-not-found';
  const inp = lbl.querySelector('input');
  if (inp && !inp.checked) lbl.click();
  return { clicked: true, checked: inp ? inp.checked : null };
}
"""

# Mirror of the production isExternalApplyElement with reason reporting.
DUMP_MODAL_JS = r"""() => {
  const isExternalApplyElement = (el) => {
    const reasons = [];
    if (!el) return ['no-el'];
    if (el.querySelector('i.fa-external-link, i.fa-external-link-alt, i.fa-external-link-square, i.fa-arrow-up-right-from-square, [class*="external-link"], [class*="arrow-up-right"], svg[class*="external"]')) reasons.push('icon');
    const html = el.innerHTML || '';
    if (/external[-_]link|arrow[-_]up[-_]right/i.test(html)) reasons.push('html');
    const text = (el.innerText || el.textContent || '').trim().toLowerCase();
    if (/\b(?:apply\s+(?:on|via)\s+company\s+site|via\s+company\s+site)\b/i.test(text)) reasons.push('text');
    const parentText = (el.parentElement ? (el.parentElement.innerText || el.parentElement.textContent || '') : '').toLowerCase();
    if (/\b(?:apply\s+(?:on|via)\s+company\s+site|via\s+company\s+site)\b/i.test(parentText)) reasons.push('parentText');
    if (el.tagName === 'A' && el.getAttribute('target') === '_blank') {
      const isApplyBtn = /\b(apply|interested)\b/i.test(text) || el.classList.contains('btn-primary') || el.classList.contains('new-btn');
      if (isApplyBtn) reasons.push('a-target-blank');
    }
    return reasons;
  };
  const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const modals = [...document.querySelectorAll('.modal, [class*="modal"], [role="dialog"]')].filter(vis);
  const out = { modalCount: modals.length, modals: [] };
  for (const m of modals) {
    const buttons = [...m.querySelectorAll('button, a.btn')].filter(vis).map(b => ({
      text: (b.innerText || '').trim().slice(0, 120),
      tag: b.tagName, cls: (b.className || '').toString().slice(0, 160),
      target: b.getAttribute('target'),
      reasons: isExternalApplyElement(b),
      html: (b.outerHTML || '').slice(0, 800),
    }));
    out.modals.push({
      text: (m.innerText || '').slice(0, 700),
      buttons,
      hasViewActiveJobs: /view active jobs?/i.test(m.innerText || ''),
    });
  }
  return out;
}
"""

CLICK_VIEW_JS = r"""() => {
  const btns = [...document.querySelectorAll('button.btn-interested.btn-success, button.btn-success.btn-md.btn-interested, button.btn-interested, button#interested-btn')]
    .filter(b => b.offsetParent !== null && !b.closest('[data-sentinel-viewed="true"]'));
  const card = btns.length ? (btns[0].closest('.employer-row, [class*="employer"], [ng-repeat]') || btns[0]) : null;
  if (!btns.length) return 'no-view-button';
  const title = card ? ((card.innerText || '').split('\n').find(l => l.trim()) || '').slice(0, 120) : '';
  btns[0].scrollIntoView({ block: 'center' });
  btns[0].click();
  if (card) card.setAttribute('data-sentinel-viewed', 'true');
  return { clicked: true, title };
}
"""

CLOSE_MODAL_JS = r"""() => {
  const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const m = [...document.querySelectorAll('.modal, [class*="modal"], [role="dialog"]')].find(vis);
  if (!m) return 'no-modal';
  const btn = m.querySelector('.application-modal-close, [ng-click*="closeApplyModal"], [ng-click*="closeApplyExternalModal"], button.close, .close, [data-dismiss="modal"], button[aria-label="Close"], [ng-click*="close"], [ng-click*="cancel"], [ng-click*="dismiss"]');
  if (btn) { btn.click(); return 'clicked:' + (btn.className || btn.tagName); }
  const backdrop = document.querySelector('.modal-backdrop');
  if (backdrop) { backdrop.click(); return 'backdrop'; }
  return 'no-close';
}
"""


async def main():
    browser = Browser(headless=False, user_data_dir=CHROME_USER_DATA)
    await browser.start()
    page = await browser.get_current_page() or await browser.new_page()
    await page.goto(URL, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(8)

    result = {}
    print("search:", await page.evaluate(SEARCH_JS))
    await asyncio.sleep(8)
    print("company:", await page.evaluate(COMPANY_JS))
    await asyncio.sleep(4)

    jobs = []
    for i in range(N_JOBS):
        clicked = await page.evaluate(CLICK_VIEW_JS)
        if clicked == 'no-view-button':
            jobs.append({"job": i, "skipped": "no-view-button"})
            break
        await asyncio.sleep(2.5)
        dump = await page.evaluate(DUMP_MODAL_JS)
        jobs.append({"job": i, "card": clicked, "modal": dump})
        print(f"--- job {i} {clicked.get('title') if isinstance(clicked, dict) else clicked}")
        for m in dump.get("modals", []):
            print("   modal:", m["text"][:160].replace("\n", " | "))
            for b in m["buttons"]:
                print(f"   btn {b['tag']} {b['text'][:60]!r} reasons={b['reasons']} cls={b['cls'][:80]!r}")
        print("   close:", await page.evaluate(CLOSE_MODAL_JS))
        await asyncio.sleep(1.5)

    result["jobs"] = jobs
    out_path = os.path.join("live_test_output", "instahyre_external_probe.json")
    os.makedirs("live_test_output", exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(result, f, indent=2, default=str)
    print(f"Wrote {out_path}")

    await browser.stop(fast=True)
    await reset_shared_playwright()
    print("Done.")


if __name__ == "__main__":
    asyncio.run(main())
