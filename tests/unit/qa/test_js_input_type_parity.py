"""Python/JS parity for control-typed answers.

The injected matcher resolves the answer for a control from
``input_type_defaults[detectedType]``.  The browser only ever reports a DOM
type (radio/select/checkbox/text/textarea/number); the Python matcher also
understands the synthetic keys (text_inr, text_lpa, select-*, date, tel).  For
the six DOM types the two must agree exactly.

Regression: the JS used a truthiness test, so an intentional empty string - the
blanked ``number`` default on a non-quantity essay question, of which the
corpus has >14k - was treated as "absent" and the resolver fell back to the
long canonical text, filling an essay into a numeric input.  The resolver now
honours the key's presence and returns the value verbatim, including "".
"""

import ast
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

import pytest

from src.patterns.pattern_matcher import PatternMatcher

REPO_ROOT = Path(__file__).resolve().parents[3]
AGENT_PY = REPO_ROOT / "src" / "sentinel" / "agent.py"

DOM_TYPES = ("text", "textarea", "radio", "select", "checkbox", "number")

KNOWN_WITH_DEFAULTS = {
    # Non-quantity essay question: number is intentionally blanked.
    "blank_number": {
        "default": "ConcurrentHashMap in Java 8+ achieves thread safety via CAS",
        "input_type_defaults": {
            "text": "ConcurrentHashMap in Java 8+ achieves thread safety via CAS",
            "textarea": "ConcurrentHashMap in Java 8+ achieves thread safety via CAS",
            "radio": "Yes",
            "select": "Yes",
            "checkbox": "Yes",
            "number": "",
        },
    },
    # Quantity question: every DOM type carries the derived value.
    "years": {
        "default": "4.5 Years",
        "input_type_defaults": {
            "text": "4.5 Years",
            "textarea": "4.5 Years",
            "radio": "4.5",
            "select": "4.5 Years",
            "checkbox": "Yes",
            "number": "4.5",
        },
    },
    # A sparse group still relies on the radio/checkbox fallbacks.
    "sparse": {
        "default": "Open to discussion",
        "input_type_defaults": {"text": "Open to discussion", "checkbox": "Yes"},
    },
}


def _extract_get_answer_for_pattern() -> str:
    """Pull the injected ``getAnswerForPattern`` function out of agent.py.

    The function lives in an f-string, so ``ast`` has already collapsed the
    doubled braces (``{{`` -> ``{``) and the recovered text is valid JS.
    """
    tree = ast.parse(AGENT_PY.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and "const getAnswerForPattern" in node.value
        ):
            match = re.search(
                r"const getAnswerForPattern = \(patternKey, inputType, defaultVal\) => \{.*?\n\s*\};",
                node.value,
                re.S,
            )
            if match:
                return match.group(0)
    raise AssertionError("getAnswerForPattern not found in agent.py")


def _run_js(cases) -> dict:
    """Evaluate the extracted resolver in Node against the supplied cases."""
    fn = _extract_get_answer_for_pattern()
    script = (
        "const KNOWN_PATTERNS_WITH_DEFAULTS = "
        + json.dumps(KNOWN_WITH_DEFAULTS)
        + ";\n"
        + "const resolveDynamic = (x) => x;\n"
        + "const KNOWN_PATTERNS = Object.fromEntries("
        + "Object.entries(KNOWN_PATTERNS_WITH_DEFAULTS).map(([k, v]) => [k, v.default]));\n"
        + fn
        + "\nconst cases = "
        + json.dumps(cases)
        + ";\nconst out = {};\n"
        + "for (const [name, key, type, flat] of cases) { out[name] = getAnswerForPattern(key, type, flat); }\n"
        + "process.stdout.write(JSON.stringify(out));\n"
    )
    proc = subprocess.run(
        ["node", "-e", script], capture_output=True, text=True, timeout=60
    )
    if proc.returncode != 0:
        raise AssertionError(f"node failed: {proc.stderr}")
    return json.loads(proc.stdout)


@pytest.mark.skipif(shutil.which("node") is None, reason="node is required")
class TestJsInputTypeParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = _run_js(
            [
                ["blank_number_number", "blank_number", "number",
                 KNOWN_WITH_DEFAULTS["blank_number"]["default"]],
                ["blank_number_text", "blank_number", "text",
                 KNOWN_WITH_DEFAULTS["blank_number"]["default"]],
                ["blank_number_radio", "blank_number", "radio",
                 KNOWN_WITH_DEFAULTS["blank_number"]["default"]],
                ["years_number", "years", "number", "4.5 Years"],
                ["years_text", "years", "text", "4.5 Years"],
                ["sparse_radio", "sparse", "radio", "Open to discussion"],
                ["sparse_checkbox", "sparse", "checkbox", "Open to discussion"],
            ]
        )

    def test_blank_number_default_stays_blank(self):
        # The essay must NOT leak into a numeric control.
        self.assertEqual(self.results["blank_number_number"], "")

    def test_blank_group_other_types_untouched(self):
        self.assertEqual(
            self.results["blank_number_text"],
            KNOWN_WITH_DEFAULTS["blank_number"]["input_type_defaults"]["text"],
        )
        self.assertEqual(
            self.results["blank_number_radio"], "Yes"
        )

    def test_quantity_defaults_read_verbatim(self):
        self.assertEqual(self.results["years_number"], "4.5")
        self.assertEqual(self.results["years_text"], "4.5 Years")

    def test_sparse_group_fallbacks_intact(self):
        self.assertEqual(self.results["sparse_radio"], "Yes")
        self.assertEqual(self.results["sparse_checkbox"], "Yes")


class TestPythonHonoursBlankDefaults:
    """The Python side of the parity contract for the same controls."""

    def test_python_returns_blank_number_for_essay_question(self, real_patterns_data, real_pattern_matcher):
        blanks = [
            pid
            for pid, p in real_patterns_data["patterns"].items()
            if (p.get("input_type_defaults") or {}).get("number") == ""
        ]
        assert blanks, "corpus should carry blanked number defaults"
        for pid in blanks[:50]:
            p = real_patterns_data["patterns"][pid]
            question = (p.get("patterns") or [""])[0]
            assert real_pattern_matcher._get_answer(pid, "number", question=question) == ""

    def test_every_dom_type_is_present_for_sampled_groups(self, real_patterns_data):
        # The JS resolver decides between "present but empty" and "absent"; if a
        # core key were missing the two languages would diverge on the fallback.
        groups = real_patterns_data["patterns"]
        sample = list(groups.items())[:2000]
        for pid, p in sample:
            itd = p.get("input_type_defaults") or {}
            for t in DOM_TYPES:
                assert t in itd, f"{pid} missing DOM type {t}"

    def test_python_and_corpus_agree_on_dom_types(self, real_patterns_data, real_pattern_matcher):
        # _get_answer applies structural sanitisation: it trims whitespace,
        # collapses "4.0" to "4" for a number, and resolves dynamic markers.
        # The JS resolver calls resolveDynamic too.  Compare modulo those
        # structural normalisations; anything else is a real divergence.
        def norm(value, dom_type):
            if not isinstance(value, str):
                return value
            value = PatternMatcher._resolve_dynamic(value) or ""
            if dom_type == "number":
                try:
                    return repr(float(value))
                except ValueError:
                    return value.strip()
            return " ".join(value.split())

        for pid, p in list(real_patterns_data["patterns"].items())[:500]:
            itd = p.get("input_type_defaults") or {}
            question = (p.get("patterns") or [""])[0]
            for t in DOM_TYPES:
                expected = itd.get(t)
                got = real_pattern_matcher._get_answer(pid, t, question=question)
                assert norm(got, t) == norm(expected, t), (
                    f"{pid}[{t}] diverged: {got!r} != {expected!r}"
                )


@pytest.mark.skipif(shutil.which("node") is None, reason="node is required")
class TestDynamicMarkerParity(unittest.TestCase):
    """The injected resolveDynamic and the Python one must format identically."""

    MARKERS = (
        "__DYNAMIC_LWD_DDMMYYYY__",
        "__DYNAMIC_TODAY_DDMMYYYY__",
        "__DYNAMIC_LWD_ISO__",
        "__DYNAMIC_LWD__",
        "__DYNAMIC_LWD_SHORT__",
        "__DYNAMIC_START_DATE__",
        "__DYNAMIC_START_DATE_US__",
        "__DYNAMIC_TODAY_US__",
        "__DYNAMIC_TODAY__",
        "__DYNAMIC_TODAY_ISO__",
        "__DYNAMIC_TODAY_TEXT__",
    )

    @classmethod
    def setUpClass(cls):
        tree = ast.parse(AGENT_PY.read_text(encoding="utf-8"))
        block = next(
            n.value
            for n in ast.walk(tree)
            if isinstance(n, ast.Constant)
            and isinstance(n.value, str)
            and "const resolveDynamic = (val) => {" in n.value
        )
        match = re.search(
            r"const resolveDynamic = \(val\) => \{.*?\n\s*\};", block, re.S
        )
        assert match, "resolveDynamic not found"
        cases = json.dumps([f"prefix {m} suffix" for m in cls.MARKERS])
        script = (
            "const resolveDynamic = " + match.group(0).split("= ", 1)[1] + "\n"
            "const out = " + cases + ".map(v => resolveDynamic(v));\n"
            "process.stdout.write(JSON.stringify(out));\n"
        )
        proc = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=60)
        assert proc.returncode == 0, proc.stderr
        cls.js_resolved = json.loads(proc.stdout)

    def test_markers_resolve_identically(self):
        for marker, js_value in zip(self.MARKERS, self.js_resolved):
            source = f"prefix {marker} suffix"
            py_value = PatternMatcher._resolve_dynamic(source)
            self.assertEqual(
                js_value, py_value, f"{marker}: JS {js_value!r} != Python {py_value!r}"
            )
