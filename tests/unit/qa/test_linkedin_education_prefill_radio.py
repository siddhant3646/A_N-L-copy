"""
Regression tests for LinkedIn education completion Q&A, radio label extraction,
prefill validation/correction, and QA metrics.
"""

import ast
import asyncio
import json
import os
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from src.patterns.pattern_loader import load_patterns
from src.patterns.pattern_matcher import PatternMatcher
from src.sentinel.agent import SentinelAgent

ROOT = Path(__file__).resolve().parents[3]


def _get_method_js_literal(class_name: str, method_name: str) -> str:
    """Return the main js_code / eval script string from a SentinelAgent method."""
    source = (ROOT / "src" / "sentinel" / "agent.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            for item in node.body:
                if isinstance(item, ast.AsyncFunctionDef) and item.name == method_name:
                    # Pick the longest string constant in the method (the injected JS script)
                    strings = [
                        sub.value
                        for sub in ast.walk(item)
                        if isinstance(sub, ast.Constant) and isinstance(sub.value, str)
                    ]
                    # Also handle f-strings (JoinedStr) for _handle_chatbot_loop
                    best = max(strings, key=len, default="")
                    if len(best) > 2000:
                        return best
                    src_seg = ast.get_source_segment(source, item) or ""
                    return src_seg
    raise AssertionError(f"Could not locate {class_name}.{method_name}")


def _extract_js_block(code: str, start_regex: str) -> str:
    """Extract a JS declaration block matching start_regex using its base indentation."""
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


def _extract_regex_js_block(code: str, start_anchor: str, end_anchor: str) -> str:
    s = code.find(start_anchor)
    if s == -1:
        raise AssertionError(f"Missing JS anchor: {start_anchor}")
    e = code.find(end_anchor, s)
    if e == -1:
        raise AssertionError(f"Missing JS end anchor: {end_anchor}")
    return code[s:e]


def _capture_injected_globals(agent: SentinelAgent) -> str:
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


class TestLinkedInEducationPrefillRadio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_patterns(str(ROOT / "config" / "qa_patterns.json"))
        cls.matcher = PatternMatcher(cls.cfg)
        cls.agent = SentinelAgent()
        cls.scripted_js = _get_method_js_literal("SentinelAgent", "_handle_scripted_fallback").replace("\x08", "\\b")
        cls.chatbot_src = _get_method_js_literal("SentinelAgent", "_handle_chatbot_loop")
        cls.injected_globals_js = _capture_injected_globals(cls.agent)

    def test_python_and_pattern_matcher_education_completion(self):
        cases = [
            ("Have you completed the following level of education: Bachelor's Degree?", "Yes"),
            ("Have you completed the following level of education: Master's Degree?", "No"),
            ("Have you completed the following level of education: High School Diploma?", "Yes"),
            ("Do you hold a B.E., B.Tech., M.E., or M.Tech. degree?", "Yes"),
            ("What is the highest level of education you have completed?", "Bachelor's Degree"),
        ]
        for question, expected in cases:
            ans_py, conf_py = self.agent._fuzzy_match_question(question)
            self.assertEqual(
                ans_py,
                expected,
                f"Python _fuzzy_match_question failed for {question!r}: got {ans_py!r} (conf={conf_py})",
            )

        matcher_cases = [
            ("Have you completed the following level of education: Bachelor's Degree?", "Yes"),
            ("Have you completed the following level of education: Master's Degree?", "No"),
            ("Have you completed the following level of education: High School Diploma?", "Yes"),
            ("What is the highest level of education you have completed?", "Bachelor's Degree"),
        ]
        for question, expected in matcher_cases:
            ans_m, score_m = self.matcher.fuzzy_match(question, input_type="radio")
            self.assertEqual(
                ans_m,
                expected,
                f"PatternMatcher failed for {question!r}: got {ans_m!r} (score={score_m})",
            )

    def test_linkedin_and_naukri_js_fuzzymatch_education_and_strict_prefill(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node runtime not installed")

        li_preamble = _extract_regex_js_block(self.scripted_js, "const KNOWN_PATTERNS =", "const fuzzyMatch =")
        li_fuzzy = _extract_js_block(self.scripted_js, r"const\s+fuzzyMatch\s*=")
        li_is_yn = _extract_js_block(self.scripted_js, r"const\s+isLikelyYesNoQuestion\s*=")
        li_default_no = _extract_js_block(self.scripted_js, r"const\s+shouldDefaultToNo\s*=")

        nk_resolve_dyn = _extract_js_block(self.chatbot_src, r"const\s+resolveDynamic\s*=")
        nk_get_answer = _extract_js_block(self.chatbot_src, r"const\s+getAnswerForPattern\s*=")
        nk_fuzzy = _extract_js_block(self.chatbot_src, r"const\s+fuzzyMatch\s*=")

        test_script = rf"""
const vm = require('vm');

function makeSandbox() {{
    const window = {{
        location: {{ hostname: 'www.linkedin.com', href: 'https://www.linkedin.com/jobs/view/1/' }},
        __SENTINEL_DEBUG__: false
    }};
    const ctx = vm.createContext({{
        window,
        document: {{}},
        console,
        Set,
        Map,
        RegExp,
        Math,
        Array,
        Object,
        String,
        Number,
        Boolean,
        JSON,
    }});
    vm.runInContext({json.dumps(self.injected_globals_js)}, ctx);
    return ctx;
}}

const liCtx = makeSandbox();
vm.runInContext(
    {json.dumps(li_preamble + "\n" + li_fuzzy + "\n" + li_is_yn + "\n" + li_default_no)},
    liCtx
);

const liNormal = vm.runInContext(`({{
    bachelor: fuzzyMatch("Have you completed the following level of education: Bachelor's Degree?"),
    masters: fuzzyMatch("Have you completed the following level of education: Master's Degree?"),
    highschool: fuzzyMatch("Have you completed the following level of education: High School Diploma?"),
    beBtech: fuzzyMatch("Do you hold a B.E., B.Tech., M.E., or M.Tech. degree?"),
    highest: fuzzyMatch("What is the highest level of education you have completed?"),
    strictBachelor: fuzzyMatch("Have you completed the following level of education: Bachelor's Degree?", true),
    strictMasters: fuzzyMatch("Have you completed the following level of education: Master's Degree?", true),
    strictHighSchool: fuzzyMatch("Have you completed the following level of education: High School Diploma?", true),
    strictRaceCond: fuzzyMatch("Can you explain what a race condition is?", true),
    strictIndep: fuzzyMatch("Can you work independently without constant supervision?", true)
}})`, liCtx);

const nkCtx = makeSandbox();
vm.runInContext(`
window.location.hostname = 'www.naukri.com';
const KNOWN_PATTERNS = window.__SENTINEL_PATTERNS__ || {{}};
const KNOWN_PATTERNS_WITH_DEFAULTS = window.__SENTINEL_PATTERNS_WITH_DEFAULTS__ || {{}};
const detectInputType = (chatLayer) => typeof chatLayer === 'string' ? chatLayer : 'radio';
` + {json.dumps(nk_resolve_dyn + "\n" + nk_get_answer + "\n" + nk_fuzzy)}, nkCtx);

const nkRes = vm.runInContext(`({{
    bachelor: fuzzyMatch("Have you completed the following level of education: Bachelor's Degree?", 'radio'),
    masters: fuzzyMatch("Have you completed the following level of education: Master's Degree?", 'radio'),
    highschool: fuzzyMatch("Have you completed the following level of education: High School Diploma?", 'radio'),
    beBtech: fuzzyMatch("Do you hold a B.E., B.Tech., M.E., or M.Tech. degree?", 'radio'),
    highest: fuzzyMatch("What is the highest level of education you have completed?", 'radio')
}})`, nkCtx);

console.log(JSON.stringify({{ liNormal, nkRes }}));
"""
        proc = subprocess.run([node], input=test_script, capture_output=True, text=True)
        self.assertEqual(
            proc.returncode,
            0,
            f"Node fuzzyMatch test failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
        )
        data = json.loads(proc.stdout.strip())
        li = data["liNormal"]
        nk = data["nkRes"]

        self.assertEqual(li["bachelor"], "Yes")
        self.assertEqual(li["masters"], "No")
        self.assertEqual(li["highschool"], "Yes")
        self.assertEqual(li["beBtech"], "Yes")
        self.assertIn("bachelor's degree", li["highest"].lower())
        self.assertEqual(li["strictBachelor"], "Yes")
        self.assertEqual(li["strictMasters"], "No")
        self.assertEqual(li["strictHighSchool"], "Yes")
        self.assertNotIn(li["strictRaceCond"], ("Decline to self-identify", "No"))
        self.assertIsNone(li["strictIndep"])

        self.assertEqual(nk["bachelor"], "Yes")
        self.assertEqual(nk["masters"], "No")
        self.assertEqual(nk["highschool"], "Yes")
        self.assertEqual(nk["beBtech"], "Yes")
        self.assertEqual(nk["highest"], "Bachelor's Degree")

    def test_linkedin_dom_label_extraction_and_prefill_radio_correction(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node runtime not installed")

        li_preamble = _extract_regex_js_block(self.scripted_js, "const KNOWN_PATTERNS =", "const fuzzyMatch =")
        get_input_label_match = re.search(r"const\s+getInputLabelText\s*=\s*[^\n]+;", self.scripted_js)
        assert get_input_label_match, "Missing const getInputLabelText"

        # Extract helpers and sections 3 / 3.1a / 3.1b directly from agent.py
        helpers = [
            li_preamble,
            _extract_js_block(self.scripted_js, r"const\s+fuzzyMatch\s*="),
            _extract_js_block(self.scripted_js, r"const\s+isQuestionText\s*="),
            _extract_js_block(self.scripted_js, r"const\s+extractInputLabelText\s*="),
            get_input_label_match.group(0),
            _extract_js_block(self.scripted_js, r"const\s+findBestRadioMatch\s*="),
            _extract_js_block(self.scripted_js, r"const\s+findBestCustomRadioMatch\s*="),
            _extract_js_block(self.scripted_js, r"const\s+shouldDefaultToNo\s*="),
            _extract_js_block(self.scripted_js, r"const\s+isLikelyYesNoQuestion\s*="),
            _extract_js_block(self.scripted_js, r"const\s+clickInput\s*="),
            _extract_js_block(self.scripted_js, r"const\s+clickCustomRadio\s*="),
            _extract_js_block(self.scripted_js, r"const\s+isInsideExperienceOrEducationEditor\s*="),
            _extract_js_block(self.scripted_js, r"const\s+findSalaryRangeMatch\s*="),
            _extract_js_block(self.scripted_js, r"const\s+findLocationRadioMatch\s*="),
        ]
        prefill_and_radio_sections = _extract_regex_js_block(
            self.scripted_js,
            "// Shared radio helpers: track bot-touched groups across 3 / 3.1a / 3.1b",
            "// 3.2 Handle Checkboxes",
        )

        dom_test_script = rf"""
const vm = require('vm');
const assert = require('assert');

class ClassList {{
    constructor(el) {{ this.el = el; this._set = new Set(); }}
    _syncFromAttr(val) {{
        this._set = new Set((val || '').trim().split(/\s+/).filter(Boolean));
    }}
    contains(c) {{ return this._set.has(c); }}
    add(c) {{ this._set.add(c); this.el._attrs['class'] = Array.from(this._set).join(' '); }}
    remove(c) {{ this._set.delete(c); this.el._attrs['class'] = Array.from(this._set).join(' '); }}
}}

class FakeNode {{
    constructor(nodeType, text) {{
        this.nodeType = nodeType;
        this._text = text || '';
        this.parentNode = null;
        this.parentElement = null;
    }}
    get textContent() {{ return this._text; }}
}}

class FakeElement {{
    constructor(tagName, attrs = {{}}, text = '') {{
        this.nodeType = 1;
        this.tagName = tagName.toUpperCase();
        this._attrs = {{ ...attrs }};
        this.children = [];
        this.childNodes = [];
        this._text = text;
        this.parentNode = null;
        this.parentElement = null;
        this.checked = Boolean(attrs.checked);
        this.disabled = Boolean(attrs.disabled);
        this.shadowRoot = null;
        this.labels = null;
        this.classList = new ClassList(this);
        if (attrs.class) this.classList._syncFromAttr(attrs.class);
        if (text) this.childNodes.push(new FakeNode(3, text));
        this.clicks = 0;
    }}
    append(child) {{
        child.parentNode = this;
        if (child.nodeType === 1) {{
            child.parentElement = this;
            this.children.push(child);
        }}
        this.childNodes.push(child);
        return this;
    }}
    get id() {{ return this._attrs.id || ''; }}
    get name() {{ return this._attrs.name || ''; }}
    get type() {{ return this._attrs.type || ''; }}
    get value() {{ return this._attrs.value !== undefined ? this._attrs.value : ''; }}
    get htmlFor() {{ return this._attrs.for || ''; }}
    get previousElementSibling() {{
        if (!this.parentElement) return null;
        const idx = this.parentElement.children.indexOf(this);
        return idx > 0 ? this.parentElement.children[idx - 1] : null;
    }}
    get nextElementSibling() {{
        if (!this.parentElement) return null;
        const idx = this.parentElement.children.indexOf(this);
        return idx >= 0 && idx + 1 < this.parentElement.children.length ? this.parentElement.children[idx + 1] : null;
    }}
    get innerText() {{
        if (this.children.length === 0) return this._text || '';
        return this.childNodes.map(c => c.nodeType === 3 ? c._text : c.innerText).filter(Boolean).join(' ').replace(/\s+/g, ' ').trim();
    }}
    get textContent() {{
        if (this.children.length === 0) return this._text || '';
        return this.childNodes.map(c => c.textContent).join('');
    }}
    getAttribute(k) {{ return Object.prototype.hasOwnProperty.call(this._attrs, k) ? String(this._attrs[k]) : null; }}
    setAttribute(k, v) {{
        this._attrs[k] = String(v);
        if (k === 'class') this.classList._syncFromAttr(String(v));
        if (k === 'checked') this.checked = true;
    }}
    hasAttribute(k) {{ return Object.prototype.hasOwnProperty.call(this._attrs, k); }}
    _matchesSingle(sel) {{
        sel = sel.trim();
        if (!sel) return false;
        let notPart = null;
        const notIdx = sel.indexOf(':not(');
        if (notIdx !== -1 && sel.endsWith(')')) {{
            notPart = sel.slice(notIdx + 5, -1);
            sel = sel.slice(0, notIdx);
        }}
        if (notPart && this._matchesSingle(notPart)) return false;
        if (!sel) return true;
        // Support simple tag#id.class[attr="val"]
        const tokens = sel.match(/(\[[^\]]+\]|[#.][^\[#.: ]+|^[a-zA-Z0-9_-]+)/g) || [];
        if (!tokens.length) return false;
        for (const tok of tokens) {{
            if (tok.startsWith('.')) {{
                if (!this.classList.contains(tok.slice(1))) return false;
            }} else if (tok.startsWith('#')) {{
                if (this.id !== tok.slice(1)) return false;
            }} else if (tok.startsWith('[')) {{
                const inner = tok.slice(1, -1);
                const eq = inner.indexOf('=');
                if (eq === -1) {{
                    if (!this.hasAttribute(inner)) return false;
                }} else {{
                    const k = inner.slice(0, eq).trim();
                    const v = inner.slice(eq + 1).trim().replace(/^['"]|['"]$/g, '');
                    if (k === 'type') {{
                        if ((this.type || '').toLowerCase() !== v.toLowerCase()) return false;
                    }} else if (this.getAttribute(k) !== v) {{
                        return false;
                    }}
                }}
            }} else {{
                if (this.tagName !== tok.toUpperCase()) return false;
            }}
        }}
        return true;
    }}
    matches(selector) {{
        return selector.split(',').some(part => {{
            const chain = part.trim().split(/\s+/);
            if (!this._matchesSingle(chain[chain.length - 1])) return false;
            let cur = this.parentElement;
            for (let k = chain.length - 2; k >= 0; k--) {{
                while (cur && !cur._matchesSingle(chain[k])) cur = cur.parentElement;
                if (!cur) return false;
                cur = cur.parentElement;
            }}
            return true;
        }});
    }}
    closest(selector) {{
        let cur = this;
        while (cur) {{
            if (cur.matches(selector)) return cur;
            cur = cur.parentElement;
        }}
        return null;
    }}
    querySelectorAll(selector) {{
        const out = [];
        const visit = (node) => {{
            for (const c of node.children) {{
                if (c.matches(selector)) out.push(c);
                visit(c);
            }}
        }};
        visit(this);
        return out;
    }}
    querySelector(selector) {{
        const all = this.querySelectorAll(selector);
        return all.length ? all[0] : null;
    }}
    scrollIntoView() {{}}
    focus() {{}}
    dispatchEvent() {{}}
    click() {{
        this.clicks += 1;
        if (this.tagName === 'INPUT' && this.type === 'radio') {{
            let root = this;
            while (root.parentElement) root = root.parentElement;
            for (const r of root.querySelectorAll('input[type="radio"]')) {{
                if (r.name && r.name === this.name) r.checked = false;
            }}
            this.checked = true;
            return;
        }}
        if (this.tagName === 'LABEL' && this.htmlFor) {{
            let root = this;
            while (root.parentElement) root = root.parentElement;
            const target = root.querySelector('[id="' + this.htmlFor + '"]');
            if (target) target.click();
        }}
        if (this.getAttribute('role') === 'radio') {{
            const parent = this.parentElement;
            if (parent) {{
                for (const s of parent.querySelectorAll('[role="radio"]')) {{
                    s.setAttribute('aria-checked', 'false');
                    s.classList.remove('selected');
                }}
            }}
            this.setAttribute('aria-checked', 'true');
            this.classList.add('selected');
        }}
        const innerInput = this.querySelector('input[type="radio"]');
        if (innerInput) innerInput.click();
    }}
}}

function makeDoc(root) {{
    return {{
        getElementById: (id) => root.querySelector('[id="' + id + '"]'),
        querySelector: (sel) => root.querySelector(sel),
        querySelectorAll: (sel) => root.querySelectorAll(sel),
    }};
}}

function makeSandbox(root) {{
    const window = {{
        location: {{ hostname: 'www.linkedin.com', href: 'https://www.linkedin.com/jobs/view/1/' }},
        __SENTINEL_DEBUG__: false,
        __SENTINEL_SELF_TOUCHED__: new Set(),
        HTMLInputElement: {{ prototype: {{}} }},
        HTMLElement: {{ prototype: {{}} }},
        getComputedStyle: () => ({{ display: 'block', visibility: 'visible', opacity: '1' }}),
    }};
    function FakeEvent(type) {{ this.type = type; }}
    const ctx = vm.createContext({{
        window,
        document: makeDoc(root),
        Event: FakeEvent,
        MouseEvent: FakeEvent,
        PointerEvent: FakeEvent,
        console,
        Set,
        Map,
        RegExp,
        Math,
        Array,
        Object,
        String,
        Number,
        Boolean,
        JSON,
    }});
    vm.runInContext({json.dumps(self.injected_globals_js)}, ctx);
    vm.runInContext(`
const isLinkedIn = true;
const queryAllDeep = (selector, r = document) => (r || document).querySelectorAll(selector);
const formResults = [];
const selfTouchedRadios = window.__SENTINEL_SELF_TOUCHED__;
const inputType = 'radio';
const modal = document.querySelector('.jobs-easy-apply-modal') || {{ querySelectorAll: () => [] }};
` + {json.dumps("\n".join(helpers))}, ctx);
    return ctx;
}}

// 1. DOM label extraction scenarios (SDUI empty span, DIV sibling, aria-labelledby, wrapper label)
(() => {{
    const docRoot = new FakeElement('div');

    // (a) SDUI decorative empty span before <label>
    const wrapA = new FakeElement('div', {{ class: 'fb-text-selectable__option', 'data-test-text-selectable-option': '' }});
    const rA = new FakeElement('input', {{ type: 'radio', id: 'rA1', name: 'gA', value: 'on' }});
    const emptySpan = new FakeElement('span', {{ class: 'visually-hidden' }}, '');
    const lblA = new FakeElement('label', {{ for: 'rA1' }}, 'Yes');
    wrapA.append(rA); wrapA.append(emptySpan); wrapA.append(lblA);
    docRoot.append(wrapA);

    // (b) Sibling DIV label (previous/next sibling)
    const wrapB = new FakeElement('div', {{ class: 'option-row' }});
    const rB = new FakeElement('input', {{ type: 'radio', id: 'rB1', name: 'gB', value: 'on' }});
    const divB = new FakeElement('div', {{}}, 'No');
    wrapB.append(rB); wrapB.append(divB);
    docRoot.append(wrapB);

    // (c) aria-labelledby
    const wrapC = new FakeElement('div');
    const lblSpanC = new FakeElement('span', {{ id: 'lblC_id' }}, "Bachelor's Degree");
    const rC = new FakeElement('input', {{ type: 'radio', id: 'rC1', name: 'gC', value: 'on', 'aria-labelledby': 'lblC_id' }});
    wrapC.append(lblSpanC); wrapC.append(rC);
    docRoot.append(wrapC);

    // (d) Single-input wrapper label
    const lblD = new FakeElement('label', {{}});
    const rD = new FakeElement('input', {{ type: 'radio', id: 'rD1', name: 'gD', value: 'on' }});
    lblD.append(rD); lblD.append(new FakeNode(3, 'Immediately'));
    docRoot.append(lblD);

    const ctx = makeSandbox(docRoot);
    ctx.__inputs = {{ rA, rB, rC, rD }};
    const extracted = vm.runInContext(`({{
        a: getInputLabelText(__inputs.rA),
        b: getInputLabelText(__inputs.rB),
        c: getInputLabelText(__inputs.rC),
        d: getInputLabelText(__inputs.rD),
    }})`, ctx);
    assert.strictEqual(extracted.a, 'yes');
    assert.strictEqual(extracted.b, 'no');
    assert.strictEqual(extracted.c, "bachelor's degree");
    assert.strictEqual(extracted.d, 'immediately');
}})();

// 2. End-to-end prefilled radio handling across Section 3 (fieldset), 3.1a (custom div), 3.1b (standalone)
(() => {{
    const pageRoot = new FakeElement('div');
    const modal = new FakeElement('div', {{ class: 'jobs-easy-apply-modal' }});
    pageRoot.append(modal);

    // Case A (Section 3 fieldset): Bachelor's Degree prefilled to "No" -> should click "Yes" & log validation_error
    const fsBach = new FakeElement('fieldset', {{ 'data-test-form-builder-radio-button-form-component': 'true' }});
    fsBach.append(new FakeElement('legend', {{}}, "Have you completed the following level of education: Bachelor's Degree?*"));
    const optYes1 = new FakeElement('div', {{ class: 'fb-text-selectable__option', 'data-test-text-selectable-option': '' }});
    const rYes1 = new FakeElement('input', {{ type: 'radio', id: 'b1_yes', name: 'q_bachelor', value: 'on' }});
    optYes1.append(rYes1); optYes1.append(new FakeElement('span', {{}}, '')); optYes1.append(new FakeElement('label', {{ for: 'b1_yes' }}, 'Yes'));
    const optNo1 = new FakeElement('div', {{ class: 'fb-text-selectable__option', 'data-test-text-selectable-option': '' }});
    const rNo1 = new FakeElement('input', {{ type: 'radio', id: 'b1_no', name: 'q_bachelor', value: 'on', checked: true }});
    optNo1.append(rNo1); optNo1.append(new FakeElement('span', {{}}, '')); optNo1.append(new FakeElement('label', {{ for: 'b1_no' }}, 'No'));
    fsBach.append(optYes1); fsBach.append(optNo1);
    modal.append(fsBach);

    // Case B (Section 3.1a custom radio div): Bachelor's Degree already prefilled "Yes" -> stays "Yes", source profile_prefilled
    const customContainer = new FakeElement('div', {{ class: 'fb-dash-form-element', 'role': 'radiogroup' }});
    customContainer.append(new FakeElement('span', {{ class: 'fb-dash-form-element__label' }}, "Have you completed the following level of education: Bachelor's Degree?"));
    const crYes = new FakeElement('div', {{ role: 'radio', 'aria-checked': 'true', 'data-test-radio-button': '' }}, 'Yes');
    const crNo = new FakeElement('div', {{ role: 'radio', 'aria-checked': 'false', 'data-test-radio-button': '' }}, 'No');
    customContainer.append(crYes); customContainer.append(crNo);
    modal.append(customContainer);

    // Case C (Section 3.1b standalone radio): Master's Degree prefilled "Yes" -> should click "No" & log validation_error
    const standaloneWrap = new FakeElement('div', {{ class: 'fb-dash-form-element' }});
    standaloneWrap.append(new FakeElement('span', {{ class: 'fb-dash-form-element__label' }}, "Have you completed the following level of education: Master's Degree?"));
    const srYes = new FakeElement('input', {{ type: 'radio', id: 'ms_yes', name: 'q_masters', value: 'on', checked: true }});
    const srYesLbl = new FakeElement('label', {{ for: 'ms_yes' }}, 'Yes');
    const srNo = new FakeElement('input', {{ type: 'radio', id: 'ms_no', name: 'q_masters', value: 'on' }});
    const srNoLbl = new FakeElement('label', {{ for: 'ms_no' }}, 'No');
    standaloneWrap.append(srYes); standaloneWrap.append(srYesLbl); standaloneWrap.append(srNo); standaloneWrap.append(srNoLbl);
    modal.append(standaloneWrap);

    // Case D (Section 3 fieldset): Contextual/bare question should NEVER be overwritten
    const fsBare = new FakeElement('fieldset');
    fsBare.append(new FakeElement('legend', {{}}, 'Visa status'));
    const brOpt1 = new FakeElement('input', {{ type: 'radio', id: 'visa_1', name: 'q_visa', value: 'H1B', checked: true }});
    const brLbl1 = new FakeElement('label', {{ for: 'visa_1' }}, 'H1B');
    const brOpt2 = new FakeElement('input', {{ type: 'radio', id: 'visa_2', name: 'q_visa', value: 'Citizen' }});
    const brLbl2 = new FakeElement('label', {{ for: 'visa_2' }}, 'Citizen');
    fsBare.append(brOpt1); fsBare.append(brLbl1); fsBare.append(brOpt2); fsBare.append(brLbl2);
    modal.append(fsBare);

    // Case E (Section 3 fieldset): PDF resume prefilled artifact should NEVER be overwritten
    const fsPdf = new FakeElement('fieldset');
    fsPdf.append(new FakeElement('legend', {{}}, 'Select resume for this application'));
    const pdf1 = new FakeElement('input', {{ type: 'radio', id: 'pdf_1', name: 'q_pdf', value: 'on', checked: true }});
    const pdf1Lbl = new FakeElement('label', {{ for: 'pdf_1' }}, 'SiddhantSinghResume2026.pdf');
    const pdf2 = new FakeElement('input', {{ type: 'radio', id: 'pdf_2', name: 'q_pdf', value: 'on' }});
    const pdf2Lbl = new FakeElement('label', {{ for: 'pdf_2' }}, 'OldResume.pdf');
    fsPdf.append(pdf1); fsPdf.append(pdf1Lbl); fsPdf.append(pdf2); fsPdf.append(pdf2Lbl);
    modal.append(fsPdf);

    const ctx = makeSandbox(pageRoot);
    const wrappedPass = '(() => {{\n' + {json.dumps(prefill_and_radio_sections)} + '\n}})();';
    vm.runInContext(wrappedPass, ctx);

    // Second pass simulation: touched groups should NOT re-fire or overwrite
    const pass1Len = vm.runInContext('formResults.length', ctx);
    vm.runInContext(wrappedPass, ctx);
    const pass2Len = vm.runInContext('formResults.length', ctx);
    const allResults = vm.runInContext('formResults', ctx);

    assert.strictEqual(rYes1.checked, true, 'Case A should click Yes');
    assert.strictEqual(rNo1.checked, false, 'Case A should uncheck No');
    assert.strictEqual(crYes.getAttribute('aria-checked'), 'true', 'Case B should remain Yes');
    assert.strictEqual(crNo.clicks, 0, 'Case B should not click No');
    assert.strictEqual(srNo.checked, true, "Case C Master's Degree should switch from Yes to No");
    assert.strictEqual(srYes.checked, false);
    assert.strictEqual(brOpt1.checked, true, 'Case D bare/contextual Visa status must remain untouched');
    assert.strictEqual(pdf1.checked, true, 'Case E PDF artifact must remain untouched');
    assert.strictEqual(pass2Len, pass1Len, 'Second pass must skip already-touched radio groups');

    console.log(JSON.stringify({{ results: allResults }}));
}})();
"""
        proc = subprocess.run([node], input=dom_test_script, capture_output=True, text=True)
        self.assertEqual(
            proc.returncode,
            0,
            f"Node DOM test failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
        )
        results = json.loads(proc.stdout.strip().splitlines()[-1])["results"]

        by_q = {}
        for row in results:
            by_q.setdefault(row["question"], []).append(row)

        bach_corr = [
            r for r in results
            if "Bachelor's Degree" in r["question"] and r.get("status") == "validation_error"
        ]
        self.assertEqual(len(bach_corr), 1, f"Expected 1 Bachelor's prefill correction, got: {results}")
        self.assertEqual(bach_corr[0]["source"], "prefill_validation")
        self.assertEqual(bach_corr[0]["selectedOption"].lower(), "yes")
        self.assertEqual([o.lower() for o in bach_corr[0]["options"]], ["yes", "no"])

        bach_ok = [
            r for r in results
            if "Bachelor's Degree" in r["question"] and r.get("source") == "profile_prefilled"
        ]
        self.assertEqual(len(bach_ok), 1, f"Expected 1 custom prefilled Bachelor's row, got: {results}")
        self.assertEqual(bach_ok[0]["selectedOption"].lower(), "yes")
        self.assertTrue(bach_ok[0]["prefilled"])

        masters_corr = [
            r for r in results
            if "Master's Degree" in r["question"] and r.get("status") == "validation_error"
        ]
        self.assertEqual(len(masters_corr), 1, f"Expected 1 Master's prefill correction, got: {results}")
        self.assertEqual(masters_corr[0]["source"], "prefill_validation")
        self.assertEqual(masters_corr[0]["selectedOption"].lower(), "no")

        visa_rows = [r for r in results if r["question"] == "Visa status"]
        self.assertEqual(len(visa_rows), 1)
        self.assertEqual(visa_rows[0]["source"], "profile_prefilled")
        self.assertEqual(visa_rows[0]["selectedOption"].lower(), "h1b")

        pdf_rows = [r for r in results if "Select resume" in r["question"]]
        self.assertEqual(len(pdf_rows), 1)
        self.assertEqual(pdf_rows[0]["source"], "profile_prefilled")

    def test_prefill_corrections_metric_incremented_on_prefill_validation(self):
        agent = SentinelAgent()
        before = agent.metrics.get("prefill_corrections", 0)
        with patch.object(agent, "_log_qa_result"):
            agent._log_qa_entries(
                [
                    {
                        "question": "Have you completed the following level of education: Bachelor's Degree?",
                        "answer": "Yes",
                        "inputType": "radio",
                        "selectedOption": "Yes",
                        "options": ["Yes", "No"],
                        "status": "validation_error",
                        "error": "prefill='No' -> expected='Yes'",
                        "source": "prefill_validation",
                    }
                ]
            )
        self.assertEqual(agent.metrics.get("prefill_corrections"), before + 1)


if __name__ == "__main__":
    unittest.main()
