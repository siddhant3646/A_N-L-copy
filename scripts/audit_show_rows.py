import csv
import os
import sys

CSV = os.path.expanduser("~/Desktop/sentinel_errors/qa_results.csv")
NEEDLES = [
    "currently reside in this role",
    "comfortable for gurgaon as your work",
    "wfo ahmedabad",
    "holding an aws certification",
    "guidewire",
    "certification on sap",
    "integrated third-party apis",
    "managed high volume api",
    "start the new role within the next 1",
    "independently designed and developed a saas",
    "previously launched a software product",
    "australian shift",
    "willing to work remotely full-time",
    "available tomorrow for virtual discussion",
    "in how many day can you join",
    "which role would be more aligned",
    "in which module you have hands on",
    "primary area of expertise",
    "proficiency in programming languages such as java, sql",
    "multithreading or race condition bug",
    "your skill?",
    "how many years of experience in gcp",
    "2-6 years of experience building production software",
]
rows = list(csv.DictReader(open(CSV, newline="", encoding="utf-8")))
print(f"total CSV rows: {len(rows)}")
for i, r in enumerate(rows, start=2):
    q = (r.get("question") or "").lower()
    if any(n in q for n in NEEDLES):
        print(f"\n#{i} [{r.get('platform')}] status={r.get('status')!r} source={r.get('source')!r}")
        print(f"   Q: {(r.get('question') or '')[:110]!r}")
        print(f"   answer={r.get('answer')!r} selected_option={r.get('selected_option')!r} input={r.get('input_type')!r} opts={(r.get('options') or '')[:120]!r}")
