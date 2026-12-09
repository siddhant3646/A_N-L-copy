"""Replay specific questions through the live pipeline and print resolved answers."""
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
    ("linkedin", "Have you worked in the xyz domain?", ["Yes", "No"], "radio"),
    ("linkedin", "Describe your xyz domain experience.", [], "textarea"),
    ("linkedin", "Explain how xyz service works.", [], "textarea"),
    ("linkedin", "Do you know about kafka?", ["Yes", "No"], "radio"),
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
        pmid = agent._pattern_matcher
        nq = pmid._normalize(q)
        t1 = pmid._tier1_match(nq, q, q, None)
    print(f"[{platform}] {q!r}\n   raw={ans!r} conf={conf} resolved={label!r}\n   tier1={t1}")