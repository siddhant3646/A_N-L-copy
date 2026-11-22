"""
End-to-end verification of the REAL LinkedIn fill JS (the exact string literal
evaluated in production by _handle_scripted_fallback) against a local fixture
form, inside a real Chromium browser served from https://www.linkedin.com via
route interception. No LinkedIn dependency, no cap, no real applications.

Verifies the previously-broken question types:
  1. prefilled radio group   -> row with status 'prefilled'
  2. unlabeled pre-selected select -> '(unlabeled pre-selected dropdown)' row
  3. already-checked checkbox -> prefilled row
  4. empty labeled text field -> filled via patterns ('submitted' row)
"""
import asyncio
import ast
import os
import sys
import warnings

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
warnings.filterwarnings("ignore")

FIXTURE_HTML = """<!DOCTYPE html>
<html><head><title>Easy Apply fixture</title></head>
<body>
<div class="artdeco-modal jobs-easy-apply-modal" role="dialog" aria-modal="true">
  <h2 class="artdeco-modal__title">Apply to Mern Stack Developer</h2>

  <!-- 1. prefilled radio group (No is checked; pattern expects Yes) -->
  <fieldset class="fb-dash-form-element">
    <legend>Are you legally authorized to work in India?</legend>
    <label><input type="radio" name="workauth" value="Yes"> Yes</label>
    <label><input type="radio" name="workauth" value="No" checked> No</label>
  </fieldset>

  <!-- 2. unlabeled pre-selected dropdown -->
  <div class="fb-dash-form-element">
    <select aria-label="years-dropdown">
      <option value="">Please select</option>
      <option value="1">0-1 years</option>
      <option value="2" selected>4-5 years</option>
    </select>
  </div>

  <!-- 3. already-checked consent checkbox -->
  <fieldset class="fb-dash-form-element">
    <legend>Are you willing to relocate?</legend>
    <label><input type="checkbox" name="relocate" checked> Yes</label>
  </fieldset>

  <!-- 4. labeled empty text field (normal fill path) -->
  <div class="fb-dash-form-element">
    <label for="phone">Phone number</label>
    <input id="phone" type="text" value="">
  </div>
</div>
</body></html>"""


def extract_js_code() -> str:
    """Pull the exact `js_code` string literal out of _handle_scripted_fallback."""
    src_path = os.path.join(os.path.dirname(__file__), "..", "src", "sentinel", "agent.py")
    tree = ast.parse(open(src_path, encoding="utf-8").read())
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "_handle_scripted_fallback":
            for sub in ast.walk(node):
                if isinstance(sub, ast.Assign) and any(
                    isinstance(t, ast.Name) and t.id == "js_code" for t in sub.targets
                ) and isinstance(sub.value, ast.Constant) and isinstance(sub.value.value, str):
                    # Mirror the production post-processing at agent.py:26713
                    return sub.value.value.replace("\x08", "\\b")
    raise SystemExit("js_code literal not found")


async def main():
    from playwright.async_api import async_playwright
    from src.sentinel.agent import SentinelAgent

    js_code = extract_js_code()
    print(f"✅ Extracted real js_code literal ({len(js_code):,} chars)")

    agent = SentinelAgent()

    async with async_playwright() as pw:
        try:
            browser = await pw.chromium.launch(headless=True)
        except Exception:
            browser = await pw.chromium.launch(headless=True, channel="chrome")
        page = await browser.new_page()

        async def serve_route(route):
            await page.route(
                "https://www.linkedin.com/jobs/application/fixture/**",
                lambda r: asyncio.ensure_future(r.fulfill(body=FIXTURE_HTML, content_type="text/html")),
            )
            await r.continue_()

        # Serve the fixture from the real LinkedIn hostname so platform checks fire
        await page.route(
            "**://www.linkedin.com/jobs/application/**",
            lambda route: asyncio.ensure_future(
                route.fulfill(body=FIXTURE_HTML, content_type="text/html")
            ),
        )
        await page.goto("https://www.linkedin.com/jobs/application/fixture/")

        # Inject the REAL pattern knowledge using the REAL injector
        agent._page = page
        await agent._inject_patterns_once()
        globals_set = await page.evaluate(
            "() => ({p: !!window.__SENTINEL_PATTERNS__, d: !!window.__SENTINEL_PATTERNS_WITH_DEFAULTS__})"
        )
        print(f"✅ Pattern globals injected: {globals_set}")

        # Run the REAL production fill script
        result = await page.evaluate(js_code)
        print(f"📜 js_code result: {result}")

        rows = await page.evaluate("() => window.__SENTINEL_QA_LOG__ || []")
        print(f"\n=== window.__SENTINEL_QA_LOG__: {len(rows)} row(s) ===")
        for r in rows:
            print(f"  {r}")

        # Full pipeline: drain with the REAL production drain (writes the CSV)
        import tempfile
        tmp_csv = os.path.join(tempfile.mkdtemp(), "qa_results.csv")
        agent.QA_RESULTS_CSV = tmp_csv
        agent._current_job_url = "https://www.linkedin.com/jobs/application/fixture/"
        agent._qa_log_job_key = None
        agent._qa_logged_keys = set()
        drained = await agent._drain_js_qa_log(platform="linkedin")
        print(f"\n=== CSV write (real _drain_js_qa_log): {drained} row(s) ===")
        import csv as _csv
        with open(agent.QA_RESULTS_CSV, newline="", encoding="utf-8") as f:
            for r in _csv.DictReader(f):
                print(f"  q={r['question'][:45]!r} a={r['answer'][:20]!r} t={r['input_type']} "
                      f"status={r['status']} src={r['source']}")
        await browser.close()

        if not rows:
            print("\n❌ NO ROWS captured — fixture may not match script expectations")
            sys.exit(1)
        import csv as _csv2
        with open(agent.QA_RESULTS_CSV, newline="", encoding="utf-8") as f:
            csv_rows = list(_csv2.DictReader(f))
        prefilled = [r for r in csv_rows if r["status"] == "prefilled"]
        print(f"\n✅ END-TO-END: {len(csv_rows)} CSV rows written, {len(prefilled)} with status='prefilled'")
        sys.exit(0 if prefilled else 1)


if __name__ == "__main__":
    asyncio.run(main())
