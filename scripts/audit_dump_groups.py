"""Dump full definitions of candidate pattern groups + keyword owners."""
import json
import sys

P = json.load(open("config/qa_patterns.json"))["patterns"]

PIDS = [
    "preference_9507",
    "full_time_only",
    "linkedin_remote_preference",
    "remote_work_preference",
    "no_contract",
    "contract_ok",
    "no_vendor",
    "availability_status",
    "interview_availability",
    "relevant_experience",
    "tech_experience_yesno",
    "gcp_experience",
    "naukri_shift_preference",
    "naukri_functional_area",
    "joining_date",
    "notice_period_days",
    "azure_certifications_specify",
    "certifications_comprehensive",
    "certification_aws",
    "certifications",
    "previous_employee_of_company",
    "preference_2803",
    "mulesoft_experience",
    "do_you_have_exp_yesno",
    "screening_comma_independently_worked",
    "built_product_from_scratch_yesno",
    "independently_designed_architecture_web_applications",
    "certificate_sap",
    "sap_certification",
    "guidewire_certification",
    "race_condition_experience",
    "multithreading_experience",
    "distributed_systems_rating",
    "communication_skills_rating",
]

for pid in PIDS:
    g = P.get(pid)
    if not g:
        print(f"\n== {pid} :: MISSING")
        continue
    print(f"\n== {pid} | cat={g.get('category')} default={g.get('default')!r} "
          f"prio={g.get('priority')} exact={g.get('requires_exact_match')}")
    print("  patterns:", g.get("patterns"))
    print("  neg:", g.get("negative_patterns"))
    print("  itd:", g.get("input_type_defaults"))
    print("  extra:", {k: v for k, v in g.items()
                        if k not in ("patterns", "category", "default", "priority",
                                     "negative_patterns", "input_type_defaults")})

print("\n\n########## KEYWORD OWNERS ##########")
KEYWORDS = ["race", "contract", "remotely", "remote full", "shift", "available tomorrow",
            "virtual interview", "face to face", "primary area of expertise",
            "certification", "guidewire", "high volume", "third-party", "third party",
            "launched a software product", "saas product", "mvp", "1-2 weeks", "1\u20132 weeks",
            "join", "hourly rate"]
for kw in KEYWORDS:
    hits = []
    for pid, g in P.items():
        for pat in (g.get("patterns") or []):
            if kw in pat:
                hits.append((pid, g.get("default"), g.get("priority")))
                break
    print(f"\n-- {kw!r}: {len(hits)} groups")
    for h in sorted(hits, key=lambda x: -(x[2] or 0))[:18]:
        print(f"     {h[0]:45s} default={h[1]!r:50s} prio={h[2]}")
