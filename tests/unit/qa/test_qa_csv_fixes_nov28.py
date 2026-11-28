"""Regression tests for the Nov 28 CSV-driven Q&A fixes.

Two behaviors locked here, driven by real failures in
``~/Desktop/sentinel_errors/qa_results.csv``:

1. Unknown-technology experience questions ("How many years of experience do
   you have in Groovy?") must answer with the candidate's total experience
   (``4.5 Years``, ``4`` on LinkedIn numeric) per the Nov 28 YOE policy.
   Known-stack and generic questions keep answering ``4.5 Years`` (``4`` on
   LinkedIn), Node.js is flattened to the standard 4.5/4 instead of 3.5, and
   zero-experience domains (General Insurance, MLOps feature stores) keep
   answering ``0 Years``. Yes/No unknown-tech questions ("Do you have
   experience with Groovy?") keep answering ``Yes``.
2. Location confirmations ("Are you currently living in Hyderabad?", "Is your
   current location Chennai?", "Are you originally from Mumbai?", "Are you
   currently in Vizag?") must answer plain ``Yes`` for any city (the
   candidate is 100% open to relocation), while what/which-city questions keep
   answering with the current city.

Both the Python matcher and the embedded JS mirrors (LinkedIn ``js_code`` and
the Naukri chatbot script) are exercised.
"""

import ast
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from src.patterns.pattern_loader import load_patterns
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


# ---------------------------------------------------------------------------
# Python matcher — unknown tech years
# ---------------------------------------------------------------------------

CSV_UNKNOWN_TECH_QUESTIONS = [
    "How many years of experience do you have in Groovy?",
    "How many years of experience do you have in MCP?",
    "How many years of experience do you have with Cortex AI?",
    "How many years of experience do you have in Sterling OMS?",
    "How many years of experience do you have in Google Vertex AI?",
    "How many years of experience do you have in google adk?",
    "How many years of experience do you have in Flutter?",
]


@pytest.mark.parametrize("question", CSV_UNKNOWN_TECH_QUESTIONS)
def test_unknown_tech_years_answer_candidate_yoe(agent, question):
    answer, confidence = agent._fuzzy_match_question(question)
    assert answer == "4.5 Years"
    assert confidence >= 0.9


@pytest.mark.parametrize(
    "question",
    [
        "How many years of experience do you have?",
        "How many years of experience do you have in your current role?",
        "How many years of experience do you have in software development?",
        "How many years of experience do you have in frontend architecture?",
        "How many years of experience do you have with handling customers?",
        "How many years of experience do you have in Java?",
        "How many years of experience do you have in Python development?",
        "How many years of experience do you have with Spring Boot & React?",
        "How many years of experience do you have in scripting language?",
        "How many years of experience do you have in Bangalore?",
        "How many years of experience do you have with REST APIs?",
        "How many years of experience do you have in Microsoft Azure?",
        "How many years of experience do you have in Gen AI?",
        "How many years of experience do you have in Kafka streaming?",
        "How many years of experience do you have in DSA?",
        "How many years of experience do you have in core Java?",
        "How many years of experience do you have in DevOps?",
        "How many years of experience do you have in data engineering?",
        "How many years of experience do you have with Apache Kafka?",
        "How many years of experience do you have in Agile methodologies?",
        "How many years of experience do you have in Java and Groovy?",
    ],
)
def test_known_and_generic_years_keep_total_experience(agent, question):
    answer, _ = agent._fuzzy_match_question(question)
    assert answer == "4.5 Years"


@pytest.mark.parametrize(
    "question",
    [
        "How many years of experience do you have in SDET role?",
        "How many years of experience do you have in healthcare?",
        "How many years of experience do you have in SAP?",
    ],
)
def test_zero_overrides_still_answer_zero(agent, question):
    answer, _ = agent._fuzzy_match_question(question)
    assert answer == "0 Years"


def test_nodejs_years_flattened_to_total(agent):
    answer, _ = agent._fuzzy_match_question("How many years of Node.js experience do you have?")
    assert answer == "4.5 Years"


@pytest.mark.parametrize(
    "question,expected",
    [
        ("How many years of experience do you have?", "4"),
        ("How many years of experience do you have in Java?", "4"),
        ("How many years of Node.js experience do you have?", "4"),
    ],
)
def test_linkedin_known_years_truncated_to_4(agent, question, expected):
    agent._current_platform = "linkedin"
    try:
        answer, _ = agent._fuzzy_match_question(question)
    finally:
        agent._current_platform = None
    assert answer == expected


def test_linkedin_unknown_tech_years_truncated_to_4(agent):
    agent._current_platform = "linkedin"
    try:
        answer, _ = agent._fuzzy_match_question(
            "How many years of experience do you have in Groovy?"
        )
    finally:
        agent._current_platform = None
    assert answer == "4"


@pytest.mark.parametrize(
    "question",
    [
        "Do you have experience with Groovy?",
        "Do you have experience in MCP?",
        "Have you worked with Flutter?",
        "Do you have any experience with Sterling OMS?",
    ],
)
def test_unknown_tech_yes_no_stays_yes(agent, question):
    answer, _ = agent._fuzzy_match_question(question)
    assert answer == "Yes"


# ---------------------------------------------------------------------------
# Python matcher — location
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "question",
    [
        "Are you currently living in Hyderabad?",
        "Is your current location Chennai?",
        "Are you currently in Mumbai?",
        "Are you currently residing in Pune?",
        "Do you currently live in Mumbai?",
        "Are you based in Delhi?",
        "Can you confirm if your primary base is Chennai?",
        "Your current location is Chennai?",
    ],
)
def test_city_confirmations_answer_yes_for_any_city(agent, question):
    answer, confidence = agent._fuzzy_match_question(question)
    assert answer == "Yes"
    assert confidence >= 0.9


@pytest.mark.parametrize(
    "question",
    [
        "What city do you currently live in?",
        "The Current city you are residing",
        "Where do you stay?",
    ],
)
def test_what_city_questions_answer_current_city(agent, question):
    answer, _ = agent._fuzzy_match_question(question)
    assert "bengaluru" in answer.lower() or "bangalore" in answer.lower()


def test_hometown_confirmations_answer_yes(agent):
    answer, _ = agent._fuzzy_match_question("Are you originally from Mumbai?")
    assert answer == "Yes"


def test_relocation_willingness_answers_yes(agent):
    answer, _ = agent._fuzzy_match_question("Are you willing to relocate to Mumbai?")
    assert answer == "Yes"


# ---------------------------------------------------------------------------
# JSON pattern file — flipped defaults stay flipped
# ---------------------------------------------------------------------------

FLIPPED_CITY_CONFIRMATION_PATTERN_IDS = [
    "location_confirmation_other_cities",
    "candidates_from_mumbai",
    "city_presence_no",
    "is_current_location_pune",
    "living_in_gurgaon_no",
    "living_in_hyderabad_no",
    "primary_base_non_bangalore",
    "onsite_working_in_hyderabad",
    "loc_based_in_delhi",
    "loc_current_in_vizag",
    "loc_current_residence_visakhapatnam",
    "loc_current_residence_kochi",
]


def test_flipped_city_confirmation_defaults(raw_config):
    groups = raw_config["patterns"]
    for pid in FLIPPED_CITY_CONFIRMATION_PATTERN_IDS:
        assert groups[pid]["default"] == "Yes", pid
    # Hometown questions answer Yes for any city too (Nov 28 policy).
    assert groups["hometown_other_cities"]["default"] == "Yes"
    assert groups["hometown_other_cities"]["input_type_defaults"]["number"] == "1"
    assert any("originally from" in v for v in groups["hometown_other_cities"]["patterns"])
    # City questions must not be stolen by the generic do-you-currently pattern.
    negs = groups["yes_no_do_you_currently"]["negative_patterns"]
    for word in ("city", "location", "live in", "residing"):
        assert word in negs
    assert "what city do you currently live in" in groups["current_city_field"]["patterns"]


# ---------------------------------------------------------------------------
# Embedded JS mirrors
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def js_eval(agent):
    """Evaluate LinkedIn and Naukri fuzzyMatch in isolated Node contexts."""
    agent_src = (ROOT / "src" / "sentinel" / "agent.py").read_text(encoding="utf-8")
    n_start = agent_src.index("const KNOWN_PATTERNS = window.__SENTINEL_PATTERNS__;")
    nk_fm_start = agent_src.index("const detectInputType = (chatLayer) => {{", n_start)
    nk_fm_end = agent_src.index("// LinkedIn-specific overrides for the chatbot loop", nk_fm_start)
    nk_fm_snippet = agent_src[nk_fm_start:nk_fm_end].replace("{{", "{").replace("}}", "}")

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
const liFns = new Function(`${data.li_snippet}\nreturn { fuzzyMatch };`)();

initGlobals('www.naukri.com');
const makeChatLayerStr = "const makeChatLayer = (t) => ({ querySelector: (sel) => (sel === 'select' && t === 'select') ? {} : ((sel === 'input[type=\\\"date\\\"]' && t === 'date') ? {} : null), querySelectorAll: (sel) => ((sel === 'input[type=\\\"radio\\\"]' && t === 'radio') || (sel === 'input[type=\\\"checkbox\\\"]' && t === 'checkbox') || (sel.includes('button') && t === 'button')) ? [1] : [] });";
const nkFns = new Function(`
const KNOWN_PATTERNS = window.__SENTINEL_PATTERNS__;
const KNOWN_PATTERNS_WITH_DEFAULTS = window.__SENTINEL_PATTERNS_WITH_DEFAULTS__;
${data.nk_fm_snippet}
${makeChatLayerStr}
return { evalNaukri: (q, t) => fuzzyMatch(q, makeChatLayer(t)) };
`)();

const req = data.cases;
const out = req.map(c => {
    // Each JS mirror reads window.location.hostname at call time (e.g.
    // formatSkillYears' LinkedIn truncation), so pin it per case.
    window.location.hostname = (c.kind === 'li_fm') ? 'www.linkedin.com' : 'www.naukri.com';
    if (c.kind === 'li_fm') return liFns.fuzzyMatch(c.q);
    if (c.kind === 'nk_fm') return nkFns.evalNaukri(c.q, c.t || 'text');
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


@pytest.mark.parametrize(
    "question,expected",
    [
        # Unknown techs answer the candidate's YOE (LinkedIn numeric truncation).
        ("How many years of experience do you have in Groovy?", "4"),
        ("How many years of experience do you have in MCP?", "4"),
        ("How many years of experience do you have with Cortex AI?", "4"),
        ("How many years of experience do you have in Sterling OMS?", "4"),
        ("How many years of experience do you have in Google Vertex AI?", "4"),
        ("How many years of experience do you have in Flutter?", "4"),
        # Known stacks keep the total experience, truncated for LinkedIn.
        ("How many years of experience do you have?", "4"),
        ("How many years of experience do you have in Java?", "4"),
        ("How many years of Node.js experience do you have?", "4"),
        ("How many years of experience do you have with Spring Boot & React?", "4"),
        ("How many years of experience do you have in Java and Groovy?", "4"),
    ],
)
def test_linkedin_js_unknown_and_known_years(js_eval, question, expected):
    (answer,) = js_eval([{"kind": "li_fm", "q": question}])
    assert answer == expected


@pytest.mark.parametrize(
    "question,expected",
    [
        ("How many years of experience do you have in Groovy?", "4.5 Years"),
        ("How many years of experience do you have in MCP?", "4.5 Years"),
        ("How many years of experience do you have with Cortex AI?", "4.5 Years"),
        ("How many years of experience do you have in Java?", "4.5 Years"),
        ("How many years of Node.js experience do you have?", "4.5 Years"),
        ("How many years of experience do you have in Java and Groovy?", "4.5 Years"),
    ],
)
def test_naukri_js_unknown_and_known_years(js_eval, question, expected):
    (answer,) = js_eval([{"kind": "nk_fm", "q": question, "t": "text"}])
    assert answer == expected


def test_js_unknown_tech_radio_years_maps_to_total_experience(js_eval):
    (naukri_answer,) = js_eval(
        [{"kind": "nk_fm", "q": "How many years of experience do you have in Groovy?", "t": "radio"}]
    )
    assert naukri_answer == "4.5 Years"


@pytest.mark.parametrize(
    "kind,host",
    [("li_fm", "www.linkedin.com"), ("nk_fm", "www.naukri.com")],
)
def test_js_city_confirmation_answers_yes(js_eval, kind, host):
    (answer,) = js_eval([{"kind": kind, "q": "Are you currently living in Hyderabad?", "t": "radio"}])
    assert answer == "Yes"


@pytest.mark.parametrize(
    "kind",
    ["li_fm", "nk_fm"],
)
def test_js_unknown_tech_yes_no_stays_yes(js_eval, kind):
    (answer,) = js_eval([{"kind": kind, "q": "Do you have experience with Groovy?", "t": "radio"}])
    assert answer == "Yes"


def test_both_js_literals_contain_unknown_tech_guard():
    """Structural parity lock: both JS mirrors must embed the guard."""
    agent_src = (ROOT / "src" / "sentinel" / "agent.py").read_text(encoding="utf-8")
    assert agent_src.count("Unknown-tech years guard (mirrors Python") == 2
    assert agent_src.count("unknownYearsQ") >= 4  # const + use in each literal
    # Python helper the guards mirror.
    assert "_has_unknown_tech_token" in agent_src
