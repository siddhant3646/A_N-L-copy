#!/usr/bin/env python3
"""Replay qa_results.csv rows through the real Q&A pipeline.

Usage: .venv/bin/python scratch_replay_audit.py [date-prefix ...]
Defaults to all rows.
"""
import csv
import io
import contextlib
import json
import sys
import re
from collections import defaultdict

from src.sentinel.agent import SentinelAgent

CSV_PATH = "/Users/siddhant/Desktop/sentinel_errors/qa_results.csv"


def norm(s):
    s = (s or "").strip().lower()
    s = re.sub(r"\s+", " ", s)
    s = s.strip().strip(".")
    return s


def main():
    prefixes = sys.argv[1:] or None
    with open(CSV_PATH, newline="", encoding="utf-8", errors="replace") as f:
        rows = list(csv.DictReader(f))
    print(f"# loaded {len(rows)} rows", file=sys.stderr)

    agent = SentinelAgent()
    results = []
    for idx, r in enumerate(rows, start=2):  # CSV line number (header=line1)
        ts = r.get("timestamp", "")
        if prefixes and not any(ts.startswith(p) for p in prefixes):
            continue
        q = (r.get("question") or "").strip()
        sel = (r.get("selected_option") or "").strip()
        opts = [o for o in (r.get("options") or "").split(", ")]
        opts = [o.strip() for o in opts if o.strip()]
        itype = (r.get("input_type") or "").strip().lower()
        plat = (r.get("platform") or "").strip()
        if plat.lower() == "linkedin_form":
            plat = "linkedin_form"
        else:
            plat = plat.lower()
        agent._current_platform = plat
        answer = None
        conf = 0.0
        err = ""
        if q:
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    answer, conf = agent._fuzzy_match_question(q)
            except Exception as exc:  # noqa
                err = f"fuzzy error: {exc}"
        rtype = itype if itype else "select"
        picked = ""
        pconf = 0.0
        if answer is not None:
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    picked, pconf = agent._match_answer_to_options(
                        str(answer), opts, q, rtype
                    )
            except Exception as exc:  # noqa
                err = (err + f" | match error: {exc}").strip(" |")
        results.append(
            {
                "line": idx,
                "ts": ts,
                "platform": plat,
                "question": q,
                "logged_answer": (r.get("answer") or "").strip(),
                "logged_sel": sel,
                "answer": answer,
                "picked": picked,
                "pconf": round(pconf or 0, 3),
                "fconf": round(conf or 0, 3),
                "input_type": itype,
                "options": opts,
                "status": (r.get("status") or "").strip(),
                "source": (r.get("source") or "").strip(),
                "err": err,
            }
        )

    # Write full results for later inspection.
    with open("scratch_replay_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    exact = mismatch = blank_now_answered = no_ans = 0
    for x in results:
        logged = norm(x["logged_sel"])
        got = norm(x["picked"])
        if not logged:
            if got:
                blank_now_answered += 1
            continue
        if not got:
            no_ans += 1
            continue
        if logged == got:
            exact += 1
        else:
            mismatch += 1
    print(f"# rows replayed: {len(results)}")
    print(f"# exact matches: {exact}")
    print(f"# mismatches: {mismatch}")
    print(f"# blank->answered: {blank_now_answered}")
    print(f"# no answer produced: {no_ans}")


if __name__ == "__main__":
    main()
