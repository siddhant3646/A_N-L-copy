"""
Regression tests for the 2026-12-03 qa_results.csv audit.

#4  "Please select the city you are currently residing or willing to relocate
    to" was logged as "Mumbai (All Areas); Bengaluru".  The Naukri chatbot JS
    reads ``input_type_defaults`` verbatim, and this generic city pattern stored
    ``"checkbox": "Yes"``.  A ``Yes`` answer reaches the "answer is Yes -> tick
    every valid option" fallback, so every offered city was ticked.  The
    singular-city control is a single-city answer, so the checkbox value is now
    the base city ("Bengaluru"); the plural preference pattern keeps its
    multi-city list.

#6  "Do you have experience in Angular/React?" was logged as "Angular; React".
    That is intended under the corpus tech-skill policy: every technology
    answers the total experience (see ``SKILL_EXPERIENCE_YEARS``), and the
    Yes/No pattern answers Yes.  The test locks that policy so a future audit
    does not "fix" it into a contradiction.
"""

import ast
import json
import shutil
import subprocess
import unittest
from pathlib import Path

from src.patterns.pattern_loader import load_patterns
from src.sentinel.agent import SentinelAgent

ROOT = Path(__file__).resolve().parents[3]


def _extract_js_fn(code: str, start_pat: str, indent_spaces: int) -> str:
    """Extract a JS block matching start_pat until a closing brace at indent_spaces."""
    lines = code.splitlines()
    for i, line in enumerate(lines):
        if start_pat in line:
            for j in range(i + 1, len(lines)):
                s = lines[j]
                if len(s) - len(s.lstrip(" ")) == indent_spaces and s.lstrip().startswith("}"):
                    return "\n".join(lines[i : j + 1])
    raise AssertionError(f"Missing JS block: {start_pat}")


class TestQACSVAuditDec03(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_patterns(str(ROOT / "config" / "qa_patterns.json"))
        cls.agent = SentinelAgent()

    def test_generic_city_checkbox_is_single_city(self):
        grp = self.cfg["patterns"]["relocate_city_selection_generic"]
        self.assertEqual(grp["default"], "Bengaluru")
        self.assertEqual(grp["input_type_defaults"]["checkbox"], "Bengaluru")

        # The plural "which locations" question legitimately ticks every city
        # the candidate is willing to relocate to.
        plural = self.cfg["patterns"]["which_locations_willing_to_relocate"]
        self.assertIn("Bengaluru", plural["input_type_defaults"]["checkbox"])
        self.assertIn("Hyderabad", plural["input_type_defaults"]["checkbox"])

    def test_singular_city_agent_answer_is_base_city(self):
        ans, score = self.agent._fuzzy_match_question(
            "Please select the city you are currently residing or willing to relocate to"
        )
        self.assertEqual(ans, "Bengaluru")
        self.assertGreaterEqual(score, 0.95)

        ans_plural, _ = self.agent._fuzzy_match_question(
            "Which of these locations are you willing to relocate to?"
        )
        self.assertIn("Bengaluru", ans_plural)
        self.assertIn("Hyderabad", ans_plural)

    def test_combined_angular_react_stays_yes_by_policy(self):
        # Angular and React both resolve to the total experience in
        # SKILL_EXPERIENCE_YEARS, so the tech-skill question answers Yes and the
        # checkbox handler ticks the offered technologies.
        grp = self.cfg["patterns"]["do_you_have_experience_angular"]
        self.assertEqual(grp["default"], "Yes")
        self.assertEqual(grp["input_type_defaults"]["checkbox"], "Yes")

        ans, _ = self.agent._fuzzy_match_question("Do you have experience in Angular/React?")
        self.assertEqual(ans, "Yes")

    def test_naukri_js_checkbox_defaults(self):
        """The injected JS must surface the same checkbox values as the JSON."""
        raw = self.agent._get_patterns_for_js()
        with_defaults = raw["with_defaults"]
        self.assertEqual(
            with_defaults["city you are currently residing or willing to relocate to"][
                "input_type_defaults"
            ]["checkbox"],
            "Bengaluru",
        )
        self.assertEqual(
            with_defaults["do you have experience in angular"]["input_type_defaults"][
                "checkbox"
            ],
            "Yes",
        )

    def test_naukri_js_fuzzy_match_with_checkbox_dom(self):
        if not shutil.which("node"):
            self.skipTest("Node.js binary not installed")

        src = (ROOT / "src" / "sentinel" / "agent.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        nk_js = ""
        for node in ast.walk(tree):
            txt = None
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                txt = node.value
            elif isinstance(node, ast.JoinedStr):
                txt = "".join(v.value if isinstance(v, ast.Constant) else "null" for v in node.values)
            if txt and "const KNOWN_PATTERNS =" in txt and "const detectInputType =" in txt and len(txt) > len(nk_js):
                nk_js = txt

        nk_parts = "\n".join(
            [
                "const KNOWN_PATTERNS = window.__SENTINEL_PATTERNS__ || {};",
                "const KNOWN_PATTERNS_WITH_DEFAULTS = window.__SENTINEL_PATTERNS_WITH_DEFAULTS__ || {};",
                "const SYNONYMS = window.__SENTINEL_SYNONYMS__ || {};",
                "const STOP_WORDS_SET = new Set(window.__SENTINEL_STOPWORDS__ || []);",
                "const EXACT_MATCH_KEYS = new Set(window.__SENTINEL_EXACT_MATCH_KEYS__ || []);",
                _extract_js_fn(nk_js, "const resolveDynamic =", 16),
                _extract_js_fn(nk_js, "const detectInputType = (", 16),
                _extract_js_fn(nk_js, "const getAnswerForPattern =", 16),
                _extract_js_fn(nk_js, "const fuzzyMatch = (", 16),
            ]
        )

        raw = self.agent._get_patterns_for_js()
        payload = json.dumps(
            {
                "nkParts": nk_parts,
                "pats_js": raw["answers"],
                "pats_with_defaults": raw["with_defaults"],
                "questions": [
                    "Please select the city you are currently residing or willing to relocate to",
                    "Which of these locations are you willing to relocate to?",
                    "Do you have experience in Angular/React?",
                ],
            }
        )

        node_script = r"""
const fs = require('fs');
const vm = require('vm');
const p = JSON.parse(fs.readFileSync(0, 'utf-8'));
const makeWindow = () => ({
    __SENTINEL_PATTERNS__: JSON.parse(JSON.stringify(p.pats_js)),
    __SENTINEL_PATTERNS_WITH_DEFAULTS__: JSON.parse(JSON.stringify(p.pats_with_defaults)),
    __SENTINEL_DEBUG__: false,
    location: { hostname: 'www.naukri.com' }
});
// A DOM stand-in that makes detectInputType() report "checkbox" while every
// other query (select, radio, option buttons) stays empty.
const checkboxDom = {
    querySelector: () => null,
    querySelectorAll: (sel) => (sel && sel.indexOf('checkbox') !== -1 ? [{}] : []),
};
const ctx = vm.createContext({
    window: makeWindow(),
    console, Set, Array, RegExp, Math, Object, String, Number, Date, parseFloat, parseInt, isNaN,
});
vm.runInContext(p.nkParts + '\nthis.__exports = { fuzzyMatch };', ctx);
const fuzzyMatch = ctx.__exports.fuzzyMatch;
console.log(JSON.stringify(p.questions.map((q) => fuzzyMatch(q, checkboxDom))));
"""
        proc = subprocess.run(
            ["node", "-e", node_script], input=payload, capture_output=True, text=True, check=True
        )
        answers = json.loads(proc.stdout)
        self.assertEqual(answers[0], "Bengaluru")
        self.assertIn("Hyderabad", answers[1])
        self.assertEqual(answers[2], "Yes")

    def test_pure_lwd_collapses_composite(self):
        """A pure "Last Working Day" field must receive the date only.

        Regression from the 2026-12-03 qa_patterns.json rewrite: the new
        ``notice_period_and_lwd`` group shares a fingerprint with the pure-LWD
        prompts, so "Last Working Day if serving Notice Period" inherited the
        composite "15 Days, LWD: ..." answer.  ``_resolve_question_intent`` now
        collapses a composite to the bare date for LWD-first questions, while
        the combined "Notice period and LWD" question keeps the composite.
        """
        from datetime import datetime, timedelta

        lwd_date = (datetime.now() + timedelta(days=15)).strftime("%d %b %Y")

        ans, conf = self.agent._fuzzy_match_question(
            "Last Working Day if serving Notice Period"
        )
        self.assertEqual(ans, lwd_date)
        self.assertNotIn("LWD:", ans)
        self.assertGreaterEqual(conf, 0.95)

        ans_comb, conf_comb = self.agent._fuzzy_match_question("Notice period and LWD")
        self.assertEqual(ans_comb, f"15 Days, LWD: {lwd_date}")
        self.assertGreaterEqual(conf_comb, 0.95)

    def test_pure_lwd_iso_and_numeric_derivation_intact(self):
        """The LWD collapse must not break typed date/number controls."""
        from datetime import datetime, timedelta

        lwd = datetime.now() + timedelta(days=15)
        matcher = self.agent._pattern_matcher

        iso_ans, _ = matcher.fuzzy_match("lwd date", input_type="date")
        self.assertEqual(iso_ans, lwd.strftime("%Y-%m-%d"))

        num_ans, _ = matcher.fuzzy_match("your lwd", input_type="number")
        self.assertEqual(num_ans, lwd.strftime("%d%m%Y"))


if __name__ == "__main__":
    unittest.main()