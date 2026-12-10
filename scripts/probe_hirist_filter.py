"""Live probe: does overriding the remembered Hirist experience filter revive the feed?

Read-only. Tries URL variants on the Java category page and reports the final
URL + how many a[href*="/j/"] links render.
"""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.core.config import CHROME_USER_DATA
from src.sentinel.run import Browser, reset_shared_playwright

VARIANTS = [
    "https://www.hirist.tech/k/java-jobs?ref=popular_tag",
    "https://www.hirist.tech/k/java-jobs?ref=popular_tag&minexp=0&maxexp=99",
    "https://www.hirist.tech/k/java-jobs?ref=popular_tag&minexp=1&maxexp=3",
    "https://www.hirist.tech/jobfeed",
]

SNAP_JS = r"""() => {
  const links = [...new Set([...document.querySelectorAll('a[href*="/j/"]')].map(a => a.getAttribute('href')))];
  const body = ((document.body && document.body.innerText) || '');
  const chip = (body.match(/Filter By:[\s\S]{0,120}/) || [''])[0].replace(/\n+/g, ' | ');
  return {url: location.href, title: document.title, linkCount: links.length,
          sample: links.slice(0, 5), filterChip: chip,
          noResult: /no result found/i.test(body)};
}
"""


async def main():
    browser = Browser(headless=False, user_data_dir=CHROME_USER_DATA)
    await browser.start()
    page = await browser.get_current_page() or await browser.new_page()
    result = {}
    for url in VARIANTS:
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        await asyncio.sleep(6)
        snap = await page.evaluate(SNAP_JS)
        result[url] = snap
        print(f"=== {url}\n   -> {json.dumps(snap, default=str)[:400]}")
    os.makedirs("live_test_output", exist_ok=True)
    with open("live_test_output/hirist_filter_probe.json", "w") as f:
        json.dump(result, f, indent=2, default=str)
    print("Wrote live_test_output/hirist_filter_probe.json")
    await browser.stop(fast=True)
    await reset_shared_playwright()


if __name__ == "__main__":
    asyncio.run(main())
