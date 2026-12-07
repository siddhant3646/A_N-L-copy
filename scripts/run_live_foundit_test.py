"""Live end-to-end test for the Foundit task.

Runs the real production handler (`_handle_foundit_apply_task`) through
`SentinelAgent.run` with a small application cap, captures screenshots/DOM,
then:

1. inspects the production qa_results.csv for rows written during the run,
2. exercises `log_qa_result` against a throwaway CSV to prove the write path,
3. shows the Applied-jobs page after the run.

Run:
    FOUNDIT_MAX_APPLICATIONS=2 .venv/bin/python scripts/run_live_foundit_test.py
"""
import asyncio
import csv
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.core.config import CHROME_USER_DATA
from src.sentinel.run import Browser, cleanup_tmp_root, stop_shared_playwright
from src.sentinel.agent import create_agent
from src.sentinel import prompts

OUTPUT_DIR = Path("live_test_output") / "foundit_live"
SCREENSHOT_DIR = OUTPUT_DIR / "screenshots"
DOM_DIR = OUTPUT_DIR / "dom"
FOUNDIT_HOME = "https://www.foundit.in/home/user"
APPLIED_JOBS_URL = "https://www.foundit.in/seeker/dashboard?activeTab=applied"

CSV_PATH = os.path.expanduser("~/Desktop/sentinel_errors/qa_results.csv")


def csv_rows():
    if not os.path.exists(CSV_PATH):
        return 0
    with open(CSV_PATH, newline="", encoding="utf-8", errors="ignore") as f:
        return sum(1 for _ in csv.DictReader(f))


async def capture_state(page, label: str):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    safe = label.replace(" ", "_").replace("/", "_").replace(":", "_")
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    DOM_DIR.mkdir(parents=True, exist_ok=True)
    try:
        await page.screenshot(path=str(SCREENSHOT_DIR / f"{timestamp}_{safe}.png"))
    except Exception as e:
        print(f"   ⚠️ screenshot failed: {e}")
    try:
        html = await page.content()
        with open(DOM_DIR / f"{timestamp}_{safe}.html", "w", encoding="utf-8") as f:
            f.write(html)
    except Exception as e:
        print(f"   ⚠️ DOM dump failed: {e}")


def new_csv_rows(before_count: int):
    """Return the rows appended to qa_results.csv since the snapshot."""
    if not os.path.exists(CSV_PATH):
        return []
    with open(CSV_PATH, newline="", encoding="utf-8", errors="ignore") as f:
        rows = list(csv.DictReader(f))
    return rows[before_count:]


def verify_writer(agent):
    """Exercise the CSV writer against a throwaway file (no prod pollution)."""
    tmp = tempfile.NamedTemporaryFile(suffix=".csv", delete=False)
    tmp.close()
    # The writer only emits a header when the target does not exist yet.
    os.unlink(tmp.name)
    original = agent.QA_RESULTS_CSV
    try:
        agent.QA_RESULTS_CSV = tmp.name
        agent.log_qa_result(
            question="LIVE TEST: synthetic foundit question",
            answer="15 days",
            input_type="text",
            options=[],
            selected_option="15 days",
            confidence=0.99,
            status="submitted",
            platform="foundit",
            url="https://www.foundit.in/job/live-test",
            source="pattern_match",
            job_id_or_url="https://www.foundit.in/job/live-test",
        )
        size = os.path.getsize(tmp.name)
        raw = open(tmp.name, encoding="utf-8", errors="ignore").read()
        print(f"   writer debug: size={size} raw={raw[:160]!r}")
        with open(tmp.name, newline="", encoding="utf-8", errors="ignore") as f:
            rows = list(csv.DictReader(f))
        print(f"   writer check: {len(rows)} row(s) -> {rows[0] if rows else 'NONE'}")
        return bool(rows) and rows[0].get("platform") == "foundit"
    finally:
        agent.QA_RESULTS_CSV = original
        try:
            os.unlink(tmp.name)
        except OSError:
            pass


async def main():
    max_apps = os.getenv("FOUNDIT_MAX_APPLICATIONS", "2")
    os.environ["FOUNDIT_MAX_APPLICATIONS"] = max_apps
    print(f"🚀 Live Foundit test (FOUNDIT_MAX_APPLICATIONS={max_apps})")

    before_rows = csv_rows()
    print(f"📊 qa_results.csv rows before: {before_rows}")

    browser = Browser(headless=False, user_data_dir=CHROME_USER_DATA)
    agent = create_agent()
    try:
        await browser.start()
        page = await browser.get_current_page() or await browser.new_page()

        await page.goto(FOUNDIT_HOME, wait_until="domcontentloaded", timeout=45000)
        await asyncio.sleep(5)
        await capture_state(page, "foundit_home")

        agent._page = page
        agent.browser = browser

        print("▶️ Running Foundit Apply Task...")
        success = await agent.run(task_description=prompts.FOUNDIT_JOB_APPLY_TASK)
        await capture_state(page, "after_task")

        print(f"\n📊 Result: success={success}, applications_submitted={agent.metrics.get('applications_submitted')}, "
              f"questions_answered={agent.metrics.get('questions_answered')}")

        # 1) Rows written to the production CSV during the run
        appended = new_csv_rows(before_rows)
        print(f"\n📊 qa_results.csv rows after: {csv_rows()} (+{len(appended)})")
        foundit_rows = [r for r in appended if (r.get("platform") or "") == "foundit"]
        print(f"📊 foundit rows appended: {len(foundit_rows)}")
        for r in foundit_rows[:10]:
            print(f"   {r.get('question')!r} -> {r.get('answer')!r} [{r.get('input_type')}] {r.get('status')}")

        # 2) Writer path check
        writer_ok = verify_writer(agent)
        print(f"📊 CSV writer check: {'PASS' if writer_ok else 'FAIL'}")

        # 3) Applied-jobs page
        await page.goto(APPLIED_JOBS_URL, wait_until="domcontentloaded", timeout=45000)
        await asyncio.sleep(4)
        await capture_state(page, "applied_jobs")
        count_text = await page.evaluate("""() => {
            const m = (document.body ? document.body.innerText : '').match(/Showing\\s+(\\d+)\\s+jobs/i);
            return m ? m[1] : '';
        }""")
        print(f"📊 Applied jobs page: showing {count_text or '?'} jobs")

        summary = {
            "success": success,
            "applications_submitted": agent.metrics.get("applications_submitted"),
            "questions_answered": agent.metrics.get("questions_answered"),
            "csv_rows_appended": len(appended),
            "foundit_csv_rows": len(foundit_rows),
            "writer_check": writer_ok,
            "applied_jobs_shown": count_text,
        }
        print(f"\nSUMMARY {summary}")
    except Exception as e:
        print(f"❌ Live test error: {e}")
        import traceback
        traceback.print_exc()
        if agent._page:
            await capture_state(agent._page, "error_state")
    finally:
        print("🔒 Closing browser...")
        await browser.stop(fast=False)
        await stop_shared_playwright()
        cleanup_tmp_root()
        print("🏁 Live foundit test finished.")


if __name__ == "__main__":
    asyncio.run(main())
