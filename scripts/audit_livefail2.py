"""Refined classification of replay rows -> genuine-bug candidates.

Excludes known artifacts and keeps only rows where the LIVE answer is blank or
not a member of a *real* option set (not the all-`on` optgroup artifact, not the
phone picker, not the field's own label, not the resume upload).
"""
import json
import re

rows = json.load(open("/tmp/replay_rows.json"))

# artifact question fingerprints
ART_Q = re.compile(
    r"phone country code|resume|follow .* to stay up|confirmed$|we must fill this position urgently"
    r"|availab.* join within \d+ days|available to work from office|proficiency in"
    r"|experience with devops|your total years or experience|siddhantsinghresume",
    re.I,
)
ART_LOGGED = {"on", "true", "false", ""}


def norm(s):
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def real_options(opts):
    if not opts:
        return True  # no options captured; treat as free-text
    low = [norm(o) for o in opts]
    if all(o in ("on", "true", "false", "") for o in low):
        return False
    return True


cands = []
for r in rows:
    q, logged, opts = r["question"], r["logged"], r["options"]
    if ART_Q.search(q):
        continue
    if not real_options(opts):
        continue
    l = norm(logged)
    if l in ART_LOGGED or l == norm(q):
        live_state = "blank" if not l else "artifact"
    elif opts:
        opts_n = [norm(o) for o in opts]
        parts = [norm(p) for p in re.split(r";\s*", logged) if p.strip()]
        if l in opts_n or (len(parts) > 1 and all(p in opts_n for p in parts) and parts):
            live_state = "valid"
        else:
            live_state = "invalid"
    else:
        live_state = "valid"
    cands.append((live_state, r))

# live wrong/dropped
live_bad = [(st, r) for st, r in cands if st in ("blank", "invalid")]
print(f"rows where LIVE answer was blank/invalid against real options: {len(live_bad)}")

byq = {}
for st, r in live_bad:
    byq.setdefault(r["question"], []).append((st, r))

for q, rs in sorted(byq.items(), key=lambda kv: -len(kv[1])):
    r0 = rs[0][1]
    print(f"\n[{len(rs)}x|{rs[0][0]}] {r0['platform']}: {q[:105]}")
    print(f"      logged={r0['logged']!r}")
    print(f"      resolved={r0['resolved']!r}  match_conf={r0['match_conf']}")
    print(f"      opts={r0['options']}")

# also: live valid but replay differs and replay label is INVALID vs options
print("\n\n===== live VALID but replay invalid (live-right / replay-wrong) =====")
n = 0
seen = set()
for st, r in cands:
    if st != "valid":
        continue
    if not r["options"]:
        continue
    opts_n = [norm(o) for o in r["options"]]
    rl = norm(r["resolved"])
    if rl and rl not in opts_n:
        n += 1
        key = r["question"]
        if key in seen:
            continue
        seen.add(key)
        print(f"[{r['platform']}] {r['question'][:95]}")
        print(f"      logged={r['logged']!r} resolved={r['resolved']!r} opts={r['options'][:6]} conf={r['match_conf']}")
print(f"(total such rows: {n})")
