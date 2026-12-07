"""Live probe: capture Instahyre opportunities page structure (pagination, cards, IDs).

Read-only: never clicks Apply/View. Only navigates, scrolls, and (if a real
Next control exists) clicks Next pagination and dumps again.
"""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.core.config import CHROME_USER_DATA
from src.sentinel.run import Browser, reset_shared_playwright

URL = "https://www.instahyre.com/candidate/opportunities/?matching=true"

DUMP_JS = r"""() => {
  const out = {};
  out.url = location.href;
  out.title = document.title;
  const bodyText = (document.body.innerText || '');
  out.bodySnippet = bodyText.slice(0, 2000);
  const showing = bodyText.match(/showing[^\\n]*/i);
  out.showingLine = showing ? showing[0] : null;
  const resultsLine = bodyText.match(/search results[^\\n]*/i);
  out.resultsLine = resultsLine ? resultsLine[0] : null;
  out.scrollHeight = document.documentElement.scrollHeight;
  out.innerHeight = window.innerHeight;

  // --- Pagination candidates ---
  const paginationInfo = [];
  const pagSelectors = [
    '.pagination', '.pagination *', '[class*="pagination"]', '[class*="pager"]',
    'ul.uib-pagination', '.uib-pagination', 'nav[aria-label*="pagination" i] a',
    'a[ng-click*="page"]', 'button[ng-click*="page"]', 'a[ng-click*="next"]',
    'button[ng-click*="next"]', '[ng-click*="setPage"]', '[ng-click*="currentPage"]',
    '[ng-click*="loadMore"]', '[ng-click*="loadNext"]', '[ng-click*="showMore"]',
    'a.page-link', 'li.page-item a', '.next-page', '[class*="next-page"]',
    'button[aria-label*="next" i]', 'a[aria-label*="next" i]',
  ];
  const seen = new Set();
  for (const sel of pagSelectors) {
    try {
      document.querySelectorAll(sel).forEach(el => {
        const key = el.tagName + '|' + (el.className && el.className.toString().slice(0,80)) + '|' + (el.innerText||'').trim().slice(0,40) + '|' + (el.getAttribute('ng-click')||'');
        if (seen.has(key)) return;
        seen.add(key);
        if (paginationInfo.length < 80) {
          paginationInfo.push({
            selectorHint: sel,
            tag: el.tagName,
            id: el.id || null,
            className: (typeof el.className === 'string' ? el.className : '').slice(0, 120),
            text: (el.innerText || el.textContent || '').trim().slice(0, 80),
            href: el.getAttribute('href'),
            ngClick: el.getAttribute('ng-click'),
            ngDisabled: el.getAttribute('ng-disabled'),
            disabled: !!el.disabled,
            ariaLabel: el.getAttribute('aria-label'),
            visible: el.offsetParent !== null,
            outerHTML: el.outerHTML.slice(0, 300),
          });
        }
      });
    } catch (e) {}
  }
  out.pagination = paginationInfo;

  // --- "Showing X - Y of Z" / load-more buttons anywhere ---
  const loadMoreBtns = [];
  document.querySelectorAll('button, a').forEach(el => {
    const t = (el.innerText || el.textContent || '').trim().toLowerCase();
    if (/load more|show more|view more|see more|next page|load next/.test(t)) {
      loadMoreBtns.push({
        tag: el.tagName, id: el.id || null,
        className: (typeof el.className === 'string' ? el.className : '').slice(0,120),
        text: (el.innerText||'').trim().slice(0,80),
        ngClick: el.getAttribute('ng-click'), href: el.getAttribute('href'),
        visible: el.offsetParent !== null,
        outerHTML: el.outerHTML.slice(0,300),
      });
    }
  });
  out.loadMoreButtons = loadMoreBtns.slice(0, 20);

  // --- Job cards + IDs ---
  const cards = [];
  const cardSels = '.opportunity-card, .employer-row, .job-card, [class*="opportunity-card"], [class*="job-card"], [ng-repeat*="opportunity in opportunities"]';
  document.querySelectorAll(cardSels).forEach((el, i) => {
    if (i >= 30) return;
    const txt = (el.innerText || '').slice(0, 200).replace(/\n+/g, ' | ');
    const viewBtn = el.querySelector('button.btn-interested, button#interested-btn, button.btn-success, a.btn, button');
    cards.push({
      index: i,
      tag: el.tagName,
      id: el.id || null,
      className: (typeof el.className === 'string' ? el.className : '').slice(0, 120),
      ngRepeat: el.getAttribute('ng-repeat'),
      dataAttrs: Array.from(el.attributes).filter(a => a.name.startsWith('data-') || a.name.startsWith('ng-')).map(a => a.name + '=' + String(a.value).slice(0,60)),
      textSnippet: txt,
      viewBtn: viewBtn ? {
        tag: viewBtn.tagName, id: viewBtn.id || null,
        className: (typeof viewBtn.className === 'string' ? viewBtn.className : '').slice(0,120),
        text: (viewBtn.innerText||'').trim().slice(0,60),
        ngClick: viewBtn.getAttribute('ng-click'),
        href: viewBtn.getAttribute('href'),
        outerHTML: viewBtn.outerHTML.slice(0,300),
      } : null,
    });
  });
  out.cardCount = document.querySelectorAll(cardSels).length;
  out.cards = cards;

  // --- View buttons (all, with their card context) ---
  const viewBtns = [];
  document.querySelectorAll('button.btn-interested, button#interested-btn, button.button-interested, .opportunity-action-links button, button.btn-success').forEach((el, i) => {
    if (i >= 30) return;
    const card = el.closest('.opportunity-card, .employer-row, [class*="opportunity"], [class*="job-card"]');
    viewBtns.push({
      index: i,
      id: el.id || null,
      className: (typeof el.className === 'string' ? el.className : '').slice(0,120),
      text: (el.innerText||'').trim().slice(0,60),
      ngClick: el.getAttribute('ng-click'),
      disabled: !!el.disabled,
      visible: el.offsetParent !== null,
      cardDataAttrs: card ? Array.from(card.attributes).filter(a => a.name.startsWith('data-')).map(a => a.name+'='+String(a.value).slice(0,60)) : [],
      outerHTML: el.outerHTML.slice(0,300),
    });
  });
  out.viewBtnCount = document.querySelectorAll('button.btn-interested, button#interested-btn, button.button-interested').length;
  out.viewBtns = viewBtns;

  // --- Angular scope info (opportunities controller) ---
  try {
    if (window.angular) {
      const scopes = [];
      const roots = document.querySelectorAll('[ng-controller], .opportunities-container, #job-search, body, [class*="opportunities"]');
      roots.forEach((el, idx) => {
        if (idx >= 5) return;
        try {
          const scope = window.angular.element(el).scope();
          if (!scope) return;
          const keys = {};
          ['opportunities','total_opportunities','totalOpportunities','totalCount','currentPage','page','pageSize','perPage','totalPages','hasMore','loading','searchResults','results','jobs'].forEach(k => {
            try {
              const v = scope[k];
              if (v !== undefined) keys[k] = Array.isArray(v) ? ('array len=' + v.length) : (typeof v === 'object' ? 'object keys=' + Object.keys(v||{}).slice(0,10).join(',') : v);
            } catch(e) {}
          });
          const fnNames = Object.keys(scope).filter(k => typeof scope[k] === 'function').slice(0, 40);
          scopes.push({
            rootTag: el.tagName, rootClass: (typeof el.className==='string'?el.className:'').slice(0,80),
            controller: el.getAttribute('ng-controller'),
            keys, functions: fnNames,
          });
        } catch(e) {}
      });
      out.angularScopes = scopes;
      // $parent chain from a card / pagination element for page fns
      try {
        const probeEl = document.querySelector('.pagination, [ng-click*="page"], .opportunity-card') || document.body;
        let s = window.angular.element(probeEl).scope();
        const chain = [];
        let depth = 0;
        while (s && depth < 6) {
          const fns = Object.keys(s).filter(k => /page|next|prev|load|more|scroll|search|opportunit/i.test(k) && typeof s[k] === 'function');
          const vals = {};
          ['currentPage','page','totalPages','total_opportunities','totalOpportunities','pageSize','hasMore'].forEach(k => { try { if (s[k] !== undefined) vals[k] = Array.isArray(s[k]) ? 'len='+s[k].length : s[k]; } catch(e){} });
          chain.push({ depth, fns: fns.slice(0,30), vals });
          s = s.$parent; depth++;
        }
        out.scopeChain = chain;
      } catch(e) { out.scopeChainError = String(e); }
    } else {
      out.angularScopes = 'no window.angular';
    }
  } catch(e) { out.angularError = String(e); }

  // --- Skills/search controls present? (are we on skills-search view or results?) ---
  const skillsInput = document.querySelector('input#skills-drop-select-job-search-selectized, input#skills-selectized');
  out.hasSkillsInput = !!skillsInput;
  const searchBtn = document.querySelector('button.skills-search-btn');
  out.hasSearchBtn = !!searchBtn;
  out.sessionStorage = {};
  try {
    for (let i = 0; i < sessionStorage.length; i++) {
      const k = sessionStorage.key(i);
      if (/instahyre|sentinel/i.test(k)) out.sessionStorage[k] = (sessionStorage.getItem(k) || '').slice(0, 80);
    }
  } catch(e) {}

  return out;
}
"""

NEXT_CLICK_JS = r"""() => {
  const candidates = [];
  const sels = [
    '.pagination .next a', '.pagination li.next a', '.pagination a[ng-click*="next" i]',
    'a[ng-click*="nextPage"]', 'button[ng-click*="nextPage"]',
    '[ng-click*="setPage"]', '.uib-pagination .next a',
    'a[aria-label*="next" i]', 'button[aria-label*="next" i]',
    'a.page-link', 'li.page-item.next a', '.next-page a', '[class*="next-page"] a',
  ];
  for (const sel of sels) {
    document.querySelectorAll(sel).forEach(el => {
      if (el.offsetParent !== null) {
        candidates.push({ sel, tag: el.tagName, text: (el.innerText||'').trim().slice(0,40),
          ngClick: el.getAttribute('ng-click'), href: el.getAttribute('href'),
          className: (typeof el.className==='string'?el.className:'').slice(0,80),
          outerHTML: el.outerHTML.slice(0,250) });
      }
    });
  }
  // Angular scope page functions
  let scopeInfo = null;
  try {
    if (window.angular) {
      const probeEl = document.querySelector('.pagination, .opportunity-card, body');
      let s = window.angular.element(probeEl).scope();
      let depth = 0;
      while (s && depth < 6 && !scopeInfo) {
        for (const k of Object.keys(s)) {
          if (/nextPage|setPage|loadMore|changePage|goToPage/i.test(k) && typeof s[k] === 'function') {
            scopeInfo = { fn: k, depth };
            break;
          }
        }
        s = s.$parent; depth++;
      }
    }
  } catch(e) {}
  return { candidates: candidates.slice(0, 20), scopeInfo };
}
"""


async def main():
    out_path = os.path.join(os.path.dirname(__file__), "..", "instahyre_pagination_probe.json")
    print("Launching browser (seeded profile, background)...")
    browser = Browser(headless=False, user_data_dir=CHROME_USER_DATA)
    await browser.start()
    page = await browser.get_current_page() or await browser.new_page()
    print(f"Navigating to {URL}")
    await page.goto(URL, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(8)

    result = {"steps": {}}

    dump1 = await page.evaluate(DUMP_JS)
    result["steps"]["initial"] = dump1
    print(f"initial: url={dump1.get('url')} cards={dump1.get('cardCount')} showing={dump1.get('showingLine')!r} paginationItems={len(dump1.get('pagination') or [])} loadMore={len(dump1.get('loadMoreButtons') or [])}")
    try:
        await page.screenshot(path=os.path.join(os.path.dirname(__file__), "..", "instahyre_probe_initial.png"), full_page=False)
    except Exception as e:
        print(f"screenshot initial failed: {e}")

    # Scroll to bottom twice (infinite-scroll check), wait for lazy load
    for i in (1, 2):
        await page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
        await asyncio.sleep(4)
        d = await page.evaluate(DUMP_JS)
        result["steps"][f"after_scroll_{i}"] = d
        print(f"after scroll {i}: cards={d.get('cardCount')} showing={d.get('showingLine')!r} scrollHeight={d.get('scrollHeight')}")

    try:
        await page.screenshot(path=os.path.join(os.path.dirname(__file__), "..", "instahyre_probe_scrolled.png"), full_page=False)
    except Exception as e:
        print(f"screenshot scrolled failed: {e}")

    # Look for a Next control and try it (pagination-only; never Apply/View)
    nxt = await page.evaluate(NEXT_CLICK_JS)
    result["next_candidates"] = nxt
    print(f"next candidates: {json.dumps(nxt)[:1500]}")

    clicked = None
    if nxt.get("candidates"):
        c = nxt["candidates"][0]
        print(f"Clicking next candidate: {c}")
        try:
            await page.evaluate("""() => {
                const sels = [
                  '.pagination .next a', '.pagination li.next a',
                  'a[ng-click*="nextPage"]', 'button[ng-click*="nextPage"]',
                  '.uib-pagination .next a', 'a[aria-label*="next" i]',
                  'button[aria-label*="next" i]', 'a.page-link', 'li.page-item.next a'
                ];
                for (const sel of sels) {
                  const el = document.querySelector(sel);
                  if (el && el.offsetParent !== null) { el.scrollIntoView({block:'center'}); el.click(); return sel; }
                }
                return null;
            }""")
            clicked = c
            await asyncio.sleep(6)
            d2 = await page.evaluate(DUMP_JS)
            result["steps"]["after_next_click"] = d2
            print(f"after next: url={d2.get('url')} cards={d2.get('cardCount')} showing={d2.get('showingLine')!r}")
            try:
                await page.screenshot(path=os.path.join(os.path.dirname(__file__), "..", "instahyre_probe_next.png"), full_page=False)
            except Exception as e:
                print(f"screenshot next failed: {e}")
        except Exception as e:
            print(f"next click failed: {e}")
            result["next_click_error"] = str(e)
    result["clicked_next"] = clicked

    with open(out_path, "w") as f:
        json.dump(result, f, indent=2, default=str)
    print(f"Wrote {out_path}")

    await browser.stop(fast=True)
    await reset_shared_playwright()
    print("Done.")


if __name__ == "__main__":
    asyncio.run(main())
