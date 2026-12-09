"""Replay questions through the *embedded LinkedIn fuzzyMatch* JS.

This is the real LinkedIn/Naukri generic-form matching path (the Python
replay is only a proxy there). Usage:

    .venv/bin/python scripts/audit_js_replay.py '<question>' [...]

Prints JSON: {question: raw_fuzzyMatch_answer}.
"""
import ast
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.sentinel.agent import SentinelAgent


def method_js_literal(class_name, method_name):
    source = open(os.path.join(ROOT, "src", "sentinel", "agent.py"), encoding="utf-8").read()
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            for item in node.body:
                if isinstance(item, ast.AsyncFunctionDef) and item.name == method_name:
                    strings = [
                        sub.value
                        for sub in ast.walk(item)
                        if isinstance(sub, ast.Constant) and isinstance(sub.value, str)
                    ]
                    best = max(strings, key=len, default="")
                    if len(best) > 2000:
                        return best
    raise SystemExit(f"no literal for {class_name}.{method_name}")


def extract_js_block(code, start_regex):
    lines = code.splitlines()
    rx = re.compile(start_regex)
    for i, line in enumerate(lines):
        if rx.search(line):
            indent = len(line) - len(line.lstrip(" "))
            for j in range(i + 1, len(lines)):
                s = lines[j]
                if not s.strip():
                    continue
                if len(s) - len(s.lstrip(" ")) == indent and s.lstrip().startswith("}"):
                    return "\n".join(lines[i : j + 1])
    raise SystemExit(f"unmatched JS block {start_regex}")


def extract_between(code, start_anchor, end_anchor):
    s = code.find(start_anchor)
    if s == -1:
        raise SystemExit(f"missing anchor {start_anchor}")
    e = code.find(end_anchor, s)
    if e == -1:
        raise SystemExit(f"missing end anchor {end_anchor}")
    return code[s:e]


def capture_injected_globals(agent):
    captured = []

    class _MockPage:
        url = "https://www.linkedin.com/jobs/view/123456/"

        async def evaluate(self, script, *args):
            if "typeof window.__SENTINEL_PATTERNS__" in script:
                return False
            captured.append(script)
            return True

    prev_page = getattr(agent, "_page", None)

    async def _run():
        agent._page = _MockPage()
        await agent._inject_patterns_once()

    try:
        asyncio.run(_run())
    finally:
        agent._page = prev_page
    assert captured, "no injected pattern tables"
    return captured[-1]


def main():
    questions = sys.argv[1:]
    if not questions:
        raise SystemExit("pass at least one question")

    agent = SentinelAgent()
    scripted = method_js_literal("SentinelAgent", "_handle_scripted_fallback").replace("\x08", "\\b")
    preamble = extract_between(scripted, "const KNOWN_PATTERNS =", "const fuzzyMatch =")
    fuzzy = extract_js_block(scripted, r"const\s+fuzzyMatch\s*=")
    injected = capture_injected_globals(agent)

    test_script = r"""
const vm = require('vm');
const window = {
  location: { hostname: 'www.linkedin.com', href: 'https://www.linkedin.com/jobs/view/1/' },
  __SENTINEL_DEBUG__: false
};
const ctx = vm.createContext({ window, document: {}, console, Set, Map, RegExp, Math, Array, Object, String, Number, Boolean, JSON, Date });
vm.runInContext(INJECTED, ctx);
vm.runInContext(PREAMBLE, ctx);
vm.runInContext(FUZZY, ctx);
const QS = QUESTIONS;
ctx.__QS__ = QS;
const out = {};
for (const q of QS) {
  try { out[q] = vm.runInContext('fuzzyMatch(__Q)', Object.assign({}, ctx, { __Q: q, window, document: {}, console, Set, Map, RegExp, Math, Array, Object, String, Number, Boolean, JSON, Date })); }
  catch (e) { out[q] = 'ERR:' + e.message; }
}
console.log(JSON.stringify(out));
"""
    node = shutil.which("node")
    if not node:
        raise SystemExit("node not installed")

    # Simpler: inject questions into the context.
    test_script = (
        "const vm = require('vm');\n"
        "const window = { location: { hostname: 'www.linkedin.com', href: 'https://www.linkedin.com/jobs/view/1/' }, __SENTINEL_DEBUG__: false };\n"
        "const ctx = vm.createContext({ window, document: {}, console, Set, Map, RegExp, Math, Array, Object, String, Number, Boolean, JSON, Date });\n"
        f"vm.runInContext({json.dumps(injected)}, ctx);\n"
        f"vm.runInContext({json.dumps(preamble)}, ctx);\n"
        f"vm.runInContext({json.dumps(fuzzy)}, ctx);\n"
        f"ctx.__QS__ = {json.dumps(questions)};\n"
        "const out = {};\n"
        "for (const q of ctx.__QS__) { try { ctx.__Q = q; out[q] = vm.runInContext('fuzzyMatch(__Q)', ctx); } catch (e) { out[q] = 'ERR:' + e.message; } }\n"
        "console.log(JSON.stringify(out));\n"
    )

    proc = subprocess.run([node], input=test_script, capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"node failed:\n{proc.stdout}\n{proc.stderr}")
    print(json.dumps(json.loads(proc.stdout.strip()), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()