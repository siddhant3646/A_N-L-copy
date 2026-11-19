#!/usr/bin/env python3
"""
Deep audit fixes script - Round 3 (Nov 19, 2026).
Applies high-priority pattern updates to config/qa_patterns.json with 100% strict schema compliance:
1. terraform_remote_state_modules (Priority 25, technical answer / Yes, never 'Karnataka')
2. project_management_methodologies (Priority 25, Agile, Scrum, Kanban, never '4.2 Years')
3. ai_experiments_and_curiosity (Priority 25, RAG pipelines & autonomous agent workflows, never '4.2 Years')
4. complex_sql_query_frequency (Priority 25, Daily, never 'Yes')
5. citi_project_experience (Priority 25, No, never '48' or '4.2 Years')
6. mlops_feature_stores_and_versioning (Priority 25, 0 / 0 Years, never '4.2 Years')
7. notice_period_bracket_two_digit_number (Priority 25, 15, never '0.5')
8. product_or_service_based_current_company (Priority 25, Product Based, never 'Yes')
9. kafka_rabbitmq_use_cases (Priority 25, Kafka event-driven microservices architecture)
10. excepted_ctc_spelling_typo (Priority 25, 3000000 / 30 LPA, never current CTC 2300000)
11. associate_subsidiary_company_ever_before (Priority 25, No)
12. employee_id_if_no_enter_na (Priority 25, NA)
13. Update location_state negative_patterns with remote state & terraform
14. Update offers_in_hand_status default to No and number: 0 (never bare 'None' or 'N/A')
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

    # 1. terraform_remote_state_modules
    patterns["terraform_remote_state_modules"] = {
        "patterns": [
            "have you written reusable terraform modules with remote state for multiple environments?",
            "have you written reusable terraform modules with remote state for multiple environments",
            "have you written reusable terraform modules with remote state",
            "written reusable terraform modules with remote state for multiple environments",
            "written reusable terraform modules with remote state",
            "terraform modules with remote state for multiple environments",
            "terraform modules with remote state",
            "terraform remote state for multiple environments",
            "terraform remote state"
        ],
        "category": "technical",
        "default": "Yes",
        "priority": 25,
        "input_type_defaults": {
            "textarea": "Yes, authored reusable Terraform modules with remote S3 backend state locking via DynamoDB across dev, staging, and prod environments.",
            "text": "Yes, authored reusable Terraform modules with remote S3 backend and DynamoDB state locking",
            "radio": "Yes",
            "checkbox": "Yes",
            "select": "Yes",
            "number": "1"
        }
    }

    # 2. project_management_methodologies
    patterns["project_management_methodologies"] = {
        "patterns": [
            "what project management methodologies have you used (waterfall, agile, hybrid agile, etc.)?",
            "what project management methodologies have you used (waterfall, agile, hybrid agile, etc.)",
            "what project management methodologies have you used?",
            "what project management methodologies have you used",
            "project management methodologies have you used (waterfall, agile, hybrid agile, etc.)",
            "project management methodologies have you used",
            "project management methodologies (waterfall, agile, hybrid agile, etc.)",
            "what methodologies have you used (waterfall, agile, hybrid agile, etc.)",
            "what methodologies have you used",
            "project management methodologies used",
            "methodologies have you used"
        ],
        "category": "technical",
        "default": "Agile, Scrum, Kanban",
        "priority": 25,
        "input_type_defaults": {
            "text": "Agile, Scrum, Kanban",
            "textarea": "Agile, Scrum, and Kanban methodologies with bi-weekly sprint planning, daily standups, backlog grooming, and retrospectives.",
            "radio": "Agile",
            "select": "Agile",
            "checkbox": "Agile",
            "number": "0"
        }
    }

    # 3. ai_experiments_and_curiosity
    patterns["ai_experiments_and_curiosity"] = {
        "patterns": [
            "what are your ai experiments/explorations? we want to understand your ai curiosity/readiness here.",
            "what are your ai experiments/explorations? we want to understand your ai curiosity/readiness here",
            "what are your ai experiments/explorations?",
            "what are your ai experiments/explorations",
            "what are your ai experiments explorations",
            "what are your ai experiments",
            "ai experiments/explorations",
            "ai experiments explorations",
            "ai curiosity/readiness",
            "ai curiosity readiness",
            "ai experiments and explorations"
        ],
        "category": "technical",
        "default": "Built production RAG pipelines with LangChain and vector databases, and developed autonomous agent workflows and evaluation frameworks.",
        "priority": 25,
        "input_type_defaults": {
            "text": "Built LLM RAG pipelines with LangChain and autonomous multi-agent workflows",
            "textarea": "Built production RAG pipelines with LangChain, ChromaDB, and OpenAI/Gemma APIs. Experimented with autonomous agent loops, prompt engineering with self-reflection, and automated eval harnesses for code generation and verification.",
            "radio": "RAG and autonomous agent workflows",
            "select": "RAG and autonomous agent workflows",
            "checkbox": "RAG and autonomous agent workflows",
            "number": ""
        }
    }

    # 4. complex_sql_query_frequency
    patterns["complex_sql_query_frequency"] = {
        "patterns": [
            "how frequently do you write complex sql queries?",
            "how frequently do you write complex sql queries",
            "frequently do you write complex sql queries",
            "how often do you write complex sql queries?",
            "how often do you write complex sql queries",
            "frequency of writing complex sql queries",
            "frequency of writing sql queries"
        ],
        "category": "skills",
        "default": "Daily",
        "priority": 25,
        "input_type_defaults": {
            "text": "Daily",
            "textarea": "Daily, routinely write and optimize complex joins, window functions, and indexing strategies in PostgreSQL and MySQL.",
            "radio": "Daily",
            "select": "Daily",
            "checkbox": "Daily",
            "number": "1"
        }
    }

    # 5. citi_project_experience
    patterns["citi_project_experience"] = {
        "patterns": [
            "have you got experience in working in citi project(when and how many months)",
            "have you got experience in working in citi project",
            "experience in working in citi project(when and how many months)",
            "experience in working in citi project",
            "working in citi project",
            "experience in citi project",
            "citi project experience",
            "citi project"
        ],
        "category": "experience",
        "default": "No",
        "priority": 25,
        "input_type_defaults": {
            "text": "No",
            "textarea": "No, I have not worked on CITI projects. My professional experience is at Everbridge building high-scale distributed systems.",
            "radio": "No",
            "select": "No",
            "checkbox": "No",
            "number": "0"
        }
    }

    # 6. mlops_feature_stores_and_versioning
    patterns["mlops_feature_stores_and_versioning"] = {
        "patterns": [
            "years of exp in implementing feature stores (like feast or tecton) or data versioning tools (like dvc or lakefs)?",
            "years of exp in implementing feature stores or data versioning tools",
            "feature stores (like feast or tecton) or data versioning tools (like dvc or lakefs)",
            "feature stores (like feast or tecton)",
            "data versioning tools (like dvc or lakefs)",
            "implementing feature stores (like feast or tecton)",
            "feature stores like feast or tecton",
            "data versioning tools like dvc or lakefs",
            "feast or tecton",
            "dvc or lakefs"
        ],
        "category": "experience",
        "default": "0",
        "priority": 25,
        "input_type_defaults": {
            "text": "0 Years",
            "number": "0",
            "radio": "0 Years",
            "select": "0 Years",
            "textarea": "0 Years",
            "checkbox": "No"
        }
    }

    # 7. notice_period_bracket_two_digit_number
    patterns["notice_period_bracket_two_digit_number"] = {
        "patterns": [
            "please confirm the notice period(7 days, 15 days, 30, 60 or 90 days just put 2 digit number)? 2 or 3 months candidates can ignore this role?",
            "please confirm the notice period(7 days, 15 days, 30, 60 or 90 days just put 2 digit number)",
            "confirm the notice period(7 days, 15 days, 30, 60 or 90 days just put 2 digit number)",
            "please confirm the notice period(7 days, 15 days, 30, 60 or 90 days",
            "notice period(7 days, 15 days, 30, 60 or 90 days just put 2 digit number)",
            "notice period(7 days, 15 days, 30, 60 or 90 days",
            "just put 2 digit number)? 2 or 3 months candidates can ignore this role",
            "just put 2 digit number notice period"
        ],
        "category": "notice_period",
        "default": "15",
        "priority": 25,
        "input_type_defaults": {
            "text": "15",
            "number": "15",
            "textarea": "15",
            "radio": "15",
            "select": "15",
            "checkbox": "15"
        }
    }

    # 8. product_or_service_based_current_company
    patterns["product_or_service_based_current_company"] = {
        "patterns": [
            "are your currently working in product base or service based company?",
            "are your currently working in product base or service based company",
            "are you currently working in product base or service based company?",
            "are you currently working in product base or service based company",
            "are you working in a product based or service based company?",
            "are you working in a product based or service based company",
            "currently working in product base or service based company",
            "product base or service based company?",
            "product base or service based company",
            "product based or service based company?",
            "product based or service based company"
        ],
        "category": "employment",
        "default": "Product Based",
        "priority": 25,
        "input_type_defaults": {
            "text": "Product Based",
            "textarea": "Product Based (Everbridge)",
            "radio": "Product Based",
            "select": "Product Based",
            "checkbox": "Product Based",
            "number": "0"
        }
    }

    # 9. kafka_rabbitmq_use_cases
    patterns["kafka_rabbitmq_use_cases"] = {
        "patterns": [
            "have you worked on apache kafka or rabbitmq? provide use cases.",
            "have you worked on apache kafka or rabbitmq? provide use cases",
            "have you worked on apache kafka or rabbitmq provide use cases",
            "worked on apache kafka or rabbitmq? provide use cases",
            "kafka or rabbitmq? provide use cases",
            "kafka or rabbitmq provide use cases",
            "apache kafka or rabbitmq provide use cases",
            "kafka use cases",
            "kafka use case"
        ],
        "category": "technical",
        "default": "Yes, architected high-throughput event-driven microservices with Apache Kafka at Everbridge for distributed notifications handling 10M+ events daily with idempotent consumer processing, dead-letter queues, and schema validation.",
        "priority": 25,
        "input_type_defaults": {
            "text": "Yes, used Apache Kafka for event streaming and distributed messaging handling 10M+ events daily.",
            "textarea": "Yes, architected high-throughput event-driven microservices with Apache Kafka at Everbridge for distributed notifications handling 10M+ events daily with idempotent consumer processing, dead-letter queues, and schema validation.",
            "radio": "Yes",
            "select": "Yes",
            "checkbox": "Yes",
            "number": "1"
        }
    }

    # 10. excepted_ctc_spelling_typo
    patterns["excepted_ctc_spelling_typo"] = {
        "patterns": [
            "what is excepted ctc?",
            "what is excepted ctc",
            "what is excepted salary?",
            "what is excepted salary",
            "excepted ctc?",
            "excepted ctc",
            "excepted salary?",
            "excepted salary",
            "what is your excepted ctc?",
            "what is your excepted ctc",
            "what is your excepted salary?",
            "what is your excepted salary",
            "excepted annual ctc",
            "excepted compensation"
        ],
        "category": "salary",
        "default": "30 LPA",
        "priority": 25,
        "input_type_defaults": {
            "text": "3000000",
            "text_inr": "3000000",
            "text_lpa": "30 LPA",
            "number": "3000000",
            "radio": "30",
            "select": "30 LPA",
            "textarea": "30 LPA",
            "checkbox": "30 LPA"
        }
    }

    # 11. associate_subsidiary_company_ever_before
    patterns["associate_subsidiary_company_ever_before"] = {
        "patterns": [
            "have you worked with exlservice.com (i) pvt. ltd. or any associate / subsidiary company ever before : if 'yes' then please mention your employee id : tenure : from (dd/mm/yy) _______________ to (dd/mm/yy) _________________",
            "have you worked with exlservice.com (i) pvt. ltd. or any associate / subsidiary company ever before",
            "have you worked with exlservice.com or any associate / subsidiary company ever before",
            "have you worked with exlservice.com",
            "associate / subsidiary company ever before",
            "associate or subsidiary company ever before",
            "any associate / subsidiary company ever before",
            "any associate or subsidiary company ever before"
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

    # 12. employee_id_if_no_enter_na
    patterns["employee_id_if_no_enter_na"] = {
        "patterns": [
            "if response to above question is yes, please provide your employee id. if no, enter na",
            "if response to above question is yes, please provide your employee id. if no enter na",
            "if response to above question is yes please provide your employee id. if no, enter na",
            "if response to above question is yes please provide your employee id",
            "please provide your employee id. if no, enter na",
            "please provide your employee id if no enter na",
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
            "number": "0"
        }
    }

    # 13. Update location_state negative_patterns with remote state & terraform
    loc_state = patterns.get("location_state")
    if loc_state:
        neg = loc_state.setdefault("negative_patterns", [])
        for kw in ["remote state", "terraform", "state file"]:
            if kw not in neg:
                neg.append(kw)
        print("Updated location_state negative_patterns with remote state keywords.")

    # 14. Update offers_in_hand_status default to No / No other offers in hand (never bare 'None' or 'N/A')
    offers_status = patterns.get("offers_in_hand_status")
    if offers_status:
        offers_status["default"] = "No"
        offers_status.setdefault("input_type_defaults", {})["text"] = "No"
        offers_status["input_type_defaults"]["textarea"] = "Currently no other offers in hand; actively interviewing and available to join within notice period."
        offers_status["input_type_defaults"]["radio"] = "No"
        offers_status["input_type_defaults"]["select"] = "No"
        offers_status["input_type_defaults"]["checkbox"] = "No"
        offers_status["input_type_defaults"]["number"] = "0"
        print("Updated offers_in_hand_status defaults to No / No other offers in hand with valid number: 0.")

    print(f"Total pattern groups after updates: {len(patterns)}")

    # Atomic write
    tmp_path = CONFIG_PATH + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, CONFIG_PATH)
    print(f"Successfully saved {CONFIG_PATH}!")

if __name__ == "__main__":
    main()
