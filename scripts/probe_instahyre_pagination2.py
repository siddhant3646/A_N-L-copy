"""Live probe 2: verify nextPage() loads page 2 + capture opportunity ID fields.

Read-only: clicks pagination Next and (if selectize available) enters 2 skills
and clicks Search. Never clicks View/Apply.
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
  out.firstCardText = (document.querySelector('.employer-row')?.innerText || '').slice(0, 160).replace(/\n+/g, ' | ');
  // pagination lis
  out.pagLis = Array.from(document.querySelectorAll('.pagination li')).map(li => ({
    text: (li.innerText || '').trim().slice(0, 30),
    ngClick: li.getAttribute('ng-click'),
    className: (typeof li.className === 'string' ? li.className : ''),
    visible: li.offsetParent !== null,
    hiddenClass: li.classList.contains('hidden'),
  }));
  // scope
  try {
    if (window.angular) {
      const el = document.querySelector('[ng-controller="candidateOpportunitiesCtrl"]') || document.querySelector('.pagination') || document.body;
      let s = window.angular.element(el).scope();
      let depth = 0;
      while (s && depth < 6) {
        if (typeof s.nextPage === 'function') break;
        s = s.$parent; depth++;
      }
      if (s) {
        out.scope = {
          depth,
          currentPage: s.currentPage,
          totalCount: s.totalCount,
          pages: s.pages,
          oppCount: Array.isArray(s.opportunities) ? s.opportunities.length : null,
        };
        const opp = (s.opportunities || [])[0];
        if (opp) {
          out.firstOppKeys = Object.keys(opp);
          const idFields = {};
          for (const k of Object.keys(opp)) {
            if (/id|opp|job/i.test(k) && (typeof opp[k] === 'string' || typeof opp[k] === 'number')) {
              idFields[k] = opp[k];
            }
          }
          out.firstOppIdFields = idFields;
          // nested company/job objects
          out.firstOppSample = {};
          for (const k of Object.keys(opp).slice(0, 30)) {
            const v = opp[k];
            if (typeof v === 'string' || typeof v === 'number' || typeof v === 'boolean') {
              out.firstOppSample[k] = String(v).slice(0, 60);
            } else if (v && typeof v === 'object') {
              out.firstOppSample[k] = 'object:' + Object.keys(v).slice(0, 12).join(',');
            }
          }
        }
        const opp2 = (s.opportunities || [])[1];
        if (opp2) {
          const ids2 = {};
          for (const k of Object.keys(opp2)) {
            if (/id|opp|job/i.test(k) && (typeof opp2[k] === 'string' || typeof opp2[k] === 'number')) ids2[k] = opp2[k];
          }
          out.secondOppIdFields = ids2;
        }
      } else {
        out.scope = 'nextPage scope not found';
      }
    }
  } catch (e) { out.scopeError = String(e); }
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

ADD_SKILLS_AND_SEARCH_JS = r"""() => {
  const addViaSelectize = (name) => {
    const el = document.getElementById('skills-drop-select-job-search') || document.querySelector('#skills-drop-select-job-search-selectized')?.selectize && document.getElementById('skills-drop-select-job-search');
    const input = document.querySelector('input#skills-drop-select-job-search-selectized');
    let sz = null;
    const host = document.getElementById('skills-drop-select-job-search');
    if (host) {
      sz = host.selectize || (window.$ && window.$(host).data('selectize')) || null;
    }
    if (!sz && input) {
      sz = input.selectize || (window.$ && window.$(input).data('selectize')) || null;
    }
    if (!sz) return 'no-selectize:' + name;
    if (sz.options && sz.options[name]) sz.addItem(name);
    else if (typeof sz.createItem === 'function') sz.createItem(name);
    else return 'no-add:' + name;
    return 'added:' + name;
  };
  const results = [];
  results.push(addViaSelectize('Java'));
  results.push(addViaSelectize('Python'));
  const btn = document.querySelector('button.skills-search-btn');
  let clicked = null;
  if (btn && btn.offsetParent !== null) {
    btn.scrollIntoView({ block: 'center' });
    btn.click();
    clicked = 'search-btn-clicked';
    if (window.angular) { try { window.angular.element(document.body).scope().$applyAsync && window.angular.element(document.body).scope().$applyAsync(); } catch(e){} }
  } else {
    clicked = 'search-btn-not-visible';
  }
  return { results, clicked, hasBtn: !!btn };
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
    result["page1_recommended"] = snap1
    print("PAGE1 (recommended):", json.dumps(snap1, indent=2)[:2500])

    click_res = await page.evaluate(CLICK_NEXT_JS)
    print("Next click:", click_res)
    await asyncio.sleep(6)
    snap2 = await page.evaluate(SNAPSHOT_JS)
    result["page2_recommended"] = snap2
    print("PAGE2 (recommended):", json.dumps(snap2, indent=2)[:2500])
    try:
        await page.screenshot(path=os.path.join(os.path.dirname(__file__), "..", "instahyre_probe_page2.png"), full_page=False)
    except Exception as e:
        print(f"screenshot page2 failed: {e}")

    # Now: back to page 1 (previous), add skills, click search, snapshot searched list
    prev_res = await page.evaluate("""() => {
        const li = document.querySelector('.pagination li[ng-click="previousPage()"]');
        if (!li) return 'prev-not-found';
        li.click();
        return 'prev-clicked';
    }""")
    print("Prev click:", prev_res)
    await asyncio.sleep(5)

    search_res = await page.evaluate(ADD_SKILLS_AND_SEARCH_JS)
    print("Skills+search:", search_res)
    result["skills_search"] = search_res
    await asyncio.sleep(8)
    snap3 = await page.evaluate(SNAPSHOT_JS)
    result["searched_page1"] = snap3
    print("SEARCHED PAGE1:", json.dumps(snap3, indent=2)[:2500])
    try:
        await page.screenshot(path=os.path.join(os.path.dirname(__file__), "..", "instahyre_probe_searched.png"), full_page=False)
    except Exception as e:
        print(f"screenshot searched failed: {e}")

    click_res2 = await page.evaluate(CLICK_NEXT_JS)
    print("Next click (searched):", click_res2)
    await asyncio.sleep(6)
    snap4 = await page.evaluate(SNAPSHOT_JS)
    result["searched_page2"] = snap4
    print("SEARCHED PAGE2:", json.dumps(snap4, indent=2)[:2500])
    try:
        await page.screenshot(path=os.path.join(os.path.dirname(__file__), "..", "instahyre_probe_searched_p2.png"), full_page=False)
    except Exception as e:
        print(f"screenshot searched p2 failed: {e}")

    out_path = os.path.join(os.path.dirname(__file__), "..", "instahyre_pagination_probe2.json")
    with open(out_path, "w") as f:
        json.dump(result, f, indent=2, default=str)
    print(f"Wrote {out_path}")

    await browser.stop(fast=True)
    await reset_shared_playwright()
    print("Done.")


if __name__ == "__main__":
    asyncio.run(main())
