"""Replay questions through the embedded *Naukri chatbot* fuzzyMatch JS.

The chatbot literal is an f-string (``{{`` -> ``{``); we unescape it and run it
in a ``vm`` sandbox with a synthetic ``chatLayer`` so ``detectInputType`` sees
the right control. Usage:

    .venv/bin/python scripts/audit_naukri_js.py text '<question>'
    .venv/bin/python scripts/audit_naukri_js.py radio '<question>'

Prints JSON {question: answer}.
"""
import ast
import asyncio
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.sentinel.agent import SentinelAgent
from scripts.audit_js_replay import capture_injected_globals, method_js_literal


def _brace_body(js, brace):
    depth = 0
    i = brace
    while i < len(js):
        c = js[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise AssertionError("unbalanced braces")


def _extract_const_fn(js, decl):
    """Extract ``const <decl> = ... => { ... };`` via brace matching."""
    start = js.find(decl)
    assert start != -1, f"{decl} not found"
    brace = js.find("{", start)
    assert brace != -1, f"{decl} has no body"
    return js[start : _brace_body(js, brace) + 1] + ";"


def naukri_fuzzy_source():
    literal = method_js_literal("SentinelAgent", "_handle_chatbot_loop")
    # Whole f-string body: unescape doubled braces.
    js = literal.replace("{{", "{").replace("}}", "}")
    # Everything from the arrow body start through the end of fuzzyMatch, so
    # every helper fuzzyMatch depends on is in scope.  Wrap so the definition
    # site's ``const`` survives and the arrow's early ``return``s stay legal.
    body_start = js.find("{", js.find("async () =>"))
    fuzzy_start = js.find("const fuzzyMatch =")
    helper_start = js.find("const getAnswerForPattern =")
    assert body_start != -1 and fuzzy_start != -1 and helper_start != -1
    helper_end = _brace_body(js, js.find("{", helper_start))
    chunk = js[body_start + 1 : helper_end + 1]
    return (
        "const __factory = () => {\n"
        + chunk
        + "\nreturn fuzzyMatch;\n};\nwindow.__FM__ = __factory();"
    )


def build_chat_layer(kind):
    """Fake chatLayer whose querySelector(All) answers match the requested type."""
    if kind == "radio":
        return (
            "{"
            "querySelector: (s) => (s.indexOf('input[type=\"radio\"]')!==-1 ? {} : null),"
            "querySelectorAll: (s) => (s.indexOf('input[type=\"radio\"]')!==-1"
            "  ? [{checked:true,value:'a',getAttribute:()=>'',parentElement:null}] : []),"
            "}"
        )
    if kind == "select":
        return (
            "{"
            "querySelector: (s) => (s.indexOf('select')!==-1 ? {} : null),"
            "querySelectorAll: () => [],"
            "}"
        )
    if kind == "checkbox":
        return (
            "{"
            "querySelector: (s) => (s.indexOf('checkbox')!==-1 ? {} : null),"
            "querySelectorAll: (s) => (s.indexOf('checkbox')!==-1"
            "  ? [{checked:true,value:'a',getAttribute:()=>'',parentElement:null}] : []),"
            "}"
        )
    # text: no special control
    return "{querySelector: () => null, querySelectorAll: () => []}"


def main():
    if len(sys.argv) < 3:
        raise SystemExit("usage: audit_naukri_js.py <text|radio|select|checkbox> <question>...")
    kind = sys.argv[1]
    questions = sys.argv[2:]

    agent = SentinelAgent()
    fuzzy = naukri_fuzzy_source()
    injected = capture_injected_globals(agent)

    node = shutil.which("node")
    if not node:
        raise SystemExit("node not installed")

    script = (
        "const vm = require('vm');\n"
        "const window = { location: { hostname: 'www.naukri.com', href: 'https://www.naukri.com/mnjuser/homepage' }, __SENTINEL_DEBUG__: false };\n"
        "const ctx = vm.createContext({ window, document: {}, console, Set, Map, RegExp, Math, Array, Object, String, Number, Boolean, JSON, Date });\n"
        f"vm.runInContext({json.dumps(injected)}, ctx);\n"
        f"vm.runInContext({json.dumps(fuzzy)}, ctx);\n"
        f"ctx.__QS__ = {json.dumps(questions)};\n"
        f"ctx.__CHAT__ = {build_chat_layer(kind)};\n"
        "const out = {};\n"
        "for (const q of ctx.__QS__) { try { ctx.__Q = q; out[q] = vm.runInContext('window.__FM__(__Q, __CHAT__)', ctx); } catch (e) { out[q] = 'ERR:' + e.message; } }\n"
        "console.log(JSON.stringify(out));\n"
    )
    proc = subprocess.run([node], input=script, capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"node failed:\n{proc.stdout}\n{proc.stderr}")
    print(json.dumps(json.loads(proc.stdout.strip()), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()