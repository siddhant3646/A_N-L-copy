"""Classify replayed rows: was the LIVE logged answer valid against the options?

A row is a candidate genuine bug when the live answer was blank or not among the
options (and the question offered options). Rows where the live answer was a
valid option are treated as live-correct; any replay disagreement there is a
replay-proxy gap, not a live failure.
"""
import json
import re

rows = json.load(open("/tmp/replay_rows.json"))

ARTIFACT_LOGGED = {"on", "true", "false", ""}
CITY = {
    "bengaluru", "bangalore", "hyderabad", "pune", "chennai", "mumbai", "delhi",
    "noida", "gurgaon", "gurugram", "kolkata", "ahmedabad", "bhubaneshwar",
}


def norm(s):
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def logged_valid(logged, options, question):
    l = norm(logged)
    if not l:
        return False
    if l in ARTIFACT_LOGGED:
        return False
    # field's own label
    if l == norm(question):
        return False
    if options:
        opts = [norm(o) for o in options]
        if l in opts:
            return True
        # logged may be a multi-select join
        parts = [norm(p) for p in re.split(r";\s*", logged) if p.strip()]
        if parts and all(p in opts for p in parts):
            return True
        return False
    return True


bugs = []
for r in rows:
    q, logged, opts = r["question"], r["logged"], r["options"]
    val = logged_valid(logged, opts, q)
    if not val:
        bugs.append(r)

print(f"total rows replayed: {len(rows)}")
print(f"rows with invalid/blank LIVE answer: {len(bugs)}")
print()

# group by question
byq = {}
for r in bugs:
    byq.setdefault(r["question"], []).append(r)

for q, rs in sorted(byq.items(), key=lambda kv: -len(kv[1])):
    r0 = rs[0]
    lines = [x["line"] for x in rs]
    print(f"[{len(rs)}x] {r0['platform']} | {q[:100]}")
    print(f"     logged={r0['logged']!r} resolved={r0['resolved']!r} opts={r0['options'][:8]}")
    print(f"     lines={lines}")
