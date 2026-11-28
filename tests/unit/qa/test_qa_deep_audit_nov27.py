"""Regression tests for Nov 27 deep Q&A audit across CSV, qa_patterns.json, Python, and JS matchers."""

import ast
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from scripts.repair_qa_patterns import trigger_map
from src.patterns.pattern_loader import load_patterns, validate_patterns
from src.patterns.pattern_matcher import PatternMatcher
from src.sentinel.agent import (
    GENERIC_SKILL_LABELS,
    SKILL_EXPERIENCE_YEARS,
    SentinelAgent,
    ZERO_EXPERIENCE_OVERRIDES,
)
from src.sentinel.question_fingerprint import STOP_WORDS, SYNONYM_MAP


@pytest.fixture(scope="module")
def raw_config():
    return load_patterns(str(ROOT / "config" / "qa_patterns.json"))


@pytest.fixture(scope="module")
def matcher(raw_config):
    return PatternMatcher(raw_config)


@pytest.fixture(scope="module")
def agent(matcher):
    ag = SentinelAgent(browser=None)
    ag._pattern_matcher = matcher
    return ag


@pytest.fixture(scope="module")
def js_eval(agent):
    """Evaluate LinkedIn JS and Naukri JS fuzzyMatch + option matching in isolated Node contexts."""
    agent_src = (ROOT / "src" / "sentinel" / "agent.py").read_text(encoding="utf-8")
    n_start = agent_src.index("const KNOWN_PATTERNS = window.__SENTINEL_PATTERNS__;")
    nk_fm_start = agent_src.index("const detectInputType = (chatLayer) => {{", n_start)
    nk_fm_end = agent_src.index("// LinkedIn-specific overrides for the chatbot loop", nk_fm_start)
    nk_fm_snippet = agent_src[nk_fm_start:nk_fm_end].replace("{{", "{").replace("}}", "}")

    nk_sr_start = agent_src.index("const answerLower = answer.toLowerCase();")
    nk_sr_end = agent_src.index("let bestRadio = null;", nk_sr_start)
    nk_sr_snippet = agent_src[nk_sr_start:nk_sr_end].replace("{{", "{").replace("}}", "}")

    tree = ast.parse(agent_src)
    linkedin_js = None
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if (
                    isinstance(target, ast.Name)
                    and target.id == "js_code"
                    and isinstance(node.value, ast.Constant)
                ):
                    linkedin_js = node.value.value
                    break

    li_start = linkedin_js.index("const KNOWN_PATTERNS = window.__SENTINEL_PATTERNS__ || {};")
    li_end = linkedin_js.index("// Helper: Check if a string looks like a question/heading", li_start)
    li_snippet = linkedin_js[li_start:li_end]

    payload = {
        "compact_groups": agent._get_patterns_for_js()["compact_groups"],
        "synonyms": SYNONYM_MAP,
        "stopwords": list(STOP_WORDS),
        "skill_years": SKILL_EXPERIENCE_YEARS,
        "zero_skills": list(ZERO_EXPERIENCE_OVERRIDES),
        "generic_skills": [agent._normalize_skill_text(s) for s in GENERIC_SKILL_LABELS],
        "li_snippet": li_snippet,
        "nk_fm_snippet": nk_fm_snippet,
        "nk_sr_snippet": nk_sr_snippet,
    }

    driver = """
const fs = require('fs');
const data = JSON.parse(fs.readFileSync(0, 'utf-8'));

function initGlobals(host) {
    global.window = {
        location: { hostname: host }, __SENTINEL_DEBUG__: false,
        __SENTINEL_SYNONYMS__: data.synonyms, __SENTINEL_STOPWORDS__: data.stopwords,
        __SENTINEL_SKILL_YEARS__: data.skill_years, __SENTINEL_ZERO_SKILL_OVERRIDES__: data.zero_skills,
        __SENTINEL_GENERIC_SKILLS__: data.generic_skills,
    };
    window.__SENTINEL_PATTERNS__ = {};
    window.__SENTINEL_PATTERNS_WITH_DEFAULTS__ = {};
    const exactKeys = [];
    for (const g of data.compact_groups) {
        const defObj = {
            default: g.d,
            category: g.c,
            input_type_defaults: Object.assign({}, g.i || {}),
            negative_patterns: g.n,
            requires_exact_match: g.e,
        };
        for (const pat of g.p) {
            window.__SENTINEL_PATTERNS__[pat] = g.d;
            window.__SENTINEL_PATTERNS_WITH_DEFAULTS__[pat] = defObj;
            if (g.e) exactKeys.push(pat);
        }
    }
    window.__SENTINEL_EXACT_MATCH_KEYS__ = exactKeys;
    global.document = { querySelector: () => null, querySelectorAll: () => [], body: { innerText: '' } };
}

initGlobals('www.linkedin.com');
const liFns = new Function(`${data.li_snippet}\nreturn { fuzzyMatch, findBestMatch };`)();

initGlobals('www.naukri.com');
const makeChatLayerStr = "const makeChatLayer = (t) => ({ querySelector: (sel) => (sel === 'select' && t === 'select') ? {} : ((sel === 'input[type=\\\"date\\\"]' && t === 'date') ? {} : null), querySelectorAll: (sel) => ((sel === 'input[type=\\\"radio\\\"]' && t === 'radio') || (sel === 'input[type=\\\"checkbox\\\"]' && t === 'checkbox') || (sel.includes('button') && t === 'button')) ? [1] : [] });";
const nkFns = new Function(`
const KNOWN_PATTERNS = window.__SENTINEL_PATTERNS__;
const KNOWN_PATTERNS_WITH_DEFAULTS = window.__SENTINEL_PATTERNS_WITH_DEFAULTS__;
${data.nk_fm_snippet}
${makeChatLayerStr}
const evalScoreRadio = (q, label, ans) => {
    const qLower = q.toLowerCase();
    const answer = ans;
    const radios = [{ value: label, id: label }];
    const getRadioLabel = () => label;
    ${data.nk_sr_snippet}
    return scoreRadio(label, { value: label, id: label });
};
return { evalNaukri: (q, t) => fuzzyMatch(q, makeChatLayer(t)), evalScoreRadio };
`)();

const req = data.cases;
const out = req.map(c => {
    if (c.kind === 'li_fm') return liFns.fuzzyMatch(c.q);
    if (c.kind === 'nk_fm') return nkFns.evalNaukri(c.q, c.t || 'text');
    if (c.kind === 'li_select') {
        const ans = liFns.fuzzyMatch(c.q);
        const opt = liFns.findBestMatch(ans, c.opts.map((o, idx) => ({ text: o, value: o, index: idx })));
        return opt ? opt.text : null;
    }
    if (c.kind === 'nk_radio_score') {
        return nkFns.evalScoreRadio(c.q, c.label, c.ans);
    }
    return null;
});
process.stdout.write(JSON.stringify(out));
"""

    def _run(cases):
        proc = subprocess.run(
            ["node", "-e", driver],
            input=json.dumps({**payload, "cases": cases}),
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(proc.stdout)

    return _run


def test_qa_patterns_schema_and_zero_conflicts(raw_config):
    assert validate_patterns(raw_config) == []
    groups = raw_config["patterns"]
    tmap = trigger_map(groups)
    conflicts = [
        k for k, gids in tmap.items()
        if len(gids) >= 2 and len({groups[g].get("default") for g in gids}) > 1
    ]
    assert conflicts == []


def test_corrupt_defaults_and_placeholders_fixed(raw_config):
    groups = raw_config["patterns"]
    assert "pune" not in groups["location_current"]["input_type_defaults"].get("radio", "").lower()
    assert "pune" not in groups["location_current"]["input_type_defaults"].get("select-aggressive", "").lower()
    assert groups["dsa"]["input_type_defaults"]["text"] == "9"
    assert "johndoe" not in groups["github_portfolio"]["default"].lower()
    assert groups["passport_number"]["default"] == "Not applicable"
    assert groups["personal_passport_number"]["default"] == "Not applicable"
    for pid in (
        "expected_salary_range",
        "salary_expectations_custom",
        "salary_minimum_acceptable",
        "expected_total_compensation_etc",
    ):
        assert groups[pid]["input_type_defaults"].get("checkbox") != "23"


def test_compliance_sanctions_citizenship_and_wd_questions(matcher, agent):
    no_cases = [
        ("Are you a citizen of Cuba, Iran, North Korea or Syria?", "radio"),
        (
            "If “Yes” to the previous question, have you subsequently either obtained citizenship, "
            "legal permanent resident status or asylum, from a country other than the United States?",
            "radio",
        ),
        (
            "Are you a citizen of the U.S., a lawful permanent resident of the U.S., or a non-U.S. "
            "citizen who is in the U.S. as an asylee or a refugee?",
            "radio",
        ),
        (
            "Are you currently party to any employment, consulting or personal services agreement "
            "that (i) restricts your right to terminate such agreements or (ii) restricts your "
            "right to work for WD immediately upon hire?",
            "radio",
        ),
        ("Are you currently working for WD as a non-employee?", "radio"),
        ("Are you open to Western Digital also considering you for temporary positions that may be a match?", "radio"),
        ("Do you have a Family or Close Friend relationship with anyone employed by WD?", "radio"),
    ]
    agent._current_platform = "linkedin"
    for q, itype in no_cases:
        pm_ans, _ = matcher.fuzzy_match(q, input_type=itype)
        ag_ans, _ = agent._fuzzy_match_question(q)
        assert pm_ans == "No", f"PM wrong for {q}: {pm_ans}"
        assert ag_ans == "No", f"AG wrong for {q}: {ag_ans}"

    # Nov 28 policy: city confirmations answer Yes even when the named city
    # is not Bangalore ("Honestly" is rhetorical, not a compliance gate).
    loc_conf = "Current Location, Hyderabad? (Honestly)"
    assert matcher.fuzzy_match(loc_conf, input_type="radio")[0] == "Yes"
    assert agent._fuzzy_match_question(loc_conf)[0] == "Yes"

    cit_emp = "Are you a citizen of the country you’ll be employed in?"
    assert matcher.fuzzy_match(cit_emp, input_type="radio")[0] == "Yes"
    assert agent._fuzzy_match_question(cit_emp)[0] == "Yes"

    oci_status = (
        "Please select your citizenship status:\n\n"
        "*Individuals holding Overseas Citizen of India, Person of Indian Origin status or "
        "any non-Indian Passport are required to select Non-Citizen (India)."
    )
    assert matcher.fuzzy_match(oci_status, input_type="select")[0] == "Indian"
    assert agent._fuzzy_match_question(oci_status)[0] == "Indian"


def test_salary_lpa_inr_polarity_and_currency(matcher, agent):
    q_curr_fixed = "What is your current Annual Fixed Compensation (in INR)?"
    assert agent._fingerprint_matcher.match(q_curr_fixed)[0] != "3000000"
    agent._current_platform = "linkedin"
    assert agent._fuzzy_match_question(q_curr_fixed)[0] == "2300000"

    assert matcher.fuzzy_match("How much annual salary are you expecting? (in LPA, e.g., 45)", input_type="text")[0] == "30"
    assert matcher.fuzzy_match("What is your expected fixed CTC in Lacs per annum?", input_type="textarea")[0] == "30"
    assert matcher.fuzzy_match("What is your current annual salary? (in LPA, e.g., 45)", input_type="text")[0] == "23"
    assert matcher.fuzzy_match("Salary expectations (please specify currency)", input_type="text")[0] == "3000000 INR"


def test_rdbms_ai_tools_product_manager_and_collision_fixes(matcher, agent):
    q_rdbms = "How many years of experience do you have working with RDBMS (SQL Server, Oracle, MySQL, PostgreSQL, etc.)?"
    assert matcher.fuzzy_match(q_rdbms, input_type="text")[0] == "4.5 Years"
    agent._current_platform = "naukri"
    assert agent._fuzzy_match_question(q_rdbms)[0] == "4.5 Years"
    agent._current_platform = "linkedin"
    assert agent._fuzzy_match_question(q_rdbms)[0] == "4"

    q_ai = "How many years of hands-on experience in AI coding tools (such as Cursor, GitHub Copilot, Claude Code, etc.) do you have?"
    assert matcher.fuzzy_match(q_ai, input_type="text")[0] == "4.5 Years"
    assert agent._fuzzy_match_question(q_ai)[0] == "4"

    q_pm = "Experience as product Manager?"
    assert matcher.fuzzy_match(q_pm, input_type="text")[0] in ("0", "0 Years")
    assert agent._fuzzy_match_question(q_pm)[0] in ("0", "0 Years")

    q_ins = "Do you have General Insurance experience, if yes how many years of experience you have?"
    agent._current_platform = "naukri"
    assert matcher.fuzzy_match(q_ins, input_type="text")[0] == "0 Years"
    assert agent._fuzzy_match_question(q_ins)[0] == "0 Years"

    assert matcher.fuzzy_match("Have you worked on RBAC/ABAC modelling and Joiner-Mover-Leaver (JML) provisioning workflows?", input_type="radio")[0] == "Yes"
    assert matcher.fuzzy_match("Have you designed and developed scalable backend systems involving asynchronous programming, APIs, and distributed services?", input_type="radio")[0] == "Yes"
    assert matcher.fuzzy_match("do you have experience in Message Queue?", input_type="text")[0] != "7/10"
    assert agent._fuzzy_match_question("do you have experience in Message Queue?")[0] != "7/10"
    assert matcher.fuzzy_match("Will you be available on 12th Dec for F2f Discussion in Bangalore, if your profile get shortlsited?", input_type="checkbox")[0] == "Yes"
    assert agent._fingerprint_matcher.match("Yes") is None


def test_open_ended_technical_and_metadata_patterns(matcher):
    assert "cach" in matcher.fuzzy_match(
        "Mention one specific optimization you implemented to reduce LLM latency or token cost in production.",
        input_type="textarea",
    )[0].lower()
    assert "oauth" in matcher.fuzzy_match(
        "How have you assessed the security of SAML, OAuth 2.0, OIDC, or SCIM integrations? Please share an example of a risk you identified.",
        input_type="textarea",
    )[0].lower()
    assert matcher.fuzzy_match("Phone country code", input_type="select")[0] == "India (+91)"
    assert matcher.fuzzy_match("What interests you most about working at/for Western Digital?*", input_type="select")[0] == "Culture"
    assert matcher.fuzzy_match("What is the largest number of employees you have directly managed?", input_type="select")[0] == "I have never managed anyone"
    assert matcher.fuzzy_match("Why are you being asked to complete this form?", input_type="radio")[0] == "veteran status"
    assert matcher.fuzzy_match("DOB as per legal document DD/MM/YYYY", input_type="text")[0] == "17/12/2000"


def test_js_linkedin_and_naukri_parity_and_rating_mapping(js_eval):
    cases = [
        {"kind": "li_fm", "q": "How much annual salary are you expecting? (in LPA, e.g., 45)"},
        {"kind": "nk_fm", "q": "How much annual salary are you expecting? (in LPA, e.g., 45)", "t": "text"},
        {"kind": "li_fm", "q": "What is your expected fixed CTC in Lacs per annum?"},
        {"kind": "nk_fm", "q": "What is your expected fixed CTC in Lacs per annum?", "t": "textarea"},
        {"kind": "li_fm", "q": "Phone country code"},
        {"kind": "nk_fm", "q": "Phone country code", "t": "select"},
        {"kind": "nk_fm", "q": "By checking this box, you consent to Okta... contacting greenhouse@okta.com.", "t": "radio"},
        {"kind": "nk_fm", "q": "Have you worked with Java 11 or above?", "t": "radio"},
        {"kind": "li_fm", "q": "Interviewed in Adani in Past 6-12 months?"},
        {"kind": "nk_fm", "q": "Do you have General Insurance experience, if yes how many years of experience you have?", "t": "text"},
        {"kind": "li_fm", "q": "How many years of experience do you have working with RDBMS (SQL Server, Oracle, MySQL, PostgreSQL, etc.)?"},
        {"kind": "nk_fm", "q": "How many years of experience do you have working with RDBMS (SQL Server, Oracle, MySQL, PostgreSQL, etc.)?", "t": "text"},
        {"kind": "li_fm", "q": "Yes"},
        {"kind": "li_fm", "q": "Are you a citizen of Cuba, Iran, North Korea or Syria?"},
        {"kind": "li_fm", "q": "What interests you most about working at/for Western Digital?*"},
        {"kind": "li_select", "q": "Please rate your C++ Exp*", "opts": ["Select an option", "Beginner", "Intermediate", "Expert"]},
        {"kind": "nk_radio_score", "q": "Please rate your C++ Exp", "label": "Intermediate", "ans": "6/10"},
        {"kind": "nk_radio_score", "q": "Please rate your C++ Exp", "label": "Beginner", "ans": "6/10"},
    ]
    res = js_eval(cases)
    assert res[0] == "30"
    assert res[1] == "30"
    assert res[2] == "30"
    assert res[3] == "30"
    assert res[4] == "India (+91)"
    assert res[5] == "India (+91)"
    assert res[6] == "Yes"
    assert res[7] == "Yes"
    assert res[8] == "No"
    assert res[9] == "0 Years"
    assert res[10] == "4.5 Years"
    assert res[11] == "4.5 Years"
    assert res[12] is None
    assert res[13] == "No"
    assert res[14] == "Culture"
    assert res[15] == "Intermediate"
    assert res[16] > res[17]
