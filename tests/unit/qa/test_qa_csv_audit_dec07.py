"""
Regression tests for the 2026-12-07 qa_results.csv audit (snapshot 13:00 IST,
3,013 rows Dec 04-07 replayed through ``_fuzzy_match_question`` +
``_match_answer_to_options``).

Genuine bugs fixed here:

* Naukri chatbot JS matched date-of-birth with a bare substring,
  ``qLower.includes('dob')``, which fires on "A**dob**e".  Rows #2292
  (Adobe Experience Manager text answered ``17/12/2000``) and #2937/#2938/
  #2940 (Adobe AEM/RTCDP/Experience Platform radios answered ``>15 years``
  because the first number of the DOB became the experience value) were all
  stolen by that substring.  The JS now requires a word-boundary ``\\bdob\\b``
  in every literal (Naukri chatbot x2, LinkedIn date-picker x2).

* Row #2864 asks for the last working day "as YYYYMMDD" but only DDMMYYYY
  format hints were recognised, so LinkedIn filled just the day number
  (``22``).  Python PHASE 0.1/PHASE 1 and the LinkedIn JS fuzzyMatch
  Pass 5/Pass 6 LWD branches now return a real YYYYMMDD date.

* Row #2995 ("How many years of experience do you have leading or managing
  software development teams while remaining hands-on with coding?") was
  answered ``1`` on LinkedIn.  The candidate has 0 years of formal people
  management; the team-management guard/pattern triggers did not cover the
  "leading or managing" phrasing.  Triggers were added to the existing
  ``team_management_experience_years`` group and the Python/Naukri guards
  were broadened (essay "describe..." questions are excluded).

* Row #2755 ("Do you have AZ-204 Certification by Microsoft?") was answered
  ``Yes`` (Naukri JS) / the generic certification list (Python).  AZ-204 is
  an unheld specific certification, like the F5-CA case locked in
  ``test_qa_aug25_fixes``; a dedicated ``az204_certification`` group now
  answers ``No``.

Neighbours are locked so these fixes cannot steal adjacent questions
(plain LWD dates, DDMMYYYY formats, real DOB questions, Java years,
"describe your experience leading a team" essays, F5 certification).
"""

import ast
import asyncio
import json
import re
import shutil
import subprocess
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from src.patterns.input_aware_resolver import InputType
from src.patterns.pattern_loader import load_patterns
from src.sentinel.agent import SentinelAgent

ROOT = Path(__file__).resolve().parents[3]

ADOBE_OPTS = [
    "No experience",
    "<2 years",
    "2-5 years",
    "5-8 years",
    "8-11 years",
    "11-14 years",
    "14-15 years",
    ">15 years",
]

YYYYMMDD_Q = (
    'If you are serving notice period, pls share your last working day as '
    'YYYYMMDD, for example 20260315; If not serving notice, pls input "0"'
)
DDMMYYYY_Q = (
    "Please confirm your Last Working Day (LWD) if you are currently "
    "serving notice period. (Please enter as DDMMYYYY e.g., if LWD is "
    "19th Oct 2026, enter as 19102026). If not serving notice, please enter NA"
)
LEADING_MANAGING_Q = (
    "How many years of experience do you have leading or managing "
    "software development teams while remaining hands-on with coding?"
)


def _expected_lwd(fmt):
    return (datetime.now() + timedelta(days=15)).strftime(fmt)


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


class TestQACSVAuditDec07Python(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_patterns(str(ROOT / "config" / "qa_patterns.json"))
        cls.agent = SentinelAgent()

    def _ans(self, question, platform="linkedin"):
        self.agent._current_platform = platform
        return self.agent._fuzzy_match_question(question)

    def _pick(self, answer, options, question, input_type=InputType.RADIO):
        return self.agent._match_answer_to_options(
            answer or "", options, question, input_type
        )

    # --- Adobe / dob substring (#2292, #2937, #2938, #2940) -----------------
    def test_adobe_experience_manager_years(self):
        ans, _ = self._ans(
            "How many years of experience do you have in Adobe Experience Manager?",
            "naukri",
        )
        self.assertEqual(ans, "4.5 Years")
        self.assertNotEqual(ans, "17/12/2000")

    def test_adobe_radios_pick_2_to_5_years(self):
        for q in (
            "How many years of experience do you have as Adobe AEM Developer ?",
            "How many years of experience do you have in Adobe RTCDP ?",
            "How many years of experience do you have in Adobe Experience Platform ?",
        ):
            ans, _ = self._ans(q, "naukri")
            picked, _ = self._pick(ans, ADOBE_OPTS, q)
            self.assertEqual(picked, "2-5 years", q)
            self.assertNotEqual(picked, ">15 years", q)

    def test_aep_neighbour_still_2_to_5(self):
        q = "How many years of experience do you have in AEP ?"
        ans, _ = self._ans(q, "naukri")
        picked, _ = self._pick(ans, ADOBE_OPTS, q)
        self.assertEqual(picked, "2-5 years")

    def test_real_dob_question_unchanged(self):
        ans, _ = self._ans("What is your date of birth?", "naukri")
        self.assertEqual(ans, "17/12/2000")

    # --- YYYYMMDD LWD format (#2864) ---------------------------------------
    def test_yyyymmdd_lwd_returns_yyyymmdd(self):
        ans, conf = self._ans(YYYYMMDD_Q, "linkedin")
        self.assertEqual(ans, _expected_lwd("%Y%m%d"))
        self.assertGreaterEqual(conf, 0.9)
        self.assertRegex(ans, r"^\d{8}$")

    def test_ddmmyyyy_lwd_still_day_first(self):
        ans, _ = self._ans(DDMMYYYY_Q, "linkedin")
        self.assertEqual(ans, _expected_lwd("%d%m%Y"))

    def test_plain_lwd_still_text_date(self):
        ans, _ = self._ans("What is your last working day?", "linkedin")
        self.assertEqual(ans, _expected_lwd("%d %b %Y"))

    # --- Leading/managing years (#2995) -------------------------------------
    def test_leading_or_managing_years_zero_linkedin(self):
        ans, conf = self._ans(LEADING_MANAGING_Q, "linkedin")
        self.assertEqual(ans, "0")
        self.assertGreaterEqual(conf, 0.9)

    def test_leading_or_managing_years_zero_naukri(self):
        ans, _ = self._ans(LEADING_MANAGING_Q, "naukri")
        self.assertEqual(ans, "0 Years")

    def test_team_management_years_still_zero(self):
        ans, _ = self._ans(
            "How many years of experience do you have in team management?",
            "linkedin",
        )
        self.assertEqual(ans, "0")

    def test_describe_leading_team_essay_not_zero(self):
        ans, _ = self._ans("Describe your experience leading a team", "linkedin")
        self.assertNotIn(ans, ("0", "0 Years"))
        self.assertTrue(ans)

    def test_java_years_not_stolen(self):
        ans_li, _ = self._ans(
            "How many years of experience do you have in Java?", "linkedin"
        )
        self.assertEqual(ans_li, "4")
        ans_nk, _ = self._ans(
            "How many years of experience do you have in Java?", "naukri"
        )
        self.assertEqual(ans_nk, "4.5 Years")

    # --- state-of-health vs state-of-residence (#2107) ----------------------
    def test_state_of_health_not_state(self):
        q = (
            "Have you passed through or are you passing through any physical "
            "ailment or state of health which required you to be on leave during "
            "last 12 months or which may require you to be on leave, including "
            "maternity leave, during the last 12 months?"
        )
        ans, _ = self._ans(q, "linkedin")
        self.assertEqual(ans, "No")
        # The CSV logs are truncated mid-sentence; the cut text must still be No.
        truncated = q[:160]
        ans, _ = self._ans(truncated, "linkedin")
        self.assertEqual(ans, "No")

    def test_state_of_residence_still_karnataka(self):
        for q in ("What state do you live in?", "What is your state of residence?"):
            ans, _ = self._ans(q, "linkedin")
            self.assertEqual(ans, "Karnataka", q)

    def test_where_currently_based_is_city(self):
        ans, _ = self._ans("Where are you currently based?", "linkedin")
        self.assertEqual(ans, "Bengaluru")

    def test_based_in_city_confirmation_still_yes(self):
        ans, _ = self._ans("Are you currently based in Chennai?", "linkedin")
        self.assertEqual(ans, "Yes")

    # --- notice-period numeric ask vs Yes/No group (#773) -------------------
    def test_notice_period_0_to_30_days_is_numeric(self):
        ans, _ = self._ans("What is Your Notice Period 0 to 30 days ?", "linkedin")
        self.assertEqual(ans, "15")

    def test_notice_period_30_days_yesno_still_no(self):
        ans, _ = self._ans("Is your notice period 30 days?", "linkedin")
        self.assertEqual(ans, "No")
        ans, _ = self._ans("Is your notice period more than 30 days?", "linkedin")
        self.assertEqual(ans, "No")

    # --- role years vs designation (#1666) ----------------------------------
    def test_role_applying_for_years_is_numeric(self):
        q = (
            "How many years of experience do you have in the role you're "
            "applying for (e.g., Development, Project Management, QA, etc.)?"
        )
        ans, _ = self._ans(q, "linkedin")
        self.assertEqual(ans, "4")

    def test_which_role_applying_for_still_designation(self):
        ans, _ = self._ans("Which role are you applying for?", "linkedin")
        self.assertEqual(ans, "Software Engineer 2 (SDE-2)")

    # --- product company typo (#1800) ---------------------------------------
    def test_product_based_company_typo_yes(self):
        ans, _ = self._ans(
            "Are you working in a producst based company or a startup?", "naukri"
        )
        self.assertEqual(ans, "Yes")

    def test_current_company_neighbour_still_everbridge(self):
        ans, _ = self._ans("What is your current company?", "linkedin")
        self.assertEqual(ans, "Everbridge")

    # --- opt-in / acknowledgement (#1752, #1753) ----------------------------
    def test_optin_hiredscore_acknowledgement_yes(self):
        # Real CSV text: it mentions "You may opt out ... at any time" later,
        # which must not stop the opt-in acknowledgement from answering Yes.
        q = (
            "PTC uses HiredScore, a Workday AI-assisted recruiting tool, to help "
            "its Talent Acquisition team assess applications more consistently "
            "and efficiently. If you opt-in, HiredScore will help identify the "
            "relevant skills, experience and qualifications in your application "
            "and compare them against the job description and role requirements. "
            "This may help PTC review your application more quickly and "
            "consistently. Your choice is voluntary. If you do not opt in, this "
            "will not negatively affect your application, which will continue to "
            "be reviewed through PTC\u2019s standard recruitment process. You may "
            "opt out or withdraw your consent at any time. For more information "
            "about how PTC uses AI in recruitment, please see our FAQ."
        )
        ans, _ = self._ans(q, "linkedin")
        self.assertEqual(ans, "Yes")

    def test_optin_retention_acknowledgement_yes(self):
        q = (
            "PTC may want to consider your application for other roles, you may "
            "opt-in to have your candidate information retained for future or "
            "alternative opportunities, PTC may keep the information you provide "
            "as part of your application and may use HiredScore to compare that "
            "information against other open PTC roles. This may benefit you by "
            "allowing PTC to consider you for alternative roles. Your choice is "
            "voluntary, and you may opt out or withdraw your consent at any "
            "time. If you do not opt in, this will not negatively affect your "
            "current application."
        )
        ans, _ = self._ans(q, "linkedin")
        self.assertEqual(ans, "Yes")

    def test_optout_question_not_answered_yes(self):
        for q in (
            "Would you like to opt out of the candidate pool?",
            "Do you wish to opt out of receiving emails?",
        ):
            ans, _ = self._ans(q, "linkedin")
            self.assertNotEqual(ans, "Yes", q)

    # --- prefill validator: weak fuzzy mapping must not overwrite ------------
    def test_prefill_country_guard_rejects_weak_fuzzy(self):
        verdict, expected, reason = self.agent._validate_prefilled_answer(
            "In which country/region are you currently based?*",
            "India",
            "select",
            ["Select an option", "Afghanistan", "China", "Chile"],
            "linkedin",
        )
        self.assertEqual(verdict, "unjudgeable", reason)
        self.assertEqual(expected, "India")

    def test_prefill_country_guard_accepts_exact(self):
        verdict, expected, _ = self.agent._validate_prefilled_answer(
            "In which country/region are you currently based?*",
            "India",
            "select",
            ["Andorra (+376)", "India", "China"],
            "linkedin",
        )
        self.assertEqual(verdict, "correct")
        self.assertEqual(expected, "India")

    # --- AZ-204 certification (#2755) ---------------------------------------
    def test_az204_certification_no(self):
        q = "Do you have AZ-204 Certification by Microsoft?"
        ans, conf = self._ans(q, "naukri")
        self.assertEqual(ans, "No")
        self.assertGreaterEqual(conf, 0.9)
        picked, _ = self._pick(ans, ["Yes", "No"], q)
        self.assertEqual(picked, "No")

    def test_f5_certification_neighbour_still_no(self):
        q = "Do you currently hold an active F5 BIG-IP Administrator (F5-CA) 201 Certification?"
        ans, _ = self._ans(q, "naukri")
        self.assertEqual(ans, "No")

    # --- config-level locks --------------------------------------------------
    def test_az204_group_config(self):
        grp = self.cfg["patterns"]["az204_certification"]
        self.assertEqual(grp["default"], "No")
        self.assertEqual(grp["input_type_defaults"]["radio"], "No")
        pats = [p.lower() for p in grp["patterns"]]
        self.assertIn("az-204 certification", pats)
        self.assertIn("do you have az-204 certification", pats)

    def test_team_management_group_has_leading_managing_triggers(self):
        pats = [
            p.lower()
            for p in self.cfg["patterns"]["team_management_experience_years"][
                "patterns"
            ]
        ]
        self.assertIn(
            "how many years of experience do you have leading or managing "
            "software development teams",
            pats,
        )
        self.assertIn("leading or managing software development teams", pats)
        self.assertIn("leading or managing teams", pats)


class TestQACSVAuditDec07JS(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agent = SentinelAgent()
        cls.chatbot_js = _get_method_js_literal(
            "SentinelAgent", "_handle_chatbot_loop"
        ).replace("\x08", "\\b")
        cls.scripted_js = _get_method_js_literal(
            "SentinelAgent", "_handle_scripted_fallback"
        ).replace("\x08", "\\b")
        cls.injected_globals_js = _capture_injected_globals(cls.agent)

    def test_no_bare_dob_substring_in_agent_source(self):
        source = (ROOT / "src" / "sentinel" / "agent.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("includes('dob')", source)
        self.assertNotIn('includes("dob")', source)

    def test_naukri_chatbot_dob_condition_word_boundary(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node runtime not installed")

        # Extract every "...date of birth...dob...birth date..." condition
        # expression from the runtime chatbot JS and evaluate it verbatim.
        conditions = []
        start = 0
        needle = "qLower.includes('date of birth')"
        tail = "qLower.includes('birth date')"
        while True:
            i = self.chatbot_js.find(needle, start)
            if i == -1:
                break
            j = self.chatbot_js.find(tail, i)
            self.assertNotEqual(j, -1, "unterminated DOB condition in chatbot JS")
            j += len(tail)
            conditions.append(self.chatbot_js[i:j])
            start = j
        self.assertGreaterEqual(len(conditions), 2, conditions)

        probes = {
            "adobe": "how many years of experience do you have in adobe experience manager?",
            "adobe_aem": "how many years of experience do you have as adobe aem developer ?",
            "dob": "what is your dob?",
            "date_of_birth": "what is your date of birth?",
            "birth_date": "please share your birth date",
        }
        # Build one evaluation per (condition, probe) pair explicitly.
        lines = ["const results = [];"]
        for i, cond in enumerate(conditions):
            for k, text in probes.items():
                lines.append(
                    f"results.push({{cond: {i}, probe: {json.dumps(k)}, "
                    f"value: ((qLower) => ({cond}))({json.dumps(text)})}});"
                )
        script = "\n".join(lines) + "\nconsole.log(JSON.stringify(results));\n"
        proc = subprocess.run(
            [node], input=script, capture_output=True, text=True
        )
        self.assertEqual(
            proc.returncode, 0, f"node DOB probe failed:\n{proc.stdout}\n{proc.stderr}"
        )
        rows = json.loads(proc.stdout.strip())
        self.assertTrue(rows)
        for row in rows:
            if row["probe"] in ("adobe", "adobe_aem"):
                self.assertFalse(row["value"], f"Adobe must not match DOB: {row}")
            else:
                self.assertTrue(row["value"], f"real DOB phrasing must match: {row}")

    def test_linkedin_js_fuzzy_match_yyyymmdd_and_leading_managing(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node runtime not installed")

        li_preamble = _extract_regex_js_block(
            self.scripted_js, "const KNOWN_PATTERNS =", "const fuzzyMatch ="
        )
        li_fuzzy = _extract_js_block(
            self.scripted_js, r"const\s+fuzzyMatch\s*="
        )

        test_script = rf"""
const vm = require('vm');
function makeSandbox() {{
    const window = {{
        location: {{ hostname: 'www.linkedin.com', href: 'https://www.linkedin.com/jobs/view/1/' }},
        __SENTINEL_DEBUG__: false
    }};
    const ctx = vm.createContext({{
        window, document: {{}}, console, Set, Map, RegExp, Math, Array, Object, String, Number, Boolean, JSON,
    }});
    vm.runInContext({json.dumps(self.injected_globals_js)}, ctx);
    return ctx;
}}
const liCtx = makeSandbox();
vm.runInContext({json.dumps(li_preamble + "\n" + li_fuzzy)}, liCtx);
const QS = {json.dumps({
            "yyyymmdd": YYYYMMDD_Q,
            "ddmmyyyy": DDMMYYYY_Q,
            "leadingManaging": LEADING_MANAGING_Q,
            "javaYears": "How many years of experience do you have in Java?",
            "dob": "What is your date of birth?",
            "az204": "Do you have AZ-204 Certification by Microsoft?",
        })};
liCtx.__QS__ = QS;
const res = vm.runInContext(
    `({{
        yyyymmdd: fuzzyMatch(__QS__.yyyymmdd),
        ddmmyyyy: fuzzyMatch(__QS__.ddmmyyyy),
        leadingManaging: fuzzyMatch(__QS__.leadingManaging),
        javaYears: fuzzyMatch(__QS__.javaYears),
        dob: fuzzyMatch(__QS__.dob),
        az204: fuzzyMatch(__QS__.az204)
    }})`,
    liCtx
);
console.log(JSON.stringify(res));
"""
        proc = subprocess.run(
            [node], input=test_script, capture_output=True, text=True
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"Node fuzzyMatch probe failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
        )
        res = json.loads(proc.stdout.strip())
        # YYYYMMDD: 8 digits, year first.
        self.assertIsNotNone(res["yyyymmdd"], res)
        self.assertRegex(res["yyyymmdd"], r"^\d{8}$")
        self.assertEqual(res["yyyymmdd"], _expected_lwd("%Y%m%d"))
        # DDMMYYYY neighbour: 8 digits, day first (differs from YYYYMMDD here).
        self.assertEqual(res["ddmmyyyy"], _expected_lwd("%d%m%Y"))
        self.assertNotEqual(res["yyyymmdd"], res["ddmmyyyy"])
        # Leading/managing years -> 0 via injected pattern triggers.
        self.assertEqual(res["leadingManaging"], "0")
        # Java years neighbour untouched (LinkedIn bare truncated number).
        self.assertEqual(res["javaYears"], "4")
        # (Real DOB resolution in the LinkedIn JS lives in the date-picker
        # handler, not fuzzyMatch; the Python DOB neighbour is asserted in
        # TestQACSVAuditDec07Python.test_real_dob_question_unchanged.)
        # AZ-204 through injected patterns -> No.
        self.assertEqual(res["az204"], "No")


if __name__ == "__main__":
    unittest.main()
