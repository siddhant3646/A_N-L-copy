"""For each target question, show the winning group and its full definition."""
import io
import os
import sys
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.sentinel.agent import SentinelAgent
from src.patterns.input_aware_resolver import InputType

TYPE_MAP = {
    "text": InputType.TEXT, "textarea": InputType.TEXTAREA, "radio": InputType.RADIO,
    "select": InputType.SELECT, "checkbox": InputType.CHECKBOX, "number": InputType.NUMBER,
    "date": InputType.DATE,
}
_OUT = io.StringIO()

# (platform, question, options, input_type)
CASES = [
    ("linkedin", "Have you fixed a multithreading or race condition bug at work?", ["Yes", "No"], "radio"),
    ("linkedin", "Do you currently reside in this role's required location?", ["Yes", "No"], "radio"),
    ("linkedin", "Are you comfortable for Gurgaon as your work location?", ["Yes", "No"], "radio"),
    ("linkedin", "Will you be ok with WFO Ahmedabad Location with shift timings 12PM to 9PM?", ["Yes", "No"], "radio"),
    ("linkedin", "Have you integrated third-party APIs (e.g., payment gateways, booking platforms) in past projects?", ["Yes", "No"], "radio"),
    ("linkedin", "Have you managed high volume api or developer platforms - billions of calls a month?", ["Yes", "No"], "radio"),
    ("hirist", "Have you submitted the application form on our careers page?", ["yes", "no"], "radio"),
    ("linkedin", "Would you be able to start the new role within the next 1-2 weeks?", ["yes", "no"], "radio"),
    ("linkedin", "Do you have any Guidewire Certifications?", ["Yes", "No"], "radio"),
    ("linkedin", "Have you independently designed and developed a SaaS product or MVP from scratch through deployment?", ["Yes", "No"], "radio"),
    ("linkedin", "Have you previously launched a software product for real customers or commercial use?", ["Yes", "No"], "radio"),
    ("linkedin", "In which module you have hands on experience", ["PC", "BC", "CC"], "radio"),
    ("linkedin", "Which role would be more aligned to your experience", ["Product Manager - Lending", "Product Manager - Transactions", "Both", "None"], "radio"),
    ("linkedin", "Total Years of Exp in Guidewire Policy centre Integration", ["No Experience", "1 Years of Experience", "5 to 7 years"], "radio"),
    ("linkedin", "Are you willing to work remotely full-time?", ["Yes", "No"], "radio"),
    ("linkedin", "This is an on-site role based on the Australian shift timings of 5:00 AM to 1:30 PM (IST). Would you be comfortable with this?", ["Yes", "No"], "radio"),
    ("linkedin", "What is your primary area of expertise? *", ["Select an option", "Front End 100%", "Back End 100%", "70% Front End / 30% Back End"], "select"),
    ("linkedin", "In how many day can you join?", [], "text"),
    ("linkedin", "Are you Available tomorrow for Virtual Discussion between 2PM to 5PM", ["Yes", "No"], "radio"),
    ("linkedin", "Are you available for Face to face Interview on 2nd December 2026 (Wednesday)", ["Available", "Not Available", "Skip this question"], "radio"),
    ("linkedin", "Are you available for Virtual Interview on this coming week?", ["Monday-wednesday", "Wednesday-Friday"], "radio"),
    ("linkedin", "This is a long term contract role with the possibility of extension. Are you open to working on a contract basis?", ["Yes", "No"], "radio"),
    ("linkedin", "This is a full-time, long-term contractual position with an initial contract duration of 1 year. Are you comfortable working under this arrangement?", ["yes", "no"], "radio"),
    ("linkedin", "Are you holding an AWS Certification?", ["Yes", "No"], "radio"),
]

with redirect_stdout(_OUT):
    agent = SentinelAgent()

for platform, q, opts, itype in CASES:
    with redirect_stdout(_OUT):
        agent._current_platform = platform
        ans, conf = agent._fuzzy_match_question(q)
        it = TYPE_MAP.get(itype, InputType.SELECT)
        if opts:
            label, mc = agent._match_answer_to_options(str(ans) if ans is not None else "", opts, q, it)
        else:
            label, mc = ans, conf
        matches = []
        try:
            for pid, ans2, sc in agent._pattern_matcher.get_all_matches(q)[:3]:
                matches.append((pid, ans2, round(sc, 3)))
        except Exception as e:
            matches.append(("ERR", str(e), 0))
    print(f"\n=== [{platform}] {q}")
    print(f"    raw={ans!r} conf={conf}  resolved={label!r} match_conf={mc}")
    print(f"    top: {matches}")
    for pid, _, _ in matches[:1]:
        g = agent._pattern_matcher.patterns['patterns'].get(pid)
        if g:
            print(f"    WINNER {pid}: cat={g.get('category')} default={g.get('default')!r} prio={g.get('priority')} exact={g.get('requires_exact_match')}")
            print(f"      patterns={g.get('patterns')}")
            print(f"      neg={g.get('negative_patterns')}")
