"""
Regression tests for the 2026-12-09 qa_results.csv audit (snapshot 3,836 rows
replayed through ``_fuzzy_match_question`` + ``_match_answer_to_options``, with
the LinkedIn/universal and Naukri chatbot ``fuzzyMatch`` JS literals as the
faithful proxy for the JS-driven platforms).

Genuine bugs fixed here:

* ``race_condition_bug_yesno``: "Have you fixed a multithreading or race
  condition bug at work?" was stolen by the bare ``race`` trigger on
  ``preference_9507`` (category ``self_identification``, default
  ``Decline to self-identify``). The candidate *has* fixed race-condition bugs,
  so a dedicated Yes/No group now answers ``Yes`` and the self-identification
  group carries ``race condition``/``race conditions``/``multithreading``
  negatives. "Have you encountered a race condition in production?" is covered
  too (it previously fell through to the ``scenario_race_condition`` essay).

* ``third_party_api_integration``: "Have you integrated third-party APIs (e.g.,
  payment gateways, booking platforms)?" was answered ``No`` by ``no_vendor``
  ("third party" substring). The candidate integrates payment/booking APIs, so
  ``no_vendor`` now carries ``api``/``apis``/``integrat``/``payment gateway``
  negatives and a dedicated group answers ``Yes``.

* ``remote_full_time_willingness``: "Are you willing to work remotely full-time?"
  was answered ``Full-time`` by ``full_time_only``. Willingness-to-work-remotely
  is a Yes/No question, so ``full_time_only`` now carries ``remote``/``remotely``/
  ``work from home``/``wfh``/``hybrid``/``onsite`` negatives and a dedicated group
  answers ``Yes``.

* ``launched_software_product`` / ``saas_mvp_independently`` /
  ``high_volume_api_platform``: product-ownership Yes/No radios with no pattern
  previously resolved to nothing. Dedicated groups now answer ``Yes``.

* ``guidewire_certification`` / ``sap_certification``: "Do you have any Guidewire
  Certifications?" / "certification on SAP" were answered with the generic
  ``AWS Certified, Java Certified`` list (``azure_certifications_specify`` /
  ``preference_2803`` over-matching). The candidate holds no Guidewire/SAP
  certification, so dedicated groups answer ``No`` and the broad certification
  groups carry technology negatives.

* ``start_within_one_to_two_weeks``: "Would you be able to start the new role
  within the next 1-2 weeks?" is ``No`` (15-day notice > 14 days). The LinkedIn
  JS rewrote the answer to the notice-period week count because the group's
  category was ``notice_period``; the category is now ``availability`` so the
  Yes/No answer survives the JS notice transform.

* ``shift_timing_comfort_yesno``: shift-timing comfort radios ("...Australian
  shift timings...Would you be comfortable?") were answered ``Day Job`` (the
  shift-preference value). A dedicated group answers ``Yes`` and
  ``naukri_shift_preference`` now carries willingness/comfort negatives.

* Python location branch: "Do you currently reside in this role's required
  location?", "Are you comfortable for Gurgaon as your work location?" and
  "Will you be ok with WFO Ahmedabad Location...?" were answered ``Bengaluru``.
  The willingness keywords now include ``comfortable for``/``ok with``/
  ``okay with``/``fine with this location`` and ``is_loc_confirm`` recognises
  ``do you currently reside in``/``do you reside in``/``are you willing to
  reside in`` — all answer ``Yes`` (100% open to relocation).

Neighbours are locked so the fixes cannot steal adjacent questions:
"What is your race?" (self-identification), "How many years of experience do
you have in Java?" (LinkedIn ``4`` / Naukri ``4.5 Years``), "How many years of
experience do you have in SAP?" (``0 Years``) and "...in Guidewire?"
(``4.5 Years``), "What certifications do you have?" (generic list),
"Are you open to working through a vendor?" (``No``), "What is your shift
preference?" (``Day Job``), "Are you looking for only full time roles?"
(``Full-time``) and "Are you willing to relocate to Bangalore?" (``Yes``).
"""

import ast
import asyncio
import json
import re
import shutil
import subprocess
import unittest
from io import StringIO
from contextlib import redirect_stdout
from pathlib import Path

from src.patterns.input_aware_resolver import InputType
from src.patterns.pattern_loader import load_patterns
from src.sentinel.agent import SentinelAgent

ROOT = Path(__file__).resolve().parents[3]

GENERIC_CERT_OPTS = ["AWS Certified", "Java Certified", "None of the above"]
YES_NO_OPTS = ["Yes", "No"]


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


class TestQACSVAuditDec09Python(unittest.TestCase):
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

    # --- race-condition Yes/No (L61/L73) -----------------------------------
    def test_fixed_race_condition_bug_yes(self):
        q = "Have you fixed a multithreading or race condition bug at work?"
        ans, conf = self._ans(q, "linkedin")
        self.assertEqual(ans, "Yes")
        self.assertGreaterEqual(conf, 0.9)
        picked, _ = self._pick(ans, YES_NO_OPTS, q)
        self.assertEqual(picked, "Yes")

    def test_encountered_race_condition_production_yes(self):
        q = "Have you encountered a race condition in production?"
        ans, _ = self._ans(q, "linkedin")
        self.assertEqual(ans, "Yes")

    def test_what_is_your_race_still_declines(self):
        ans, _ = self._ans("What is your race?", "linkedin")
        self.assertEqual(ans, "Decline to self-identify")

    def test_race_condition_essay_not_yes(self):
        ans, _ = self._ans(
            "How would you debug a race condition in a distributed system?",
            "linkedin",
        )
        self.assertNotIn(ans, ("Yes", "No"))
        self.assertTrue(ans)

    # --- third-party APIs (L2252/L2258) ------------------------------------
    def test_third_party_api_integration_yes(self):
        q = (
            "Have you integrated third-party APIs (e.g., payment gateways, "
            "booking platforms) in past projects?"
        )
        ans, conf = self._ans(q, "linkedin")
        self.assertEqual(ans, "Yes")
        self.assertGreaterEqual(conf, 0.9)

    def test_open_to_vendor_still_no(self):
        ans, _ = self._ans("Are you open to working through a vendor?", "naukri")
        self.assertEqual(ans, "No")

    # --- remote full-time willingness (L543/L544) --------------------------
    def test_remote_full_time_willingness_yes(self):
        q = "Are you willing to work remotely full-time?"
        ans, conf = self._ans(q, "linkedin")
        self.assertEqual(ans, "Yes")
        self.assertGreaterEqual(conf, 0.9)
        picked, _ = self._pick(ans, YES_NO_OPTS, q)
        self.assertEqual(picked, "Yes")

    def test_only_full_time_roles_still_full_time(self):
        for q in ("Are you looking for only full time roles?", "Do you want only full time?"):
            ans, _ = self._ans(q, "linkedin")
            self.assertEqual(ans, "Full-time", q)

    # --- product ownership Yes/No ------------------------------------------
    def test_launched_software_product_yes(self):
        q = (
            "Have you previously launched a software product for real customers "
            "or commercial use?"
        )
        ans, _ = self._ans(q, "linkedin")
        self.assertEqual(ans, "Yes")

    def test_saas_mvp_independently_yes(self):
        q = (
            "Have you independently designed and developed a SaaS product or MVP "
            "from scratch through deployment?"
        )
        ans, _ = self._ans(q, "linkedin")
        self.assertEqual(ans, "Yes")

    def test_high_volume_api_platform_yes(self):
        q = (
            "Have you managed high volume api or developer platforms - billions "
            "of calls a month?"
        )
        ans, _ = self._ans(q, "linkedin")
        self.assertEqual(ans, "Yes")

    # --- certifications (L606/L3544/L3768) ---------------------------------
    def test_guidewire_certification_no(self):
        ans, _ = self._ans("Do you have any Guidewire Certifications?", "naukri")
        self.assertEqual(ans, "No")

    def test_sap_certification_no(self):
        q = "certification on SAP"
        ans, _ = self._ans(q, "foundit")
        self.assertEqual(ans, "No")
        # The generic cert list must no longer own this question.
        picked, _ = self._pick(ans, GENERIC_CERT_OPTS, q)
        self.assertNotEqual(picked, "AWS Certified")

    def test_azure_certification_neighbour_unchanged(self):
        ans, _ = self._ans("Do you have any Azure certifications? (if yes, specify)", "linkedin")
        self.assertEqual(ans, "Yes, Azure Fundamentals (AZ-900)")

    def test_generic_certification_list_unchanged(self):
        for q in ("What certifications do you have?", "List your certifications"):
            ans, _ = self._ans(q, "linkedin")
            self.assertIn("certifications", ans.lower(), q)

    def test_sap_years_still_zero(self):
        ans, _ = self._ans("How many years of experience do you have in SAP?", "naukri")
        self.assertEqual(ans, "0 Years")

    def test_guidewire_years_still_total(self):
        ans, _ = self._ans("How many years of experience do you have in Guidewire?", "naukri")
        self.assertEqual(ans, "4.5 Years")

    # --- start within 1-2 weeks (L3722) ------------------------------------
    def test_start_within_two_weeks_no(self):
        for q in (
            "Would you be able to start the new role within the next 1-2 weeks?",
            "Would you be able to start the new role within the next 1\u20132 weeks?",
        ):
            ans, conf = self._ans(q, "linkedin")
            self.assertEqual(ans, "No", q)
            self.assertGreaterEqual(conf, 0.9)

    def test_notice_period_still_15_days(self):
        ans, _ = self._ans("How long is your notice period?", "naukri")
        self.assertEqual(ans, "15")

    # --- shift timing comfort (L478/L480/L481) -----------------------------
    def test_shift_timing_comfort_yes(self):
        q = (
            "This is an on-site role based on the Australian shift timings of "
            "5:00 AM to 1:30 PM (IST). Would you be comfortable working in this shift?"
        )
        ans, _ = self._ans(q, "linkedin")
        self.assertEqual(ans, "Yes")

    def test_shift_preference_still_day_job(self):
        ans, _ = self._ans("What is your shift preference?", "naukri")
        self.assertEqual(ans, "Day Job")

    # --- location willingness / residency (L1123/L1475/L3505) --------------
    def test_currently_reside_in_required_location_yes(self):
        q = "Do you currently reside in this role's required location?"
        ans, _ = self._ans(q, "linkedin")
        self.assertEqual(ans, "Yes")
        picked, _ = self._pick(ans, YES_NO_OPTS, q)
        self.assertEqual(picked, "Yes")

    def test_comfortable_for_gurgaon_yes(self):
        q = "Are you comfortable for Gurgaon as your work location?"
        ans, _ = self._ans(q, "hirist")
        self.assertEqual(ans, "Yes")

    def test_ok_with_wfo_ahmedabad_yes(self):
        q = "Will you be ok with WFO Ahmedabad Location with shift timings 12PM to 9PM?"
        ans, _ = self._ans(q, "linkedin")
        self.assertEqual(ans, "Yes")

    def test_relocate_bangalore_still_yes(self):
        ans, _ = self._ans("Are you willing to relocate to Bangalore?", "linkedin")
        self.assertEqual(ans, "Yes")

    def test_current_location_still_city(self):
        ans, _ = self._ans("What is your current location?", "linkedin")
        self.assertEqual(ans, "Bengaluru")


class TestQACSVAuditDec09Groups(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_patterns(str(ROOT / "config" / "qa_patterns.json"))
        cls.patterns = cls.cfg["patterns"]

    def test_new_groups_exist_with_expected_defaults(self):
        expected = {
            "race_condition_bug_yesno": "Yes",
            "third_party_api_integration": "Yes",
            "remote_full_time_willingness": "Yes",
            "launched_software_product": "Yes",
            "saas_mvp_independently": "Yes",
            "high_volume_api_platform": "Yes",
            "guidewire_certification": "No",
            "sap_certification": "No",
            "start_within_one_to_two_weeks": "No",
            "shift_timing_comfort_yesno": "Yes",
        }
        for gid, default in expected.items():
            self.assertIn(gid, self.patterns, gid)
            group = self.patterns[gid]
            self.assertEqual(group["default"], default, gid)
            self.assertIn("input_type_defaults", group, gid)
            self.assertTrue(group["patterns"], gid)

    def test_start_group_category_is_availability(self):
        # Must NOT be notice_period or the LinkedIn JS rewrites the
        # Yes/No answer to the notice week count ("2").
        self.assertEqual(
            self.patterns["start_within_one_to_two_weeks"]["category"],
            "availability",
        )

    def test_self_identification_race_negatives(self):
        negs = self.patterns["preference_9507"]["negative_patterns"]
        for needle in ("race condition", "multithreading", "concurrency bug"):
            self.assertTrue(
                any(needle in n for n in negs),
                f"preference_9507 must exclude {needle!r}: {negs}",
            )

    def test_no_vendor_negatives_include_api(self):
        negs = self.patterns["no_vendor"]["negative_patterns"]
        for needle in ("api", "integrat", "payment gateway"):
            self.assertTrue(
                any(needle in n for n in negs),
                f"no_vendor must exclude {needle!r}: {negs}",
            )

    def test_full_time_only_negatives_include_remote(self):
        negs = self.patterns["full_time_only"]["negative_patterns"]
        for needle in ("remote", "remotely", "wfh", "hybrid"):
            self.assertTrue(
                any(needle in n for n in negs),
                f"full_time_only must exclude {needle!r}: {negs}",
            )

    def test_certification_groups_exclude_other_techs(self):
        for gid in ("azure_certifications_specify", "preference_2803"):
            negs = self.patterns[gid]["negative_patterns"]
            for needle in ("guidewire", "sap"):
                self.assertTrue(
                    any(needle in n for n in negs),
                    f"{gid} must exclude {needle!r}: {negs}",
                )


class TestQACSVAuditDec09JS(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agent = SentinelAgent()
        cls.scripted_js = _get_method_js_literal(
            "SentinelAgent", "_handle_scripted_fallback"
        ).replace("\x08", "\\b")
        cls.injected_globals_js = _capture_injected_globals(cls.agent)

    def _run_li_fuzzy(self, questions):
        node = shutil.which("node")
        if not node:
            self.skipTest("node runtime not installed")
        li_preamble = _extract_regex_js_block(
            self.scripted_js, "const KNOWN_PATTERNS =", "const fuzzyMatch ="
        )
        li_fuzzy = _extract_js_block(self.scripted_js, r"const\s+fuzzyMatch\s*=")
        test_script = rf"""
const vm = require('vm');
const window = {{
  location: {{ hostname: 'www.linkedin.com', href: 'https://www.linkedin.com/jobs/view/1/' }},
  __SENTINEL_DEBUG__: false
}};
const ctx = vm.createContext({{
  window, document: {{}}, console, Set, Map, RegExp, Math, Array, Object, String, Number, Boolean, JSON,
}});
vm.runInContext({json.dumps(self.injected_globals_js)}, ctx);
vm.runInContext({json.dumps(li_preamble + "\n" + li_fuzzy)}, ctx);
ctx.__QS__ = {json.dumps(questions)};
const res = vm.runInContext(
  `(function(){{ const o = {{}}; for (const k in __QS__) o[k] = fuzzyMatch(__QS__[k]); return o; }})()`,
  ctx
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
        return json.loads(proc.stdout.strip())

    def test_linkedin_js_yes_no_fixes(self):
        res = self._run_li_fuzzy({
            "race": "Have you fixed a multithreading or race condition bug at work?",
            "thirdParty": (
                "Have you integrated third-party APIs (e.g., payment gateways, "
                "booking platforms) in past projects?"
            ),
            "remote": "Are you willing to work remotely full-time?",
            "launched": (
                "Have you previously launched a software product for real "
                "customers or commercial use?"
            ),
            "saas": (
                "Have you independently designed and developed a SaaS product or "
                "MVP from scratch through deployment?"
            ),
            "highVolume": (
                "Have you managed high volume api or developer platforms - "
                "billions of calls a month?"
            ),
        })
        self.assertEqual(res["race"], "Yes", res)
        self.assertEqual(res["thirdParty"], "Yes", res)
        self.assertEqual(res["remote"], "Yes", res)
        self.assertEqual(res["launched"], "Yes", res)
        self.assertEqual(res["saas"], "Yes", res)
        self.assertEqual(res["highVolume"], "Yes", res)

    def test_linkedin_js_guards(self):
        res = self._run_li_fuzzy({
            "startWeeks": "Would you be able to start the new role within the next 1-2 weeks?",
            "raceSelfId": "What is your race?",
            "javaYears": "How many years of experience do you have in Java?",
        })
        self.assertEqual(res["startWeeks"], "No", res)
        self.assertEqual(res["raceSelfId"], "Decline to self-identify", res)
        self.assertEqual(res["javaYears"], "4", res)

    def test_linkedin_js_new_unfixed_rows(self):
        res = self._run_li_fuzzy({
            "csvImport": "Have you built an Excel/CSV import for 200,000+ rows?",
            "multiTenant": "Have you built a multi-tenant app where one user can never see another user's data?",
            "enterpriseApi": "Have you independently integrated enterprise applications and APIs and taken solutions through devel",
            "mentored": "Who have you mentored recently and on what? Give an example of feedback you gave that changed outcomes.",
            "ownedFeature": "In one sentence, mention one complex product feature you owned from development to production.",
            "reasonNew": "Can you briefly explain your reason for looking for a new opportunity?",
            "emailNotice": "Shortlisted candidates will be contacted via email only. keep an eye on your inbox & spam/junk.",
            "prodApps": "How many applications have you personally taken to production yourself (deployment, hosting, backups) and supported with real users?",
            "arch": "Have you designed and lead full- stack enterprise application architecture?",
        })
        self.assertEqual(res["csvImport"], "Yes", res)
        self.assertEqual(res["multiTenant"], "Yes", res)
        self.assertEqual(res["enterpriseApi"], "Yes", res)
        self.assertIn("mentored", res["mentored"].lower(), res)
        self.assertIn("Everbridge", res["ownedFeature"], res)
        self.assertIn("opportun", res["reasonNew"].lower(), res)
        self.assertEqual(res["emailNotice"], "siddhant3646@gmail.com", res)
        self.assertIn("4", res["prodApps"], res)
        self.assertIn("Yes", res["arch"], res)


class TestQACSVAuditDec09Unfixed22(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agent = SentinelAgent()
        cls.cfg = load_patterns(str(ROOT / "config" / "qa_patterns.json"))
        cls.patterns = cls.cfg["patterns"]

    def _ans(self, q, platform, opts=None, it=InputType.TEXT):
        opts = opts or []
        self.agent._current_platform = platform
        buf = StringIO()
        with redirect_stdout(buf):
            ans, conf = self.agent._fuzzy_match_question(q)
            resolved = self.agent._match_answer_to_options(str(ans) if ans else "", opts, q, it) if ans else ("", 0.0)
        return (ans or ""), resolved[0]

    def test_csv_import_yes_radio(self):
        ans, resolved = self._ans("Have you built an Excel/CSV import for 200,000+ rows?", "linkedin", ["Yes", "No"], InputType.RADIO)
        self.assertEqual(resolved or ans, "Yes")

    def test_multi_tenant_yes_radio(self):
        ans, resolved = self._ans("Have you built a multi-tenant app where one user can never see another user's data?", "linkedin", ["Yes", "No"], InputType.RADIO)
        self.assertEqual(resolved or ans, "Yes")

    def test_product_from_scratch_essay(self):
        ans, _ = self._ans("Have you built a product for customers use from scratch (pref-AI product/agent/module) Name the product and explain your contribution.", "hirist", [], InputType.TEXTAREA)
        self.assertIn("Everbridge", ans)
        self.assertIn("incident", ans.lower())

    def test_enterprise_api_yes_radio(self):
        ans, resolved = self._ans("Have you independently integrated enterprise applications and APIs and taken solutions through devel", "linkedin", ["Yes", "No"], InputType.RADIO)
        self.assertEqual(resolved or ans, "Yes")

    def test_mentored_recently_essay(self):
        ans, _ = self._ans("Who have you mentored recently and on what? Give an example of feedback you gave that changed outcomes.", "linkedin", [], InputType.TEXTAREA)
        self.assertIn("mentored", ans.lower())
        self.assertNotIn("4+ years in backend", ans.lower())

    def test_webmethods_rca_not_generic(self):
        ans, _ = self._ans("Describe a production issue you handled in webMethods and how you performed root cause analysis (RCA) and resolution.", "hirist", [], InputType.TEXTAREA)
        self.assertTrue(ans)
        self.assertIn("webmethods", ans.lower())
        self.assertTrue(
            "no hands-on" in ans.lower() or "no direct" in ans.lower() or "don't have" in ans.lower() or "do not have" in ans.lower(),
            ans,
        )

    def test_exit_month_year_na(self):
        ans, _ = self._ans("If the answer for the above question is yes, please mention the month and year of exit. Else mark as NA", "naukri", [], InputType.TEXT)
        self.assertEqual(ans.strip().upper(), "NA")

    def test_designed_led_full_stack_arch_yes(self):
        ans, _ = self._ans("Have you designed and lead full- stack enterprise application architecture?", "linkedin", [], InputType.TEXT)
        self.assertTrue(ans.lower().startswith("yes"))

    def test_complex_feature_one_sentence(self):
        ans, _ = self._ans("In one sentence, mention one complex product feature you owned from development to production.", "linkedin", [], InputType.TEXT)
        self.assertIn("Everbridge", ans)

    def test_shortlisted_email_notice(self):
        ans, _ = self._ans("Shortlisted candidates will be contacted via email only. keep an eye on your inbox & spam/junk.", "linkedin", [], InputType.TEXT)
        self.assertEqual(ans, "siddhant3646@gmail.com")

    def test_reason_new_opportunity_essay(self):
        ans, _ = self._ans("Can you briefly explain your reason for looking for a new opportunity?", "hirist", [], InputType.TEXTAREA)
        self.assertIn("growth", ans.lower())

    def test_websocket_socketio_experience(self):
        ans, _ = self._ans("How much exp for web sockets or Socket.io ?", "hirist", [], InputType.TEXTAREA)
        self.assertTrue(ans.startswith("4.5") or "4.5 years" in ans.lower(), ans)

    def test_careers_page_submitted_yes(self):
        ans, resolved = self._ans("Have you submitted the application form on our careers page? [link] Only candidates who complete it will be reviewed", "hirist", ["Yes", "No"], InputType.RADIO)
        self.assertEqual(resolved or ans, "Yes")

    def test_apps_taken_to_production_count(self):
        ans, _ = self._ans("How many applications have you personally taken to production yourself (deployment, hosting, backups) and supported with real users?", "linkedin", [], InputType.TEXT)
        self.assertIn("4", ans)

    def test_gw_cc_exp(self):
        ans, _ = self._ans("Exp in GW CC", "naukri", [], InputType.TEXT)
        self.assertIn("4.5", ans)

    def test_linux_bare(self):
        ans, _ = self._ans("Linux", "naukri", [], InputType.TEXT)
        self.assertIn("4.5", ans)

    def test_ex_cognizant_still_no(self):
        ans, resolved = self._ans("Are you an Ex-Cognizant?", "naukri", ["Yes", "No"], InputType.RADIO)
        self.assertEqual(resolved or ans, "No")

    def test_linux_years_question_not_regressed(self):
        ans, _ = self._ans("How many years of experience do you have in Linux?", "naukri", [], InputType.TEXT)
        self.assertIn("4.5", ans)

    def test_guidewire_claimcenter_years_not_regressed(self):
        ans, _ = self._ans("How many years of experience do you have in Guidewire ClaimCenter?", "naukri", [], InputType.TEXT)
        self.assertIn("4.5", ans)

    def test_reason_job_change_not_stolen(self):
        ans, _ = self._ans("Please mention the reason for looking for a job change", "hirist", [], InputType.TEXTAREA)
        self.assertTrue("growth" in ans.lower() or "challeng" in ans.lower(), ans)


if __name__ == "__main__":
    unittest.main()
