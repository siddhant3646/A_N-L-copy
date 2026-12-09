"""Find corpus groups whose patterns contain any of the given substrings."""
import json
import sys

PATTERNS = json.load(open('config/qa_patterns.json'))['patterns']

QUERIES = [
    "currently reside in this role",
    "required location",
    "fine with 3rd party payroll",
    "third party payroll",
    "multithreading",
    "race condition",
    "integrated third-party api",
    "third-party apis",
    "third party apis",
    "managed high volume api",
    "billions of calls",
    "submitted the application form",
    "careers page",
    "start the new role",
    "1-2 weeks",
    "guidewire certification",
    "guidewire certifications",
    "independently designed and developed a saas",
    "saas product or mvp",
    "previously launched a software product",
    "launched a software product",
    "which module you have hands on",
    "module you have hands",
    "role would be more aligned",
    "guidewire policy centre integration",
    "guidewire policy center integration",
    "guidewire claim",
    "property and casualty",
    "willing to work remotely",
    "remotely full-time",
    "australian shift",
    "shift timings",
    "primary area of expertise",
    "in how many day can you join",
    "available tomorrow for",
    "virtual discussion",
    "face to face interview",
    "virtual interview on this coming week",
    "open to working on a contract basis",
    "contractual position",
    "holding an aws certification",
    "aws certification",
    "wfo",
    "ahmedabad",
    "gurgaon",
    "work location",
    "comfortable for",
    "immediate join",
    "how immediate",
]

for q in QUERIES:
    hits = []
    for pid, g in PATTERNS.items():
        for p in g.get('patterns', []):
            if q in p:
                hits.append((pid, g.get('default'), g.get('priority')))
                break
    print(f"\n### {q!r}  ({len(hits)} groups)")
    for pid, d, pr in hits[:12]:
        print(f"   {pid} | default={d!r} | prio={pr}")
