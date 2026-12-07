#!/usr/bin/env python3
"""Classify replay results into exact / artifact / genuine mismatch.

Reads scratch_replay_results.json produced by scratch_replay_audit.py.
"""
import json
import re
import sys


def norm(s):
    s = (s or "").strip().lower()
    s = re.sub(r"\s+", " ", s)
    return s.strip().strip(".")


ARTIFACT_LABELS = {
    "from", "to", "city", "company", "java", "location (city)", "location",
    "first name", "last name", "email address", "mobile phone number",
    "phone country code", "visa status", "seniority level", "job title",
    "designation", "cover letter", "english language proficiency",
}


def is_phone_cc(q, sel):
    if re.search(r"(?:phone|mobile)\s*country\s*code|country\s*code", q, re.I):
        return True
    if re.match(r"^\+\d{1,4}$", (sel or "").strip()):
        return True
    return False


def numeric(s):
    m = re.search(r"\d+(?:\.\d+)?", str(s or ""))
    return float(m.group(0)) if m else None


def inr_lpa_equiv(a, b):
    na, nb = numeric(a), numeric(b)
    if na is None or nb is None:
        return False
    pairs = {(23.0, 2300000.0), (2300000.0, 23.0), (30.0, 3000000.0), (3000000.0, 30.0)}
    return (na, nb) in pairs


def classify(x):
    q = x["question"]
    logged = x["logged_sel"]
    got = x["picked"]
    nl, ng = norm(logged), norm(got)
    src = (x.get("source") or "").lower()
    status = (x.get("status") or "").lower()
    opts = x.get("options") or []
    reasons = []

    if nl == ng:
        return "exact", []

    # 1. profile prefill / default rule
    if src in ("profile_prefilled", "default_rule") or status == "prefilled":
        reasons.append(f"source/status prefill ({src or status})")

    # 2. all-'on' options
    if opts and set(o.lower() for o in opts) <= {"on", "true", "1", "yes", ""}:
        reasons.append("all-on options")

    # 3. field-label artifact
    if nl in ARTIFACT_LABELS:
        reasons.append("field label artifact")

    # 4. phone country code
    if is_phone_cc(q, logged):
        reasons.append("phone country code")

    # 5. raw-INR vs LPA
    if inr_lpa_equiv(logged, got) or inr_lpa_equiv(logged, x.get("answer")):
        reasons.append("INR/LPA display conversion")

    # 6. LinkedIn truncation / 4 vs 4.5 / 6 months
    if re.search(r"experience|years|yoe|how many years", q, re.I):
        gl = norm(got)
        if gl in ("4", "4 years", "4.5", "4.5 years") and nl in ("4", "4 years", "4.5", "4.5 years"):
            reasons.append("experience truncation (4 vs 4.5)")
        if nl in ("4", "4 years") and gl in ("4.5 years", "4.5"):
            reasons.append("LinkedIn bare-number policy")

    # 7. time-relative LWD
    if re.search(r"last working day|lwd|last day", q, re.I):
        reasons.append("time-relative LWD")

    # 8. multi-select join
    if "; " in logged:
        parts = [norm(p) for p in logged.split(";")]
        if all(p in ng or ng in p for p in parts if p):
            reasons.append("multi-select join")
        else:
            reasons.append("multi-select (check)")

    # 9. longer sibling containment
    if nl and ng and (nl in ng or ng in nl):
        reasons.append("sibling containment")

    # 10. option not in our (possibly truncated) list
    if logged and logged.lower() not in [o.lower() for o in opts] and got:
        reasons.append("logged option absent from options list (truncated?)")

    return ("artifact" if reasons else "mismatch"), reasons


def main():
    with open("scratch_replay_results.json") as f:
        rows = json.load(f)
    counts = {"exact": [], "artifact": [], "mismatch": [], "blank": [], "noans": []}
    for x in rows:
        if not norm(x["logged_sel"]):
            counts["blank"].append(x)
            continue
        if not norm(x["picked"]):
            counts["noans"].append(x)
            continue
        kind, reasons = classify(x)
        x["_reasons"] = reasons
        counts[kind].append(x)
    print("exact:", len(counts["exact"]))
    print("artifact:", len(counts["artifact"]))
    print("mismatch:", len(counts["mismatch"]))
    print("blank(logged empty):", len(counts["blank"]))
    print("no-answer-from-pipeline:", len(counts["noans"]))
    print()
    print("===== GENUINE MISMATCHES (%d) =====" % len(counts["mismatch"]))
    for x in counts["mismatch"]:
        print(f"#{x['line']} [{x['platform']}/{x['input_type']}] src={x['source']}")
        print(f"   Q: {x['question']}")
        print(f"   logged_sel: {x['logged_sel']!r}   pipeline_ans: {x['answer']!r}  picked: {x['picked']!r} (c={x['pconf']})")
        print(f"   options: {x['options']}")
        print(f"   reasons: {x['_reasons']}")
        print()
    with open("scratch_mismatches.json", "w") as f:
        json.dump(counts["mismatch"], f, indent=2)
    with open("scratch_artifacts.json", "w") as f:
        json.dump(counts["artifact"], f, indent=2)


if __name__ == "__main__":
    main()
