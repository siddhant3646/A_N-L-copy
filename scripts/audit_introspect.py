"""Introspect the Q&A pipeline for a batch of (platform, question, options, input_type)."""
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

CASES = [
    ("linkedin", "Are you holding an AWS Certification?", ["Yes", "No"], "radio"),
    ("linkedin", "In which country/region are you currently based?*", ["Select an option", "India", "China", "United States"], "select"),
    ("linkedin", "In which module you have hands on experience", ["PC", "BC", "CC"], "radio"),
    ("linkedin", "Which role would be more aligned to your experience", ["Product Manager - Lending", "Product Manager - Transactions", "Both", "None"], "radio"),
    ("linkedin", "Are you fine with 3rd party payroll?", ["Yes", "No"], "radio"),
    ("naukri", "Are you fine with 3rd party payroll?", ["Yes", "No"], "radio"),
    ("linkedin", "Total Years of Exp in Guidewire Policy centre Integration", ["No Experience", "1 Years of Experience", "5 to 7 years"], "radio"),
    ("linkedin", "Have you fixed a multithreading or race condition bug at work?", ["Yes", "No"], "radio"),
    ("linkedin", "Do you currently reside in this role's required location?", ["Yes", "No"], "radio"),
    ("hirist", "Are you comfortable for Gurgaon as your work location?", ["Yes", "No"], "radio"),
    ("linkedin", "Are you comfortable for Gurgaon as your work location?", ["Yes", "No"], "radio"),
    ("linkedin", "Are you okay for Gurgaon location?", ["Yes", "No"], "radio"),
    ("linkedin", "Will you be ok with WFO Ahmedabad Location with shift timings 12PM to 9PM?", ["Yes", "No"], "radio"),
    ("linkedin", "Have you integrated third-party APIs (e.g., payment gateways, booking platforms) in past projects?", ["Yes", "No"], "radio"),
    ("linkedin", "Have you managed high volume api or developer platforms - billions of calls a month?", ["Yes", "No"], "radio"),
    ("hirist", "Have you submitted the application form on our careers page?", ["yes", "no"], "radio"),
    ("linkedin", "Would you be able to start the new role within the next 1-2 weeks?", ["yes", "no"], "radio"),
    ("linkedin", "This is a long term contract role with the possibility of extension. Are you open to working on a contract basis?", ["Yes", "No"], "radio"),
    ("linkedin", "Do you have experience in Angular/React?", ["Angular", "React"], "checkbox"),
    ("linkedin", "Are you available for Face to face Interview on 2nd December 2026 (Wednesday)", ["Available", "Not Available", "Skip this question"], "radio"),
    ("linkedin", "Are you available for Virtual Interview on this coming week?", ["Monday-wednesday", "Wednesday-Friday"], "radio"),
    ("linkedin", "How many years of experience do you have as Adobe AEM Developer?", ["No experience", "2-5 years", ">15 years"], "radio"),
    ("linkedin", "How many years of experience in GCP.", ["1", "2"], "radio"),
    ("hirist", "Are you holding an AWS Certification?", ["Yes", "No"], "radio"),
    ("linkedin", "Do you have any Guidewire Certifications?", ["Yes", "No"], "radio"),
    ("naukri", "Do you have any Guidewire Certifications?", ["Yes", "No"], "radio"),
    ("linkedin", "Proficiency in programming languages such as Java, SQL, and XML", ["No Experience", "2/10_Beginner", "6/10_Proficient", "7/10_Advanced"], "radio"),
    ("linkedin", "Are you an Ex-Cognizant?", ["Yes", "No"], "radio"),
    ("linkedin", "How do you currently use AI tools such as GitHub Copilot, Cursor, Claude, or similar tools in your work?", ["Yes", "No"], "radio"),
    ("linkedin", "Have you independently designed and developed a SaaS product or MVP from scratch through deployment?", ["Yes", "No"], "radio"),
    ("linkedin", "Have you previously launched a software product for real customers or commercial use?", ["Yes", "No"], "radio"),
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
            for pid, ans2, sc in agent._pattern_matcher.get_all_matches(q)[:6]:
                matches.append((pid, ans2, round(sc, 3)))
        except Exception as e:
            matches.append(("ERR", str(e), 0))
    print(f"\n=== [{platform}] {q}")
    print(f"    raw={ans!r} conf={conf}  resolved={label!r} match_conf={mc}")
    print(f"    top matches: {matches}")
