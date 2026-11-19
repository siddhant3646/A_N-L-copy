import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JSON_PATH = ROOT / "config" / "qa_patterns.json"

print(f"Loading {JSON_PATH}...")
with open(JSON_PATH, "r", encoding="utf-8") as f:
    data = json.load(f)

patterns = data.setdefault("patterns", {})

# 1. third_party_payroll_disqualification
patterns["third_party_payroll_disqualification"] = {
    "patterns": [
        "are you comfortable to work on third party payroll?",
        "are you comfortable to work on third party payroll",
        "are you comfortable to work on 3rd party payroll",
        "are you comfortable to work on 3rd party payroll?",
        "comfortable to work on third party payroll",
        "comfortable to work on 3rd party payroll",
        "are you willing to work in 3rd party payroll ?",
        "are you willing to work in 3rd party payroll?",
        "are you willing to work in 3rd party payroll",
        "are you willing to work on 3rd party payroll",
        "willing to work in 3rd party payroll",
        "willing to work on 3rd party payroll",
        "third party payroll",
        "3rd party payroll",
        "contractual payroll",
        "willing to work on third party payroll",
        "open for third party payroll",
        "open to third party payroll"
    ],
    "category": "employment",
    "default": "No",
    "priority": 25,
    "input_type_defaults": {
        "radio": "No",
        "select": "No",
        "text": "No",
        "textarea": "No, I am only seeking full-time direct/permanent employment opportunities.",
        "checkbox": "No",
        "number": "0"
    }
}
print("Added third_party_payroll_disqualification")

# 2. work_permit_required_gate
patterns["work_permit_required_gate"] = {
    "patterns": [
        "do you require a work permit to work in this location?",
        "do you require a work permit to work in this location",
        "do you require a work permit?",
        "do you require a work permit",
        "will you require a work permit now or in the future?",
        "will you require a work permit now or in the future",
        "will you require a work permit",
        "require a work permit to work in this location",
        "require a work permit",
        "need a work permit to work in this location",
        "need a work permit",
        "do you need a work permit",
        "do you require work authorization or visa sponsorship",
        "do you need a work permit to work in this location"
    ],
    "category": "work_authorization",
    "default": "No",
    "priority": 25,
    "input_type_defaults": {
        "radio": "No",
        "select": "No",
        "text": "No",
        "textarea": "No, I am an Indian citizen and legally authorized to work in India without any work permit or sponsorship.",
        "checkbox": "No",
        "number": "0"
    }
}
print("Added work_permit_required_gate")

# Update wa_work_permit negative patterns
if "wa_work_permit" in patterns:
    negs = patterns["wa_work_permit"].setdefault("negative_patterns", [])
    for w in ["require", "need", "do you require", "will you require", "would you require", "in this location", "to work in this location"]:
        if w not in negs:
            negs.append(w)
    print("Updated wa_work_permit negative patterns")

# 3. compliance_freelancing_other_clients
patterns["compliance_freelancing_other_clients"] = {
    "patterns": [
        "are you currently freelancing or working with any other client?",
        "are you currently freelancing or working with any other client",
        "are you freelancing or working with any other client",
        "currently freelancing or working with any other client",
        "working with any other client",
        "working with any other client?",
        "freelancing or working with any other client",
        "are you currently freelancing",
        "are you currently freelancing?",
        "are you working with any other client",
        "currently freelancing"
    ],
    "category": "compliance",
    "default": "No",
    "priority": 25,
    "input_type_defaults": {
        "radio": "No",
        "select": "No",
        "text": "No",
        "textarea": "No, I am working full-time at Everbridge and am not engaged in any freelancing, moonlighting, or side client work.",
        "checkbox": "No",
        "number": "0"
    }
}
print("Added compliance_freelancing_other_clients")

# 4. cooling_period_recent_interview
patterns["cooling_period_recent_interview"] = {
    "patterns": [
        "taken interview with virtusa in recent one year?",
        "taken interview with virtusa in recent one year",
        "taken interview with virtusa recently ?",
        "taken interview with virtusa recently",
        "taken interview with virtusa in recent 6 months",
        "interviewed with virtusa in the last 6 months",
        "interviewed with virtusa in the last 1 year",
        "taken interview with virtusa",
        "have you interviewed with virtusa in the past 6 months",
        "have you taken interview with virtusa in the past 6 months",
        "cooling period",
        "are you in a cooling period",
        "cooling-off period"
    ],
    "category": "compliance",
    "default": "No",
    "priority": 25,
    "input_type_defaults": {
        "radio": "No",
        "select": "No",
        "text": "No",
        "textarea": "No",
        "checkbox": "No",
        "number": "0"
    }
}
print("Added cooling_period_recent_interview")

# 5. shift_preference
patterns["shift_preference"] = {
    "patterns": [
        "please share your shift preference",
        "share your shift preference",
        "what is your shift preference",
        "shift preference",
        "preferred shift",
        "shift preference?",
        "preference for shift"
    ],
    "category": "preference",
    "default": "Day Job",
    "priority": 20,
    "input_type_defaults": {
        "radio": "Day Job",
        "select": "Day Job",
        "text": "Day Job",
        "textarea": "Day Job",
        "checkbox": "Day Job",
        "number": ""
    }
}
print("Added shift_preference")

# 6. primary_backend_language
patterns["primary_backend_language"] = {
    "patterns": [
        "which primary backend language you have worked upon?",
        "which primary backend language you have worked upon",
        "primary backend language you have worked upon",
        "which primary backend language have you worked upon",
        "primary backend language",
        "which primary backend language",
        "primary backend programming language",
        "primary backend tech"
    ],
    "category": "technical",
    "default": "Java",
    "priority": 25,
    "input_type_defaults": {
        "radio": "Java",
        "select": "Java",
        "text": "Java",
        "textarea": "Java (Java 17 / Java 21) & Spring Boot",
        "checkbox": "Java",
        "number": ""
    }
}
print("Added primary_backend_language")

if "skills_tech_stack" in patterns:
    negs = patterns["skills_tech_stack"].setdefault("negative_patterns", [])
    for w in ["primary backend language", "backend language"]:
        if w not in negs:
            negs.append(w)
    print("Updated skills_tech_stack negative patterns")

# 7. reactive_programming_skill
patterns["reactive_programming_skill"] = {
    "patterns": [
        "reactive programming",
        "reactive programming experience",
        "experience in reactive programming",
        "years of experience in reactive programming",
        "reactive programming (spring webflux / project reactor)",
        "project reactor",
        "project reactor experience"
    ],
    "category": "skills",
    "default": "4.2 Years",
    "priority": 25,
    "input_type_defaults": {
        "radio": "4.2",
        "select": "4.2 Years",
        "text": "4.2 Years of experience with reactive programming using Spring WebFlux, Project Reactor, and RxJava.",
        "textarea": "4.2 Years of experience with reactive programming using Spring WebFlux, Project Reactor, and RxJava.",
        "number": "4",
        "checkbox": "Yes"
    }
}
print("Added reactive_programming_skill")

if "skills_languages" in patterns:
    negs = patterns["skills_languages"].setdefault("negative_patterns", [])
    for w in ["reactive", "reactive programming"]:
        if w not in negs:
            negs.append(w)
    print("Updated skills_languages negative patterns")

# 8. are_you_based_out_of
patterns["are_you_based_out_of"] = {
    "patterns": [
        "are you based out of?",
        "are you based out of",
        "where are you based out of",
        "where are you based out of?",
        "based out of",
        "based out of?"
    ],
    "category": "location",
    "default": "Bengaluru",
    "priority": 25,
    "input_type_defaults": {
        "radio": "Bengaluru",
        "select": "Bengaluru",
        "text": "Bengaluru",
        "textarea": "Bengaluru, Karnataka, India",
        "checkbox": "Bengaluru",
        "number": "",
        "select-location": "Bengaluru"
    }
}
print("Added are_you_based_out_of")

# 9. candidate_willing_location_work_from
patterns["candidate_willing_location_work_from"] = {
    "patterns": [
        "which location is the candidate willing to work from?",
        "which location is the candidate willing to work from",
        "which location is candidate willing to work from",
        "location candidate is willing to work from",
        "which location are you willing to work from"
    ],
    "category": "location",
    "default": "Bangalore",
    "priority": 25,
    "input_type_defaults": {
        "radio": "Bangalore",
        "select": "Bangalore",
        "text": "Bangalore",
        "textarea": "Bangalore",
        "checkbox": "Bangalore",
        "number": ""
    }
}
print("Added candidate_willing_location_work_from")

# 10. f2f_interview_location_bangalore
patterns["f2f_interview_location_bangalore"] = {
    "patterns": [
        "willing to available for f2f interview on 21st nov 2026",
        "willing to available for f2f interview",
        "available for f2f interview on 21st nov",
        "willing to be available for f2f interview",
        "available for f2f interview in bangalore"
    ],
    "category": "location",
    "default": "Bangalore (Ecospace)",
    "priority": 25,
    "input_type_defaults": {
        "radio": "Bangalore (Ecospace)",
        "select": "Bangalore (Ecospace)",
        "text": "Bangalore (Ecospace)",
        "textarea": "Bangalore (Ecospace)",
        "checkbox": "Bangalore (Ecospace)",
        "number": ""
    }
}
print("Added f2f_interview_location_bangalore")

# 11. naukri_current_employment_status_options
patterns["naukri_current_employment_status_options"] = {
    "patterns": [
        "your current employment status",
        "current employment status",
        "current employment status?",
        "employment status"
    ],
    "category": "notice_period",
    "default": "Serving Notice Period",
    "priority": 25,
    "input_type_defaults": {
        "radio": "Serving Notice Period",
        "select": "Serving Notice Period",
        "text": "Serving Notice Period (15 days remaining)",
        "textarea": "Serving Notice Period (15 days remaining)",
        "checkbox": "Serving Notice Period",
        "number": "15"
    }
}
print("Added naukri_current_employment_status_options")

# 12. desired_start_date priority and dynamic boost
if "desired_start_date" in patterns:
    patterns["desired_start_date"]["priority"] = 25
    patterns["desired_start_date"]["default"] = "__DYNAMIC_LWD__"
    patterns["desired_start_date"]["dynamic_answer"] = True
    patterns["desired_start_date"].setdefault("input_type_defaults", {})["text"] = "__DYNAMIC_LWD__"
    patterns["desired_start_date"]["input_type_defaults"]["textarea"] = "__DYNAMIC_LWD__"
    print("Updated desired_start_date")

# 13. embedded_c_experience
patterns["embedded_c_experience"] = {
    "patterns": [
        "how many years of experience do you have in embedded c?",
        "how many years of experience do you have in embedded c",
        "years of experience in embedded c",
        "experience in embedded c",
        "embedded c experience",
        "how many years of experience in embedded c"
    ],
    "category": "experience",
    "default": "0 Years",
    "priority": 25,
    "input_type_defaults": {
        "radio": "0",
        "select": "0 Years",
        "text": "0 Years",
        "textarea": "0 Years",
        "number": "0",
        "checkbox": "No"
    }
}
print("Added embedded_c_experience")

# 14. low_monthly_ctc_gate
patterns["low_monthly_ctc_gate"] = {
    "patterns": [
        "are you comfortable with 28k to 30k monthly ctc?",
        "are you comfortable with 28k to 30k monthly ctc",
        "comfortable with 28k to 30k monthly ctc",
        "28k to 30k monthly ctc",
        "are you comfortable with 20k to 25k monthly ctc",
        "are you comfortable with 25k to 30k monthly ctc",
        "are you comfortable with 15k to 20k monthly ctc",
        "are you comfortable with monthly ctc?"
    ],
    "category": "salary",
    "default": "No",
    "priority": 25,
    "input_type_defaults": {
        "radio": "No",
        "select": "No",
        "text": "No",
        "textarea": "No, my current compensation is 23 LPA (~1.92 Lakhs/month), so this monthly CTC range is not acceptable.",
        "checkbox": "No",
        "number": "0"
    }
}
print("Added low_monthly_ctc_gate")

if "monthly_salary" in patterns:
    negs = patterns["monthly_salary"].setdefault("negative_patterns", [])
    for w in ["comfortable", "are you comfortable", "okay with", "ok with", "agree", "28k", "30k", "25k", "20k", "15k"]:
        if w not in negs:
            negs.append(w)
    print("Updated monthly_salary negative patterns")

# 15. exp_aws_migration_boolean
patterns["exp_aws_migration_boolean"] = {
    "patterns": [
        "any exp in aws migration ?",
        "any exp in aws migration",
        "any experience in aws migration",
        "experience in aws migration",
        "do you have experience in migration of java application to aws?"
    ],
    "category": "skills",
    "default": "Yes",
    "priority": 22,
    "input_type_defaults": {
        "radio": "Yes",
        "select": "Yes",
        "checkbox": "Yes",
        "text": "Yes, 4.2 Years of experience migrating monolithic and on-premise Java applications to AWS ECS/EKS.",
        "textarea": "Yes, 4.2 Years of experience migrating monolithic and on-premise Java applications to AWS ECS/EKS.",
        "number": "4"
    }
}
print("Added exp_aws_migration_boolean")

# 16. professional_background_company_type
patterns["professional_background_company_type"] = {
    "patterns": [
        "which of the following best describes your professional background",
        "which of the following best describes your professional background?",
        "best describes your professional background",
        "professional background"
    ],
    "category": "employment",
    "default": "Top product company",
    "priority": 25,
    "input_type_defaults": {
        "radio": "Top product company",
        "select": "Top product company",
        "text": "Top product company",
        "textarea": "Top product company (Everbridge - Global Enterprise Critical Event Management Product Company)",
        "checkbox": "Top product company",
        "number": ""
    }
}
print("Added professional_background_company_type")

# Save back to JSON
print(f"Saving updated patterns to {JSON_PATH}...")
with open(JSON_PATH, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2, ensure_ascii=False)

print("Successfully updated qa_patterns.json!")
