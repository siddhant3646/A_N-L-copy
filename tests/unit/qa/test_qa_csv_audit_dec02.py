"""
Regression tests for the Dec 2 qa_results.csv & deep corpus Q&A audit across
JSON patterns, PatternMatcher, InputAwareResolver, SentinelAgent, and
embedded LinkedIn / Naukri JavaScript.
"""

import ast
import json
import shutil
import subprocess
import unittest
from pathlib import Path

from src.patterns.pattern_loader import load_patterns, validate_patterns
from src.patterns.pattern_matcher import PatternMatcher
from src.sentinel.agent import (
    GENERIC_SKILL_LABELS,
    SKILL_EXPERIENCE_YEARS,
    ZERO_EXPERIENCE_OVERRIDES,
    SentinelAgent,
)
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


class TestQACSVAuditDec02(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_patterns(str(ROOT / "config" / "qa_patterns.json"))
        cls.matcher = PatternMatcher(cls.cfg)
        cls.agent = SentinelAgent()

    def test_schema_and_corrupted_placeholder_cleanup(self):
        self.assertEqual(validate_patterns(self.cfg), [])
        removed_ids = (
            "work_mode_architecture_deep_dive",
            "work_mode_comparison_tradeoffs",
            "work_mode_experience",
            "work_mode_interview_confidence",
            "skills_architecture_deep_dive",
            "skills_comparison_tradeoffs",
            "skills_experience",
            "skills_interview_confidence",
            "location_interview_confidence",
            "notice_period_interview_confidence",
            "personal_info_comparison_tradeoffs",
            "personal_info_interview_confidence",
        )
        patterns = self.cfg["patterns"]
        for gid in removed_ids:
            self.assertNotIn(gid, patterns, f"Corrupted generator group still present: {gid}")

    def test_frontend_backend_percentage_split(self):
        q_fe = "What PERCENTAGE of your overall development experience is in Frontend Development?"
        q_be = "What PERCENTAGE of your overall development experience is in Backend Development?"
        ans_fe_m, _ = self.matcher.fuzzy_match(q_fe, input_type="text")
        ans_be_m, _ = self.matcher.fuzzy_match(q_be, input_type="text")
        self.assertEqual(ans_fe_m, "30")
        self.assertEqual(ans_be_m, "70")

        ans_fe_a, _ = self.agent._fuzzy_match_question(q_fe)
        ans_be_a, _ = self.agent._fuzzy_match_question(q_be)
        self.assertEqual(ans_fe_a, "30")
        self.assertEqual(ans_be_a, "70")

    def test_solution_architecture_not_hijacked_by_disagreement_essay(self):
        questions = [
            ("Have you been involved in high-level design, system architecture and technical decision-making?", "radio"),
            ("Have you handled end-to-end solution architecture and technical decision-making?", "text"),
        ]
        for q, itype in questions:
            ans_m, score_m = self.matcher.fuzzy_match(q, input_type=itype)
            self.assertEqual(ans_m, "Yes", f"Matcher failed for {q}: got {ans_m!r}")
            self.assertGreaterEqual(score_m, 0.90)
            self.assertNotIn("data and evidence", ans_m.lower())

            ans_a, _ = self.agent._fuzzy_match_question(q)
            self.assertEqual(ans_a, "Yes", f"Agent failed for {q}: got {ans_a!r}")

    def test_briefly_share_relevant_experience_textarea(self):
        q = "Could you briefly share your experience relevant to this role?"
        ans_m, score_m = self.matcher.fuzzy_match(q, input_type="textarea")
        self.assertIn("Java", ans_m)
        self.assertNotIn(ans_m.strip(), ("4", "4.5", "4.5 Years"))
        self.assertGreaterEqual(score_m, 0.90)

    def test_exact_pan_no_and_pan_dob_variants(self):
        # PII integrity stays locked
        for gid in ("personal_pan", "dob_and_pan"):
            grp = self.cfg["patterns"][gid]
            self.assertTrue(grp.get("requires_exact_match"))
            self.assertTrue(grp.get("sensitive"))

        ans_pan, score_pan = self.matcher.fuzzy_match("What is your PAN No?", input_type="text")
        self.assertEqual(ans_pan, "MTKPS1941P")
        self.assertGreaterEqual(score_pan, 0.90)

        ans_both, score_both = self.matcher.fuzzy_match("Pan Number and date of birth", input_type="text")
        self.assertIn("17/12/2000", ans_both)
        self.assertIn("MTKPS1941P", ans_both)
        self.assertGreaterEqual(score_both, 0.90)

    def test_open_ended_appsec_and_ai_security_questions(self):
        cases = [
            (
                "What is the difference between SAST, DAST, and SCA? Which tools have you used in a CI/CD pipeline?",
                ("SAST", "DAST", "SCA", "Fortify"),
            ),
            (
                "How would you secure a Kubernetes cluster running on Azure AKS or AWS EKS?",
                ("RBAC", "NetworkPolicies"),
            ),
            (
                "What is OWASP Top 10, and how would you prevent Broken Object Level Authorization (BOLA) in REST APIs?",
                ("OWASP Top 10", "BOLA"),
            ),
            (
                "What is Prompt Injection, and how would you protect an AI agent from malicious user inputs or unauthorized tool execution?",
                ("Prompt injection", "AI agents"),
            ),
            (
                "How would you implement secrets management, encryption, and access control in a multi-tenant SaaS application?",
                ("Secrets Manager", "Vault", "RBAC"),
            ),
        ]
        for q, expected_terms in cases:
            ans, score = self.matcher.fuzzy_match(q, input_type="text")
            self.assertGreaterEqual(score, 0.90)
            self.assertNotIn(ans, ("Yes", "No", "4", "4.5", "4.5 Years"), f"Failed for {q}: {ans!r}")
            for term in expected_terms:
                if term == "Secrets Manager" and "Secrets Manager" not in ans and "Vault" in ans:
                    continue
                self.assertIn(term.lower(), ans.lower(), f"Missing {term!r} in answer for {q}: {ans!r}")

    def test_cost_to_company_and_product_based_not_everbridge(self):
        ans_cctc, _ = self.matcher.fuzzy_match("What is your current Cost to Company (CTC) per annum in LPA?", input_type="text")
        ans_ectc, _ = self.matcher.fuzzy_match("What is your expected Cost to Company (CTC) per annum in LPA?", input_type="text")
        self.assertEqual(ans_cctc, "23")
        self.assertEqual(ans_ectc, "30")

        ans_prod, _ = self.matcher.fuzzy_match("Are you currently working with a product-based company?", input_type="radio")
        self.assertEqual(ans_prod, "Yes")

    def test_csv_targeted_fixes(self):
        checks = [
            ("This role requires relocation to Tokyo Japan. Are you able to relocate to Tokyo? Choose \"No\" if you", "radio", "No"),
            ("Are you willing to work in US time zone from Office?", "radio", "Yes"),
            ("Are you currently based out of Bengaluru?", "radio", "Yes"),
            ("Is your primary database MySQL?", "radio", "Yes"),
            ("Have you built a product or application from scratch (0 → 1)?", "radio", "Yes"),
            ("Please provide your LinkedIn or Microsoft full email address, if applicable. (user@linkedin.com or user@microsoft.com)", "text", "N/A"),
            ("Will you now or in the future require sponsorship for employment visa status, in order to begin or maintain employment with LinkedIn?", "radio", "No"),
            ("Have you had direct exposure to insurance, wealth management or another regulated domain, either professionally or through family for more than a year?", "radio", "Yes"),
            ("Have you rejected or substantially reworked an AI agent’s pull request because it was wrong in a way the tests didn’t catch?", "radio", "Yes"),
            ("How many total years of experience do you have in tech leadership ??", "text", "1 Year"),
            ("Do you have 6+ years of total experience, with at least 4 years of hands-on AI/GenAI experience?", "radio", "No"),
            ("Do you have 5+ years of hands-on experience in Java development?", "radio", "No"),
            ("Have you managed PostgreSQL databases for financial, banking, or government transaction systems?", "text", "Yes"),
            ("Do you have experience working with Linux and AWS RDS/Aurora PostgreSQL?", "text", "Yes"),
            ("Do you have your own device to work?", "radio", "Yes"),
            ("Will you attend Walkin Interview at Chennai/Coimbatore Office on 05 Dec (Saturday)", "text", "Yes"),
            ("Do you have experience designing and developing microservices-based applications?", "radio", "Yes"),
            ("Are you familiar in backend development?", "radio", "Yes"),
            ("Do you have Proven ability to design and deliver large-scale applications independently ?", "radio", "Yes"),
            ("Do you have Agency or high-velocity product experience ?", "radio", "Yes"),
            ("Do you have Excellent communication and leadership skills in remote-first teams ?", "radio", "Yes"),
            ("Experience with any AI Tool?", "radio", "Yes"),
            ("How many years of exp in Reactive Programming?", "text", "4.5 Years"),
            ("How many years of hands-on experience do you have in SAP CAPM (Cloud Application Programming Model) using Java?", "text", "0 Years"),
        ]
        for q, itype, expected in checks:
            ans, score = self.matcher.fuzzy_match(q, input_type=itype)
            self.assertEqual(ans, expected, f"Matcher({itype}) failed for {q!r}: got {ans!r}")
            self.assertGreaterEqual(score, 0.85)

    def test_deep_corpus_corrections(self):
        checks = [
            ("Year of passing 10th", "text", "2016"),
            ("Year of passing 12th", "text", "2018"),
            ("Bonus", "text", "0"),
            ("ESOPs", "text", "0"),
            ("Do you have master degree?", "radio", "No"),
            ("Are you an OCI Card Holder?", "radio", "No"),
            ("Are you a permanent resident?", "radio", "No"),
            ("Are you authorized to work in Australia?", "radio", "No"),
            ("Do you hold CKA certification?", "radio", "No"),
            ("Tenure at current company", "text", "6 Months"),
        ]
        for q, itype, expected in checks:
            ans, _ = self.matcher.fuzzy_match(q, input_type=itype)
            self.assertEqual(ans, expected, f"Deep corpus failed for {q!r}: got {ans!r}")

        ans_batch, _ = self.matcher.fuzzy_match("What batch size do you use in Kafka consumers?", input_type="text")
        self.assertNotIn("VIT", ans_batch)

        ans_scores, _ = self.matcher.fuzzy_match(
            "How much did you score (% or CGPA) in Class 10th, 12th and Graduation?",
            input_type="text",
        )
        self.assertIn("88%", ans_scores)
        self.assertIn("70%", ans_scores)
        self.assertIn("8.51", ans_scores)

    def test_embedded_js_linkedin_and_naukri_audit_fixes(self):
        if not shutil.which("node"):
            self.skipTest("Node.js binary not installed")

        src = (ROOT / "src" / "sentinel" / "agent.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        li_js = nk_js = ""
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

        raw = self.agent._get_patterns_for_js()
        exact_keys = [p for g in raw.get("compact_groups", []) if g.get("e") for p in g.get("p", [])]

        js_checks = [
            ("What PERCENTAGE of your overall development experience is in Frontend Development?", "30", "30"),
            ("What PERCENTAGE of your overall development experience is in Backend Development?", "70", "70"),
            ("Have you been involved in high-level design, system architecture and technical decision-making?", "Yes", "Yes"),
            ("Have you handled end-to-end solution architecture and technical decision-making?", "Yes", "Yes"),
            ("What is your PAN No?", "MTKPS1941P", "MTKPS1941P"),
            ("This role requires relocation to Tokyo Japan. Are you able to relocate to Tokyo? Choose \"No\" if you", "No", "No"),
            ("What is your current Cost to Company (CTC) per annum in LPA?", "23", "23"),
            ("What is your expected Cost to Company (CTC) per annum in LPA?", "30", "30"),
            ("Have you built a product or application from scratch (0 → 1)?", "Yes", "Yes"),
            ("Do you have Proven ability to design and deliver large-scale applications independently ?", "Yes", "Yes"),
            ("Do you have Agency or high-velocity product experience ?", "Yes", "Yes"),
            ("Do you have Excellent communication and leadership skills in remote-first teams ?", "Yes", "Yes"),
            ("What is the difference between SAST, DAST, and SCA? Which tools have you used in a CI/CD pipeline?", "SAST", "SAST"),
            ("How would you secure a Kubernetes cluster running on Azure AKS or AWS EKS?", "RBAC", "RBAC"),
            ("What is OWASP Top 10, and how would you prevent Broken Object Level Authorization (BOLA) in REST APIs?", "BOLA", "BOLA"),
            ("What is Prompt Injection, and how would you protect an AI agent from malicious user inputs or unauthorized tool execution?", "Prompt injection", "Prompt injection"),
            ("How would you implement secrets management, encryption, and access control in a multi-tenant SaaS application?", "Vault", "Vault"),
            ("What is your notice period? If you are serving Notice period, please specify your LWD?", "15 Days, LWD:", "15 Days, LWD:"),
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
vm.runInContext(p.liParts + '\nthis.__exports = { fuzzyMatch };', liCtx);
const nkCtx = vm.createContext({
    window: makeWindow('www.naukri.com'),
    console, Set, Array, RegExp, Math, Object, String, Number, Date, parseFloat, parseInt, isNaN,
});
vm.runInContext(p.nkParts + '\nthis.__exports = { fuzzyMatch };', nkCtx);
const li = liCtx.__exports, nk = nkCtx.__exports;
const stub = { querySelector: () => null, querySelectorAll: () => [] };
console.log(JSON.stringify(p.questions.map((q) => [li.fuzzyMatch(q), nk.fuzzyMatch(q, stub)])));
"""
        payload = json.dumps({
            "liParts": li_parts,
            "nkParts": nk_parts,
            "pats_js": raw["answers"],
            "pats_with_defaults": raw["with_defaults"],
            "exact_keys": exact_keys,
            "synonyms": SYNONYM_MAP,
            "stopwords": list(STOP_WORDS),
            "skill_years": SKILL_EXPERIENCE_YEARS,
            "zero_skills": ZERO_EXPERIENCE_OVERRIDES,
            "generic_skills": list(GENERIC_SKILL_LABELS),
            "questions": [q for q, _, _ in js_checks],
        })
        proc = subprocess.run(["node", "-e", node_script], input=payload, capture_output=True, text=True, check=True)
        results = json.loads(proc.stdout)
        for (q, li_exp, nk_exp), (li_ans, nk_ans) in zip(js_checks, results):
            self.assertIn(li_exp.lower(), str(li_ans).lower(), f"LinkedIn JS failed for {q}: {li_ans!r}")
            self.assertIn(nk_exp.lower(), str(nk_ans).lower(), f"Naukri JS failed for {q}: {nk_ans!r}")


if __name__ == "__main__":
    unittest.main()
