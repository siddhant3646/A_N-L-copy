"""Targeted keyword search over pattern corpus."""
import json

P = json.load(open("config/qa_patterns.json"))["patterns"]

def show(pid):
    g = P.get(pid)
    if not g:
        print(f"  == {pid} MISSING")
        return
    print(f"  == {pid} | cat={g.get('category')} default={g.get('default')!r} "
          f"prio={g.get('priority')}")
    print(f"     patterns: {g.get('patterns')}")
    print(f"     neg: {g.get('negative_patterns')}")
    print(f"     itd: {g.get('input_type_defaults')}")

KEYWORDS = [
    "remotely", "3rd party", "third-party apis", "payment gateways", "gurgaon",
    "wfo", "australian", "virtual interview", "careers page", "launched a software",
    "billions", "start the new role", "guidewire", "hands on experience module",
    "current location", "reside", "technical lead", "more aligned", "hourly",
    "high volume", "available tomorrow", "event driven", "rabbitmq",
    "oracle sql", "distributed systems at scale", "primary area of expertise",
    "how immediate", "in how many day",
]
for kw in KEYWORDS:
    hits = []
    for pid, g in P.items():
        for pat in (g.get("patterns") or []):
            if kw in pat:
                hits.append((pid, g.get("default"), g.get("priority")))
                break
    print(f"\n### {kw!r}: {len(hits)} groups")
    for h in sorted(hits, key=lambda x: -(x[2] or 0))[:12]:
        print(f"   {h[0]:48s} default={h[1]!r:52s} prio={h[2]}")

print("\n\n##### FULL GROUPS #####")
for pid in [
    "remote_work_ok_yes", "contract_position_comfort", "third_party_payroll_disqualification",
    "remote_any_country", "full_time_only", "naukri_functional_area", "gcp_experience",
    "interview_virtual_slot", "virtual_interview_yes", "preference_9507",
    "no_contract", "availability_status", "interview_availability",
]:
    show(pid)
