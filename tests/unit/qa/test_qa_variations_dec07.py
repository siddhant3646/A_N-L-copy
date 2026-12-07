"""
Regression tests for the 2026-12-07 deep-audit variation coverage.

Evidence base: ``qa_results.csv`` Dec 04-07 (3,035+ rows, 967 distinct
questions). 108 rows were logged ``missing_pattern``/blank across 46 distinct
phrasings, clustered as:

* LinkedIn bullet affirmation statements ("• Proficiency in SQL ...",
  "• Experience with ...") on Yes/No radios. ``fuzzyMatch`` returned a
  numeric years/rating answer ("4"/"9") that the radio picker cannot map
  onto Yes/No options, and ``isLikelyYesNoQuestion`` did not recognise
  statement-form questions at all.
* Threshold statements ("6 years + experience in JAVA Full Stack") whose
  ``N years +`` ordering escaped the ``shouldDefaultToNo`` experience gate
  ("6+ years" was covered, "6 years +" was not).
* "Are you an Ex-Cognizant?" logged Yes: no ex-employee rule matched the
  ``Ex-<Company>`` form in the LinkedIn JS (Python already answered No).
* Descriptive questions with no pattern/intercept: frontend/backend work
  split (logged via ``safe_fallback`` = Yes), backend-experience
  description (answered bare "4"), role category (JS answered "Backend",
  not matching the "Software Engineering & Development" option), and the
  AI-tools workflow essay (answered bare "Yes").

Fixes locked here: statement-form recognition in the LinkedIn JS helpers,
the ``N years +`` gate regex, generic ex-employee rules (LinkedIn JS +
Naukri JS intercepts), Pass-5/pre-check intercepts for role category,
frontend/backend split, backend description and AI-tools usage, Python
intercepts for the same descriptive questions, and new ``qa_patterns.json``
groups (statement confirmations, threshold-No, AI workflow, work split,
backend description, role category, full-stack both-ends, onsite/schedule
confirmation, consent variants, ex-employee, education-level variants).

Neighbours locked so the fixes cannot steal adjacent questions: rating
asks ("Rate your proficiency in Java (1-5)") stay numeric, plain
"how many years" questions keep returning truncated LinkedIn years.
"""

import ast
import asyncio
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from src.patterns.pattern_loader import load_patterns
from src.patterns.pattern_matcher import PatternMatcher
from src.sentinel.agent import SentinelAgent

ROOT = Path(__file__).resolve().parents[3]

AI_USAGE_Q = (
    "How do you currently use AI tools such as GitHub Copilot, Cursor, "
    "Claude, or similar tools in your development workflow?"
)
AI_ESSAY_PREFIX = "Yes, I use AI coding assistants such as GitHub Copilot and Cursor daily"
SPLIT_Q = (
    "In your most recent role, how was your work generally divided "
    "between frontend and backend development?"
)
SPLIT_PREFIX = "Mostly backend (Java Spring Boot microservices) with React frontend"
BACKEND_DESC_Q = "Which option best describes your backend experience?"
BACKEND_DESC_PREFIX = "I have 4.5 years of backend experience building Java Spring Boot microservices"
ROLE_CATEGORY_Q = "Which role category most closely matches your current or recent position?"


def _get_method_js_literal(class_name, method_name):
    """Longest runtime string constant of a SentinelAgent method (injected JS)."""
    source = (ROOT / "src" / "sentinel" / "agent.py").read_text(encoding="utf-8")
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
    raise AssertionError(f"Could not locate {class_name}.{method_name} JS literal")


def _extract_js_block(code, start_regex):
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
    raise AssertionError(f"Unmatched JS block for {start_regex}")


def _extract_regex_js_block(code, start_anchor, end_anchor):
    s = code.find(start_anchor)
    if s == -1:
        raise AssertionError(f"Missing JS anchor: {start_anchor}")
    e = code.find(end_anchor, s)
    if e == -1:
        raise AssertionError(f"Missing JS end anchor: {end_anchor}")
    return code[s:e]


def _capture_injected_globals(agent):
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
    assert captured, "_inject_patterns_once did not evaluate pattern tables"
    return captured[-1]


class TestQaVariationsDec07(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_patterns(str(ROOT / "config" / "qa_patterns.json"))
        cls.matcher = PatternMatcher(cls.cfg)
        cls.agent = SentinelAgent()
        cls.agent._current_platform = "linkedin"
        cls.scripted_js = _get_method_js_literal("SentinelAgent", "_handle_scripted_fallback").replace("\x08", "\\b")
        cls.chatbot_src = _get_method_js_literal("SentinelAgent", "_handle_chatbot_loop")
        cls.injected_globals_js = _capture_injected_globals(cls.agent)

    # ---- PatternMatcher tier (Hirist/Indeed/Python fallback path) ----
    def test_pattern_matcher_new_groups(self):
        cases = [
            ("• Proficiency in SQL and relational databases", "radio", "Yes"),
            ("• Proficiency in Oracle, PostgreSQL, SQL Server", "radio", "Yes"),
            ("• Proficiency in Java, Spring Framework, and Hibernate.", "radio", "Yes"),
            ("• Experience with distributed, event-driven, and high-performance systems.", "radio", "Yes"),
            ("• Experience with distributed, event-driven, and high-performance systems.", "text", "4.5 Years"),
            ("• 6 years + experience in JAVA Full Stack", "radio", "No"),
            (AI_USAGE_Q, "radio", "Yes"),
            (BACKEND_DESC_Q, "select", "Backend services with Java Spring Boot microservices, REST APIs, Kafka, PostgreSQL, MongoDB (4.5 years)"),
            (ROLE_CATEGORY_Q, "select", "Software Engineering & Development"),
            ("Have you worked on features where you were involved in both the frontend and backend implementation?", "radio", "Yes"),
            ("This role requires working onsite at our Baner, Pune office three days per week. Are you able to meet this requirement?", "radio", "Yes"),
            ("We are currently 6 days working in a week with alternate Sat also off, are you okay working 6 days from office?", "radio", "Yes"),
            ("I consent to the processing of my personal data for recruitment purposes", "radio", "Yes"),
            ("Send me job alerts, newsletters and recruitment updates", "checkbox", "Yes"),
            ("Email me about similar job opportunities", "radio", "Yes"),
            ("Are you an Ex-Cognizant?", "radio", "No"),
            ("Have you completed the following level of education: MBA?", "radio", "No"),
            ("Have you completed the following level of education: Associate's Degree?", "radio", "Yes"),
            ("Do you have a Master's degree?", "radio", "No"),
        ]
        for question, itype, expected in cases:
            ans, score = self.matcher.fuzzy_match(question, input_type=itype)
            self.assertEqual(
                ans, expected,
                f"PatternMatcher({itype}) failed for {question!r}: got {ans!r} (score={score})",
            )

        for question, itype, prefix in [
            (AI_USAGE_Q, "textarea", AI_ESSAY_PREFIX),
            (SPLIT_Q, "text", SPLIT_PREFIX),
            (SPLIT_Q, "select", SPLIT_PREFIX),
            (BACKEND_DESC_Q, "text", BACKEND_DESC_PREFIX),
        ]:
            ans, score = self.matcher.fuzzy_match(question, input_type=itype)
            self.assertTrue(
                (ans or "").startswith(prefix),
                f"PatternMatcher({itype}) failed for {question!r}: got {ans!r} (score={score})",
            )

    def test_pattern_matcher_rating_neighbours_not_stolen(self):
        for question in [
            "Rate your proficiency in Java (1-5)",
            "Rate your proficiency in SQL (1-10)",
        ]:
            ans, _score = self.matcher.fuzzy_match(question, input_type="radio")
            self.assertNotEqual(
                ans, "Yes",
                f"Rating question stolen by statement pattern: {question!r} -> {ans!r}",
            )

    # ---- Python agent intercepts ----
    def test_python_agent_intercepts(self):
        cases = [
            (AI_USAGE_Q, AI_ESSAY_PREFIX, True),
            (SPLIT_Q, SPLIT_PREFIX, True),
            (BACKEND_DESC_Q, BACKEND_DESC_PREFIX, True),
            (ROLE_CATEGORY_Q, "Software Engineering & Development", False),
            ("Are you an Ex-Cognizant?", "No", False),
            ("• Proficiency in SQL and relational databases", "Yes", False),
        ]
        for question, expected, is_prefix in cases:
            ans, _conf = self.agent._fuzzy_match_question(question)
            if is_prefix:
                self.assertTrue(
                    (ans or "").startswith(expected),
                    f"Python agent failed for {question!r}: got {ans!r}",
                )
            else:
                self.assertEqual(
                    ans, expected,
                    f"Python agent failed for {question!r}: got {ans!r}",
                )

    def test_python_agent_years_neighbours_intact(self):
        for question in [
            "How many years of backend experience do you have?",
            "How many years of experience do you have in Java Spring Boot?",
        ]:
            ans, _conf = self.agent._fuzzy_match_question(question)
            self.assertEqual(
                ans, "4",
                f"Years neighbour broken for {question!r}: got {ans!r} (LinkedIn truncated)",
            )

    # ---- LinkedIn JS (generic form literal) ----
    def test_linkedin_js_fuzzymatch_and_helpers(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node runtime not installed")

        li_preamble = _extract_regex_js_block(self.scripted_js, "const KNOWN_PATTERNS =", "const fuzzyMatch =")
        li_fuzzy = _extract_js_block(self.scripted_js, r"const\s+fuzzyMatch\s*=")
        li_is_yn = _extract_js_block(self.scripted_js, r"const\s+isLikelyYesNoQuestion\s*=")
        li_default_no = _extract_js_block(self.scripted_js, r"const\s+shouldDefaultToNo\s*=")

        driver = (
            "\n;window.__RESULTS__ = (function () {\n"
            "  function fm(q) { try { return fuzzyMatch(q); } catch (e) { return 'ERR:' + e; } }\n"
            "  return {\n"
            f"    profSql: fm({json.dumps('• Proficiency in SQL and relational databases')}),\n"
            f"    profJava: fm({json.dumps('• Proficiency in Java, Spring Framework, and Hibernate.')}),\n"
            f"    roleCat: fm({json.dumps(ROLE_CATEGORY_Q)}),\n"
            f"    split: fm({json.dumps(SPLIT_Q)}),\n"
            f"    aiUsage: fm({json.dumps(AI_USAGE_Q)}),\n"
            f"    backendDesc: fm({json.dumps(BACKEND_DESC_Q)}),\n"
            f"    exCognizant: fm({json.dumps('Are you an Ex-Cognizant?')}),\n"
            f"    yearsJava: fm({json.dumps('How many years of experience do you have in Java Spring Boot?')}),\n"
            f"    ratingJava: fm({json.dumps('Rate your proficiency in Java (1-5)')}),\n"
            f"    isynBullet: isLikelyYesNoQuestion({json.dumps('• Proficiency in SQL and relational databases')}),\n"
            f"    isynExpWith: isLikelyYesNoQuestion({json.dumps('• Experience with distributed systems.')}),\n"
            f"    isynRating: isLikelyYesNoQuestion({json.dumps('Rate your proficiency in Java (1-5)')}),\n"
            f"    isynYears: isLikelyYesNoQuestion({json.dumps('How many years of experience do you have in Java?')}),\n"
            f"    defNo6plus: shouldDefaultToNo({json.dumps('• 6 years + experience in JAVA Full Stack')}),\n"
            f"    defNo4plus: shouldDefaultToNo({json.dumps('• 4 years + experience in JAVA Full Stack')}),\n"
            f"    defNoRange: shouldDefaultToNo({json.dumps('• 3-6 years of JAVA Backend Development experience')}),\n"
            f"    defNoEx: shouldDefaultToNo({json.dumps('Are you an Ex-Cognizant?')}),\n"
            f"    defNoFormer: shouldDefaultToNo({json.dumps('Are you a former employee of TCS?')}),\n"
            f"    defNoTech: shouldDefaultToNo({json.dumps('Have you worked with Spring Boot?')})\n"
            "  };\n"
            "})();\n"
        )
        full_src = li_preamble + "\n" + li_fuzzy + "\n" + li_is_yn + "\n" + li_default_no + driver

        test_script = (
            "const vm = require('vm');\n"
            "function makeSandbox() {\n"
            "  const window = { location: { hostname: 'www.linkedin.com', href: 'https://www.linkedin.com/jobs/view/1/' }, __SENTINEL_DEBUG__: false };\n"
            "  const ctx = vm.createContext({ window: window, document: {}, console: console, Set: Set, Map: Map, RegExp: RegExp, Math: Math, Array: Array, Object: Object, String: String, Number: Number, Boolean: Boolean, JSON: JSON });\n"
            "  vm.runInContext(" + json.dumps(self.injected_globals_js) + ", ctx);\n"
            "  return ctx;\n"
            "}\n"
            "const liCtx = makeSandbox();\n"
            "vm.runInContext(" + json.dumps(full_src) + ", liCtx);\n"
            "console.log(JSON.stringify(liCtx.window.__RESULTS__));\n"
        )
        proc = subprocess.run([node], input=test_script, capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, f"Node LinkedIn JS test failed:\n{proc.stderr[-2000:]}")
        r = json.loads(proc.stdout.strip())

        self.assertEqual(r["profSql"], "Yes", r)
        self.assertEqual(r["profJava"], "Yes", r)
        self.assertEqual(r["roleCat"], "Software Engineering & Development", r)
        self.assertTrue((r["split"] or "").startswith(SPLIT_PREFIX), r)
        self.assertTrue((r["aiUsage"] or "").startswith(AI_ESSAY_PREFIX), r)
        self.assertTrue((r["backendDesc"] or "").startswith(BACKEND_DESC_PREFIX), r)
        self.assertEqual(r["exCognizant"], "No", r)
        self.assertEqual(r["yearsJava"], "4", r)
        self.assertNotEqual(r["ratingJava"], "Yes", r)

        self.assertTrue(r["isynBullet"], r)
        self.assertTrue(r["isynExpWith"], r)
        self.assertFalse(r["isynRating"], r)
        self.assertFalse(r["isynYears"], r)

        self.assertTrue(r["defNo6plus"], r)
        self.assertFalse(r["defNo4plus"], r)
        self.assertFalse(r["defNoRange"], r)
        self.assertTrue(r["defNoEx"], r)
        self.assertTrue(r["defNoFormer"], r)
        self.assertFalse(r["defNoTech"], r)

    # ---- Naukri chatbot JS (type-aware literal) ----
    def test_naukri_js_fuzzymatch_intercepts(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node runtime not installed")

        nk_resolve_dyn = _extract_js_block(self.chatbot_src, r"const\s+resolveDynamic\s*=")
        nk_get_answer = _extract_js_block(self.chatbot_src, r"const\s+getAnswerForPattern\s*=")
        nk_fuzzy = _extract_js_block(self.chatbot_src, r"const\s+fuzzyMatch\s*=")

        test_script = (
            "const vm = require('vm');\n"
            "function makeSandbox() {\n"
            "  const window = { location: { hostname: 'www.naukri.com', href: 'https://www.naukri.com/' }, __SENTINEL_DEBUG__: false };\n"
            "  const ctx = vm.createContext({ window: window, document: {}, console: console, Set: Set, Map: Map, RegExp: RegExp, Math: Math, Array: Array, Object: Object, String: String, Number: Number, Boolean: Boolean, JSON: JSON });\n"
            "  vm.runInContext(" + json.dumps(self.injected_globals_js) + ", ctx);\n"
            "  return ctx;\n"
            "}\n"
            "const nkCtx = makeSandbox();\n"
            "vm.runInContext(\n"
            "  'const KNOWN_PATTERNS = window.__SENTINEL_PATTERNS__ || {};\\n'\n"
            "  + 'const KNOWN_PATTERNS_WITH_DEFAULTS = window.__SENTINEL_PATTERNS_WITH_DEFAULTS__ || {};\\n'\n"
            "  + 'const detectInputType = (chatLayer) => typeof chatLayer === \"string\" ? chatLayer : \"radio\";\\n'\n"
            "  + " + json.dumps(nk_resolve_dyn + "\n" + nk_get_answer + "\n" + nk_fuzzy) + ", nkCtx);\n"
            "const nkRes = vm.runInContext(`({\n"
            f"  profRadio: fuzzyMatch({json.dumps('• Proficiency in SQL and relational databases')}, 'radio'),\n"
            f"  profText: fuzzyMatch({json.dumps('• Proficiency in SQL and relational databases')}, 'text'),\n"
            f"  sixPlusRadio: fuzzyMatch({json.dumps('• 6 years + experience in JAVA Full Stack')}, 'radio'),\n"
            f"  fourPlusRadio: fuzzyMatch({json.dumps('• 4 years + experience in JAVA Full Stack')}, 'radio'),\n"
            f"  exCognizant: fuzzyMatch({json.dumps('Are you an Ex-Cognizant?')}, 'radio'),\n"
            f"  roleCat: fuzzyMatch({json.dumps(ROLE_CATEGORY_Q)}, 'radio'),\n"
            f"  split: fuzzyMatch({json.dumps(SPLIT_Q)}, 'text'),\n"
            f"  aiRadio: fuzzyMatch({json.dumps(AI_USAGE_Q)}, 'radio'),\n"
            f"  aiText: fuzzyMatch({json.dumps(AI_USAGE_Q)}, 'text'),\n"
            f"  backendDesc: fuzzyMatch({json.dumps(BACKEND_DESC_Q)}, 'text')\n"
            "})`, nkCtx);\n"
            "console.log(JSON.stringify(nkRes));\n"
        )
        proc = subprocess.run([node], input=test_script, capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, f"Node Naukri JS test failed:\n{proc.stderr[-2000:]}")
        r = json.loads(proc.stdout.strip())

        self.assertEqual(r["profRadio"], "Yes", r)
        self.assertEqual(r["profText"], "4.5 Years", r)
        self.assertEqual(r["sixPlusRadio"], "No", r)
        self.assertEqual(r["fourPlusRadio"], "Yes", r)
        self.assertEqual(r["exCognizant"], "No", r)
        self.assertEqual(r["roleCat"], "Software Engineering & Development", r)
        self.assertTrue((r["split"] or "").startswith(SPLIT_PREFIX), r)
        self.assertEqual(r["aiRadio"], "Yes", r)
        self.assertTrue((r["aiText"] or "").startswith(AI_ESSAY_PREFIX), r)
        # Naukri pattern tier may return the short select-style descriptive
        # string; either descriptive backend answer is correct here.
        self.assertTrue(
            (r["backendDesc"] or "").startswith(BACKEND_DESC_PREFIX)
            or (r["backendDesc"] or "").startswith("Backend services with Java Spring Boot microservices"),
            r,
        )


if __name__ == "__main__":
    unittest.main()
