"""
Regression tests for the Dec 1 qa_results.csv deep audit across JSON patterns,
PatternMatcher, InputAwareResolver, QuestionClassifier, SentinelAgent, and
embedded LinkedIn / Naukri JavaScript.
"""

import ast
import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path

from scripts.repair_qa_patterns import trigger_map
from src.patterns.input_aware_resolver import InputAwareResolver, InputType, Option
from src.patterns.pattern_loader import load_patterns, validate_patterns
from src.patterns.pattern_matcher import PatternMatcher
from src.sentinel.agent import (
    GENERIC_SKILL_LABELS,
    SKILL_EXPERIENCE_YEARS,
    ZERO_EXPERIENCE_OVERRIDES,
    SentinelAgent,
)
from src.sentinel.question_classifier import QuestionCategory, QuestionClassifier
from src.sentinel.question_fingerprint import STOP_WORDS, SYNONYM_MAP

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


class TestQACSVAuditDec01(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_patterns(str(ROOT / "config" / "qa_patterns.json"))
        cls.matcher = PatternMatcher(cls.cfg)
        cls.resolver = InputAwareResolver()
        cls.classifier = QuestionClassifier()

        cls.agent = SentinelAgent.__new__(SentinelAgent)
        cls.agent._pattern_matcher = cls.matcher
        cls.agent._fingerprint_matcher = None
        cls.agent._question_classifier = cls.classifier
        cls.agent._learned_patterns = {}
        cls.agent._pattern_learner = None
        cls.agent._self_healing = None
        cls.agent._current_platform = "linkedin"
        cls.agent._qa_patterns = cls.cfg

    def test_json_schema_and_trigger_conflicts_clean(self):
        self.assertEqual(validate_patterns(self.cfg), [])
        pats = self.cfg["patterns"]
        tmap = trigger_map(pats)
        conflicts = {
            trig: [(gid, pats[gid].get("default")) for gid in gids]
            for trig, gids in tmap.items()
            if len({str(pats[gid].get("default", "")) for gid in gids}) > 1
        }
        self.assertEqual(conflicts, {}, f"Conflicting duplicate triggers found: {list(conflicts.items())[:10]}")

    def test_age_18_plus_and_candidate_age_and_additional_months(self):
        for itype in ("radio", "select", "checkbox"):
            ans, _ = self.matcher.fuzzy_match("Are you at least 18 years of age or older?", input_type=itype)
            self.assertEqual(ans, "Yes")
        self.agent._current_platform = "linkedin"
        ans_ag, _ = self.agent._fuzzy_match_question("Are you at least 18 years of age or older?")
        self.assertEqual(ans_ag, "Yes")

        age_ans, _ = self.matcher.fuzzy_match("What is your Age?", input_type="radio")
        self.assertEqual(age_ans, "25")
        resolved_age = self.resolver.resolve(
            age_ans,
            InputType.RADIO,
            [Option("1", "18 to 24 Years"), Option("2", "25 to 32 Years"), Option("3", "33 to 40 Years")],
            question="What is your Age?",
        )
        self.assertEqual(resolved_age.matched_option.label, "25 to 32 Years")

        self.assertEqual(
            self.matcher.fuzzy_match("Please select your total additional months of experience:", input_type="select")[0],
            "6 months",
        )
        self.assertEqual(
            self.matcher.fuzzy_match("Please select your total additional months of experience:", input_type="number")[0],
            "6",
        )
        self.assertEqual(
            self.agent._fuzzy_match_question("Please select your total additional months of experience:")[0],
            "6",
        )

    def test_linkedin_microsoft_ex_employee_prompts_return_na(self):
        prompts = [
            "Please provide your LinkedIn or Microsoft full email address, if applicable.",
            "If you have previously worked at LinkedIn or Microsoft, please provide your last date of employment, if applicable.",
        ]
        for q in prompts:
            pm_ans, _ = self.matcher.fuzzy_match(q, input_type="text")
            ag_ans, _ = self.agent._fuzzy_match_question(q)
            self.assertEqual(pm_ans, "N/A", f"Matcher failed for: {q}")
            self.assertEqual(ag_ans, "N/A", f"Agent failed for: {q}")
            self.assertNotIn("linkedin.com/in/", pm_ans)
            self.assertNotIn("linkedin.com/in/", ag_ans)

    def test_rating_and_cloud_provider_dropdowns_not_hijacked(self):
        cases = [
            (
                "Core Programming Languages - Rate your professional/internship proficiency in our core languages (Python/Java/Go) especially python",
                ["Beginner", "Intermediate", "Advanced", "Expert"],
                "Advanced",
            ),
            (
                "Full-Stack Ownership - Rate your experience delivering both backend services and frontend apps",
                ["Beginner", "Intermediate", "Advanced", "Expert"],
                "Advanced",
            ),
            (
                "DevOps & Containerization - Rate your production experience with Docker and CI/CD pipelines",
                ["Beginner", "Intermediate", "Advanced", "Expert"],
                "Advanced",
            ),
            (
                "Cloud Infrastructure - Rate your experience with a major cloud provider (AWS/GCP/Azure)",
                ["None", "Basic", "Advanced (Production architecture & scaling)"],
                "Advanced (Production architecture & scaling)",
            ),
            (
                "API Design & Architecture - Rate your experience with REST or gRPC APIs",
                ["I only consume existing APIs", "Design and build scalable production APIs"],
                "Design and build scalable production APIs",
            ),
            (
                "Cloud Infrastructure - Rate your proficiency with a major cloud provider",
                ["None", "AWS", "GCP", "Azure"],
                "AWS",
            ),
        ]
        for q, opts, expected_opt in cases:
            pm_ans, _ = self.matcher.fuzzy_match(q, input_type="select")
            self.assertNotIn(pm_ans.lower(), ("no", "none", "beginner", "4", "4.5 years"))
            res = self.resolver.resolve(
                pm_ans,
                InputType.SELECT,
                [Option(o, o, i) for i, o in enumerate(opts)],
                question=q,
            )
            self.assertIsNotNone(res.matched_option, f"No option matched for: {q} (ans={pm_ans!r})")
            self.assertEqual(res.matched_option.label, expected_opt)

        self.agent._current_platform = "linkedin"
        for q, _, _ in cases[:-1]:
            ag_ans, _ = self.agent._fuzzy_match_question(q)
            self.assertEqual(ag_ans, "9", f"Agent returned unexpected rating for: {q}")
        self.assertEqual(self.agent._fuzzy_match_question(cases[-1][0])[0], "AWS")

    def test_total_compensation_variable_and_foreign_currency_gbp(self):
        q_total = "What is your expected yearly gross total compensation for this position (base plus any variable pay)?"
        self.assertEqual(self.matcher.fuzzy_match(q_total, input_type="text")[0], "3000000")
        self.assertEqual(self.agent._fuzzy_match_question(q_total)[0], "3000000")

        q_gbp = "What is your expected annual compensation for relocation to Belfast, United Kingdom (in GBP)?"
        self.assertEqual(self.matcher.fuzzy_match(q_gbp, input_type="text")[0], "75000")
        self.assertEqual(self.agent._fuzzy_match_question(q_gbp)[0], "75000")

    def test_java_v8_experience_and_decimal_commas_in_resolver(self):
        q = "Please specify your level of hands-on experience with Java (Version 8 or higher)"
        ans_pm, _ = self.matcher.fuzzy_match(q, input_type="radio")
        self.assertEqual(ans_pm, "4.5 Years")

        self.agent._current_platform = "naukri"
        self.assertEqual(self.agent._fuzzy_match_question(q)[0], "4.5 Years")
        self.agent._current_platform = "linkedin"
        self.assertEqual(self.agent._fuzzy_match_question(q)[0], "4")

        opts = [
            Option("1", "0-1 years", 0),
            Option("2", "1-3,5 years", 1),
            Option("3", "3,5-5 years", 2),
            Option("4", "More than 5 years", 3),
        ]
        res = self.resolver.resolve("4.5 Years", InputType.RADIO, opts, question=q)
        self.assertIsNotNone(res.matched_option)
        self.assertEqual(res.matched_option.label, "3,5-5 years")

    def test_thank_you_skip_and_whitespace(self):
        self.assertEqual(self.matcher.fuzzy_match("Thank you for your responses.", input_type="text")[0], "")
        self.assertEqual(self.agent._fuzzy_match_question("Thank you for your responses.")[0], "")
        self.assertEqual(self.matcher.fuzzy_match("   ", input_type="text"), (None, 0.0))
        self.assertEqual(self.agent._fuzzy_match_question("   "), (None, 0.0))
        self.assertTrue(self.classifier.should_skip_question("Thank you for your responses."))

    def test_llm_rag_splunk_work_visa_exp_gates_and_preferred_city_order(self):
        for q_tech in (
            "Have you worked with Large Language Models (LLMs) and RAG pipelines in a hands-on capacity?",
            "Have you worked with Splunk or similar observability platforms?",
        ):
            pm_ans, _ = self.matcher.fuzzy_match(q_tech, input_type="radio")
            ag_ans, _ = self.agent._fuzzy_match_question(q_tech)
            self.assertEqual(pm_ans, "Yes")
            self.assertEqual(ag_ans, "Yes")
            cls_ans, _ = self.classifier.get_answer(q_tech)
            self.assertEqual(cls_ans, "Yes", f"Classifier failed for: {q_tech}")
            res = self.resolver.resolve(
                "Yes",
                InputType.RADIO,
                [Option("Yes", "Yes", 0), Option("No", "No", 1)],
                question=q_tech,
            )
            self.assertEqual(res.matched_option.label, "Yes")

        pref_res = self.resolver.resolve(
            "Bangalore, Delhi NCR, Hyderabad, Mumbai, Pune, Gurgaon, Chennai, Kolkata, Ahmedabad, Noida",
            InputType.RADIO,
            [Option("Chennai", "Chennai", 0), Option("Bangalore", "Bangalore", 1), Option("Hyderabad", "Hyderabad", 2)],
            question="What is your preferred location?",
        )
        self.assertEqual(pref_res.matched_option.label, "Bangalore")

        self.assertEqual(self.matcher.fuzzy_match("Do you possess a work visa ?", input_type="radio")[0], "No")
        self.assertEqual(
            self.matcher.fuzzy_match("Do you have a minimum of 10 years of software development experience?", input_type="radio")[0],
            "No",
        )
        self.assertEqual(
            self.agent._fuzzy_match_question("Do you have a minimum of 10 years of software development experience?")[0],
            "No",
        )

    def test_embedded_js_linkedin_and_naukri_parity(self):
        if not shutil.which("node"):
            self.skipTest("Node.js binary not installed")

        src = (ROOT / "src" / "sentinel" / "agent.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        li_js = ""
        nk_js = ""
        for node in ast.walk(tree):
            txt = None
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                txt = node.value
            elif isinstance(node, ast.JoinedStr):
                txt = "".join(v.value if isinstance(v, ast.Constant) else "null" for v in node.values)
            if txt:
                if "const findBestMatch = (" in txt and len(txt) > len(li_js):
                    li_js = txt
                if "const KNOWN_PATTERNS =" in txt and "const detectInputType =" in txt and len(txt) > len(nk_js):
                    nk_js = txt

        li_pre_start = li_js.find("const KNOWN_PATTERNS")
        kp_end = li_js.find("\n", li_pre_start) + 1
        fbd_idx = li_js.find("const clickCustomRadio =")
        self.assertNotEqual(li_pre_start, -1)
        self.assertNotEqual(fbd_idx, -1)
        li_parts = "\n".join([
            "const KNOWN_PATTERNS = window.__SENTINEL_PATTERNS__ || {};",
            li_js[kp_end:fbd_idx],
            _extract_js_fn(li_js, "const shouldDefaultToNo = (", 16),
            _extract_js_fn(li_js, "const isLikelyYesNoQuestion = (", 16),
        ])

        nk_parts = "\n".join([
            "const KNOWN_PATTERNS = window.__SENTINEL_PATTERNS__ || {};",
            "const KNOWN_PATTERNS_WITH_DEFAULTS = window.__SENTINEL_PATTERNS_WITH_DEFAULTS__ || {};",
            "const SYNONYMS = window.__SENTINEL_SYNONYMS__ || {};",
            "const STOP_WORDS_SET = new Set(window.__SENTINEL_STOPWORDS__ || []);",
            "const EXACT_MATCH_KEYS = new Set(window.__SENTINEL_EXACT_MATCH_KEYS__ || []);",
            _extract_js_fn(nk_js, "const resolveDynamic =", 16),
            _extract_js_fn(nk_js, "const detectInputType = (", 16),
            _extract_js_fn(nk_js, "const getAnswerForPattern =", 16),
            _extract_js_fn(nk_js, "const fuzzyMatch = (", 16),
        ])

        nk_sr_start = nk_js.find("const answerLower = answer.toLowerCase();")
        nk_sr_block = _extract_js_fn(nk_js, "const scoreRadio = (", 20)
        nk_sr_end = nk_js.find(nk_sr_block) + len(nk_sr_block)
        sr_code = nk_js[nk_sr_start:nk_sr_end]

        raw_js_bundle = self.agent._get_patterns_for_js()
        exact_keys = [
            p
            for g in raw_js_bundle.get("compact_groups", [])
            if g.get("e")
            for p in g.get("p", [])
        ]

        node_script = r"""
const fs = require('fs');
const vm = require('vm');
const p = JSON.parse(fs.readFileSync(0, 'utf-8'));

const makeWindow = (host) => ({
    __SENTINEL_PATTERNS__: JSON.parse(JSON.stringify(p.pats_js)),
    __SENTINEL_PATTERNS_WITH_DEFAULTS__: JSON.parse(JSON.stringify(p.pats_with_defaults)),
    __SENTINEL_EXACT_MATCH_KEYS__: [...p.exact_keys],
    __SENTINEL_SYNONYMS__: p.synonyms,
    __SENTINEL_STOPWORDS__: p.stopwords,
    __SENTINEL_SKILL_YEARS__: p.skill_years,
    __SENTINEL_ZERO_SKILL_OVERRIDES__: p.zero_skills,
    __SENTINEL_GENERIC_SKILLS__: p.generic_skills,
    __SENTINEL_PROFILE__: {
        name: 'Siddhant Singh', email: 'siddhant3646@gmail.com', phone: '7905828880',
        city: 'Bengaluru', location: 'Bengaluru, Karnataka, India',
        current_ctc: 23, expected_ctc: 30, notice_period: 15,
        experience_years: 4.5, linkedin_url: 'https://www.linkedin.com/in/siddhant-singh/',
        github_url: 'https://github.com/siddhant3646', portfolio_url: 'https://siddhant3646.github.io/Portfolio/'
    },
    __SENTINEL_DEBUG__: false,
    location: { hostname: host }
});

const liCtx = vm.createContext({
    window: makeWindow('www.linkedin.com'),
    document: { querySelector: () => null, querySelectorAll: () => [] },
    isSelectPlaceholderText: (t) => !t || /^(select|choose|please select|--)/i.test(t.trim()),
    console, Set, Array, RegExp, Math, Object, String, Number, Date, parseFloat, parseInt, isNaN,
});
vm.runInContext(p.liParts + '\nthis.__exports = { fuzzyMatch, findBestMatch, findBestRadioMatch, findBestCustomRadioMatch, shouldDefaultToNo };', liCtx);
const li = liCtx.__exports;

const nkCtx = vm.createContext({
    window: makeWindow('www.naukri.com'),
    console, Set, Array, RegExp, Math, Object, String, Number, Date, parseFloat, parseInt, isNaN,
});
vm.runInContext(
    p.nkParts +
    '\nthis.__exports = { fuzzyMatch };\nthis.__makeScoreRadio = function(answer, q, opts) {\n' +
    'const qLower = (q || "").toLowerCase();\n' +
    'const getRadioLabel = (r) => r.value || "";\n' +
    'const radios = (opts || []).map(o => ({ value: o, id: o }));\n' +
    p.srCode + '\nreturn scoreRadio;\n};',
    nkCtx
);
const nk = nkCtx.__exports;

const results = {};
const checkLiSelect = (q, opts) => {
    const ans = li.fuzzyMatch(q);
    const m = li.findBestMatch(ans, opts.map((t, i) => ({text: t, value: t, index: i + 1})));
    return { ans, opt: m ? m.text : null };
};
const checkLiRadio = (q, opts) => {
    const ans = li.fuzzyMatch(q);
    const rads = opts.map(t => ({id: t, value: t, getAttribute: () => t, closest: () => null, parentElement: null}));
    const m = li.findBestRadioMatch(ans, rads);
    const cm = li.findBestCustomRadioMatch(ans, rads.map(r => ({...r, querySelector: () => null, innerText: r.value, textContent: r.value})));
    return { ans, opt: m ? m.value : null, copt: cm ? cm.value : null, sdn: li.shouldDefaultToNo(q) };
};
const checkNkRadio = (q, opts) => {
    const stub = { querySelector: (sel) => (sel.includes('radio') ? {} : null), querySelectorAll: () => [] };
    const ans = nk.fuzzyMatch(q, stub);
    const scorer = nkCtx.__makeScoreRadio(ans, q, opts);
    let bestO = null, bestS = -1;
    for (const o of opts) {
        const s = scorer(o, {value: o, id: o});
        if (s > bestS) { bestS = s; bestO = o; }
    }
    return { ans, opt: bestO };
};

results.age18Li = checkLiRadio('Are you at least 18 years of age or older?', ['Yes', 'No']);
results.age18Nk = checkNkRadio('Are you at least 18 years of age or older?', ['Yes', 'No']);
results.msEmailLi = li.fuzzyMatch('Please provide your LinkedIn or Microsoft full email address, if applicable.');
results.msLastDateLi = li.fuzzyMatch('If you have previously worked at LinkedIn or Microsoft, please provide your last date of employment, if applicable.');
results.msEmailNk = nk.fuzzyMatch('Please provide your LinkedIn or Microsoft full email address, if applicable.', { querySelector: () => null, querySelectorAll: () => [] });
results.msLastDateNk = nk.fuzzyMatch('If you have previously worked at LinkedIn or Microsoft, please provide your last date of employment, if applicable.', { querySelector: () => null, querySelectorAll: () => [] });
results.coreLangs = checkLiSelect('Core Programming Languages - Rate your professional/internship proficiency in our core languages (Python/Java/Go) especially python', ['Beginner', 'Intermediate', 'Advanced', 'Expert']);
results.fullstack = checkLiSelect('Full-Stack Ownership - Rate your experience delivering both backend services and frontend apps', ['Beginner', 'Intermediate', 'Advanced', 'Expert']);
results.devops = checkLiSelect('DevOps & Containerization - Rate your production experience with Docker and CI/CD pipelines', ['Beginner', 'Intermediate', 'Advanced', 'Expert']);
results.cloudExp = checkLiSelect('Cloud Infrastructure - Rate your experience with a major cloud provider (AWS/GCP/Azure)', ['None', 'Basic', 'Advanced (Production architecture & scaling)']);
results.cloudProv = checkLiSelect('Cloud Infrastructure - Rate your proficiency with a major cloud provider', ['None', 'AWS', 'GCP', 'Azure']);
results.cloudProvNk = nk.fuzzyMatch('Cloud Infrastructure - Rate your proficiency with a major cloud provider', { querySelector: () => null, querySelectorAll: () => [] });
results.apiDesign = checkLiSelect('API Design & Architecture - Rate your experience with REST or gRPC APIs', ['I only consume existing APIs', 'Design and build scalable production APIs']);
results.totalCompLi = li.fuzzyMatch('What is your expected yearly gross total compensation for this position (base plus any variable pay)?');
results.totalCompNk = nk.fuzzyMatch('What is your expected yearly gross total compensation for this position (base plus any variable pay)?', { querySelector: () => null, querySelectorAll: () => [] });
results.gbpLi = li.fuzzyMatch('What is your expected annual compensation for relocation to Belfast, United Kingdom (in GBP)?');
results.gbpNk = nk.fuzzyMatch('What is your expected annual compensation for relocation to Belfast, United Kingdom (in GBP)?', { querySelector: () => null, querySelectorAll: () => [] });
results.java8Nk = checkNkRadio('Please specify your level of hands-on experience with Java (Version 8 or higher)', ['Less than 1 year', '1-3,5 years', '3,5-5 years', 'More than 5 years']);
results.java8Li = checkLiRadio('Please specify your level of hands-on experience with Java (Version 8 or higher)', ['Less than 1 year', '1-3,5 years', '3,5-5 years', 'More than 5 years']);
results.thankYouLi = li.fuzzyMatch('Thank you for your responses.');
results.thankYouNk = nk.fuzzyMatch('Thank you for your responses.', { querySelector: () => null, querySelectorAll: () => [] });
results.splunkNk = nk.fuzzyMatch('Have you worked with Splunk or similar observability platforms?', { querySelector: () => null, querySelectorAll: () => [] });
results.min10Nk = checkNkRadio('Do you have a minimum of 10 years of software development experience?', ['Yes', 'No']);
results.visaLi = checkLiRadio('Do you possess a work visa ?', ['Yes', 'No']);
results.frontendNk = checkNkRadio('Experience in front end Development', ['Angular - 1 + Years', 'ReactJS - 1 + Years']);
results.javaRateLi = checkLiRadio('How would you rate yourself in Java Programming?', ['Beginner', 'Intermediate', 'Expert']);
results.javaRateNk = checkNkRadio('How would you rate yourself in Java Programming?', ['Beginner', 'Intermediate', 'Expert']);

console.log(JSON.stringify(results));
"""

        proc = subprocess.run(
            ["node", "-e", node_script],
            input=json.dumps({
                "liParts": li_parts,
                "nkParts": nk_parts,
                "srCode": sr_code,
                "pats_js": raw_js_bundle["answers"],
                "pats_with_defaults": raw_js_bundle["with_defaults"],
                "exact_keys": exact_keys,
                "synonyms": SYNONYM_MAP,
                "stopwords": list(STOP_WORDS),
                "skill_years": SKILL_EXPERIENCE_YEARS,
                "zero_skills": list(ZERO_EXPERIENCE_OVERRIDES),
                "generic_skills": [SentinelAgent._normalize_skill_text(s) for s in GENERIC_SKILL_LABELS],
            }),
            capture_output=True,
            text=True,
            check=True,
        )
        res = json.loads(proc.stdout.strip())

        self.assertEqual(res["age18Li"]["opt"], "Yes")
        self.assertFalse(res["age18Li"]["sdn"])
        self.assertEqual(res["age18Nk"]["opt"], "Yes")

        self.assertEqual(res["msEmailLi"], "N/A")
        self.assertEqual(res["msLastDateLi"], "N/A")
        self.assertEqual(res["msEmailNk"], "N/A")
        self.assertEqual(res["msLastDateNk"], "N/A")

        self.assertEqual(res["coreLangs"]["opt"], "Advanced")
        self.assertEqual(res["fullstack"]["opt"], "Advanced")
        self.assertEqual(res["devops"]["opt"], "Advanced")
        self.assertEqual(res["cloudExp"]["opt"], "Advanced (Production architecture & scaling)")
        self.assertEqual(res["cloudProv"]["opt"], "AWS")
        self.assertEqual(res["cloudProvNk"], "AWS")
        self.assertEqual(res["apiDesign"]["opt"], "Design and build scalable production APIs")

        self.assertEqual(res["totalCompLi"], "3000000")
        self.assertEqual(res["totalCompNk"], "3000000")
        self.assertEqual(res["gbpLi"], "75000")
        self.assertEqual(res["gbpNk"], "75000")

        self.assertEqual(res["java8Nk"]["opt"], "3,5-5 years")
        self.assertEqual(res["java8Li"]["opt"], "3,5-5 years")
        self.assertEqual(res["java8Li"]["copt"], "3,5-5 years")

        self.assertEqual(res["thankYouLi"], "")
        self.assertEqual(res["thankYouNk"], "")
        self.assertEqual(res["splunkNk"], "Yes")
        self.assertEqual(res["min10Nk"]["opt"], "No")
        self.assertEqual(res["visaLi"]["opt"], "No")
        self.assertEqual(res["frontendNk"]["opt"], "ReactJS - 1 + Years")
        self.assertEqual(res["javaRateLi"]["opt"], "Expert")
        self.assertEqual(res["javaRateLi"]["copt"], "Expert")
        self.assertEqual(res["javaRateNk"]["opt"], "Expert")


if __name__ == "__main__":
    unittest.main()
