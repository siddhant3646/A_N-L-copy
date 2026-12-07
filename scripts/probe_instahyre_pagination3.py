"""Live probe 3: pagination window edge (page 10 -> Next) on skills-searched list.

Read-only: adds 2 skills, searches, clicks page-number li '10', snapshots,
clicks Next li (or reports hidden), snapshots again. Never View/Apply.
"""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.core.config import CHROME_USER_DATA
from src.sentinel.run import Browser, reset_shared_playwright

URL = "https://www.instahyre.com/candidate/opportunities/?matching=true"

SEARCH_JS = r"""() => {
  const host = document.getElementById('skills-drop-select-job-search');
  const sz = host ? (host.selectize || (window.$ && window.$(host).data('selectize'))) : null;
  const res = [];
  if (sz) {
    for (const name of ['Java', 'Python']) {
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

SNAPSHOT_JS = r"""() => {
  const out = {};
  const bodyText = document.body.innerText || '';
  const m = bodyText.match(/showing\s+\d+\s*-\s*\d+\s+out\s+of\s+\d+\s+jobs/i);
  out.showingLine = m ? m[0] : null;
  out.firstCardText = (document.querySelector('.employer-row')?.innerText || '').slice(0, 120).replace(/\n+/g, ' | ');
  out.pagLis = Array.from(document.querySelectorAll('.pagination li')).map(li => ({
    text: (li.innerText || '').trim().slice(0, 20),
    ngClick: li.getAttribute('ng-click'),
    className: (typeof li.className === 'string' ? li.className : ''),
    visible: li.offsetParent !== null,
  }));
  try {
    if (window.angular) {
      const el = document.querySelector('[ng-controller="candidateOpportunitiesCtrl"]') || document.querySelector('.pagination') || document.body;
      let s = window.angular.element(el).scope();
      let d = 0;
      while (s && d < 6 && typeof s.nextPage !== 'function') { s = s.$parent; d++; }
      if (s) {
        out.scope = { currentPage: s.currentPage, totalCount: s.totalCount, pages: s.pages,
          oppCount: Array.isArray(s.opportunities) ? s.opportunities.length : null,
          firstJobId: s.opportunities && s.opportunities[0] && s.opportunities[0].job ? s.opportunities[0].job.id : null,
          firstOppId: s.opportunities && s.opportunities[0] ? (s.opportunities[0].id || null) : null };
      }
    }
  } catch (e) { out.scopeError = String(e); }
  return out;
}
"""

CLICK_PAGE_10_JS = r"""() => {
  const lis = Array.from(document.querySelectorAll('.pagination li[ng-click*="nthPage"]'));
  const li = lis.find(x => (x.innerText || '').trim() === '10');
  if (!li) return 'page10-li-not-found; pages=' + lis.map(x => (x.innerText||'').trim()).join(',');
  li.scrollIntoView({ block: 'center' });
  li.click();
  return 'clicked page 10';
}
"""

CLICK_NEXT_JS = r"""() => {
  const li = document.querySelector('.pagination li[ng-click="nextPage()"]');
  if (!li) return 'next-li-not-found';
  const info = { hiddenClass: li.classList.contains('hidden'), visible: li.offsetParent !== null, className: li.className };
  li.scrollIntoView({ block: 'center' });
  li.click();
  return { clicked: true, before: info };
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
    result["searched_p1"] = await page.evaluate(SNAPSHOT_JS)
    print("P1:", json.dumps(result["searched_p1"])[:600])

    print("click page10:", await page.evaluate(CLICK_PAGE_10_JS))
    await asyncio.sleep(6)
    result["p10"] = await page.evaluate(SNAPSHOT_JS)
    print("P10:", json.dumps(result["p10"], indent=2)[:1800])

    print("click next@10:", await page.evaluate(CLICK_NEXT_JS))
    await asyncio.sleep(6)
    result["after_next_from_p10"] = await page.evaluate(SNAPSHOT_JS)
    print("AFTER NEXT FROM P10:", json.dumps(result["after_next_from_p10"], indent=2)[:1800])

    # Also test: can scope.nextPage() advance even if li hidden?
    out_path = os.path.join(os.path.dirname(__file__), "..", "instahyre_pagination_probe3.json")
    with open(out_path, "w") as f:
        json.dump(result, f, indent=2, default=str)
    print(f"Wrote {out_path}")

    await browser.stop(fast=True)
    await reset_shared_playwright()
    print("Done.")


if __name__ == "__main__":
    asyncio.run(main())
