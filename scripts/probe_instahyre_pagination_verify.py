"""Live-verify the exact C2 pagination snippet inserted into agent.py.

Navigates to the matching page, runs the snippet (adapted only by inlining
the showingMatch computation it depends on), and checks:
 1. first run -> INSTAHYRE_NEXT_PAGE_CLICKED
 2. immediate re-run -> INSTAHYRE_NEXT_PAGE_LOADING (double-click guard) or CLICKED
 3. after wait -> "Showing 31 - 60 ..." (page actually advanced)
Never clicks View/Apply.
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.core.config import CHROME_USER_DATA
from src.sentinel.run import Browser, reset_shared_playwright

URL = "https://www.instahyre.com/candidate/opportunities/?matching=true"

SNIPPET_JS = r"""() => {
    const bodyText = (document.body.innerText || '');
    const showingMatch = bodyText.match(/showing\s+\d+\s*-\s*(\d+)\s+out\s+of\s+(\d+)\s+jobs/i);
    if (!showingMatch) return 'NO_SHOWING_LINE';

    // ==== BEGIN verbatim pagination block from agent.py C2 (vars inlined) ====
    const showingEnd = showingMatch ? parseInt(showingMatch[1], 10) : NaN;
    const showingTotal = showingMatch ? parseInt(showingMatch[2], 10) : NaN;
    const morePagesByCount = !isNaN(showingEnd) && !isNaN(showingTotal) && showingEnd < showingTotal;
    const nextPageLi = document.querySelector('.pagination li[ng-click="nextPage()"]');
    const nextPageVisible = !!nextPageLi && !nextPageLi.classList.contains('hidden') && nextPageLi.offsetParent !== null;
    const showingKey = showingMatch ? showingMatch[0] : '';
    const pageAdvanceTs = parseInt(sessionStorage.getItem('instahyre_page_advance_ts') || '0', 10);
    const pageAdvanceFrom = sessionStorage.getItem('instahyre_page_advance_from') || '';
    if (pageAdvanceTs > 0 && showingKey !== pageAdvanceFrom) {
        sessionStorage.removeItem('instahyre_page_advance_ts');
        sessionStorage.removeItem('instahyre_page_advance_from');
        return 'INSTAHYRE_NEXT_PAGE_LOADED';
    }
    if (nextPageVisible && (morePagesByCount || isNaN(showingEnd))) {
        const advanceAgeMs = Date.now() - pageAdvanceTs;
        if (pageAdvanceTs > 0 && showingKey === pageAdvanceFrom && advanceAgeMs < 10000) {
            return 'INSTAHYRE_NEXT_PAGE_LOADING';
        }
        if (pageAdvanceTs > 0 && showingKey === pageAdvanceFrom && advanceAgeMs >= 10000) {
            sessionStorage.removeItem('instahyre_page_advance_ts');
            sessionStorage.removeItem('instahyre_page_advance_from');
        }
        nextPageLi.scrollIntoView({ block: 'center' });
        nextPageLi.click();
        sessionStorage.setItem('instahyre_page_advance_ts', String(Date.now()));
        sessionStorage.setItem('instahyre_page_advance_from', showingKey);
        sessionStorage.removeItem('instahyre_all_applied_scrolls');
        sessionStorage.removeItem('instahyre_wait_results_count');
        document.querySelectorAll('[data-sentinel-viewed="true"], [data-sentinel-skipped="true"]').forEach(el => {
            el.removeAttribute('data-sentinel-viewed');
            el.removeAttribute('data-sentinel-skipped');
            el.classList.remove('sentinel-viewed');
            el.classList.remove('sentinel-skipped');
        });
        return 'INSTAHYRE_NEXT_PAGE_CLICKED';
    }
    // ==== END verbatim block ====
    return 'NO_ADVANCE';
}
"""

SHOWING_JS = r"""() => {
  const m = (document.body.innerText || '').match(/showing\s+\d+\s*-\s*\d+\s+out\s+of\s+\d+\s+jobs/i);
  return m ? m[0] : null;
}
"""


async def main():
    browser = Browser(headless=False, user_data_dir=CHROME_USER_DATA)
    await browser.start()
    page = await browser.get_current_page() or await browser.new_page()
    await page.goto(URL, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(8)
    print("before:", await page.evaluate(SHOWING_JS))

    r1 = await page.evaluate(SNIPPET_JS)
    print("run1:", r1)
    r2 = await page.evaluate(SNIPPET_JS)
    print("run2 (immediate, guard check):", r2)

    await asyncio.sleep(6)
    print("after wait:", await page.evaluate(SHOWING_JS))
    r3 = await page.evaluate(SNIPPET_JS)
    print("run3 (on new page, should advance again or load):", r3)
    await asyncio.sleep(6)
    print("final:", await page.evaluate(SHOWING_JS))

    await browser.stop(fast=True)
    await reset_shared_playwright()
    print("Done.")


if __name__ == "__main__":
    asyncio.run(main())
