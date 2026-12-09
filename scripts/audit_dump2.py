"""Dump full definitions of candidate pattern groups for the audit fix list."""
import json

P = json.load(open("config/qa_patterns.json"))["patterns"]

PIDS = [
    # race condition
    "preference_9507", "race_condition_experience", "race_condition_fixed",
    # remote / full-time
    "full_time_only", "linkedin_remote_preference", "remote_work_ok_yes",
    "remote_any_country", "remote_work_location", "remote_work_preference",
    # third-party / contract
    "third_party_payroll_disqualification", "no_vendor", "no_contract",
    "contract_ok", "contract_position_comfort", "contract_work_ok",
    "vendor_payroll_ok",
    # shift / interview availability
    "naukri_shift_preference", "available_tomorrow", "interview_availability",
    "availability_status", "interview_virtual_slot", "virtual_interview_yes",
    # GCP / hands-on module / functional area
    "gcp_experience", "skill_exp_gcp", "relevant_experience", "tech_experience_yesno",
    "naukri_functional_area", "primary_area_of_expertise",
    # certs
    "azure_certifications_specify", "az204_certification", "certifications_comprehensive",
    "certificate_sap", "sap_certification", "guidewire_certification",
    "certification_aws", "certifications", "preference_2803", "certifications_any",
    "certification_details",
    # launched / saas / mvp
    "previous_employee_of_company", "built_product_from_scratch_yesno",
    "independently_designed_architecture_web_applications",
    "screening_comma_independently_worked", "do_you_have_exp_yesno",
    # joining
    "joining_date", "notice_period_days", "earliest_start_date", "immediate_join",
    # location yes/no
    "current_location_yesno", "reside_in_location",
]

def show(pid):
    g = P.get(pid)
    if not g:
        print(f"\n== {pid} :: MISSING")
        return
    print(f"\n== {pid} | cat={g.get('category')} default={g.get('default')!r} "
          f"prio={g.get('priority')} exact={g.get('requires_exact_match')}")
    print("  patterns:", g.get("patterns"))
    print("  neg:", g.get("negative_patterns"))
    print("  itd:", g.get("input_type_defaults"))
    extra = {k: v for k, v in g.items()
             if k not in ("patterns", "category", "default", "priority",
                          "negative_patterns", "input_type_defaults")}
    if extra:
        print("  extra:", extra)

for pid in PIDS:
    show(pid)
