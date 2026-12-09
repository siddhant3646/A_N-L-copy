"""Regression guard for trigger collisions: a broad bare-word pattern must not
steal questions that belong to another group."""
import io
import os
import sys
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.sentinel.agent import SentinelAgent
from src.patterns.input_aware_resolver import InputType

_OUT = io.StringIO()

# (platform, question, options, input_type, legacy_tier1_ids)
CASES = [
    ("linkedin", "Have you fixed a multithreading or race condition bug at work?", ["Yes", "No"], "radio", []),
    ("linkedin", "Do you currently reside in this role's required location?", ["Yes", "No"], "radio", []),
    ("linkedin", "Are you willing to work remotely full-time?", ["Yes", "No"], "radio", ["linkedin_remote_preference"]),
    ("linkedin", "Are you willing to relocate to Gurgaon?", ["Yes", "No"], "radio", ["loc_relocate_openness_gurgaon"]),
    ("linkedin", "What is your work location?", [], "text", ["location_preferred"]),
    ("linkedin", "In which module you have hands on experience", ["PC", "BC", "CC"], "radio", []),
    ("linkedin", "How many years of experience in GCP.", ["1", "2"], "radio", []),
    ("linkedin", "What is your primary area of expertise? *", ["Select an option", "Front End 100%", "Back End 100%"], "select", ["experience_7883"]),
    ("linkedin", "This is a long term contract role with the possibility of extension. Are you open to working on a contract basis?", ["Yes", "No"], "radio", []),
    ("linkedin", "This is a full-time, long-term contractual position with an initial contract duration of 1 year. Are you comfortable working under this arrangement?", ["yes", "no"], "radio", []),
    ("linkedin", "Are you fine with 3rd party payroll?", ["Yes", "No"], "radio", []),
    ("linkedin", "Would you be able to start the new role within the next 1-2 weeks?", ["yes", "no"], "radio", []),
    ("linkedin", "Have you independently designed and developed a SaaS product or MVP from scratch through deployment?", ["Yes", "No"], "radio", []),
    ("linkedin", "Have you previously launched a software product for real customers or commercial use?", ["Yes", "No"], "radio", []),
    ("linkedin", "Have you integrated third-party APIs (e.g., payment gateways, booking platforms) in past projects?", ["Yes", "No"], "radio", []),
    ("hirist", "Have you submitted the application form on our careers page? Only candidates who complete it will be reviewed", ["yes", "no"], "radio", []),
    ("linkedin", "This is an on-site role based on the Australian shift timings of 5:00 AM to 1:30 PM (IST). Would you be comfortable with this?", ["Yes", "No"], "radio", []),
    ("linkedin", "Are you Available tomorrow for Virtual Discussion between 2PM to 5PM", ["Yes", "No"], "radio", []),
    ("linkedin", "Will you be ok with WFO Ahmedabad Location with shift timings 12PM to 9PM?", ["Yes", "No"], "radio", []),
    ("linkedin", "Are you comfortable for Gurgaon as your work location?", ["Yes", "No"], "radio", []),
    ("linkedin", "Are you okay for Bengaluru location?", ["Yes", "No"], "radio", []),
    ("linkedin", "Are you holding an AWS Certification?", ["Yes", "No"], "radio", []),
    # Neighbours that must keep their current owners
    ("linkedin", "Do you know about kafka?", ["Yes", "No"], "radio", []),
    ("linkedin", "What is your race?", ["Asian (Indian)"], "select", ["preference_9507"]),
    ("linkedin", "Describe your work experience.", [], "textarea", []),
    ("linkedin", "How many years of experience do you have?", [], "number", []),
    ("linkedin", "Are you open to relocate to Gurgaon?", ["Yes", "No"], "radio", ["loc_relocate_openness_gurgaon"]),
]

with redirect_stdout(_OUT):
    agent = SentinelAgent()

for platform, q, opts, itype, want_t1 in CASES:
    with redirect_stdout(_OUT):
        agent._current_platform = platform
        pm = agent._pattern_matcher
        nq = pm._normalize(q)
        t1 = pm._tier1_match(nq, q, q, None)
        ans, conf = agent._fuzzy_match_question(q)
        label = ans
        if opts:
            label, _ = agent._match_answer_to_options(str(ans) if ans is not None else "", opts, q, InputType.RADIO)
        t2 = pm._tier2_match(nq, q, q, None)
        t3 = pm._tier3_match(nq, q, q, None)
    print(f"[{platform}] {q[:88]}")
    print(f"    t1={t1}")
    print(f"    t2={t2}")
    print(f"    t3={t3}")
    print(f"    raw={ans!r} -> {label!r}  want_t1={want_t1}")