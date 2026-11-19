#!/usr/bin/env python3
"""
Deep audit fixes script - Round 2 (Nov 19, 2026).
Applies high-priority pattern updates to config/qa_patterns.json:
1. cooling_period_appeared_for_interview (Priority 25, No)
2. embedded_and_product_design_zero (Priority 25, No experience / 0)
3. data_privacy_consent_acknowledgment (Priority 25, I agree / Yes)
4. ai_generated_code_percentage (Priority 25, 30%)
5. pure_python_fullstack_screening (Priority 25, Yes, I have fullstack Python experience...)
6. pan_details_saturday_drive (Priority 25, MTKPS1941P)
7. negative_patterns updates to prevent cross-pollution:
   - location patterns exclude interview / cooling period
   - notice period patterns exclude PAN card details
"""

import json
import os
import sys

CONFIG_PATH = os.path.abspath("config/qa_patterns.json")

def main():
    print(f"Loading {CONFIG_PATH}...")
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    patterns = data.get("patterns", {})
    print(f"Loaded {len(patterns)} pattern groups.")

    # 1. cooling_period_appeared_for_interview
    patterns["cooling_period_appeared_for_interview"] = {
        "patterns": [
            "have you ever appeared for an interview at any exl location during the last 90 days? if 'yes' then please mention the date :",
            "have you ever appeared for an interview at any exl location during the last 90 days",
            "have you ever appeared for an interview at any exl location",
            "have you ever appeared for an interview at any location during the last 90 days",
            "have you ever appeared for an interview during the last 90 days",
            "have you appeared for an interview during the last 90 days",
            "appeared for an interview at any location during the last 90 days",
            "appeared for an interview at any location",
            "appeared for an interview during the last 90 days",
            "attended an interview during the last 90 days",
            "attended an interview in the last 90 days",
            "interview at any location during the last 90 days",
            "interviewed in the last 90 days"
        ],
        "category": "compliance",
        "default": "No",
        "priority": 25,
        "input_type_defaults": {
            "text": "No",
            "textarea": "No",
            "radio": "No",
            "select": "No",
            "checkbox": "No",
            "number": "0"
        }
    }

    # 2. Update embedded_and_product_design_zero
    embedded_patterns = patterns.get("embedded_and_product_design_zero", {})
    existing_pats = set(embedded_patterns.get("patterns", []))
    new_embedded_pats = [
        "how many years of experience do you have in embedded c++ ?",
        "how many years of experience do you have in embedded c++",
        "how many years of experience do you have in rtos ?",
        "how many years of experience do you have in rtos",
        "how many years of experience do you have in device drivers ?",
        "how many years of experience do you have in device drivers",
        "how many years of experience do you have in embedded c?",
        "how many years of experience do you have in embedded c",
        "years of experience in embedded c++",
        "years of experience in rtos",
        "years of experience in device drivers",
        "experience in embedded c++",
        "experience in rtos",
        "experience in device drivers"
    ]
    for p in new_embedded_pats:
        existing_pats.add(p)
    embedded_patterns["patterns"] = sorted(list(existing_pats))
    embedded_patterns["default"] = "0 Years"
    embedded_patterns["priority"] = 25
    embedded_patterns["input_type_defaults"] = {
        "radio": "No experience",
        "select": "No experience",
        "text": "0 Years",
        "textarea": "0 Years",
        "number": "0",
        "checkbox": "No"
    }
    patterns["embedded_and_product_design_zero"] = embedded_patterns

    # 3. data_privacy_consent_acknowledgment
    patterns["data_privacy_consent_acknowledgment"] = {
        "patterns": [
            "by submitting my application i acknowledge and consent to the data privacy policies of the westernacher group. i am particularly aware about the exchange of my information within the westernacher group, as well as that my data could be transferred to third countries. i understand that my application data may be stored for up to 24 months for statutory and recruitment‑related purposes. https://westernacher.com/wp-content/uploads/2022/02/data-protection-information.pdf",
            "by submitting my application i acknowledge and consent to the data privacy policies of the westernacher group",
            "by submitting my application i acknowledge and consent to the data privacy policies",
            "i acknowledge and consent to the data privacy policies",
            "i understand that my application data may be stored for up to 24 months for statutory and recruitment-related purposes",
            "i understand that my application data may be stored for up to 24 months",
            "data privacy policies of the westernacher group"
        ],
        "category": "compliance",
        "default": "I agree",
        "priority": 25,
        "input_type_defaults": {
            "text": "I agree",
            "textarea": "I acknowledge and agree to the data privacy policies.",
            "radio": "Yes",
            "select": "Yes",
            "checkbox": "Yes",
            "number": "1"
        }
    }

    # 4. ai_generated_code_percentage
    patterns["ai_generated_code_percentage"] = {
        "patterns": [
            "in your daily practice, how much code is ai generated? (in percentage)",
            "in your daily practice, how much code is ai generated",
            "how much code is ai generated? (in percentage)",
            "how much code is ai generated",
            "percentage of code that is ai generated",
            "ai generated code percentage",
            "how much of your code is ai generated",
            "percentage of daily code is ai generated"
        ],
        "category": "technical",
        "default": "30%",
        "priority": 25,
        "input_type_defaults": {
            "text": "30%",
            "number": "30",
            "radio": "30%",
            "select": "30%",
            "textarea": "Around 30% of boilerplate, unit test scaffolding, and repetitive logic is AI-assisted using GitHub Copilot and Claude, while core architecture, business domain logic, and complex system designs are handcrafted."
        }
    }

    # 5. pure_python_fullstack_screening
    patterns["pure_python_fullstack_screening"] = {
        "patterns": [
            "we are looking pure python fullstack developers only (please dont apply ur profile not matching)",
            "we are looking pure python fullstack developers only",
            "pure python fullstack developers only",
            "looking pure python fullstack developers only",
            "pure python fullstack developer"
        ],
        "category": "technical",
        "default": "Yes, I have fullstack Python experience with FastAPI, Django, and React.",
        "priority": 25,
        "input_type_defaults": {
            "text": "Yes, I have fullstack Python experience with FastAPI, Django, and React.",
            "textarea": "Yes, I have fullstack Python experience building production services with FastAPI, Django, and React alongside my primary Java/Spring Boot stack.",
            "radio": "Yes",
            "select": "Yes",
            "checkbox": "Yes"
        }
    }

    # 6. pan_details_saturday_drive
    patterns["pan_details_saturday_drive"] = {
        "patterns": [
            "if available to join in ltm for this saturday drive, please mention your pan details for us to process your candidature further",
            "if available to join in ltm for this saturday drive, please mention your pan details",
            "please mention your pan details for us to process your candidature further",
            "mention your pan details for us to process your candidature further"
        ],
        "category": "personal_info",
        "default": "MTKPS1941P",
        "priority": 25,
        "sensitive": True,
        "requires_exact_match": True,
        "input_type_defaults": {
            "text": "MTKPS1941P",
            "textarea": "MTKPS1941P",
            "radio": "MTKPS1941P",
            "select": "MTKPS1941P",
            "checkbox": "MTKPS1941P",
            "number": ""
        }
    }

    # 7. Add negative patterns to location patterns
    loc_keys = ["are_you_based_out_of", "location_specific", "current_location", "location"]
    for k in loc_keys:
        if k in patterns:
            np_list = patterns[k].get("negative_patterns", [])
            for neg in ["appeared for an interview", "interviewed with", "cooling period", "attended an interview", "interview at"]:
                if neg not in np_list:
                    np_list.append(neg)
            patterns[k]["negative_patterns"] = np_list

    # 8. Add negative patterns to notice period patterns
    np_keys = ["notice_period", "notice_period_phrases", "notice_period_in_months_exact"]
    for k in np_keys:
        if k in patterns:
            np_list = patterns[k].get("negative_patterns", [])
            for neg in ["pan details", "pan card", "pan number", "saturday drive"]:
                if neg not in np_list:
                    np_list.append(neg)
            patterns[k]["negative_patterns"] = np_list

    print(f"Total pattern groups now: {len(patterns)}")
    data["patterns"] = patterns

    print("Writing updated patterns to config/qa_patterns.json...")
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print("Done! Patterns updated successfully.")

if __name__ == "__main__":
    main()
