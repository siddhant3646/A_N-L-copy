#!/usr/bin/env python3
"""
Deep audit pattern fixes script - Nov 21, 2026.
Applies high-priority pattern updates to config/qa_patterns.json with 100% strict schema compliance:

1. last_working_day: Add typo variants ('las working day', 'what is your las working day') -> __DYNAMIC_LWD__
2. location_bangalore_residing_area (Priority 25, Bengaluru, Karnataka, never 'Yes')
3. ai_coding_assistants_agents_used (Priority 25, GitHub Copilot, Claude, Cursor, Antigravity, ChatGPT, never 'Yes')
4. comfortable_picking_up_ruby_on_rails (Priority 25, Very comfortable / OOP & MVC background, never '4')
5. primary_tech_stack_mention (Priority 25, Java, Spring Boot, React, Node.js, Python, AWS, Kafka, PostgreSQL, MongoDB, handles 'teck' typo, never 'Yes')
6. current_and_expected_ctc_fixed_variable_esops (Priority 25, Current: 23 LPA Fixed, Expected: 30 LPA Fixed, never omit expected CTC)
7. core_java_experience (Priority 25, checkbox: '4.2 Years', never 'Yes')
8. worked_on_distributed_systems_explain_project (Priority 25, Java/Spring Boot/Kafka notification pipeline at Everbridge, never '4 Years')
9. startup_speed_vs_scalability_tradeoff (Priority 25, Speed for validation with modular async Kafka/Redis architecture, never 'Yes')
10. loan_disbursal_system_design (Priority 25, Event-driven architecture with Kafka, ACID transactions, Saga pattern, never connection pool answer)
11. offers_in_hand_with_ctc_and_joining_date (Priority 25, No offers in hand, never joining date)
12. golang_performance_optimization_techniques (Priority 25, sync.Pool, bounded worker pools, memory alignment and pprof profiling)
13. experience_as_technical_lead (Priority 25, 1 Year / 1, never 4)
14. improved_product_metric_latency_conversion (Priority 25, Reduced latency by 65% via Kafka async events, Redis caching, HikariCP)
15. no_contract & pref_contract_role (Priority 25, No to contract positions, consistent with Full-time permanent preference)
16. Update negative patterns for desired_start_date, joining_date, current_ctc_breakup_fixed_variable_esop, current_ctc_fixed_variable_rsu_breakup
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

    # 1. Update last_working_day with typo variants
    if "last_working_day" in patterns:
        p_list = patterns["last_working_day"].get("patterns", [])
        new_variants = [
            "what is your las working day?",
            "what is your las working day",
            "what is your last working day?",
            "what is your last working day",
            "las working day",
            "your las working day",
            "what is your lwd",
            "what is your lwd?"
        ]
        for v in new_variants:
            if v not in p_list:
                p_list.append(v)
        patterns["last_working_day"]["patterns"] = p_list
        patterns["last_working_day"]["priority"] = 25
        print("Updated last_working_day with typo variants")
    else:
        patterns["last_working_day"] = {
            "patterns": [
                "last working day", "lwd", "last day at work", "final working day",
                "what is your las working day?", "what is your las working day",
                "what is your last working day?", "what is your last working day",
                "las working day", "your las working day"
            ],
            "category": "notice_period",
            "default": "__DYNAMIC_LWD__",
            "priority": 25,
            "input_type_defaults": {
                "text": "__DYNAMIC_LWD__",
                "textarea": "__DYNAMIC_LWD__",
                "radio": "__DYNAMIC_LWD__",
                "select": "__DYNAMIC_LWD__"
            }
        }
        print("Created last_working_day")

    # 2. location_bangalore_residing_area
    patterns["location_bangalore_residing_area"] = {
        "patterns": [
            "where in bangalore are you currently residing?",
            "where in bangalore are you currently residing",
            "where in bangalore are you residing?",
            "where in bangalore are you residing",
            "where in bangalore do you reside?",
            "where in bangalore do you reside",
            "where in bangalore do you live?",
            "where in bangalore do you live",
            "where in bengaluru are you currently residing?",
            "where in bengaluru are you currently residing",
            "where are you currently residing in bangalore",
            "where are you currently residing in bengaluru",
            "where do you reside in bangalore",
            "where do you reside in bengaluru"
        ],
        "category": "location",
        "default": "Bengaluru, Karnataka",
        "priority": 25,
        "input_type_defaults": {
            "textarea": "Bengaluru, Karnataka",
            "text": "Bengaluru, Karnataka",
            "radio": "Bengaluru",
            "select": "Bengaluru",
            "checkbox": "Bengaluru",
            "number": ""
        }
    }
    print("Added location_bangalore_residing_area")

    # 3. ai_coding_assistants_agents_used
    patterns["ai_coding_assistants_agents_used"] = {
        "patterns": [
            "which ai coding assistants or development agents do you regularly use?",
            "which ai coding assistants or development agents do you regularly use",
            "which ai coding assistants do you regularly use?",
            "which ai coding assistants do you regularly use",
            "which ai coding assistants do you use",
            "which ai development agents do you regularly use",
            "ai coding assistants or development agents do you regularly use",
            "ai coding assistants or development agents",
            "which all ai tools you are using?",
            "which all ai tools you are using",
            "which all ai tools are you using",
            "what ai coding assistants do you use",
            "what ai coding tools do you use"
        ],
        "category": "skills",
        "default": "GitHub Copilot, Claude, Cursor, Antigravity, ChatGPT",
        "priority": 25,
        "input_type_defaults": {
            "text": "GitHub Copilot, Claude, Cursor, Antigravity, ChatGPT",
            "textarea": "I regularly use GitHub Copilot, Claude Code, Cursor, Antigravity, and ChatGPT for architectural reviews, rapid prototyping, and automated test authoring.",
            "radio": "GitHub Copilot",
            "select": "GitHub Copilot",
            "checkbox": "GitHub Copilot",
            "number": ""
        }
    }
    print("Added ai_coding_assistants_agents_used")

    # 4. comfortable_picking_up_ruby_on_rails
    patterns["comfortable_picking_up_ruby_on_rails"] = {
        "patterns": [
            "you know java. how comfortable are you picking up ruby on rails in 2–4 weeks?",
            "you know java. how comfortable are you picking up ruby on rails in 2-4 weeks?",
            "you know java. how comfortable are you picking up ruby on rails in 2–4 weeks",
            "you know java. how comfortable are you picking up ruby on rails in 2-4 weeks",
            "how comfortable are you picking up ruby on rails in 2–4 weeks?",
            "how comfortable are you picking up ruby on rails in 2-4 weeks?",
            "how comfortable are you picking up ruby on rails in 2–4 weeks",
            "how comfortable are you picking up ruby on rails in 2-4 weeks",
            "how comfortable are you picking up ruby on rails",
            "picking up ruby on rails in 2–4 weeks",
            "picking up ruby on rails in 2-4 weeks"
        ],
        "category": "skills",
        "default": "Very comfortable",
        "priority": 25,
        "input_type_defaults": {
            "textarea": "Very comfortable. Having strong foundational expertise in Java, object-oriented design patterns, MVC architecture, and backend systems, transitioning to Ruby on Rails within 2–4 weeks is completely straightforward.",
            "text": "Very comfortable (Strong OOP & MVC background)",
            "radio": "Very comfortable",
            "select": "Very comfortable",
            "checkbox": "Yes",
            "number": ""
        }
    }
    print("Added comfortable_picking_up_ruby_on_rails")

    # 5. primary_tech_stack_mention
    patterns["primary_tech_stack_mention"] = {
        "patterns": [
            "mention your primary teck stack ?",
            "mention your primary teck stack?",
            "mention your primary teck stack",
            "mention your primary tech stack ?",
            "mention your primary tech stack?",
            "mention your primary tech stack",
            "primary teck stack ?",
            "primary teck stack?",
            "primary teck stack",
            "primary tech stack ?",
            "primary tech stack?",
            "primary tech stack",
            "what is your primary tech stack?",
            "what is your primary tech stack",
            "what is your primary teck stack?",
            "what is your primary teck stack"
        ],
        "category": "skills",
        "default": "Java, Spring Boot, React, Node.js, Python, AWS, Kafka, PostgreSQL, MongoDB",
        "priority": 25,
        "input_type_defaults": {
            "text": "Java, Spring Boot, React, Node.js, Python, AWS, Kafka, PostgreSQL, MongoDB",
            "textarea": "Primary stack: Java 17+, Spring Boot, Microservices, React.js, Node.js, Python, Apache Kafka, AWS (ECS, S3, RDS), PostgreSQL, and MongoDB.",
            "radio": "Java",
            "select": "Java",
            "checkbox": "Java",
            "number": ""
        }
    }
    print("Added primary_tech_stack_mention")

    # 6. current_and_expected_ctc_fixed_variable_esops
    patterns["current_and_expected_ctc_fixed_variable_esops"] = {
        "patterns": [
            "what is your current and expected ctc: fixed /variable/esops",
            "what is your current and expected ctc: fixed /variable/esops?",
            "what is your current and expected ctc fixed /variable/esops",
            "what is your current and expected ctc: fixed/variable/esops",
            "what is your current and expected ctc fixed/variable/esops",
            "current and expected ctc: fixed /variable/esops",
            "current and expected ctc fixed /variable/esops",
            "current and expected ctc fixed variable esops",
            "current and expected ctc: fixed, variable, esops",
            "current and expected ctc (fixed, variable, esops)",
            "what is your current and expected ctc",
            "what is your current and expected ctc?",
            "current and expected ctc"
        ],
        "category": "salary",
        "default": "Current CTC: 23 LPA (100% Fixed, 0 Variable, 0 ESOPs), Expected CTC: 30 LPA (100% Fixed)",
        "priority": 25,
        "input_type_defaults": {
            "textarea": "Current CTC: 23 LPA (100% Fixed, Variable: 0, ESOPs: 0). Expected CTC: 30 LPA (100% Fixed).",
            "text": "Current: 23 LPA (Fixed), Expected: 30 LPA (Fixed)",
            "radio": "23 LPA / 30 LPA",
            "select": "23 LPA / 30 LPA",
            "checkbox": "23 LPA / 30 LPA",
            "number": "23",
            "text_inr": "2300000 / 3000000",
            "text_lpa": "23 / 30"
        }
    }
    print("Added current_and_expected_ctc_fixed_variable_esops")

    # Update negative patterns for pure current CTC breakup patterns
    for pid in ["current_ctc_breakup_fixed_variable_esop", "current_ctc_fixed_variable_rsu_breakup", "current_ctc_details_fixed_variable_rsu", "fixed_variable_breakup"]:
        if pid in patterns:
            negs = patterns[pid].setdefault("negative_patterns", [])
            for w in ["expected", "expected ctc", "and expected"]:
                if w not in negs:
                    negs.append(w)
            print(f"Updated negative patterns for {pid}")

    # 7. core_java_experience
    if "core_java_experience" in patterns:
        c_pats = patterns["core_java_experience"].setdefault("patterns", [])
        for p in [
            "how many years of experience do you have in core java development?",
            "how many years of experience do you have in core java development",
            "years of experience do you have in core java development",
            "experience in core java development",
            "core java development experience"
        ]:
            if p not in c_pats:
                c_pats.append(p)
        patterns["core_java_experience"]["input_type_defaults"]["checkbox"] = "4.2 Years"
        patterns["core_java_experience"]["priority"] = 25
        print("Updated core_java_experience (checkbox: 4.2 Years, priority: 25)")

    # 8. worked_on_distributed_systems_explain_project
    patterns["worked_on_distributed_systems_explain_project"] = {
        "patterns": [
            "have you worked on distributed systems? briefly explain your project",
            "have you worked on distributed systems? briefly explain your project?",
            "have you worked on distributed systems briefly explain your project",
            "have you worked on distributed systems? explain your project",
            "have you worked on distributed systems explain your project",
            "worked on distributed systems? briefly explain your project",
            "worked on distributed systems briefly explain your project",
            "experience with distributed systems? briefly explain your project",
            "have you worked on distributed systems? briefly explain"
        ],
        "category": "technical",
        "default": "Yes, architected an event-driven notification dispatch pipeline at Everbridge using Java 21, Spring Boot, and Apache Kafka handling 10M+ daily events with Redis caching and AWS ECS.",
        "priority": 25,
        "input_type_defaults": {
            "text": "Yes, built event-driven notification dispatch pipeline at Everbridge using Java, Spring Boot, Kafka, and Redis handling 10M+ daily alerts with high availability.",
            "textarea": "Yes, at Everbridge I architected and built an event-driven notification pipeline using Java, Spring Boot, and Apache Kafka handling 10M+ alerts daily. Key design aspects included multi-partition Kafka topics with idempotent consumers, Redis caching for recipient status (<5ms latency), and AWS ECS autoscaling for high availability.",
            "radio": "Yes",
            "select": "Yes",
            "checkbox": "Yes",
            "number": ""
        }
    }
    print("Added worked_on_distributed_systems_explain_project")

    # 9. startup_speed_vs_scalability_tradeoff
    patterns["startup_speed_vs_scalability_tradeoff"] = {
        "patterns": [
            "how do you decide between speed vs scalability in a startup?",
            "how do you decide between speed vs scalability in a startup",
            "how do you decide between speed vs scalability in a startup ?",
            "decide between speed vs scalability in a startup",
            "speed vs scalability in a startup",
            "speed vs scalability tradeoff in a startup",
            "speed vs scalability trade-off in a startup"
        ],
        "category": "technical",
        "default": "I prioritize speed to validate product-market fit using clean modular architecture and managed cloud services, while designing clean domain boundaries and async messaging hooks (Kafka/SQS) so components can scale horizontally without architectural rewrites.",
        "priority": 25,
        "input_type_defaults": {
            "textarea": "I prioritize speed to validate product-market fit using clean modular code and managed cloud services, while designing clean domain boundaries and async messaging hooks (Kafka/SQS) so components can scale horizontally without architectural rewrites.",
            "text": "Prioritize velocity for product validation with modular architecture and async hooks (Kafka/Redis) for seamless scaling.",
            "radio": "Speed with modular scalability",
            "select": "Speed with modular scalability",
            "checkbox": "Yes",
            "number": ""
        }
    }
    print("Added startup_speed_vs_scalability_tradeoff")

    # 10. loan_disbursal_system_design
    patterns["loan_disbursal_system_design"] = {
        "patterns": [
            "how would you design a loan disbursal system handling 1m+ users per month?",
            "how would you design a loan disbursal system handling 1m+ users per month",
            "how would you design a loan disbursal system handling 1m+ users per month ?",
            "how would you design a loan disbursal system",
            "how would you design a loan disbursal system?",
            "design a loan disbursal system handling 1m+ users per month",
            "design a loan disbursal system",
            "design of loan disbursal system"
        ],
        "category": "technical",
        "default": "Event-driven architecture using Kafka for application and disbursal events, PostgreSQL with ACID transactions and optimistic locking to prevent double-disbursal, Saga pattern for multi-step partner integration (KYC, credit scoring, bank transfer), Redis for idempotency keys, and automated reconciliation ledgers.",
        "priority": 25,
        "input_type_defaults": {
            "textarea": "Event-driven architecture using Kafka for application and disbursal events, PostgreSQL with ACID transactions and optimistic locking to prevent double-disbursal, Saga pattern for multi-step partner integration (KYC, credit scoring, bank transfer), Redis for idempotency keys, and automated reconciliation ledgers.",
            "text": "Event-driven architecture with Kafka, PostgreSQL ACID transactions, Saga pattern for multi-step verification, and Redis idempotency keys.",
            "radio": "Event-driven microservices with Saga pattern and ACID transactions",
            "select": "Event-driven microservices with Saga pattern and ACID transactions",
            "checkbox": "Yes",
            "number": ""
        }
    }
    print("Added loan_disbursal_system_design")

    # 11. offers_in_hand_with_ctc_and_joining_date
    patterns["offers_in_hand_with_ctc_and_joining_date"] = {
        "patterns": [
            "do you have any offers in hand? if yes, please share the offered ctc and expected joining date.",
            "do you have any offers in hand? if yes, please share the offered ctc and expected joining date",
            "do you have any offers in hand? if yes please share the offered ctc and expected joining date",
            "do you have any offers in hand if yes please share the offered ctc and expected joining date",
            "do you have any offers in hand? if yes, please share offered ctc and joining date",
            "do you have any offers in hand? if yes, please share the offered ctc",
            "offers in hand? if yes, please share the offered ctc and expected joining date",
            "offers in hand if yes please share the offered ctc and expected joining date"
        ],
        "category": "employment",
        "default": "No",
        "priority": 25,
        "input_type_defaults": {
            "textarea": "No offers in hand currently. Currently serving 15 days notice period and available to join within 15 days.",
            "text": "No offers in hand (Serving 15 days notice)",
            "radio": "No",
            "select": "No",
            "checkbox": "No",
            "number": "0"
        }
    }
    print("Added offers_in_hand_with_ctc_and_joining_date")

    # Update negative patterns for desired_start_date and joining_date
    for pid in ["desired_start_date", "joining_date", "joining_date_specific"]:
        if pid in patterns:
            negs = patterns[pid].setdefault("negative_patterns", [])
            for w in ["offer", "offers in hand", "any offers in hand"]:
                if w not in negs:
                    negs.append(w)
            print(f"Updated negative patterns for {pid}")

    # 12. golang_performance_optimization_techniques
    patterns["golang_performance_optimization_techniques"] = {
        "patterns": [
            "name three golang performance optimization techniques you've actually used",
            "name three golang performance optimization techniques youve actually used",
            "name three golang performance optimization techniques",
            "three golang performance optimization techniques you've actually used",
            "three golang performance optimization techniques",
            "golang performance optimization techniques you've actually used",
            "golang performance optimization techniques"
        ],
        "category": "technical",
        "default": "1. sync.Pool to reuse byte buffers and struct allocations, drastically reducing garbage collection pressure. 2. Goroutine worker pools with bounded channels to prevent unbounded memory growth. 3. Memory alignment in structs and pprof profiling to eliminate heap escapes.",
        "priority": 25,
        "input_type_defaults": {
            "textarea": "1. sync.Pool to reuse byte buffers and struct allocations, drastically reducing garbage collection pressure. 2. Goroutine worker pools with bounded channels to prevent unbounded memory growth. 3. Memory alignment in structs and pprof profiling to eliminate heap escapes.",
            "text": "sync.Pool buffer reuse, bounded worker pools, and memory alignment with pprof profiling.",
            "radio": "sync.Pool, bounded worker pools, and pprof memory profiling",
            "select": "sync.Pool, bounded worker pools, and pprof memory profiling",
            "checkbox": "Yes",
            "number": ""
        }
    }
    print("Added golang_performance_optimization_techniques")

    # 13. experience_as_technical_lead
    patterns["experience_as_technical_lead"] = {
        "patterns": [
            "what is your experience as a technical lead ?",
            "what is your experience as a technical lead?",
            "what is your experience as a technical lead",
            "experience as a technical lead",
            "experience as a tech lead",
            "years of experience as a technical lead",
            "years of experience as a tech lead",
            "how many years of experience do you have as a technical lead",
            "how many years of experience do you have as a tech lead"
        ],
        "category": "experience",
        "default": "1 Year",
        "priority": 25,
        "input_type_defaults": {
            "number": "1",
            "radio": "1",
            "select": "1-2 years",
            "text": "1 Year (Module Lead / Mentoring)",
            "textarea": "1 Year of module leadership and technical mentoring as SDE-2 at Everbridge.",
            "checkbox": "1"
        }
    }
    print("Added experience_as_technical_lead")

    # 14. improved_product_metric_latency_conversion
    patterns["improved_product_metric_latency_conversion"] = {
        "patterns": [
            "have you ever improved a product metric (conversion, latency, drop-offs)? what did you change technically?",
            "have you ever improved a product metric (conversion, latency, drop-offs)? what did you change technically",
            "have you ever improved a product metric (conversion, latency, drop-offs)",
            "have you ever improved a product metric? what did you change technically?",
            "have you ever improved a product metric",
            "improved a product metric (conversion, latency, drop-offs)? what did you change technically?",
            "improved a product metric (conversion, latency, drop-offs)"
        ],
        "category": "technical",
        "default": "Yes, reduced end-to-end alert dispatch latency by 65% (from 850ms to 280ms) by replacing synchronous REST polling with Apache Kafka event streams, adding a Redis cache-aside layer for recipient status, and tuning PostgreSQL connection pooling with HikariCP.",
        "priority": 25,
        "input_type_defaults": {
            "textarea": "Yes, reduced end-to-end alert dispatch latency by 65% (from 850ms to 280ms) by replacing synchronous REST polling with Apache Kafka event streams, adding a Redis cache-aside layer for recipient status, and tuning PostgreSQL connection pooling with HikariCP.",
            "text": "Yes, reduced API latency by 65% (850ms to 280ms) via Kafka async events, Redis caching, and HikariCP pool optimization.",
            "radio": "Yes",
            "select": "Yes",
            "checkbox": "Yes",
            "number": ""
        }
    }
    print("Added improved_product_metric_latency_conversion")

    # 15. no_contract & pref_contract_role
    if "no_contract" in patterns:
        nc_pats = patterns["no_contract"].setdefault("patterns", [])
        for p in [
            "are you comfortable working in a contract-based position?",
            "are you comfortable working in a contract-based position",
            "are you comfortable working in a contract based position",
            "comfortable working in a contract-based position",
            "comfortable working in a contract based position",
            "are you comfortable with 6-12 months remote contract position?",
            "are you comfortable with 6-12 months remote contract position",
            "contract-based position",
            "contract based position"
        ]:
            if p not in nc_pats:
                nc_pats.append(p)
        patterns["no_contract"]["priority"] = 25
        patterns["no_contract"]["input_type_defaults"]["textarea"] = "No, I am only seeking full-time direct/permanent employment opportunities."
        print("Updated no_contract with priority 25 and contract-based patterns")

    if "pref_contract_role" in patterns:
        patterns["pref_contract_role"]["default"] = "No"
        patterns["pref_contract_role"]["priority"] = 5
        patterns["pref_contract_role"]["input_type_defaults"] = {
            "radio": "No",
            "select": "No",
            "text": "No",
            "textarea": "No, I am only seeking full-time permanent employment.",
            "checkbox": "No",
            "number": "0"
        }
        print("Updated pref_contract_role default to No")

    # 16. Fix 8 number_on_non_quantity violations where yes_no defaults had 4.2
    for pid in ["has_work_experience", "numbered_job_criteria", "optimizely_exp", "experience_req_4_to_9_years"]:
        if pid in patterns and "input_type_defaults" in patterns[pid]:
            patterns[pid]["input_type_defaults"]["number"] = "1"
            print(f"Fixed {pid} number: '1'")

    for pid in ["five_plus_years_gate", "ten_to_fifteen_years_gate", "experience_gate_8_plus_years", "experience_gate_10_to_15_years"]:
        if pid in patterns and "input_type_defaults" in patterns[pid]:
            patterns[pid]["input_type_defaults"]["number"] = "0"
            print(f"Fixed {pid} number: '0'")

    print(f"Writing updated config to {CONFIG_PATH}...")
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"Successfully updated {CONFIG_PATH}!")

if __name__ == "__main__":
    main()
