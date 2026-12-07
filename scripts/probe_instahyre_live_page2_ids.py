"""Live probe: capture job/opportunity IDs from page 2 and the pagination
elements the injected JS clicks.

Read-only: clicks only the pagination Next control. Never clicks View/Apply.
"""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.core.config import CHROME_USER_DATA
from src.sentinel.run import Browser, reset_shared_playwright

URL = "https://www.instahyre.com/candidate/opportunities/?matching=true"

SNAPSHOT_JS = r"""() => {
  const out = {};
  const bodyText = document.body.innerText || '';
  const m = bodyText.match(/showing\s+\d+\s*-\s*\d+\s+out\s+of\s+\d+\s+jobs/i);
  out.showingLine = m ? m[0] : null;

  // Pagination elements the script interacts with
  const pag = document.querySelector('.pagination');
  const nextLi = document.querySelector('.pagination li[ng-click="nextPage()"]');
  const prevLi = document.querySelector('.pagination li[ng-click="previousPage()"]');
  const pageLis = Array.from(document.querySelectorAll('.pagination li[ng-click*="nthPage"]'));
  const describe = (el) => el ? {
    tag: el.tagName,
    text: (el.innerText || '').trim(),
    ngClick: el.getAttribute('ng-click'),
    className: typeof el.className === 'string' ? el.className : '',
    hiddenClass: el.classList.contains('hidden'),
    visible: el.offsetParent !== null,
    outerHTML: el.outerHTML.slice(0, 300),
  } : null;
  out.pagination = {
    containerClass: pag ? pag.className : null,
    next: describe(nextLi),
    previous: describe(prevLi),
    pageNumbers: pageLis.map(li => (li.innerText || '').trim()),
  };

  // Angular scope: every opportunity on this page with its ids
  try {
    if (window.angular) {
      const el = document.querySelector('[ng-controller="candidateOpportunitiesCtrl"]') || document.querySelector('.pagination') || document.body;
      let s = window.angular.element(el).scope();
      let d = 0;
      while (s && d < 6 && typeof s.nextPage !== 'function') { s = s.$parent; d++; }
      if (s) {
        out.scope = { depth: d, currentPage: s.currentPage, totalCount: s.totalCount, pages: s.pages };
        const opps = Array.isArray(s.opportunities) ? s.opportunities : [];
        out.opportunityIds = opps.map(o => ({
          oppId: o && o.id,
          jobId: o && o.job ? o.job.id : null,
          employer: o && o.employer ? o.employer.company_name : null,
          jobTitle: o && o.job ? (o.job.title || o.job.designation || null) : null,
          resourceUri: o ? o.resource_uri : null,
        }));
      }
    }
  } catch (e) { out.scopeError = String(e); }

  // DOM card attributes (what the view/apply loop sees)
  out.cards = Array.from(document.querySelectorAll('.employer-row')).slice(0, 4).map(c => {
    const attrs = {};
    for (const a of c.attributes || []) attrs[a.name] = a.value;
    const viewBtn = c.querySelector('button.btn-interested, .btn-interested, button');
    return {
      attrs,
      text: (c.innerText || '').slice(0, 80).replace(/\n+/g, ' | '),
      viewBtn: viewBtn ? {
        selector: viewBtn.className,
        text: (viewBtn.innerText || '').trim(),
        visible: viewBtn.offsetParent !== null,
      } : null,
    };
  });
  out.cardCount = document.querySelectorAll('.employer-row').length;
  return out;
}
"""

CLICK_NEXT_JS = r"""() => {
  const li = document.querySelector('.pagination li[ng-click="nextPage()"]');
  if (!li) return 'not-found';
  li.scrollIntoView({ block: 'center' });
  li.click();
  return 'clicked: ' + (li.innerText || '').trim();
}
"""


async def main():
    browser = Browser(headless=False, user_data_dir=CHROME_USER_DATA)
    await browser.start()
    page = await browser.get_current_page() or await browser.new_page()
    print(f"Navigating to {URL}")
    await page.goto(URL, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(8)

    result = {}
    snap1 = await page.evaluate(SNAPSHOT_JS)
    result["page1"] = snap1
    print("PAGE 1:", snap1.get("showingLine"))
    print("  opp ids:", [o["oppId"] for o in snap1.get("opportunityIds", [])][:10])
    print("  pagination next:", json.dumps(snap1.get("pagination", {}).get("next"))[:300])

    click_res = await page.evaluate(CLICK_NEXT_JS)
    print("Next click:", click_res)
    await asyncio.sleep(6)

    snap2 = await page.evaluate(SNAPSHOT_JS)
    result["page2"] = snap2
    print("PAGE 2:", snap2.get("showingLine"))
    print("  opp ids:", [o["oppId"] for o in snap2.get("opportunityIds", [])][:10])
    print("  job ids:", [o["jobId"] for o in snap2.get("opportunityIds", [])][:10])
    print("  pagination next:", json.dumps(snap2.get("pagination", {}).get("next"))[:300])

    p1_ids = {o["oppId"] for o in snap1.get("opportunityIds", [])}
    p2_ids = {o["oppId"] for o in snap2.get("opportunityIds", [])}
    result["idCheck"] = {
        "page1Count": len(p1_ids),
        "page2Count": len(p2_ids),
        "overlap": sorted(p1_ids & p2_ids),
        "page2Examples": sorted(p2_ids - p1_ids)[:10],
    }
    print("ID CHECK:", json.dumps(result["idCheck"]))

    out_path = os.path.join(os.path.dirname(__file__), "..", "instahyre_live_page2_ids.json")
    with open(out_path, "w") as f:
        json.dump(result, f, indent=2, default=str)
    print(f"Wrote {out_path}")

    await browser.stop(fast=True)
    await reset_shared_playwright()
    print("Done.")


if __name__ == "__main__":
    asyncio.run(main())
