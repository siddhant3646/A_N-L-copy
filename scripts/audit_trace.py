"""Trace which line inside _fuzzy_match_question returns for a given question."""
import io
import linecache
import os
import sys
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.sentinel.agent import SentinelAgent

QUERY = sys.argv[1] if len(sys.argv) > 1 else "Do you currently reside in this role's required location?"
PLATFORM = sys.argv[2] if len(sys.argv) > 2 else "linkedin"

_out = io.StringIO()
with redirect_stdout(_out):
    agent = SentinelAgent()
agent._current_platform = PLATFORM

file_name = os.path.abspath("src/sentinel/agent.py")
hits = []


def tracer(frame, event, arg):
    if event == "line" and frame.f_code.co_filename == file_name:
        ln = frame.f_lineno
        if 1399 <= ln <= 3900:
            hits.append(ln)
    return tracer


with redirect_stdout(_out):
    sys.settrace(tracer)
    res = agent._fuzzy_match_question(QUERY)
    sys.settrace(None)

print("RESULT:", res)
print("last 30 executed lines in 1399-3900:")
for ln in hits[-30:]:
    src = linecache.getline(file_name, ln).rstrip()
    print(f"  {ln}: {src}")
