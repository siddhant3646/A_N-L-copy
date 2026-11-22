#!/usr/bin/env python3
"""
apply_deep_audit_fixes.py
Applies deep audit fixes to config/qa_patterns.json.
"""

import json
import os
import sys

PATTERNS_FILE = os.path.join(os.path.dirname(__file__), "..", "config", "qa_patterns.json")

def main():
    print(f"Loading {PATTERNS_FILE}...")
    with open(PATTERNS_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    pats = data["patterns"]

    # 1. current_salary: bump priority from 7 to 12 so generic Current CTC matches 23 LPA
    if "current_salary" in pats:
        pats["current_salary"]["priority"] = 12
        pats["current_salary"]["default"] = "23 LPA"
        cur_pats = set(pats["current_salary"].get("patterns", []))
        for p in [
            "what is your current ctc?",
            "what is your current ctc",
            "current ctc",
            "cctc",
            "what is your cctc",
            "your cctc"
        ]:
            cur_pats.add(p)
        pats["current_salary"]["patterns"] = sorted(list(cur_pats))
        pats["current_salary"]["input_type_defaults"] = {
            "text": "23 LPA",
            "textarea": "23 LPA",
            "select": "23 LPA",
            "radio": "23",
            "number": "23",
            "text_inr": "2300000",
            "text_lpa": "23",
            "checkbox": "23"
        }
        print("Updated current_salary priority to 12 and input_type_defaults")

    # 2. ctc_in_lakhs: remove generic patterns that steal from current_salary
    if "ctc_in_lakhs" in pats:
        remove_pats = {"cctc", "what is your cctc", "your cctc"}
        pats["ctc_in_lakhs"]["patterns"] = [
            p for p in pats["ctc_in_lakhs"].get("patterns", []) if p not in remove_pats
        ]
        print("Cleaned generic patterns from ctc_in_lakhs")

    # 3. variable_component: add negative patterns so expected gross total compensation doesn't match 0
    if "variable_component" in pats:
        neg = set(pats["variable_component"].get("negative_patterns", []))
        for np in [
            "total compensation",
            "gross total",
            "base plus",
            "expected yearly",
            "expected compensation",
            "expected total",
            "gross total compensation"
        ]:
            neg.add(np)
        pats["variable_component"]["negative_patterns"] = sorted(list(neg))
        print("Added negative patterns to variable_component")

    # 4. expected_yearly_gross_total_compensation (NEW)
    pats["expected_yearly_gross_total_compensation"] = {
        "patterns": [
            "what is your expected yearly gross total compensation for this position in your local currency (base plus any variable pay)?",
            "what is your expected yearly gross total compensation for this position in your local currency (base plus any variable pay)",
            "what is your expected yearly gross total compensation for this position in your local currency",
            "what is your expected yearly gross total compensation for this position in your local currency?",
            "expected yearly gross total compensation for this position in your local currency (base plus any variable pay)?",
            "expected yearly gross total compensation for this position in your local currency (base plus any variable pay)",
            "expected yearly gross total compensation for this position in your local currency",
            "expected yearly gross total compensation",
            "gross total compensation for this position in your local currency",
            "expected gross total compensation"
        ],
        "category": "salary",
        "default": "3000000",
        "priority": 22,
        "numeric_default": "3000000",
        "inr_default": "3000000",
        "lpa_default": "30",
        "input_type_defaults": {
            "text": "3000000",
            "textarea": "30 LPA (Fixed Expected Gross Total Compensation)",
            "radio": "30",
            "select": "30 LPA",
            "number": "3000000",
            "text_inr": "3000000",
            "text_lpa": "30",
            "checkbox": "30"
        }
    }
    print("Added expected_yearly_gross_total_compensation")

    # 5. work_authorization_us: add all US authorization variants
    if "work_authorization_us" in pats:
        us_pats = set(pats["work_authorization_us"].get("patterns", []))
        for p in [
            "are you legally authorized to work in the u.s ?",
            "are you legally authorized to work in the u.s?",
            "are you legally authorized to work in the u.s",
            "are you legally authorized to work in the us ?",
            "are you legally authorized to work in the us?",
            "are you legally authorized to work in the us",
            "legally authorized to work in the u.s ?",
            "legally authorized to work in the u.s?",
            "legally authorized to work in the u.s",
            "legally authorized to work in the us",
            "authorized to work in the u.s.",
            "authorized to work in the u.s",
            "authorized to work in the us",
            "work authorization in the u.s",
            "work authorization in the us"
        ]:
            us_pats.add(p)
        pats["work_authorization_us"]["patterns"] = sorted(list(us_pats))
        pats["work_authorization_us"]["default"] = "No"
        pats["work_authorization_us"]["priority"] = 25
        print("Updated work_authorization_us patterns and priority")

    # 6. formal_leadership_people_mgmt_years: add team management patterns (0 years)
    if "formal_leadership_people_mgmt_years" in pats:
        mgmt_pats = set(pats["formal_leadership_people_mgmt_years"].get("patterns", []))
        for p in [
            "how many years of experience do you have in team management?",
            "how many years of experience do you have in team management",
            "years of experience do you have in team management",
            "how many years of experience in team management",
            "years of experience in team management",
            "experience in team management",
            "team management experience",
            "years of team management experience"
        ]:
            mgmt_pats.add(p)
        pats["formal_leadership_people_mgmt_years"]["patterns"] = sorted(list(mgmt_pats))
        pats["formal_leadership_people_mgmt_years"]["priority"] = 22
        pats["formal_leadership_people_mgmt_years"]["default"] = "0"
        pats["formal_leadership_people_mgmt_years"]["input_type_defaults"] = {
            "text": "0",
            "number": "0",
            "radio": "0",
            "select": "No experience",
            "checkbox": "0",
            "textarea": "0 years of formal people management or team management experience. I am a hands-on Software Engineer 2."
        }
        print("Updated formal_leadership_people_mgmt_years with team management patterns")

    # 7. previous_employee_of_company (NEW)
    pats["previous_employee_of_company"] = {
        "patterns": [
            "are you a previous employee of aptiv as contractor full time",
            "are you a previous employee of aptiv as contractor or full time",
            "are you a previous employee of aptiv",
            "are you a previous employee",
            "previous employee of",
            "previous employee",
            "are you a former employee",
            "former employee of",
            "former employee",
            "were you previously employed by",
            "were you previously employed with",
            "have you previously worked as contractor or full time",
            "previously worked as contractor or full time",
            "previously worked as a contractor"
        ],
        "category": "compliance",
        "default": "No",
        "priority": 22,
        "negative_patterns": ["everbridge"],
        "input_type_defaults": {
            "radio": "No",
            "select": "No",
            "checkbox": "No",
            "text": "No",
            "textarea": "No - I have not previously worked for or been employed by this company. My current employer is Everbridge.",
            "number": "0"
        }
    }
    print("Added previous_employee_of_company")

    # 8. full_time_only: add negative patterns so ex-employee questions don't match
    if "full_time_only" in pats:
        ft_neg = set(pats["full_time_only"].get("negative_patterns", []))
        for np in [
            "previous employee",
            "former employee",
            "ex-employee",
            "contractor full time",
            "contractor or full time",
            "previously worked"
        ]:
            ft_neg.add(np)
        pats["full_time_only"]["negative_patterns"] = sorted(list(ft_neg))
        print("Added negative patterns to full_time_only")

    # 9. full_name: add full name question variants
    if "full_name" in pats:
        fn_pats = set(pats["full_name"].get("patterns", []))
        for p in [
            "what is your full name?",
            "what is your full name",
            "what's your full name",
            "what is your name?",
            "what is your name",
            "what is your name ?",
            "enter your name",
            "your name",
            "name as per aadhar"
        ]:
            fn_pats.add(p)
        pats["full_name"]["patterns"] = sorted(list(fn_pats))
        print("Added question variants to full_name")

    # 10. highest_qualification_comprehensive: add minimum qualification variants
    if "highest_qualification_comprehensive" in pats:
        hq_pats = set(pats["highest_qualification_comprehensive"].get("patterns", []))
        for p in [
            "what is your minimum qualification?",
            "what is your minimum qualification",
            "what is minimum qualification",
            "minimum qualification",
            "minimum educational qualification"
        ]:
            hq_pats.add(p)
        pats["highest_qualification_comprehensive"]["patterns"] = sorted(list(hq_pats))
        print("Added minimum qualification variants to highest_qualification_comprehensive")

    # 11. last_working_date and last_working_day: add typo variants
    for lwd_key in ["last_working_date", "last_working_day"]:
        if lwd_key in pats:
            lwd_pats = set(pats[lwd_key].get("patterns", []))
            for p in [
                "what is your las working day?",
                "what is your las working day",
                "what is your las working date?",
                "what is your las working date",
                "las working day",
                "las working date"
            ]:
                lwd_pats.add(p)
            pats[lwd_key]["patterns"] = sorted(list(lwd_pats))
    print("Added las working day typo variants to last_working_date and last_working_day")

    # 12. backend_technologies_worked_with: add extensive hands-on experience & back-end phrasings
    if "backend_technologies_worked_with" in pats:
        be_pats = set(pats["backend_technologies_worked_with"].get("patterns", []))
        for p in [
            "which back-end technologies do you have extensive hands-on experience with? (select all that apply)",
            "which back-end technologies do you have extensive hands-on experience with",
            "which backend technologies do you have extensive hands-on experience with? (select all that apply)",
            "which backend technologies do you have extensive hands-on experience with",
            "which back-end technologies do you have experience with",
            "which backend technologies do you have experience with",
            "backend technologies do you have extensive hands-on experience with"
        ]:
            be_pats.add(p)
        pats["backend_technologies_worked_with"]["patterns"] = sorted(list(be_pats))
        pats["backend_technologies_worked_with"]["priority"] = 20
        pats["backend_technologies_worked_with"]["input_type_defaults"]["radio"] = "Java"
        pats["backend_technologies_worked_with"]["input_type_defaults"]["select"] = "Java"
        pats["backend_technologies_worked_with"]["input_type_defaults"]["checkbox"] = "Java"
        print("Updated backend_technologies_worked_with")

    # 13. frontend_technologies_worked_with (NEW)
    pats["frontend_technologies_worked_with"] = {
        "patterns": [
            "which front-end technologies do you have extensive hands-on experience with? (select all that apply)",
            "which front-end technologies do you have extensive hands-on experience with",
            "which frontend technologies do you have extensive hands-on experience with? (select all that apply)",
            "which frontend technologies do you have extensive hands-on experience with",
            "which front-end technologies do you have experience with",
            "which frontend technologies do you have experience with",
            "frontend technologies do you have extensive hands-on experience with"
        ],
        "category": "technical_screening",
        "default": "React.js, JavaScript, TypeScript, HTML/CSS, Tailwind CSS",
        "priority": 20,
        "input_type_defaults": {
            "text": "React.js, JavaScript, TypeScript, HTML/CSS, Tailwind CSS",
            "textarea": "React.js, JavaScript, TypeScript, HTML/CSS, Tailwind CSS, Redux, and modern frontend workflows.",
            "radio": "React",
            "select": "React",
            "checkbox": "Javascript",
            "number": ""
        }
    }
    print("Added frontend_technologies_worked_with")

    # 14. cpp_development_experience (NEW)
    pats["cpp_development_experience"] = {
        "patterns": [
            "what is experience in c++ 14 version?",
            "what is experience in c++ 14 version",
            "what is relavent experience in c++ development?",
            "what is relavent experience in c++ development",
            "what is relevant experience in c++ development?",
            "what is relevant experience in c++ development",
            "experience in c++ 14 version",
            "relavent experience in c++ development",
            "relevant experience in c++ development"
        ],
        "category": "experience",
        "default": "4.5 Years",
        "priority": 18,
        "input_type_defaults": {
            "text": "4.5 Years",
            "textarea": "4.5 Years of experience in C++ and systems programming.",
            "number": "4.5",
            "radio": "4.5",
            "select": "4.5 Years",
            "checkbox": "4.5"
        }
    }
    print("Added cpp_development_experience")

    # 15. edge_ai_hardware_worked_on (NEW)
    pats["edge_ai_hardware_worked_on"] = {
        "patterns": [
            "which edge ai hardware have you worked on (hailo, nvidia jetson, intel movidius, arm ethos-u, google coral)?",
            "which edge ai hardware have you worked on (hailo, nvidia jetson, intel movidius, arm ethos-u, google coral)",
            "which edge ai hardware have you worked on",
            "edge ai hardware have you worked on",
            "edge ai hardware you worked on",
            "edge ai hardware worked on"
        ],
        "category": "technical_screening",
        "default": "None / NA",
        "priority": 18,
        "input_type_defaults": {
            "text": "None / NA",
            "textarea": "None - My focus is on cloud backend systems, microservices, and distributed architecture (AWS, Docker, Kubernetes).",
            "radio": "None",
            "select": "None",
            "checkbox": "No",
            "number": "0"
        }
    }
    print("Added edge_ai_hardware_worked_on")

    print(f"Total pattern groups now: {len(pats)}")
    print(f"Writing to {PATTERNS_FILE}...")
    tmp = PATTERNS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, PATTERNS_FILE)
    print("Saved successfully!")

if __name__ == "__main__":
    main()
