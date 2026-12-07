#!/usr/bin/env python3
"""Add 1000 new, collision-free Q&A patterns to config/qa_patterns.json.

The generator is deliberately conservative:

* Every question string is normalised (lowercase, punctuation stripped) and
  skipped when an existing group already owns it.
* Pattern ids are prefixed and skipped when already present, so re-running the
  script only ever adds fresh groups.
* ``input_type_defaults`` are *derived* through
  ``src/patterns/input_type_sanitizer.build_input_type_defaults`` -- the same
  code the runtime and the repair script use -- instead of being hand written.
* Before writing, the new groups are audited with
  ``scripts/audit_qa_input_types.audit_patterns`` and the script aborts on any
  violation.  Nothing is written without a clean audit.

Composition of the 1000 groups:

* 700 technical deep-dive groups across 7 new dimensions
  (migration/upgrade, cost optimisation, compliance/governance,
  troubleshooting, capacity planning, multi-tenant isolation and legacy
  modernisation), spread across the technology x feature taxonomy.
* 300 non-technical groups spanning relocation, interview logistics, work
  mode, notice/joining, compensation, education, compliance, self-id,
  consent, behavioural, role preferences, soft skills, environment, career
  goals, onboarding documents, communication and job-search logistics.

Usage::

    python scripts/generate_qa_expansion_1000.py            # dry run
    python scripts/generate_qa_expansion_1000.py --apply    # write JSON
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import re
import shutil
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence, Set, Tuple

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PATTERNS = ROOT / "config" / "qa_patterns.json"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from patterns.input_type_sanitizer import build_input_type_defaults  # noqa: E402
import taxonomy_data as td  # noqa: E402

TARGET_TOTAL = 1000
TECH_TARGET = 700
NONTECH_TARGET = TARGET_TOTAL - TECH_TARGET
EXPANSION_PREFIX = "expn"
EXPANSION_NOTE = "QA expansion 2026-12-07"


# ---------------------------------------------------------------------------
# Normalisation helpers
# ---------------------------------------------------------------------------

def clean_trigger(text: str) -> str:
    """Lowercase, strip punctuation and collapse whitespace (corpus style)."""
    text = str(text).lower().strip()
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split())


def slugify(text: str) -> str:
    text = str(text).lower().strip()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    return text.strip("_")


def _make_entry(
    pattern_id: str,
    questions: Sequence[str],
    category: str,
    default: str,
    priority: int,
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    entry: Dict[str, Any] = {
        "patterns": list(questions),
        "category": category,
        "default": default,
        "priority": priority,
    }
    if extra:
        entry.update(copy.deepcopy(extra))
    entry["input_type_defaults"] = build_input_type_defaults(entry)
    entry["note"] = EXPANSION_NOTE
    return entry


# ---------------------------------------------------------------------------
# Technical family: 7 new dimensions over technology x feature
# ---------------------------------------------------------------------------

TECH_DIMENSIONS: List[Dict[str, Any]] = [
    {
        "slug": "migration_upgrade",
        "prefix": "mig",
        "category": "skills",
        "priority": 14,
        "quota": 100,
        "questions": [
            "how do you plan and execute a migration or major upgrade of {tech} {feat}",
            "describe your strategy for a backward compatible upgrade of {tech} {feat}",
            "have you handled a legacy to modern migration for {tech} {feat}",
        ],
        "default": (
            "Yes, planned and executed migration and upgrade programs for {tech} covering {feat}, "
            "with rollback plans, backward compatibility checks and zero downtime cutovers."
        ),
        "negative_patterns": ["salary", "ctc", "notice period", "current ctc", "expected ctc"],
    },
    {
        "slug": "cost_optimization",
        "prefix": "cost",
        "category": "skills",
        "priority": 13,
        "quota": 100,
        "questions": [
            "how do you optimize cost and resource usage for {tech} {feat}",
            "describe a cost reduction initiative you led for {tech} {feat}",
            "how do you measure total cost of ownership for {tech} {feat}",
        ],
        "default": (
            "Yes, reduced infrastructure and licensing cost for {tech} while maintaining {feat}, "
            "through right sizing, caching, utilization dashboards and budget alerts."
        ),
        "negative_patterns": ["salary", "ctc", "notice period"],
    },
    {
        "slug": "compliance_governance",
        "prefix": "gov",
        "category": "skills",
        "priority": 14,
        "quota": 100,
        "questions": [
            "how do you implement regulatory compliance and audit controls for {tech} {feat}",
            "describe governance and data privacy practices you applied to {tech} {feat}",
            "how do you prove compliance for {tech} {feat} during an audit",
        ],
        "default": (
            "Yes, implemented audit ready controls for {tech} covering {feat}, including access reviews, "
            "encryption, retention policies and evidence collection."
        ),
        "negative_patterns": ["salary", "ctc", "notice period"],
    },
    {
        "slug": "troubleshooting_debugging",
        "prefix": "debug",
        "category": "skills",
        "priority": 13,
        "quota": 100,
        "questions": [
            "how do you troubleshoot production failures in {tech} {feat}",
            "walk through a root cause analysis you performed on {tech} {feat}",
            "what diagnostic tooling do you use for {tech} {feat}",
        ],
        "default": (
            "I diagnose production failures in {tech} by correlating traces, metrics and logs, reproducing "
            "the issue, isolating the fault and validating the fix for {feat}."
        ),
        "negative_patterns": ["salary", "ctc", "notice period"],
    },
    {
        "slug": "capacity_planning",
        "prefix": "cap",
        "category": "skills",
        "priority": 12,
        "quota": 100,
        "questions": [
            "how do you capacity plan and forecast load for {tech} {feat}",
            "describe how you right size resources for {tech} {feat}",
            "how do you prepare {tech} {feat} for a traffic spike",
        ],
        "default": (
            "I capacity plan {tech} for {feat} using load tests, peak traffic history and headroom targets, "
            "then right size resources and review them every release."
        ),
        "negative_patterns": ["salary", "ctc", "notice period"],
    },
    {
        "slug": "multi_tenant_isolation",
        "prefix": "tenant",
        "category": "skills",
        "priority": 13,
        "quota": 100,
        "questions": [
            "how do you enforce tenant isolation and per tenant security in {tech} {feat}",
            "describe your multi tenant design for {tech} {feat}",
            "how do you prevent noisy neighbor problems in {tech} {feat}",
        ],
        "default": (
            "I design {tech} for multi tenancy with tenant scoped access control, isolated data paths and "
            "noisy neighbor protection while covering {feat}."
        ),
        "negative_patterns": ["salary", "ctc", "notice period"],
    },
    {
        "slug": "legacy_modernization",
        "prefix": "modern",
        "category": "skills",
        "priority": 13,
        "quota": 100,
        "questions": [
            "how do you modernize a legacy system built on {tech} {feat}",
            "describe an incremental refactoring plan for {tech} {feat}",
            "how do you decommission old components while replacing {tech} {feat}",
        ],
        "default": (
            "I modernize legacy {tech} incrementally for {feat}: characterize behaviour with tests, extract "
            "seams, migrate behind flags and decommission old paths safely."
        ),
        "negative_patterns": ["salary", "ctc", "notice period"],
    },
]


# ---------------------------------------------------------------------------
# Non-technical family
# ---------------------------------------------------------------------------

def _scenario(
    slug: str,
    category: str,
    default: str,
    questions: Sequence[str],
    priority: int = 9,
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    return {
        "slug": slug,
        "category": category,
        "default": default,
        "questions": list(questions),
        "priority": priority,
        "extra": extra or {},
    }


def _city_scenarios() -> List[List[Dict[str, Any]]]:
    cities = [
        "Bengaluru", "Hyderabad", "Pune", "Mumbai", "Gurugram", "Noida", "Delhi",
        "Chennai", "Kolkata", "Ahmedabad", "Kochi", "Jaipur", "Indore", "Chandigarh",
        "Coimbatore", "Dubai", "Singapore", "London", "Toronto", "New York",
    ]
    families: List[List[Dict[str, Any]]] = []
    for city in cities:
        s = slugify(city)
        families.append([
            _scenario(
                f"relocation_timeline_{s}", "location", "Within 2 to 4 weeks",
                [
                    f"how soon can you relocate to {city.lower()}",
                    f"what is your relocation timeline for {city.lower()}",
                    f"when would you be able to move to {city.lower()}",
                ],
                priority=8,
            ),
            _scenario(
                f"relocation_assistance_{s}", "location",
                "Yes, open to relocation with standard relocation support",
                [
                    f"do you require relocation assistance for {city.lower()}",
                    f"will you need relocation support to move to {city.lower()}",
                ],
                priority=8,
            ),
            _scenario(
                f"temporary_assignment_{s}", "location",
                "Yes, open to a temporary assignment",
                [
                    f"are you open to a temporary assignment in {city.lower()}",
                    f"would you consider a short term project based in {city.lower()}",
                ],
                priority=8,
            ),
        ])
    return families


def _interview_scenarios() -> List[Dict[str, Any]]:
    topics = [
        ("phone_screening", "a 30 minute phone screening call"),
        ("video_screening", "a 30 minute video screening"),
        ("technical_round", "a 60 minute technical round"),
        ("live_coding", "a live coding session"),
        ("take_home", "a take home coding assignment"),
        ("system_design", "a system design interview"),
        ("hiring_manager", "a hiring manager round"),
        ("panel_loop", "a full panel interview loop"),
        ("bar_raiser", "a bar raiser interview"),
        ("hr_round", "an hr discussion round"),
        ("weekend_slot", "an interview on a weekend"),
        ("early_slot", "an interview in an early morning slot"),
        ("late_slot", "an interview in a late evening slot"),
        ("rescheduled_slot", "a rescheduled interview"),
        ("google_meet", "a video interview on google meet"),
        ("zoom_call", "a video interview on zoom"),
        ("teams_call", "a video interview on microsoft teams"),
        ("in_person_blr", "an in person interview in bengaluru"),
        ("short_notice", "an in person interview at short notice"),
        ("recorded_video", "a recorded video interview"),
        ("code_review_round", "a code review discussion round"),
        ("culture_fit", "a culture fit conversation"),
        ("aptitude", "an aptitude test"),
        ("pair_programming", "a pair programming round"),
    ]
    out = []
    for slug, topic in topics:
        out.append(_scenario(
            f"interview_{slug}", "availability", "Yes, available and flexible",
            [
                f"are you available for {topic}",
                f"can you attend {topic}",
                f"would you be comfortable with {topic}",
            ],
            priority=8,
        ))
    return out


def _work_mode_scenarios() -> List[Dict[str, Any]]:
    topics = [
        ("hybrid", "a hybrid work model"),
        ("office_5", "working 5 days from office"),
        ("office_4", "working 4 days from office"),
        ("office_3", "working 3 days from office"),
        ("office_2", "working 2 days from office"),
        ("remote", "fully remote work"),
        ("rotational", "rotational shifts"),
        ("night", "night shifts"),
        ("us_hours", "us hours overlap"),
        ("uk_hours", "uk hours overlap"),
        ("emea_hours", "emea hours overlap"),
        ("apac_hours", "apac hours overlap"),
        ("weekend", "weekend support"),
        ("oncall_24x7", "a 24 7 on call rotation"),
        ("release_oncall", "on call during releases"),
        ("global_travel", "global travel"),
        ("client_travel", "client site travel"),
        ("byod", "a byod policy"),
        ("hot_desk", "hot desking"),
        ("open_office", "an open office layout"),
        ("fixed_term", "a fixed term contract"),
        ("part_time", "part time work"),
    ]
    out = []
    for slug, topic in topics:
        out.append(_scenario(
            f"workmode_{slug}", "work_mode", "Yes, fully comfortable",
            [f"are you comfortable with {topic}", f"can you support {topic}"],
            priority=9,
        ))
    return out


def _notice_scenarios() -> List[Dict[str, Any]]:
    rows = [
        ("serving", "currently serving your notice period", "Yes, currently serving notice"),
        ("fifteen_days", "a 15 day notice period", "Yes, 15 days"),
        ("buyout", "notice period buyout", "Yes, open to buyout"),
        ("early_release", "early release from your current employer", "Yes, early release is possible"),
        ("join_15", "joining within 15 days", "Yes, can join within 15 days"),
        ("join_now", "joining immediately", "Yes, can join immediately"),
        ("offer_letter", "an offer letter from your current employer", "Yes, available"),
        ("relieving_letter", "a relieving letter", "Yes, available on completion of notice"),
        ("last_week", "being in the last week of your notice period", "Yes, in the final week of notice"),
        ("lwd_confirmed", "a confirmed last working day", "__DYNAMIC_LWD__"),
        ("extend", "extending your notice by a few days", "Yes, can extend if needed"),
        ("hold_offer", "holding an offer for 30 days", "Yes, can hold for 30 days"),
        ("resign_after_offer", "resigning after receiving the offer", "Yes, will resign after the offer"),
        ("bgv", "background verification time", "Yes, standard bgv timelines are fine"),
        ("documents", "document submission during onboarding", "Yes, all documents are ready"),
        ("negotiate", "negotiating the notice period", "Yes, 15 days is negotiable"),
        ("handover", "completing the handover", "Yes, handover is in progress"),
        ("join_after_bonus", "joining after the next bonus payout", "Yes, can align joining after the payout"),
    ]
    out = []
    for slug, phrase, answer in rows:
        out.append(_scenario(
            f"notice_{slug}", "notice_period", answer,
            [f"are you comfortable with {phrase}", f"can you confirm {phrase}", f"please confirm {phrase}"],
            priority=10,
        ))
    return out


def _compensation_scenarios() -> List[Dict[str, Any]]:
    rows = [
        ("current_fixed", "what is your current fixed ctc", "23 LPA"),
        ("expected_fixed", "what is your expected fixed ctc", "30 LPA"),
        ("current_total", "what is your current total ctc", "23 LPA"),
        ("expected_total", "what is your expected total ctc", "30 LPA"),
        ("variable_pay", "what is your current variable pay", "0% variable pay, 100% fixed"),
        ("expected_hike", "what percentage hike are you expecting", "30%"),
        ("monthly_take_home", "what is your monthly take home salary", "150000 INR"),
        ("esop_unvested", "do you have unvested esops", "No"),
        ("joining_bonus", "do you expect a joining bonus", "Open to a joining bonus if offered"),
        ("negotiable", "is your expected ctc negotiable", "Yes, negotiable for the right role"),
        ("last_appraisal", "did you receive an appraisal in the last cycle", "Yes"),
        ("salary_slips", "can you share last 3 months salary slips", "Yes"),
        ("form16", "can you provide form 16", "Yes"),
        ("bank_statements", "can you provide bank statements", "Yes"),
        ("offer_in_hand", "do you have an offer in hand", "No"),
        ("counter_offer", "would you accept a counter offer from your current employer", "No, I will not accept a counter offer"),
        ("retention_bonus", "are you holding any retention bonus", "No"),
        ("relocation_allowance", "do you need a relocation allowance", "Yes, if relocation support is available"),
    ]
    out = []
    for slug, question, answer in rows:
        out.append(_scenario(
            f"comp_{slug}", "salary", answer,
            [question, f"please share details for {question}"],
            priority=10,
        ))
    return out


def _education_scenarios() -> List[Dict[str, Any]]:
    rows = [
        ("highest_degree", "what is your highest degree", "B.Tech in Computer Science"),
        ("university", "which university did you attend", "VIT Bhopal University"),
        ("graduation_year", "when did you graduate", "2022"),
        ("cgpa", "what is your cgpa", "8.51 CGPA"),
        ("backlogs", "do you have any backlogs", "No"),
        ("gap", "do you have any education gap", "No"),
        ("full_time", "was your degree full time", "Yes"),
        ("cs_major", "did you major in computer science", "Yes"),
        ("marksheets", "do you have all mark sheets", "Yes"),
        ("degree_certificate", "do you have your degree certificate", "Yes"),
        ("masters", "do you have a masters degree", "No"),
        ("higher_studies", "are you planning higher studies", "No"),
        ("certifications", "do you have relevant certifications", "Yes, cloud and backend certifications"),
        ("english_medium", "was your education in english medium", "Yes"),
        ("transcripts", "can you provide official transcripts", "Yes"),
    ]
    out = []
    for slug, question, answer in rows:
        out.append(_scenario(
            f"edu_{slug}", "education", answer,
            [question, f"please confirm {question}"],
            priority=9,
        ))
    return out


def _compliance_scenarios() -> List[Dict[str, Any]]:
    rows = [
        ("criminal_record", "have you ever been convicted of a crime", "No"),
        ("pending_case", "do you have any pending legal cases", "No"),
        ("disciplinary", "have you faced any disciplinary action", "No"),
        ("non_compete", "are you under a non compete agreement", "No"),
        ("conflict_interest", "do you have any conflict of interest", "No"),
        ("bgv_consent", "do you consent to background verification", "Yes"),
        ("drug_test", "do you consent to a drug test", "Yes"),
        ("police_verification", "can you provide police verification", "Yes"),
        ("passport", "do you have a valid passport", "Yes"),
        ("terminated", "have you ever been terminated from a job", "No"),
        ("rehire", "are you eligible for rehire at your previous employer", "Yes"),
        ("references", "can you provide professional references", "Yes"),
        ("employment_proof", "can you provide employment proof", "Yes"),
        ("address_proof", "can you provide address proof", "Yes"),
        ("gap_explanation", "can you explain any employment gaps", "Yes, there are no unexplained gaps"),
    ]
    out = []
    for slug, question, answer in rows:
        out.append(_scenario(
            f"legal_{slug}", "compliance", answer,
            [question, f"please confirm: {question}"],
            priority=9,
        ))
    return out


def _self_id_scenarios() -> List[Dict[str, Any]]:
    rows = [
        ("gender", "what is your gender", "Male", {}),
        ("pronouns", "what are your pronouns", "He/Him/His", {}),
        ("veteran", "are you a military veteran", "No", {}),
        ("disability", "do you have a disability", "No", {}),
        ("disability_percentage", "what is your disability percentage", "0", {}),
        ("nationality", "what is your nationality", "Indian", {}),
        ("marital_status", "what is your marital status", "Single", {}),
        ("ethnicity", "what is your race or ethnicity", "Asian", {}),
        ("orientation", "what is your sexual orientation", "Prefer not to say", {}),
        ("transgender", "do you identify as transgender", "Prefer not to say", {}),
    ]
    out = []
    for slug, question, answer, extra in rows:
        out.append(_scenario(
            f"selfid_{slug}", "self_identification", answer,
            [question],
            priority=8,
            extra=extra,
        ))
    return out


def _consent_scenarios() -> List[Dict[str, Any]]:
    rows = [
        ("data_processing", "do you consent to processing of your personal data"),
        ("privacy_policy", "do you accept the privacy policy"),
        ("terms", "do you accept the terms and conditions"),
        ("job_alerts", "would you like to receive job alerts"),
        ("newsletter", "do you want to subscribe to the newsletter"),
        ("whatsapp", "can we contact you on whatsapp"),
        ("sms", "can we send you sms updates"),
        ("recruiter_contact", "can recruiters contact you"),
        ("talent_pool", "do you want to be part of our talent pool"),
        ("future_opportunities", "can we contact you about future opportunities"),
        ("retention", "do you consent to data retention for 12 months"),
        ("marketing", "do you consent to marketing communications"),
    ]
    return [
        _scenario(f"consent_{slug}", "data_consent", "Yes", [question], priority=7)
        for slug, question in rows
    ]


def _behavioral_scenarios() -> List[Dict[str, Any]]:
    rows = [
        ("tight_deadline", "you had to deliver under a tight deadline",
         "In a release with a two week deadline I split the work into shippable slices, cut scope with the product owner and delivered the critical path on time with tests."),
        ("production_incident", "a production incident needed debugging",
         "During a latency spike I correlated traces and dashboards, isolated a slow database query and shipped an index plus cache fix within the hour."),
        ("disagreement", "you disagreed with a teammate",
         "A teammate and I disagreed on an API design; I wrote a short comparison of both options, we reviewed it together and agreed on the simpler contract."),
        ("failed_project", "a project did not go as planned",
         "A migration slipped because of an underestimated dependency; I raised it early, re-planned the scope and documented the lessons for the next release."),
        ("mentorship", "you mentored someone",
         "I mentored a new engineer through their first feature with paired design sessions, small reviewable pull requests and weekly feedback."),
        ("ownership", "you took ownership beyond your scope",
         "I noticed flaky tests slowing the whole team, so I fixed the root causes and added a CI gate even though it was outside my feature work."),
        ("ambiguity", "the requirements were ambiguous",
         "For a vague dashboard request I interviewed the stakeholders, wrote acceptance criteria and confirmed a prototype before building."),
        ("review_feedback", "you received tough code review feedback",
         "A reviewer flagged a concurrency bug in my change; I appreciated it, added a regression test and reworked the locking design."),
        ("cross_team", "you worked across teams",
         "I coordinated with the platform and data teams to agree on a schema contract, rollout order and rollback plan for a shared service change."),
        ("tech_debt", "you had to pay down technical debt",
         "I catalogued recurring defects, prioritised the riskiest module and refactored it behind tests over two sprints."),
        ("priority_conflict", "two priorities conflicted",
         "When a customer escalation collided with a roadmap item I quantified the impact, proposed a short-term mitigation and a scheduled long-term fix."),
        ("learning", "you had to learn a new technology quickly",
         "I learned Kafka Streams for a real-time feature by building a small spike, reading the docs and pairing with an expert before production rollout."),
        ("stakeholder", "you had to communicate with stakeholders",
         "I translated a complex reliability issue into a one page summary with impact, options and a recommendation for non-technical stakeholders."),
        ("mistake", "you made a mistake",
         "I once shipped a config change without a canary; I reverted immediately, added a canary step and shared the post-mortem with the team."),
        ("lead_without_title", "you led without a title",
         "I led a small working group on observability standards, set the agenda and delivered shared dashboards adopted by three teams."),
        ("customer", "you handled a difficult customer",
         "A frustrated customer reported a billing bug; I listened, reproduced it, gave a timeline and followed up until it was verified fixed."),
        ("escalation", "you were on an on-call escalation",
         "I triaged an alert at night, mitigated customer impact first and completed a blameless root cause analysis the next day."),
        ("tradeoff", "you had to make a design tradeoff",
         "For a reporting feature I chose precomputed aggregates over live joins after benchmarking, accepting slightly stale numbers for a 10x latency win."),
        ("estimation", "your estimate was off",
         "After an underestimated task I started breaking work into smaller units and tracking actuals so future estimates were grounded in data."),
        ("security", "you found a security issue",
         "I found an authorization gap in an internal endpoint, reported it responsibly, added a policy check and a regression test."),
        ("performance", "you fixed a performance regression",
         "I profiled a slow endpoint, found an N+1 query and cut p95 latency by 70% with a batched fetch and a query plan review."),
        ("interviewing", "you interviewed candidates",
         "I run technical interviews with a consistent scorecard, focusing on problem solving and communication rather than trivia."),
        ("documentation", "you improved documentation",
         "I rewrote the onboarding guide after watching new hires struggle, reducing setup from a day to under an hour."),
        ("remote", "you collaborated remotely",
         "I work asynchronously with written proposals, recorded demos and clear handoffs across time zones."),
        ("balance", "you had to manage workload and avoid burnout",
         "During a heavy release I protected focus blocks, delegated reviews and raised capacity concerns before they became a problem."),
        ("open_source", "you contributed to open source",
         "I contributed a bug fix and tests to a library we depend on, then upstreamed it so the whole team could drop a local patch."),
        ("hackathon", "you built something quickly in a hackathon",
         "In a weekend hackathon I built a log triage prototype with two teammates, splitting the work by interface and demoing a working flow."),
        ("automation", "you automated a repetitive task",
         "I automated release checks that used to take an hour, turning them into a pipeline that catches issues in minutes."),
    ]
    out = []
    for slug, topic, answer in rows:
        out.append(_scenario(
            f"behav_{slug}", "behavioral", answer,
            [f"describe a time when {topic}", f"tell me about a situation where {topic}"],
            priority=8,
        ))
    return out


def _preference_scenarios() -> List[Dict[str, Any]]:
    rows = [
        ("preferred_role", "what kind of role are you looking for", "Backend or full stack software engineering roles with distributed systems ownership"),
        ("preferred_stack", "what is your preferred tech stack", "Java, Spring Boot, Python, React and AWS"),
        ("company_size", "what company size do you prefer", "Open to startups as well as large enterprises"),
        ("preferred_industry", "what industry do you prefer", "Fintech, SaaS, developer tools or enterprise software"),
        ("preferred_work_mode", "what is your preferred work mode", "Hybrid or remote, open to office"),
        ("preferred_location", "what is your preferred work location", "Bengaluru, open to relocation across India"),
        ("team_size", "what team size do you prefer", "Small to medium teams of 5 to 20 engineers"),
        ("management", "do you want a people management role", "No, I prefer the individual contributor track"),
        ("product_or_service", "do you prefer product companies or service companies", "Product companies"),
        ("startup_or_enterprise", "do you prefer startups or enterprises", "Open to both"),
        ("fintech", "do you want to work in fintech", "Yes"),
        ("job_change_reason", "why are you looking for a change", "Seeking new technical challenges, ownership and career advancement"),
        ("career_switch", "are you open to a career switch", "Yes, within software engineering"),
        ("first_priority", "what is your first priority in a new role", "Learning, ownership and impact"),
        ("salary_priority", "is salary your top priority", "Competitive pay matters, but growth and ownership come first"),
        ("five_years", "where do you see yourself in 5 years", "Leading distributed systems architecture as a senior engineer"),
        ("long_term", "are you looking for long term employment", "Yes, long term"),
        ("company_stage", "do you prefer early stage or late stage companies", "Open to both"),
        ("ic_track", "are you interested in the ic track", "Yes"),
        ("immediate_priority", "what would make you accept an offer", "Strong engineering culture, learning and fair compensation"),
        ("preferred_domain", "what domain interests you most", "Distributed systems, developer platforms and fintech"),
        ("preferred_company_type", "what type of company do you prefer", "A product company with strong engineering culture"),
        ("preferred_role_scope", "what scope do you prefer in your next role", "Owning a service end to end with backend and reliability scope"),
    ]
    out = []
    for slug, question, answer in rows:
        out.append(_scenario(f"pref_{slug}", "preference", answer, [question], priority=8))
    return out


def _soft_skill_scenarios() -> List[Dict[str, Any]]:
    skills = [
        ("communication", "communication"),
        ("teamwork", "teamwork"),
        ("mentoring", "mentoring"),
        ("ownership", "ownership"),
        ("adaptability", "adaptability"),
        ("time_management", "time management"),
        ("critical_thinking", "critical thinking"),
        ("problem_solving", "problem solving"),
        ("conflict_resolution", "conflict resolution"),
        ("attention_to_detail", "attention to detail"),
        ("curiosity", "curiosity"),
        ("leadership", "leadership"),
        ("empathy", "empathy"),
        ("documentation", "documentation"),
        ("presentation", "presentation"),
        ("negotiation", "negotiation"),
        ("prioritization", "prioritization"),
        ("feedback", "giving and receiving feedback"),
        ("debugging_mindset", "a debugging mindset"),
        ("learning_agility", "learning agility"),
        ("accountability", "accountability"),
        ("collaboration", "collaboration"),
    ]
    out = []
    for slug, skill in skills:
        out.append(_scenario(
            f"soft_{slug}", "soft_skills", "Yes, strong and practiced daily",
            [f"do you consider yourself strong in {skill}", f"how would you describe your {skill}"],
            priority=8,
        ))
    return out


def _environment_scenarios() -> List[Dict[str, Any]]:
    topics = [
        ("pair_programming", "pair programming"),
        ("async_communication", "async communication"),
        ("documentation_culture", "a documentation first culture"),
        ("review_culture", "a strong code review culture"),
        ("oncall", "being on call"),
        ("fast_pace", "a fast paced environment"),
        ("regulated", "a regulated environment"),
        ("ambiguity", "ambiguity"),
        ("cross_timezone", "cross timezone collaboration"),
        ("hybrid", "a hybrid setup"),
        ("remote", "a fully remote setup"),
        ("office_first", "an office first culture"),
        ("flat_hierarchy", "a flat hierarchy"),
        ("process_heavy", "a process heavy environment"),
        ("incident_review", "blameless incident reviews"),
        ("metrics_driven", "a metrics driven culture"),
        ("security_reviews", "regular security reviews"),
        ("design_docs", "design document reviews"),
    ]
    out = []
    for slug, topic in topics:
        out.append(_scenario(
            f"env_{slug}", "preference", "Yes, comfortable",
            [f"are you comfortable working in {topic}", f"can you thrive in {topic}"],
            priority=8,
        ))
    return out


def _career_scenarios() -> List[Dict[str, Any]]:
    rows = [
        ("three_years", "where do you see yourself in 3 years", "Owning a critical backend service and mentoring engineers as a senior engineer"),
        ("strength", "what is your greatest strength", "I combine hands-on backend engineering with end-to-end ownership of production systems"),
        ("weakness", "what is your greatest weakness", "I can over-engineer solutions, so I now timebox design work and validate with the simplest option first"),
        ("why_me", "why should we hire you", "I bring 4.5 years of production Java and distributed systems experience with a strong testing and debugging discipline"),
        ("career_goal", "what is your career goal", "To grow into a senior distributed systems engineer with deep reliability expertise"),
        ("biggest_learning", "what is your biggest learning in your career", "Reliable software comes from observability, tests and small reversible changes"),
        ("role_model", "who is your role model", "Engineers who combine deep technical judgement with clear written communication"),
        ("proudest", "what is your proudest achievement", "Leading a production reliability improvement that cut recurring incidents for my service"),
        ("challenge", "what is your biggest professional challenge", "Balancing delivery speed with long-term maintainability, which I handle with incremental refactoring"),
    ]
    out = []
    for slug, question, answer in rows:
        out.append(_scenario(f"career_{slug}", "behavioral", answer, [question], priority=8))
    return out


def _document_scenarios() -> List[Dict[str, Any]]:
    rows = [
        ("payslips", "can you provide your recent payslips"),
        ("relieving_letter", "can you provide a relieving letter"),
        ("offer_letter", "can you provide your current offer letter"),
        ("experience_letter", "can you provide an experience letter"),
        ("bank_details", "can you share your bank details for payroll"),
        ("pf_transfer", "are you ready for pf transfer"),
        ("uan", "do you have a uan number"),
        ("tax_declaration", "can you submit tax declarations"),
        ("form16", "can you provide form 16"),
        ("address_proof", "can you provide address proof"),
        ("identity_proof", "can you provide identity proof"),
        ("education_certificates", "can you provide education certificates"),
        ("passport_copy", "can you provide a passport copy"),
        ("emergency_contact", "can you provide an emergency contact"),
    ]
    out = []
    for slug, question in rows:
        out.append(_scenario(
            f"docs_{slug}", "employment", "Yes",
            [question, f"please confirm that you {question.replace('can you ', 'can ')}"],
            priority=8,
        ))
    return out


def _communication_scenarios() -> List[Dict[str, Any]]:
    rows = [
        ("english", "how would you rate your english proficiency", "Fluent"),
        ("languages", "which languages do you speak", "English and Hindi"),
        ("written", "is your written communication strong", "Yes"),
        ("public_speaking", "are you comfortable with public speaking", "Yes"),
        ("client_communication", "have you worked directly with clients", "Yes"),
        ("standups", "are you comfortable running standups", "Yes"),
        ("presentations", "can you present to leadership", "Yes"),
        ("documentation", "do you write good technical documentation", "Yes"),
        ("async_writing", "do you communicate well in writing", "Yes"),
        ("escalation", "can you escalate clearly when needed", "Yes"),
        ("listening", "are you a good listener", "Yes"),
        ("feedback", "can you give constructive feedback", "Yes"),
        ("cross_cultural", "have you worked with international teams", "Yes"),
    ]
    out = []
    for slug, question, answer in rows:
        out.append(_scenario(f"comm_{slug}", "soft_skills", answer, [question], priority=8))
    return out


def _job_search_scenarios() -> List[Dict[str, Any]]:
    rows = [
        ("employment_status", "are you currently employed", "Yes, employed at Everbridge"),
        ("total_experience", "what is your total experience", "4.5 Years"),
        ("relevant_experience", "how many years of relevant experience do you have", "4.5 Years"),
        ("current_company", "what is your current company", "Everbridge"),
        ("current_designation", "what is your current designation", "Software Engineer 2 (SDE-2)"),
        ("employment_type", "what is your employment type", "Full-time"),
        ("available_to_start", "when can you start", "Within 15 days"),
        ("desired_employment", "what type of employment are you looking for", "Full-time permanent"),
        ("lwd", "what is your last working day", "__DYNAMIC_LWD__"),
        ("shift_preference", "what is your shift preference", "Day shift, flexible for overlap"),
    ]
    out = []
    for slug, question, answer in rows:
        out.append(_scenario(f"jobs_{slug}", "employment", answer, [question], priority=9))
    return out


def non_technical_families() -> List[List[Dict[str, Any]]]:
    return [
        *_city_scenarios(),
        _interview_scenarios(),
        _work_mode_scenarios(),
        _notice_scenarios(),
        _compensation_scenarios(),
        _education_scenarios(),
        _compliance_scenarios(),
        _self_id_scenarios(),
        _consent_scenarios(),
        _behavioral_scenarios(),
        _preference_scenarios(),
        _soft_skill_scenarios(),
        _environment_scenarios(),
        _career_scenarios(),
        _document_scenarios(),
        _communication_scenarios(),
        _job_search_scenarios(),
    ]


def _round_robin(families: Sequence[Sequence[Dict[str, Any]]]) -> Iterator[Dict[str, Any]]:
    """Yield one item from each family in turn, so early picks stay diverse."""
    indexes = [0] * len(families)
    remaining = sum(len(f) for f in families)
    while remaining:
        for family_index, family in enumerate(families):
            index = indexes[family_index]
            if index < len(family):
                indexes[family_index] = index + 1
                remaining -= 1
                yield family[index]


# ---------------------------------------------------------------------------
# Generation
# ---------------------------------------------------------------------------

def _load(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _existing_index(data: Dict[str, Any]) -> Tuple[Set[str], Set[str]]:
    ids: Set[str] = set()
    triggers: Set[str] = set()
    for pattern_id, entry in (data.get("patterns") or {}).items():
        ids.add(pattern_id)
        for trigger in entry.get("patterns") or []:
            cleaned = clean_trigger(trigger)
            if cleaned:
                triggers.add(cleaned)
    return ids, triggers


def generate(data: Dict[str, Any], target: int = TARGET_TOTAL) -> Dict[str, Dict[str, Any]]:
    existing_ids, existing_triggers = _existing_index(data)
    new_ids: Set[str] = set()
    new_triggers: Set[str] = set()
    generated: Dict[str, Dict[str, Any]] = {}

    def add(pattern_id: str, questions: Sequence[str], category: str, default: str,
            priority: int, extra: Optional[Dict[str, Any]] = None) -> bool:
        if pattern_id in existing_ids or pattern_id in new_ids:
            return False
        unique: List[str] = []
        for question in questions:
            cleaned = clean_trigger(question)
            if not cleaned or cleaned in existing_triggers or cleaned in new_triggers:
                continue
            unique.append(cleaned)
        if not unique:
            return False
        entry = _make_entry(pattern_id, unique, category, default, priority, extra)
        generated[pattern_id] = entry
        new_ids.add(pattern_id)
        new_triggers.update(unique)
        return True

    # --- technical groups -------------------------------------------------
    combos: List[Tuple[str, str, str, str]] = [
        (tech_slug, tech_name, feat_slug, feat_name)
        for tech_slug, tech_name in td.TECHNOLOGIES
        for feat_slug, feat_name in td.FEATURES
    ]
    total_combos = len(combos)
    tech_target = min(TECH_TARGET, target)
    tech_quota = tech_target // len(TECH_DIMENSIONS)
    produced = 0
    for dimension_index, dimension in enumerate(TECH_DIMENSIONS):
        offset = dimension_index * 977
        made = 0
        for step in range(total_combos):
            tech_slug, tech_name, feat_slug, feat_name = combos[(offset + step * 7) % total_combos]
            pattern_id = f"{EXPANSION_PREFIX}_{dimension['prefix']}_{tech_slug}_{feat_slug}"
            questions = [
                question.format(tech=tech_name, feat=feat_name)
                for question in dimension["questions"]
            ]
            if add(
                pattern_id,
                questions,
                dimension["category"],
                dimension["default"].format(tech=tech_name, feat=feat_name),
                dimension["priority"],
                {"negative_patterns": dimension["negative_patterns"]}
                if dimension.get("negative_patterns")
                else None,
            ):
                made += 1
                produced += 1
            if made >= tech_quota or produced >= tech_target:
                break
        if produced >= tech_target:
            break

    # --- non-technical groups --------------------------------------------
    remaining = target - len(generated)
    for scenario in _round_robin(non_technical_families()):
        if remaining <= 0:
            break
        if add(
            f"{EXPANSION_PREFIX}_nt_{scenario['slug']}",
            scenario["questions"],
            scenario["category"],
            scenario["default"],
            scenario["priority"],
            scenario["extra"],
        ):
            remaining -= 1

    return generated


# ---------------------------------------------------------------------------
# Validation + write
# ---------------------------------------------------------------------------

def audit_new(generated: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    from audit_qa_input_types import audit_patterns

    return audit_patterns({"patterns": generated}, max_examples=10)


def _atomic_write(path: Path, data: Dict[str, Any]) -> Path:
    backup = path.with_name(f"{path.name}.bak-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}")
    shutil.copy2(path, backup)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)
    os.chmod(path, 0o644)
    return backup


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Add 1000 new QA patterns.")
    parser.add_argument("--patterns", default=str(DEFAULT_PATTERNS), help="Path to qa_patterns.json")
    parser.add_argument("--target", type=int, default=TARGET_TOTAL, help="Number of new pattern groups")
    parser.add_argument("--apply", action="store_true", help="Write the JSON (default is a dry run)")
    args = parser.parse_args(list(argv) if argv is not None else None)

    path = Path(args.patterns)
    if not path.exists():
        print(f"Patterns file not found: {path}", file=sys.stderr)
        return 2

    data = _load(path)
    before = len(data.get("patterns") or {})
    generated = generate(data, target=args.target)

    if len(generated) != args.target:
        print(
            f"ERROR: generated {len(generated)} groups, expected {args.target}",
            file=sys.stderr,
        )
        return 1

    report = audit_new(generated)
    print(f"New pattern groups: {len(generated)}")
    print(f"New question strings: {sum(len(v['patterns']) for v in generated.values())}")
    print(f"Input-type audit violations: {report['violation_count']}")
    if report["violation_count"]:
        for code, count in report["violation_codes"].items():
            print(f"  {code}: {count}")
            for row in report["examples"].get(code, [])[:5]:
                print(f"    - {row['pattern_id']} {row['field']}={row['value']!r} {row['detail']}")
        print("Aborting: fix the generator before writing.", file=sys.stderr)
        return 1

    by_category = Counter(entry["category"] for entry in generated.values())
    print("\nBy category:")
    for category, count in by_category.most_common():
        print(f"  {category:22s} {count:5d}")

    if not args.apply:
        print("\n[DRY RUN] nothing written; pass --apply to merge into the corpus")
        return 0

    updated = copy.deepcopy(data)
    updated["patterns"].update(generated)
    backup = _atomic_write(path, updated)
    print(f"\nApplied. Patterns: {before} -> {len(updated['patterns'])}. Backup: {backup}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
