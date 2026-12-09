"""Replay every answered qa_results.csv row through the real Q&A pipeline.

Usage: .venv/bin/python scripts/audit_replay_qa_csv.py [csv_path] [out_path]

Writes a JSON list of rows with the resolved label/confidence for review.
"""
import csv
import io
import json
import os
import sys
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.sentinel.agent import SentinelAgent
from src.patterns.input_aware_resolver import InputType

CSV_PATH = sys.argv[1] if len(sys.argv) > 1 else "/Users/siddhant/Desktop/sentinel_errors/qa_results.csv"
OUT_PATH = sys.argv[2] if len(sys.argv) > 2 else "/tmp/replay_rows.json"

PLATFORM_MAP = {
    "LinkedIn_Form": "linkedin",
    "linkedin_form": "linkedin",
}

TYPE_MAP = {
    "text": InputType.TEXT,
    "textarea": InputType.TEXTAREA,
    "radio": InputType.RADIO,
    "select": InputType.SELECT,
    "checkbox": InputType.CHECKBOX,
    "number": InputType.NUMBER,
    "date": InputType.DATE,
    "email": InputType.EMAIL,
    "tel": InputType.TEL,
}

_OUT = io.StringIO()


def main():
    with redirect_stdout(_OUT):
        agent = SentinelAgent()

    rows = list(csv.DictReader(open(CSV_PATH, newline="", encoding="utf-8")))
    out = []
    for i, r in enumerate(rows, start=2):  # header is line 1
        q = (r.get("question") or "").strip()
        sel = (r.get("selected_option") or "").strip()
        if not q or not sel:
            continue
        platform = PLATFORM_MAP.get((r.get("platform") or "").strip(), (r.get("platform") or "default").strip())
        itype_raw = (r.get("input_type") or "").strip().lower()
        options = [o.strip() for o in (r.get("options") or "").split(", ") if o.strip()]
        with redirect_stdout(_OUT):
            agent._current_platform = platform
            ans, conf = agent._fuzzy_match_question(q)
            itype = TYPE_MAP.get(itype_raw, InputType.SELECT)
            if options:
                label, mconf = agent._match_answer_to_options(str(ans) if ans is not None else "", options, q, itype)
            else:
                label, mconf = (ans if ans is not None else ""), 0.5
        out.append({
            "line": i,
            "platform": platform,
            "input_type": itype_raw,
            "question": q,
            "logged": sel,
            "options": options,
            "pipeline_answer": ans,
            "resolved": label,
            "match_conf": mconf,
            "answer_conf": conf,
            "logged_answer": (r.get("answer") or "").strip(),
        })
    with open(OUT_PATH, "w") as f:
        json.dump(out, f, indent=1)
    print(f"replayed {len(out)} rows -> {OUT_PATH}")


if __name__ == "__main__":
    main()
