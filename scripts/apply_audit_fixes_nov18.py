import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JSON_PATH = ROOT / "config" / "qa_patterns.json"

print(f"Loading {JSON_PATH}...")
with open(JSON_PATH, "r", encoding="utf-8") as f:
    data = json.load(f)

patterns = data.setdefault("patterns", {})

# 0. instahyre_multipart_profile_summary priority boost
if "instahyre_multipart_profile_summary" in patterns:
    patterns["instahyre_multipart_profile_summary"]["priority"] = 25
    print("Boosted instahyre_multipart_profile_summary priority to 25")

# 1. composite_cctc_ectc
patterns["composite_cctc_ectc"] = {
    "patterns": [
        "cctc? ectc?( in lacs)",
        "cctc? ectc? (in lacs)",
        "cctc? ectc?",
        "cctc & ectc",
        "cctc and ectc",
        "current ctc & expected ctc",
        "cctc and ectc in lacs",
        "cctc / ectc",
        "cctc, ectc",
        "cctc ectc in lacs",
        "cctc and ectc (in lacs)"
    ],
    "category": "salary",
    "default": "Current CTC: 23 LPA, Expected CTC: 30 LPA",
    "priority": 15,
    "negative_patterns": [
        "notice",
        "location",
        "total years",
        "years of experience",
        "gurgaon",
        "hybrid",
        "fintech",
        "managerial",
        "mentoring"
    ],
    "input_type_defaults": {
        "text": "Current CTC: 23 LPA, Expected CTC: 30 LPA",
        "textarea": "Current CTC: 23 LPA, Expected CTC: 30 LPA",
        "radio": "Current CTC: 23 LPA, Expected CTC: 30 LPA",
        "select": "Current CTC: 23 LPA, Expected CTC: 30 LPA",
        "checkbox": "Current CTC: 23 LPA, Expected CTC: 30 LPA",
        "number": "23"
    }
}
print("Added/Updated composite_cctc_ectc")

# 2. government_employment_inquiry
patterns["government_employment_inquiry"] = {
    "patterns": [
        "are you currently employed with government or government agency in any capacity or were employed in the last 12 months ?",
        "are you currently employed with government or government agency in any capacity or were employed in the last 12 months",
        "are you currently employed with government or government agency",
        "employed with government or government agency in any capacity",
        "are you currently employed with government",
        "employed with government agency",
        "are you a government employee",
        "government official or agency employee",
        "employment with government or government agency",
        "employed in government or public sector"
    ],
    "category": "compliance",
    "default": "No",
    "priority": 25,
    "requires_exact_match": True,
    "input_type_defaults": {
        "radio": "No",
        "select": "No",
        "text": "No",
        "textarea": "No",
        "checkbox": "No",
        "number": "0"
    }
}
print("Added/Updated government_employment_inquiry")

# Update existing domain_government with negative patterns
if "domain_government" in patterns:
    negs = patterns["domain_government"].setdefault("negative_patterns", [])
    for word in ["employed", "employment", "agency", "capacity", "official", "last 12 months"]:
        if word not in negs:
            negs.append(word)
    print("Updated domain_government negative patterns")

# 3. mulesoft_experience (maintains candidate total experience 4.2 Years / 4)
patterns["mulesoft_experience"] = {
    "patterns": [
        "how many years of experience do you have in mulesoft integration?",
        "how many years of experience do you have in mulesoft integration",
        "how many years of experience do you have in mulesoft anypoint platform?",
        "how many years of experience do you have in mulesoft anypoint platform",
        "how many years of experience do you have in cloudhub?",
        "how many years of experience do you have in cloudhub",
        "how many years of experience do you have in mulesoft?",
        "how many years of experience do you have in mulesoft",
        "years of experience in mulesoft",
        "experience in mulesoft integration",
        "experience in mulesoft anypoint platform",
        "experience in cloudhub",
        "experience in mulesoft",
        "mulesoft experience",
        "mulesoft integration experience",
        "cloudhub experience",
        "anypoint platform experience"
    ],
    "category": "experience",
    "default": "4.2 Years",
    "priority": 25,
    "input_type_defaults": {
        "radio": "4.2",
        "select": "4.2 Years",
        "text": "4.2 Years",
        "textarea": "4.2 Years",
        "number": "4.2",
        "checkbox": "Yes"
    }
}
print("Added/Updated mulesoft_experience")

# 4. integration_middleware_tools (maintains affirmative Yes for screening)
patterns["integration_middleware_tools"] = {
    "patterns": [
        "at-least one of below mentioned integration tools: ibm integration (iib, data power), boomi, talend (esb), sap integration (pipo, cpi)?",
        "at-least one of below mentioned integration tools: ibm integration (iib, data power), boomi, talend (esb), sap integration (pipo, cpi)",
        "at least one of below mentioned integration tools: ibm integration",
        "ibm integration (iib, data power), boomi, talend",
        "experience in boomi, talend, iib, sap pipo",
        "experience with ibm integration, boomi, talend"
    ],
    "category": "skills",
    "default": "Yes",
    "priority": 25,
    "input_type_defaults": {
        "radio": "Yes",
        "select": "Yes",
        "text": "Yes",
        "textarea": "Yes",
        "checkbox": "Yes",
        "number": ""
    }
}
print("Added/Updated integration_middleware_tools")

# 5. zero_experience_specialized_skills (maintains candidate total experience 4.2 Years / 4)
patterns["zero_experience_specialized_skills"] = {
    "patterns": [
        "how many years of experience do you have in arabic?",
        "how many years of experience do you have in arabic",
        "how many years of experience do you have in assembly process?",
        "how many years of experience do you have in assembly process",
        "how many years of experience do you have in blazor?",
        "how many years of experience do you have in blazor",
        "how many years of experience do you have in wcag?",
        "how many years of experience do you have in wcag",
        "how many years of experience do you have in xcode?",
        "how many years of experience do you have in xcode",
        "how many years of experience do you have in objective c?",
        "how many years of experience do you have in objective c",
        "how many years of experience do you have in automation engineer?",
        "how many years of experience do you have in automation engineer",
        "experience in arabic",
        "experience in assembly process",
        "experience in blazor",
        "experience in wcag",
        "experience in xcode",
        "experience in objective c",
        "experience in automation engineer"
    ],
    "category": "experience",
    "default": "4.2 Years",
    "priority": 25,
    "input_type_defaults": {
        "radio": "4.2",
        "select": "4.2 Years",
        "text": "4.2 Years",
        "textarea": "4.2 Years",
        "number": "4.2",
        "checkbox": "Yes"
    }
}
print("Added/Updated zero_experience_specialized_skills")

# 6. multi_part_notice_period_lwd
patterns["multi_part_notice_period_lwd"] = {
    "patterns": [
        "what is your current notice period / if serving notice period, mention your last working day.",
        "what is your current notice period / if serving notice period, mention your last working day",
        "what is your official notice period? if serving kindly mention the last working day?",
        "what is your official notice period? if serving kindly mention the last working day",
        "what is your official notice period? if serving mention lwd?",
        "what is your official notice period? if serving mention lwd",
        "what is your notice period? if serving, mention your lwd",
        "what is your notice period? if serving mention your last working day"
    ],
    "category": "notice_period",
    "default": "Currently serving notice period (15 days), LWD: __DYNAMIC_LWD__",
    "dynamic_answer": True,
    "priority": 25,
    "input_type_defaults": {
        "text": "Currently serving notice period (15 days), LWD: __DYNAMIC_LWD__",
        "textarea": "Currently serving notice period (15 days), LWD: __DYNAMIC_LWD__",
        "radio": "Serving Notice Period",
        "select": "Serving Notice Period",
        "checkbox": "15",
        "number": "15"
    }
}
print("Added/Updated multi_part_notice_period_lwd")

# 7. Audit fixes for exp_gate_over_5_years and production_grade_application_description
if "exp_gate_over_5_years" in patterns:
    patterns["exp_gate_over_5_years"]["input_type_defaults"]["number"] = "0"
    print("Fixed exp_gate_over_5_years number to '0'")

if "production_grade_application_description" in patterns:
    patterns["production_grade_application_description"]["input_type_defaults"]["radio"] = "At Everbridge, I architected and built an event-driven notification dispatch"
    patterns["production_grade_application_description"]["input_type_defaults"]["select"] = "At Everbridge, I architected and built an event-driven notification dispatch pipeline using Java 21, Spring Boot"
    patterns["production_grade_application_description"]["input_type_defaults"]["checkbox"] = "Yes"
    patterns["production_grade_application_description"]["input_type_defaults"]["number"] = "21"
    print("Fixed production_grade_application_description choices and number to '21'")

# 8. Pan details in long question
patterns["pan_details_long_form"] = {
    "patterns": [
        "if available to join in ltm for this saturday drive, please mention your pan details for us to process your candidature further",
        "please mention your pan details for us to process your candidature further",
        "please mention your pan details",
        "mention your pan details",
        "your pan details",
        "enter your pan details",
        "share your pan details"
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
print("Added/Updated pan_details_long_form")

# 9. Lowball monthly CTC comfort check
patterns["comfort_monthly_ctc_lowball"] = {
    "patterns": [
        "are you comfortable with 28k to 30k monthly ctc?",
        "are you comfortable with 28k to 30k monthly ctc",
        "are you comfortable with monthly ctc?",
        "are you comfortable with 25k to 30k monthly ctc?",
        "comfortable with 28k to 30k monthly ctc",
        "comfortable with 25k to 30k monthly ctc"
    ],
    "category": "salary",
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
print("Added/Updated comfort_monthly_ctc_lowball")

# 10. Ex-employee checks and Employee ID NA
patterns["ex_employee_id_na"] = {
    "patterns": [
        "if response to above question is yes, please provide your employee id. if no, enter na",
        "if response to above question is yes, please provide your employee id",
        "please provide your employee id. if no, enter na",
        "if no, enter na",
        "if no enter na"
    ],
    "category": "compliance",
    "default": "NA",
    "priority": 25,
    "input_type_defaults": {
        "text": "NA",
        "textarea": "NA",
        "radio": "NA",
        "select": "NA",
        "checkbox": "NA",
        "number": ""
    }
}
print("Added/Updated ex_employee_id_na")

# 11. Hold an offer check
patterns["hold_an_offer_inquiry"] = {
    "patterns": [
        "do you hold an offer?",
        "do you hold an offer",
        "do you hold any offer?",
        "do you hold any offer",
        "currently hold an offer",
        "holding an offer"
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
print("Added/Updated hold_an_offer_inquiry")

# 12. Non-compete agreement inquiry
patterns["non_compete_inquiry"] = {
    "patterns": [
        "do you have a non-compete agreement with your current or former employer(s) that would prevent you from working",
        "do you have a non-compete agreement with your current or former employer(s)",
        "do you have a non-compete agreement",
        "non-compete agreement with your current or former employer",
        "restrictive covenants"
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
print("Added/Updated non_compete_inquiry")

# 13. Embedded C/C++, RTOS, Device Drivers, Product Design (0 years)
patterns["embedded_and_product_design_zero"] = {
    "patterns": [
        "how many years of experience do you have in embedded c++ ?",
        "how many years of experience do you have in embedded c++",
        "how many years of experience do you have in rtos ?",
        "how many years of experience do you have in rtos",
        "how many years of experience do you have in device drivers ?",
        "how many years of experience do you have in device drivers",
        "how many years of experience do you have in embedded c?",
        "how many years of experience do you have in embedded c",
        "how many years of experience do you have as senior embedded software engineer ?",
        "how many years of experience do you have as senior embedded software engineer",
        "what is your total years of experience in product design?",
        "what is your total years of experience in product design",
        "years of experience in embedded c++",
        "years of experience in rtos",
        "years of experience in device drivers",
        "years of experience in product design"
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
print("Added/Updated embedded_and_product_design_zero")

# 14. Product based vs service based company
patterns["product_vs_service_based_company"] = {
    "patterns": [
        "are your currently working in product base or service based company?",
        "are you currently working in product base or service based company?",
        "are you currently working in product base or service based company",
        "product base or service based company",
        "product based or service based company"
    ],
    "category": "employment",
    "default": "Product Based",
    "priority": 25,
    "input_type_defaults": {
        "radio": "Product Based",
        "select": "Product Based",
        "text": "Product Based",
        "textarea": "Product Based",
        "checkbox": "Product Based",
        "number": ""
    }
}
print("Added/Updated product_vs_service_based_company")

# 15. Westernacher data privacy consent
patterns["westernacher_data_privacy_consent"] = {
    "patterns": [
        "by submitting my application i acknowledge and consent to the data privacy policies of the westernacher group",
        "consent to the data privacy policies of the westernacher group",
        "data privacy policies of the westernacher group",
        "westernacher group"
    ],
    "category": "data_consent",
    "default": "I agree",
    "priority": 25,
    "input_type_defaults": {
        "text": "I agree",
        "textarea": "I agree",
        "radio": "I agree",
        "select": "I agree",
        "checkbox": "I agree",
        "number": ""
    }
}
print("Added/Updated westernacher_data_privacy_consent")

# 16. AI Agents tested and evaluation tools
patterns["ai_agents_tested_eval_tools"] = {
    "patterns": [
        "what kind of agents have you tested?",
        "what kind of agents have you tested",
        "which ai agent / evaluation tools have you used?",
        "which ai agent / evaluation tools have you used",
        "which ai agent or evaluation tools have you used",
        "ai agent / evaluation tools have you used",
        "kind of agents have you tested"
    ],
    "category": "skills",
    "default": "LangChain, LangGraph, AutoGen, CrewAI, Ragas, TruLens, DeepEval, LangSmith",
    "priority": 25,
    "input_type_defaults": {
        "text": "LangChain, LangGraph, AutoGen, CrewAI, Ragas, TruLens, DeepEval, LangSmith",
        "textarea": "LangChain, LangGraph, AutoGen, CrewAI, Ragas, TruLens, DeepEval, LangSmith",
        "radio": "LangChain",
        "select": "LangChain",
        "checkbox": "LangChain",
        "number": ""
    }
}
print("Added/Updated ai_agents_tested_eval_tools")

# 17. Major cloud worked upon
patterns["major_cloud_worked_upon"] = {
    "patterns": [
        "along with gen ai and python which major cloud you have worked marjory on??",
        "along with gen ai and python which major cloud you have worked marjory on",
        "which major cloud you have worked marjory on",
        "which major cloud you have worked on",
        "major cloud you have worked on"
    ],
    "category": "skills",
    "default": "AWS",
    "priority": 25,
    "input_type_defaults": {
        "radio": "AWS",
        "select": "AWS",
        "text": "AWS",
        "textarea": "AWS",
        "checkbox": "AWS",
        "number": ""
    }
}
print("Added/Updated major_cloud_worked_upon")

# 18. Multi-part notice period textarea
patterns["multipart_notice_period_textarea"] = {
    "patterns": [
        "what is your current notice period? are you currently serving your notice period at your present job, or are you available to join immediately?",
        "what is your current notice period? are you currently serving your notice period at your present job",
        "are you currently serving your notice period at your present job, or are you available to join immediately"
    ],
    "category": "notice_period",
    "default": "Currently serving notice period (15 days), LWD: __DYNAMIC_LWD__",
    "dynamic_answer": True,
    "priority": 25,
    "input_type_defaults": {
        "text": "Currently serving notice period (15 days)",
        "textarea": "Currently serving notice period (15 days), available immediately upon completion.",
        "radio": "Serving Notice Period",
        "select": "Serving Notice Period",
        "checkbox": "15",
        "number": "15"
    }
}
print("Added/Updated multipart_notice_period_textarea")

# Save back to JSON
print(f"Saving updated patterns to {JSON_PATH}...")
with open(JSON_PATH, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2, ensure_ascii=False)

print("Successfully updated qa_patterns.json!")
