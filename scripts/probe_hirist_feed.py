"""Live probe: what does the Hirist feed show and why does collection return 0?

Read-only. Opens the feed + one category page, reports:
  - a[href*="/j/"] count and a few sample hrefs
  - login state from __NEXT_DATA__
  - whether the "no result" phrases are visible and where
  - whether loading skeletons are still on screen
"""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.core.config import CHROME_USER_DATA
from src.sentinel.run import Browser, reset_shared_playwright

URLS = [
    "https://www.hirist.tech/jobfeed",
    "https://www.hirist.tech/k/java-jobs?ref=popular_tag",
]

SNAP_JS = r"""() => {
  const links = [...document.querySelectorAll('a[href*="/j/"]')].map(a => a.getAttribute('href'));
  const uniq = [...new Set(links)];
  const body = (document.body ? document.body.innerText : '') || '';
  const lower = body.toLowerCase();
  const phrases = ['no result found', 'sorry, no result found', 'change your search criteria', 'no jobs found'];
  const matched = phrases.filter(p => lower.includes(p));
  // Where does each phrase live?
  const holders = [];
  for (const p of matched) {
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    let n;
    while ((n = walker.nextNode())) {
      if ((n.textContent || '').toLowerCase().includes(p)) {
        const el = n.parentElement;
        const r = el ? el.getBoundingClientRect() : {width:0,height:0};
        holders.push({phrase: p, tag: el ? el.tagName : null, cls: el ? (el.className || '').toString().slice(0,80) : '',
                      visible: !!(el && r.width > 0 && r.height > 0), text: (n.textContent||'').trim().slice(0,80)});
        break;
      }
    }
  }
  let next = null;
  try {
    const nd = window.__NEXT_DATA__;
    next = {
      page: nd && nd.page,
      isLoggedIn: nd && nd.props && nd.props.pageProps && nd.props.initialState
        ? (nd.props.initialState.auth || {}).isLoggedIn : undefined,
      jobCount: nd && nd.props && nd.props.pageProps && nd.props.pageProps.jobMandateInfo
        ? (Array.isArray(nd.props.pageProps.jobMandateInfo) ? nd.props.pageProps.jobMandateInfo.length : 'obj') : undefined,
    };
  } catch (e) { next = {error: String(e)}; }
  const skeletons = document.querySelectorAll('[class*="skeleton"], [class*="Skeleton"]').length;
  return {url: location.href, title: document.title, linkCount: uniq.length,
          sample: uniq.slice(0, 8), matchedPhrases: matched, holders,
          next, skeletons, bodySnippet: body.slice(0, 300)};
}
"""


async def main():
    browser = Browser(headless=False, user_data_dir=CHROME_USER_DATA)
    await browser.start()
    page = await browser.get_current_page() or await browser.new_page()
    result = {}
    for url in URLS:
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        await asyncio.sleep(6)
        snap = await page.evaluate(SNAP_JS)
        result[url] = snap
        print(f"=== {url}")
        print(json.dumps(snap, indent=2, default=str)[:2500])
        await page.evaluate("window.scrollBy(0, 800)")
        await asyncio.sleep(2)
        snap2 = await page.evaluate(SNAP_JS)
        result[url + "#after-scroll"] = {k: snap2[k] for k in ("linkCount", "matchedPhrases", "skeletons")}
        print("after scroll:", result[url + "#after-scroll"])
    os.makedirs("live_test_output", exist_ok=True)
    with open("live_test_output/hirist_feed_probe.json", "w") as f:
        json.dump(result, f, indent=2, default=str)
    print("Wrote live_test_output/hirist_feed_probe.json")
    await browser.stop(fast=True)
    await reset_shared_playwright()
    print("Done.")


if __name__ == "__main__":
    asyncio.run(main())
