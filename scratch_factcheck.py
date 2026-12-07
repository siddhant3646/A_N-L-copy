#!/usr/bin/env python3
"""Heuristic fact-check of the *logged* answers in qa_results.csv.

Independent of the replay: flags rows whose logged answer/selected_option
contradicts the candidate facts. Prints candidates for manual review.
"""
import csv
import re
import sys

CSV_PATH = "/Users/siddhant/Desktop/sentinel_errors/qa_results.csv"
SCOPE = ("2026-12-05", "2026-12-06", "2026-12-07")


def check(r):
    q = (r["question"] or "")
    ql = q.lower()
    a = (r["answer"] or "").strip()
    s = (r["selected_option"] or "").strip()
    blob = (a + " || " + s).lower()
    out = []

    def add(m):
        out.append(m)

    # experience / years
    if re.search(r"how many years of experience|years of experience|total experience|yoe|how many years", ql):
        nums = re.findall(r"\d+(?:\.\d+)?", blob)
        bad = [n for n in nums if float(n) not in (0.0, 1.0, 2.0, 3.0, 4.0, 4.5, 54.0)]
        if bad:
            add(f"experience question with odd number(s) {bad}")
        if re.search(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b", blob):
            add("date leaked into experience answer")

    # strong proficiency / proficient
    if re.search(r"strong proficiency|are you proficient|proficient in|do you have (strong )?(hands.?on|experience) with", ql):
        if re.match(r"^\d+(\.\d+)?\s*(years?)?$", blob.strip()):
            add("proficiency question answered with a bare number")

    # expected ctc
    if re.search(r"expected (ctc|salary|compensation)|ectc|exp ctc|salary expectation", ql) and "current" not in ql:
        if re.search(r"\b23\b", blob) and not re.search(r"\b30\b", blob):
            add("expected CTC shows only 23")
        if re.search(r"\b2300000\b", blob) and not re.search(r"\b3000000\b", blob):
            add("expected CTC shows only 2300000")

    # current ctc
    if re.search(r"current (ctc|salary|compensation)|cctc|present ctc", ql) and "expected" not in ql:
        if re.search(r"\b30\b", blob) and not re.search(r"\b23\b", blob):
            add("current CTC shows only 30")
        if re.search(r"\b3000000\b", blob) and not re.search(r"\b2300000\b", blob):
            add("current CTC shows only 3000000")

    # compound CTC
    if re.search(r"current and expected|current\s*&\s*expected|cctc.*ectc|both current", ql):
        if not (re.search(r"\b23\b", blob) and re.search(r"\b30\b", blob)):
            add("compound CTC missing 23 or 30")

    # notice
    if re.search(r"notice period|how soon|availability to join|when can you join|joining", ql):
        if re.match(r"^\d{1,2}/\d{1,2}/\d{2,4}", blob.strip()):
            add("notice/join question answered with a bare date")
        if re.search(r"\b(30|60|90)\s*(days|day)?\b", blob) and "15" not in blob:
            add("notice period shows 30/60/90 not 15")

    # employer on headcount / org size
    if re.search(r"(headcount|size of|how many (people|employees)|team size|organization size)", ql):
        if re.search(r"everbridge|fiserv|nielsen|deloitte|okta", blob):
            add("headcount/size question answered with employer name")

    # join-window stolen by yes/no
    if re.search(r"within how many days|how many days will you be able|join window|notice.*days", ql):
        if blob.strip() in ("yes", "no", "yes || yes", "no || no"):
            add("join-window answered Yes/No")

    # location answered yes/no
    if re.search(r"\b(city|location|based in|residing)\b", ql):
        if blob.strip() in ("yes", "no") and "willing" not in ql and "relocat" not in ql:
            add("location question answered Yes/No")

    # PII leak: DOB/phone/email into non-PII
    if re.search(r"17/12/2000|12/17/2000", blob) and not re.search(r"birth|dob|age|date of birth", ql):
        add("DOB leaked into non-DOB question")
    if re.search(r"7905828880|\+91-?7905828880", blob) and not re.search(r"phone|mobile|contact|whatsapp", ql):
        add("phone leaked into non-phone question")
    if re.search(r"siddhant3646@gmail\.com", blob) and not re.search(r"email|mail", ql):
        add("email leaked into non-email question")

    # "how many years" with tech where candidate should be 4.5 but answer <2  (already covered)

    return out


def main():
    rows = list(csv.DictReader(open(CSV_PATH, newline="", encoding="utf-8", errors="replace")))
    scope = [r for r in rows if r["timestamp"][:10] in SCOPE]
    print(f"# scope rows: {len(scope)} (dates {SCOPE})")
    flagged = []
    for i, r in enumerate(rows, start=2):
        if r["timestamp"][:10] not in SCOPE:
            continue
        if not (r["question"] or "").strip():
            continue
        msgs = check(r)
        if msgs:
            flagged.append((i, r, msgs))
    print(f"# flagged: {len(flagged)}")
    for i, r, msgs in flagged:
        print(f"#{i} [{r['platform']}/{r['input_type']}] {r['source']}")
        print(f"   Q: {r['question'][:120]}")
        print(f"   answer={r['answer']!r} sel={r['selected_option']!r} opts={r['options'][:80]!r}")
        print(f"   -> {msgs}")
        print()


if __name__ == "__main__":
    main()
