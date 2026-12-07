# AGENTS.md — Sentinel Project Context

## Project Overview

Sentinel is a Playwright-driven job-application automation bot covering **LinkedIn, Naukri, Instahyre, Hirist, Indeed and Foundit**. It fills application forms, answers screening questions, runs Easy Apply / chatbot / questionnaire flows, and logs every answer it gives or rejects. Q&A is multi-tier: hardcoded intent intercepts in Python → question fingerprints → learned patterns → keyword rules → the JSON pattern corpus (`config/qa_patterns.json`) → question-classifier fallback, with a Gemma LLM (Google AI Studio) as the last resort on Instahyre (every question) and Indeed/Hirist (only when pattern resolution fails). The same JSON corpus is injected into the page for the embedded JS matchers used on LinkedIn/Naukri.

## How to Run

```bash
# Main automation: infinite loop over the task table, then Instahyre
# "intersession" passes until the next cycle starts.
python src/sentinel/run.py

# Bounded run (0 = unbounded, the default)
SENTINEL_MAX_CYCLES=2 python src/sentinel/run.py

# Tests (use .venv/bin/pytest if the venv is not activated)
pytest                              # all tests
pytest tests/unit/qa/               # Q&A-specific tests
pytest --cov=src                    # with coverage
pytest -m "not slow"                # skip slow tests

# CLI utilities (the `sentinel` launcher is not executable: chmod +x it
# or invoke it through Python)
python sentinel stats
python sentinel patterns
python sentinel failures
python sentinel unknown
python sentinel learn
python sentinel export <output-file>

# Live testing
python scripts/run_live_linkedin_test.py
python scripts/test_live_naukri_only.py      # also instahyre/hirist/indeed
```

The runner's task table in `src/sentinel/run.py` currently has **10 active tasks** per cycle: Hirist Application, Foundit Application, Instahyre Inbox Questionnaire, Naukri Application, LinkedIn Application, Instahyre Search, Naukri Employment LWD +15, Naukri Employment LWD +14, Naukri Profile Update, Naukri Early Access. The Indeed task is present but commented out. Between cycles the runner keeps launching Instahyre intersession passes for a random 15-20 minute window.

## Environment Variables

| Variable | Purpose | Example |
|---|---|---|
| `CHROME_USER_DATA` | Chrome user data directory (logged-in profile) | `/Users/siddhant/Library/Application Support/Google/Chrome` |
| `CHROME_EXECUTABLE_PATH` | Chrome/Chromium executable (`src/core/config.py` default is the macOS Chrome) | `/usr/bin/chromium-browser` |
| `GOOGLE_AI_API_KEY` | Google AI Studio API key(s) for Gemma. Comma-separated values are accepted | `AQ.Ab8...` |
| `GOOGLE_AI_API_KEYS` | Same key pool as above; both are merged by `_parse_google_ai_keys()` | `key1,key2` |
| `RESUME_FILE_PATH` | Resume PDF path for LinkedIn Easy Apply | `/Users/siddhant/Desktop/Resume/SiddhantSinghResume2026.pdf` |
| `SENTINEL_PROFILE_DIR` | Persistent seeded Chrome profile used across tasks | `profiles/sentinel_profile` |
| `CHROME_SEED_PROFILE` | Source profile to seed from (defaults to `CHROME_USER_DATA`) | `/Users/.../Google/Chrome` |
| `FORCE_RESEED` | `1/true/yes` forces re-copying the seed profile | `1` |
| `SENTINEL_FOREGROUND_BROWSER` | `1/true/yes` disables macOS background (centered) Chrome mode | `1` |
| `SENTINEL_MAX_CYCLES` | Stop after N cycles (0 = run forever) | `2` |
| `SENTINEL_JS_DEBUG` | Enables JS-side debug logging in injected scripts (`window.__SENTINEL_DEBUG__`) | `1` |

No `.env.example` exists; `.env` is gitignored and loaded by `src/core/config.py` with the stdlib. There is no `HEADLESS` switch: `headless=False` is hardcoded in the runner's `Browser(...)` calls; background mode on macOS runs headed Chrome behind other windows.

## Architecture

### Multi-Tier Q&A System

1. **Hardcoded intercepts (PHASE 0 / 0.05 / 0.1)** inside `SentinelAgent._fuzzy_match_question()` (`agent.py:1386`): skip phrases, skill-aware experience/eligibility gates, and a large block of compliance/intent intercepts (work authorization, salary/CTC, notice/LWD, location, essays). Confidence 0.90-0.99.
2. **Fingerprint matching (PHASE 0.5, `agent.py:2813`)**: `FingerprintMatcher` normalizes questions (stop words + synonym map) and matches the built-in corpus.
3. **Learned patterns (PHASE 0.6, `agent.py:2839`)**: self-healing patterns and the pattern learner, confidence >= 0.5.
4. **Keyword priority rules (PHASE 1, `agent.py:2848`)**: category detection and ordered overrides.
5. **JSON pattern corpus (PHASE 2, `agent.py:3677`)**: `PatternMatcher` over `config/qa_patterns.json` (threshold 0.65), then `_validate_and_retry()`.
6. **Question-classifier fallback (PHASE 3, `agent.py:3692`)**: `QuestionClassifier` smart defaults, confidence >= 0.4.
7. **Gemma LLM fallback**: `GemmaLLMClient` (`llm_client.py`) when the tiers above fail on Instahyre/Indeed/Hirist. Fail-open: returns `None` and the caller continues.

### QA CSV Logging Pipeline

Every answered, skipped, prefilled or rejected question must reach `~/Desktop/sentinel_errors/qa_results.csv`. `SentinelAgent._log_qa_result()` (`agent.py:4340`, public alias `log_qa_result` at 4397) is the single writer; all platforms funnel through it.

| Helper | Purpose |
|---|---|
| `_log_qa_entries()` (`agent.py:4402`) | Writes a list of `{question, answer, inputType/input_type/t, selectedOption/s, options, status, source}` dicts; dedupes repeats per application (keyed on `_current_job_url`) and labels blank answers `status='unknown'` |
| `_log_qa_payload()` (`agent.py:4491`) | Parses a `MARKER\|JSON` string returned by an injected script and feeds `_log_qa_entries()` |
| `_drain_js_qa_log()` (`agent.py:4558`) | Reads and clears the page-side mirror array `window.__SENTINEL_QA_LOG__` |
| `_log_naukri_chatbot_result()` (`agent.py:4517`, called at 15712) | Naukri chatbot answer, `CHATBOT_SKIPPED_QUESTION:` and `CHATBOT_SUBMISSION_ERROR:` rows |
| `_log_question_detailed()` / `_log_all_questions()` / `_log_unknown_question()` | Legacy per-question writers |

Injected page scripts push each answered control into their local `formResults` / `genericResults` array **and** into `window.__SENTINEL_QA_LOG__` (`attachQaLog()` at `agent.py:16958`). `_handle_scripted_fallback` drains that global after every `page.evaluate()` (`agent.py:28817-28818`), so early-exit returns (`LINKEDIN_FORM_STUCK`, `LINKEDIN_INVALID_CARD_REMOVED`) never lose rows. LinkedIn modal cleanup also drains before closing (15988, 16072).

Per-platform call sites: LinkedIn/generic JS → the drain + payload pair in `_handle_scripted_fallback`; Naukri chatbot → `_log_naukri_chatbot_result` in `_handle_chatbot_loop`; Instahyre → 1 site in `_answer_instahyre_questionnaire` (`agent.py:12265`); Hirist → 8 sites in `_hirist_fill_questionnaire` (`agent.py:11565-11828`); Indeed → 3 sites in `_indeed_answer_questions` (`agent.py:10369-10417`); Foundit → `log_qa_result` per question in `_foundit_answer_questionnaire`.

Coverage is locked by `tests/unit/sentinel/test_qa_csv_coverage.py`, `tests/unit/sentinel/test_radio_checkbox_csv.py`, `tests/unit/sentinel/test_linkedin_modal_qa_logging.py`, `tests/unit/platforms/test_hirist_qa_logging_and_console_filtering.py` and `tests/unit/platforms/test_instahyre_gemma_answers.py`.

### Embedded JavaScript

LinkedIn, Naukri and Instahyre form filling use injected JavaScript via `page.evaluate()`. The JS matchers are huge string literals inside `agent.py` (inside `_handle_scripted_fallback`, `agent.py:16890-28831`, and `_handle_chatbot_loop` for Naukri). The pattern tables are injected at runtime from `qa_patterns.json` by `_inject_patterns_once()` (`agent.py:562`): `window.__SENTINEL_PATTERNS__`, `__SENTINEL_PATTERNS_WITH_DEFAULTS__`, `__SENTINEL_SYNONYMS__`, `__SENTINEL_STOPWORDS__`, `__SENTINEL_PROFILE__`, `__SENTINEL_SKILL_YEARS__`, `__SENTINEL_ZERO_SKILL_OVERRIDES__`, `__SENTINEL_GENERIC_SKILLS__`, `__SENTINEL_EXACT_MATCH_KEYS__`. Synthetic taxonomy combinatorics (`exp_*`, `skill_*_hands_on`, ...) are excluded from injection to stay under Chrome CDP payload limits.

### Key Conventions

- `qa_patterns.json` is the single source of truth for Q&A patterns
- `input_type_defaults` in patterns map HTML input types to appropriate answer formats
- Platform detection via `self._current_platform` (Python, `_detect_platform()` at `agent.py:802`) and `window.location.hostname` (JS)
- `profiles/resume.json` is the profile source for `ProfileStore` (name/email/phone required)
- Dynamic placeholders are resolved by `PatternMatcher._resolve_dynamic()` (see below)

## Candidate Profile

Source of truth at runtime: `profiles/resume.json` (via `ProfileStore`) plus hardcoded intercepts in `agent.py` / `llm_client.py`.

| Field | Value |
|---|---|
| Name | Siddhant Singh |
| Email | siddhant3646@gmail.com |
| Phone | +91-7905828880 |
| Location | Bengaluru (Bangalore), Karnataka, India |
| DOB | 17/12/2000 |
| Gender | Male |
| Nationality | Indian |
| Total Experience | 4.5 years (54 months) |
| Current Employer | Everbridge |
| Designation | Software Engineer 2 (SDE-2) |
| Employment Type | Full-time (Permanent) |
| Current CTC | 23 LPA (23,00,000 INR) — 100% Fixed |
| Expected CTC | 30 LPA (30,00,000 INR) — 100% Fixed |
| Notice Period | 15 days (serving notice) |
| Work Authorization | Indian citizen, authorized in India, no sponsorship needed |
| LinkedIn | https://www.linkedin.com/in/siddhant-singh/ (agent/llm_client/pattern corpus); `resume.json` says `/in/siddhant3646/` |
| GitHub | https://github.com/siddhant3646 |
| Portfolio | https://siddhant3646.github.io/Portfolio/ |
| Primary Stack | Java, Spring Boot, React, Node.js, Python, AWS, Kafka, PostgreSQL, MongoDB |
| Education | B.Tech in Computer Science (VIT Bhopal, 2022, 8.51 CGPA) |
| Willing to Relocate | Yes, 100% open |

## Q&A Policy Decisions

These are the current conventions for the pattern corpus (Dec 2026):

- **Marketing/contact opt-ins**: answer Yes (job alerts, newsletters, WhatsApp/SMS updates, recruiter contact). Required terms/privacy/data-processing consents are also Yes.
- **City living / "based in X" confirmations**: answer Yes for any city. The candidate is 100% open to relocation (Nov 28 policy, also implemented in `pattern_matcher._resolve_question_intent` and `QuestionClassifier`). Exception: JS `fuzzyMatch` Pass 5 still defaults non-Bangalore living questions to `No` when nothing else matched.
- **Work authorization**: India → authorized / no sponsorship needed. US/UK/EU/CA/AU → not authorized, **require sponsorship = Yes** in the corpus. Note: `pattern_matcher._resolve_question_intent` (`pattern_matcher.py:510-513`) and JS Pass 5 still force `No` on generic sponsorship prompts; changing the final runtime answer would require a logic change.
- **PII**: the corpus carries real values (name, email, phone, DOB, PAN, address) with `sensitive` / `requires_exact_match` where appropriate; Aadhaar/passport are `NA` (not in the profile).

## Platform-Specific Rules

**Experience policy:** total experience is **4.5 years (54 months)** everywhere. Every platform answers **"4.5 Years"** (numeric controls carry `4.5`) **except LinkedIn**, whose numeric-only fields get a bare **`"4"`** — truncated, never rounded (`Math.round(4.5)` would yield `5`). `QuestionClassifier` defines platform configs only for Naukri, LinkedIn, Instahyre and `default`, so Indeed and Hirist use the `default` 4.5-year values.

### LinkedIn
- Experience as **bare whole numbers**, truncated (`4`, not `4.5` or `5`)
- Salary as **raw INR** (2300000 / 3000000)
- Notice as **days** (15)
- Form filling via injected JS with 6-pass `fuzzyMatch`

### Naukri
- Experience as **"4.5 Years"** (numeric controls `4.5`)
- Salary as **raw INR** (2300000 / 3000000)
- Chatbot-based Q&A flow with input-type-aware `fuzzyMatch`, plus recommended-jobs Easy Apply handled by the generic JS

### Instahyre
- Experience as **"4.5 Years"** (numeric years fields keep one decimal: `4.5`)
- LLM (Gemma) based answering for the questionnaire
- CTC as **"23 LPA" / "30 LPA"**
- Angular scope manipulation for form interaction

### Indeed
- Experience as **"4.5 Years"**; numeric controls extract the bare number (`4.5`)
- Salary as **raw INR** (2300000 / 3000000)
- Iframe/SmartApply flow; Gemma only when pattern resolution fails

### Hirist
- Experience as **"4.5 Years"**; numeric controls carry `4.5`
- Salary as **raw INR** (2300000 / 3000000)
- **Applies to all jobs** — no experience-range or senior/executive title filtering. `_handle_hirist_apply_task()` clicks apply for every collected job link.
- Gemma only when pattern resolution fails

### Foundit
- Experience as **"4.5 Years"** (numeric controls `4.5`); default `QuestionClassifier` config
- In-site apply is a **single API call** (`POST /job-detail/api/jobApply`, body `{"job":{"jobId":...}}`) triggered by `#applyBtn.jobMainInfoCard__applyButton`; `#applyBtn` is duplicated in the similar-jobs carousel, always scope it
- Popups before submit: **Screen Questionnaire** (`applyJobLogic__*`; radio/checkbox/select/textarea; Apply disabled until every answer is filled), **Manage Profile** (exactly one active profile), identity form (name/email/mobile → `jobApplyAOR`), Profile not found
- Applied marker: `.applyJob__btn--applied`, text `Applied`/`Application Sent`, `/applied-success`, or the entry in `Dashboard → Applied jobs` (`/seeker/dashboard?activeTab=applied`)
- External-ATS jobs show "This job is posted on the external site" → skip
- Job links open a **new tab**; the handler navigates in place (the runner popup allowlist also covers foundit)
- Per-job apply only, capped by `FOUNDIT_MAX_APPLICATIONS` (default 15, also the attempt cap); search URL via `FOUNDIT_SEARCH_URL`

## Q&A Matching Flow (Complete)

Entry point: `SentinelAgent._fuzzy_match_question()` at `agent.py:1386`

```
PHASE 0: Skip Patterns (line 1399)
  Detects skip/restart phrases → returns ('', 1.0)
  Keywords: 'skip this question', 'try again', 'restart conversation', ...
  ↓
PHASE 0.05: Skill-aware experience & eligibility gates (line 1410)
  - 0-5 self-rating scales → 3 for AI topics, else 4
  - CTC threshold gate (_answer_ctc_threshold_gate)
  - Experience threshold gate (_answer_experience_threshold_gate)
  - Zero-skill yes/no (_answer_zero_skill_yes_no) with a strong-pattern deferral
  - Skill-years resolution: unknown tech → total experience (4.5),
    zero domains (product manager, SAP, Oracle ERP, ...) → 0
  ↓
PHASE 0.1: Critical Compliance & Specific Intent Intercepts (line 1494)
  Large hardcoded block (agent.py:1494-2812), confidence 0.95-0.99:
  - Conflict of interest / cooling period / non-compete / disciplinary → 'No'
  - Address → 'Bengaluru, Karnataka, India'
  - Scalable backend system / REST APIs in Spring Boot → long technical answers
  - Resume attachment → portfolio URL
  - Academic eligibility / shift flexibility → 'Yes'
  - Pronouns → 'He/Him/His'
  - Work authorization / ex-employee / relocation → platform-aware values
  ↓
PHASE 0.5: Fingerprint Matching (line 2813)
  FingerprintMatcher normalizes and matches question variations.
  Resolves dynamic values; validates via detect_expected_format() + validate_answer().
  ↓
PHASE 0.6: Learned Pattern Matching (line 2839)
  Self-healing patterns + pattern learner. Threshold: confidence >= 0.5
  ↓
PHASE 1: Keyword-based Priority Matching (line 2848)
  Category detection variables (verified):
  - is_salary_question, is_experience_question, is_notice_question
  - is_rating_question, is_yes_no_proficiency, is_project_count
  - is_tech_question, is_dsa_question, is_location_question
  - is_lwd_question, is_joining_availability, is_country_question
  Ordering constraints that must hold:
  - Yes/No proficiency BEFORE rating (else "Strong proficiency in Java?" → 9)
  - Compound CTC before current-only/expected-only
  - LWD date before notice period; "days left" returns the day count
  ↓
PHASE 2: JSON Pattern Fuzzy Matching (line 3677)
  PatternMatcher over qa_patterns.json (3 tiers), then _validate_and_retry().
  ↓
PHASE 3: Smart Category Fallback (line 3692)
  QuestionClassifier defaults. Threshold: confidence >= 0.4
  ↓
FINAL: Return (None, best_score) (line 3709)
```

### JS-Side FuzzyMatch

#### Naukri Chatbot (inside `_handle_chatbot_loop`, agent.py:13192; `fuzzyMatch` defined at 13234, called at 14026)
1. `detectInputType(chatLayer)` decides text/select/radio/checkbox/date/button before matching
2. Pre-check intercepts (compliance, PII, location, salary, notice, education, ...)
3. Pattern matching: sorts keys by length (descending), exact → substring → normalized match with collision detection
4. Post-match: Yes/No override, numeric exclusion, negative-indicator checks

#### LinkedIn / generic form (inside `_handle_scripted_fallback`, agent.py:16890; `fuzzyMatch` defined at 17247)
6-pass matching:
| Pass | Line | Description |
|---|---|---|
| 1 | 17589 | Exact match (highest priority) |
| 2 | 17595 | Substring match with anti-collision guards |
| 3 | 17624 | Contains-words match (all significant words) |
| 4 | 17653 | Keyword overlap (score threshold 0.35) |
| 5 | 17679 | Smart type-based defaults (safety net) |
| 6 | 17892 | Platform-specific overrides (post-match disambiguation) |

## Platform Internals

### LinkedIn Form Filling (`_handle_scripted_fallback`, line 16890)

1. **Pattern Injection**: `_inject_patterns_once()` (line 562) injects the JSON corpus as `window.__SENTINEL_PATTERNS__` / `__SENTINEL_PATTERNS_WITH_DEFAULTS__` via `page.evaluate()` (skipped on Instahyre/Hirist/Indeed/profile pages)
2. **Form Detection**: Detects Easy Apply modal, iterates form sections
3. **Input Handling**:
   - **Radio buttons**: matches label text against patterns, selects best option
   - **Checkboxes**: clicks when the answer is affirmative
   - **Select dropdowns**: matches option text, handles numeric ranges
   - **Text/Textarea**: fills with the pattern answer
   - **Number inputs**: extracts the numeric value
4. **6-Pass FuzzyMatch**: see above
5. **Platform Overrides**: LinkedIn-specific transformations (whole-number experience, raw INR salary)

### Naukri Chatbot (`_handle_chatbot_loop`, line 13192)

1. **Chatbot Detection**: waits for `chatbot_DrawerContentWrapper`
2. **Question Extraction**: reads question text from the chatbot DOM
3. **Input-Type-Aware fuzzyMatch**: detects control type before matching
4. **Answer Injection**: fills the answer into the chatbot input
5. **Iteration**: loops through chatbot questions until completion
6. **Post-Apply Navigation**: handles the post-apply redirect (`_handle_naukri_post_apply`, line 13071)
7. **Platform Overrides**: Naukri formatting ("4.5 Years", raw INR)

### Instahyre (`_answer_instahyre_questionnaire`, line 12003)

1. **Angular Scope Manipulation**: reads/writes form data through Angular scopes
2. **LLM Integration**: Gemma answers questionnaire questions (`agent.py:12203`)
3. **Questionnaire Flow**: iterates questionnaire sections
4. **Acknowledgment Flow**: `_send_instahyre_ack` (line 12658) handles the acknowledgement message
5. **Submission**: submits the completed questionnaire

Inbox flow: `_handle_instahyre_inbox_task()` (line 8002) opens message cards, fills the questionnaire, sends the ack, and stops when the first card already has the ack.

### Hirist (`_hirist_fill_questionnaire`, line 11522)

`_handle_hirist_apply_task()` (line 10648) collects every job link, clicks apply, scans the questionnaire (`_hirist_scan_questionnaire`, 11034), resolves options (`_hirist_pick_option`, 11234) and fills controls. Gemma is consulted only when pattern resolution fails (lines 11601, 11749).

### Indeed (`_indeed_answer_questions`, line 10234)

`_handle_indeed_apply_task()` (line 8966) drives search, Easy-apply filtering, job cards and the SmartApply frame. Text/radio/checkbox/select setters live at 10430/10488/10555/10611; Gemma is consulted on unresolved questions (line 10359).

### Task dispatch

`SentinelAgent.run()` (`agent.py:5330`) is a 120-step loop (`MAX_STEPS_DEFAULT`) that dispatches: Instahyre inbox → Indeed → Hirist → Naukri profile-update / employment-LWD / early-access handlers → otherwise `_handle_scripted_fallback()` (LinkedIn, Naukri jobs, Instahyre search).

---

## qa_patterns.json Schema

**File:** `config/qa_patterns.json` (~75 MiB / 78,518,528 bytes, 1,327,589 lines, 67,861 pattern groups, 227,871 question variants)

### Top-Level Structure

```json
{
  "version": "3.0",
  "description": "...",
  "platform_defaults": { "naukri": {...}, "linkedin": {...}, "instahyre": {...}, "indeed": {...}, "hirist": {...} },
  "platform_specific_rules": { "naukri": {...}, "linkedin": {...}, "instahyre": {...}, "indeed": {...}, "hirist": {...} },
  "patterns": { ... },
  "categories": { ... },
  "learning": { "enabled": true, "auto_learn_threshold": 0.8, ... }
}
```

Only `patterns` is read by the code. `platform_defaults`, `platform_specific_rules`, `categories` and `learning` are metadata/docs and are currently not consumed by any Python or JS path.

### Pattern Entry Fields

| Field | Type | Required | Description | Entries |
|---|---|---|---|---|
| `patterns` | `string[]` | Yes | Question text variants (lowercased) for fuzzy matching | 67,861 |
| `category` | `string` | Yes | Classification label (see categories below) | 67,861 |
| `default` | `string` | Yes | Default answer (static or dynamic placeholder) | 67,861 |
| `priority` | `number` | Yes in practice | Match priority (higher = matched first, range 2-20) | 67,861 |
| `input_type_defaults` | `object` | Yes in practice | Maps HTML input types → answer formats | 67,861 |
| `negative_patterns` | `string[]` | No | Substrings that disqualify this pattern | 13,070 |
| `platform_overrides` | `object` | No | Per-platform answer overrides | 189 |
| `requires_exact_match` | `boolean` | No | No substring/fuzzy matching allowed (PII/sensitive) | 110 |
| `numeric_default` | `string` | No | Numeric-only answer (e.g. "23" for salary) | 87 |
| `sensitive` | `boolean` | No | Contains PII (phone, email, DOB, PAN, passport) | 61 |
| `note` | `string` | No | Human-readable documentation | 59 |
| `inr_default` | `string` | No | Raw INR value (e.g. "3000000") | 12 |
| `lpa_default` | `string` | No | LPA value (e.g. "30") | 12 |
| `dynamic_answer` | `boolean` | No | Answer computed at runtime | 8 |
| `requires_context` | `boolean` | No | Needs platform context to resolve | 2 |
| `format` | `string` | No | Expected answer format (e.g. "mm/dd/yyyy") | 1 |

### Input Type Keys

Six keys are present on every pattern: `text`, `textarea`, `radio`, `select`, `checkbox`, `number`.

Optional keys (16 distinct keys in total): `text_inr` (499), `text_lpa` (495), `date` (49), `select-education` (33), `select-location` (26), `tel` (12), `select-aggressive` (8), `button` (5), `numeric` (2), `select-ctc` (1). `button` aliases to `radio` and `numeric` to `number` in `input_type_sanitizer.INPUT_TYPE_ALIASES`.

### All 27 Categories

| Category | Count |
|---|---|
| `skills` | 52,407 |
| `experience` | 12,492 |
| `preference` | 558 |
| `soft_skills` | 308 |
| `location` | 292 |
| `yes_no` | 258 |
| `availability` | 224 |
| `education` | 213 |
| `salary` | 196 |
| `personal_info` | 163 |
| `compliance` | 158 |
| `notice_period` | 120 |
| `employment` | 107 |
| `work_authorization` | 87 |
| `technical` | 73 |
| `work_mode` | 46 |
| `technical_screening` | 46 |
| `data_consent` | 35 |
| `screening` | 28 |
| `self_identification` | 25 |
| `behavioral` | 15 |
| `role` | 3 |
| `skip` | 2 |
| `leadership` | 2 |
| `work` | 1 |
| `compensation` | 1 |
| `personal` | 1 |

The top-level `categories` metadata section only defines 17 of these (with `smart_fallback` flags); the remaining categories have no metadata and fall back to `QuestionClassifier` behavior in code.

### Dynamic Placeholders

Resolved by `PatternMatcher._resolve_dynamic()`:

| Placeholder | Meaning |
|---|---|
| `__DYNAMIC_TODAY_US__` | Today as MM/DD/YYYY |
| `__DYNAMIC_TODAY_ISO__` | Today as YYYY-MM-DD |
| `__DYNAMIC_TODAY__` | Today as DD/MM/YYYY |
| `__DYNAMIC_TODAY_TEXT__` | Today as "05 Dec 2026" |
| `__DYNAMIC_TODAY_DDMMYYYY__` | Today as DDMMYYYY |
| `__DYNAMIC_LWD__` | Last Working Day (today + 15 days) as "05 Dec 2026" |
| `__DYNAMIC_LWD_ISO__` | LWD as YYYY-MM-DD |
| `__DYNAMIC_LWD_DDMMYYYY__` | LWD as DDMMYYYY |
| `__DYNAMIC_LWD_SHORT__` | LWD as "05-Dec-26" |
| `__DYNAMIC_START_DATE__` | Start date (today + 15) as DD/MM/YYYY |
| `__DYNAMIC_START_DATE_US__` | Start date as MM/DD/YYYY |

### Example Entries

**Minimal:**
```json
"some_pattern": {
  "patterns": ["question text variant"],
  "category": "skills",
  "default": "Yes"
}
```

**Full:**
```json
"current_salary": {
  "patterns": ["ctc", "gross current salary"],
  "category": "salary",
  "default": "23 LPA",
  "numeric_default": "23",
  "priority": 7,
  "negative_patterns": ["expected ctc", "expected salary"],
  "input_type_defaults": {
    "radio": "23",
    "select": "23 LPA",
    "text": "23 LPA",
    "number": "23",
    "text_inr": "2300000",
    "textarea": "23 LPA",
    "checkbox": "Yes"
  }
}
```

---

## How to Add QA Patterns

**When to add:** when a question is answered incorrectly (found in `qa_results.csv`) or falls through as `missing_pattern`.

### Step-by-Step Process

1. **Identify the question** from `qa_results.csv` or `failure_log.jsonl`
2. **Create a unique pattern ID** (snake_case, descriptive)
3. **Add question variants** to `patterns` (lowercased, multiple phrasings)
4. **Set category** (one of the 27 categories)
5. **Set default answer** (platform-appropriate format)
6. **Add `input_type_defaults`** for the relevant controls (all six core keys is the house style)
7. **Set priority** (2-20, higher = matched first)
8. **Add `negative_patterns`** if the pattern could over-match
9. **Validate JSON** and run the input-type audit:
   ```bash
   python -m json.tool config/qa_patterns.json > /dev/null
   python scripts/audit_qa_input_types.py
   ```
10. **Run tests** before committing

### Naming Conventions

- Pattern IDs: `snake_case`, descriptive (e.g., `current_salary`, `experience_domain_specific`)
- Patterns array: lowercase, no punctuation, multiple variants
- Categories: reuse an existing category when possible

### Priority Guidelines

| Priority | Use Case |
|---|---|
| 2-5 | Generic/broad patterns (experience, location) |
| 6-10 | Standard patterns (salary, notice period) |
| 11-15 | Specific technical patterns |
| 16-20 | Highly specific/technical explanations |

### Field Usage Guide

| Field | When to Use |
|---|---|
| `requires_exact_match: true` | PII, sensitive data, self-identification (prevents fuzzy matching) |
| `sensitive: true` | Phone, email, DOB, PAN, passport (controls logging/redaction) |
| `negative_patterns` | Broad patterns that could steal matches (e.g. "experience" excluding "java experience") |
| `platform_overrides` | When the answer differs by platform |
| `dynamic_answer: true` | When the answer is computed at runtime (dates) |
| `numeric_default` | When the form expects a pure number (e.g. "23" for salary) |
| `inr_default` | Raw INR value (e.g. "2300000") |
| `lpa_default` | LPA value (e.g. "23") |

### Complete Example

```json
"java_spring_boot_experience": {
  "patterns": [
    "experience in java spring boot",
    "java spring boot experience",
    "how many years of java spring boot",
    "years of experience in java spring boot"
  ],
  "category": "experience",
  "default": "4.5 Years",
  "priority": 12,
  "negative_patterns": ["salary", "notice period"],
  "input_type_defaults": {
    "radio": "4.5",
    "select": "4.5 Years",
    "text": "4.5 Years",
    "number": "4.5",
    "textarea": "4.5 Years of experience in Java Spring Boot",
    "checkbox": "Yes"
  }
}
```

### Testing After Adding

```bash
pytest tests/unit/qa/ -v
```

Add a test in `tests/unit/qa/test_qa_*.py` if the pattern is critical. Existing audits (`test_qa_csv_audit_dec04_r2.py`, `test_input_type_defaults_matrix.py`) replay real CSV rows and validate the whole corpus.

---

## File-by-File Guide

### Core Application

| File | Lines | Purpose |
|---|---|---|
| `src/sentinel/agent.py` | 28,831 | Core `SentinelAgent` class (139 methods). Q&A tiers (`_fuzzy_match_question`), platform handlers, embedded JS (`_handle_scripted_fallback` spans 16890-28831), CSV logging |
| `src/sentinel/run.py` | 1,585 | Runner. `Browser` class (Chrome lifecycle, CDP background mode, profile seeding), `main()` task table + cycle/intersession loop |
| `src/sentinel/prompts.py` | 472 | Task prompts: `COMMON_CONTEXT`, `NAUKRI_JOB_APPLY_TASK`, `LINKEDIN_JOB_APPLY_TASK`, `INSTAHYRE_*`, `HIRIST_JOB_APPLY_TASK`, `INDEED_JOB_APPLY_TASK`, LWD task builder |
| `src/sentinel/cli.py` | 410 | Learning-analytics CLI (`stats`, `patterns`, `failures`, `unknown`, `learn`, `export`) |
| `src/sentinel/schemas.py` | 28 | `ManagerIntent`, `ActionResult`, `SentinelState` dataclasses |

### Q&A & Pattern Matching

| File | Lines | Purpose |
|---|---|---|
| `config/qa_patterns.json` | 1,327,589 | Single source of truth for Q&A. 67,861 groups / 227,871 variants across 27 categories |
| `src/patterns/pattern_matcher.py` | 1,512 | `PatternMatcher`: 3-tier matching (exact/substring, category-scoped, global fuzzy) with `difflib.SequenceMatcher` (threshold 0.65), normalization (C++ → cpp, C# → csharp), negative patterns, intent resolution, dynamic markers |
| `src/patterns/pattern_loader.py` | 373 | `load_patterns()` (mtime-cached), `validate_patterns()`, `PatternLoader` class |
| `src/patterns/input_aware_resolver.py` | 740 | `InputAwareResolver`, `Option`, `MatchResult`, `NumericRangeMatcher`, `OptionExtractor`. Maps answers to available options (ranges, synonyms, notice/CTC logic) |
| `src/patterns/input_type_sanitizer.py` | 2,090 | `sanitize_answer` / `sanitize_answer_structural`, `build_input_type_defaults`, intent detection, PII detection, candidate constants. Makes answers structurally safe per control type |
| `src/patterns/answer_validator.py` | 169 | `AnswerValidator`: category-specific validation (salary/experience must have numbers, notice ≤ 12 months, location not a number). `fix()` auto-corrects |
| `src/patterns/enhanced_answer_validator.py` | 172 | `EnhancedAnswerValidator`: platform format rules + option-aware validation on top of the base validator |

### Candidate Profile & Config

| File | Lines | Purpose |
|---|---|---|
| `src/core/config.py` | 46 | Loads `.env` (stdlib, no python-dotenv). Exports `CHROME_USER_DATA`, `CHROME_EXECUTABLE_PATH`, `GOOGLE_AI_API_KEY(S)`, `RESUME_FILE_PATH` |
| `src/core/profile_store.py` | 88 | `ProfileStore`: loads `profiles/resume.json`, validates name/email/phone, dotted-path accessor, `to_js_dict()` for JS injection |
| `profiles/resume.json` | — | Candidate profile data (gitignored). Runtime source of truth for personal info |

### Intelligence & Learning

| File | Lines | Purpose |
|---|---|---|
| `src/sentinel/self_healing.py` | 499 | `FailureLogger`, `LearnedPattern`, `RecoveryEngine`, `SelfHealingMatcher`. Logs failures to `failure_log.jsonl`, persists learned patterns, recovery strategies |
| `src/sentinel/question_classifier.py` | 915 | `QuestionClassifier`: keyword/regex categorization, platform configs, smart defaults, option-aware answers |
| `src/sentinel/question_fingerprint.py` | 1,026 | `FingerprintMatcher`, `SuccessTracker`, `detect_expected_format`, `validate_answer`, `SYNONYM_MAP`, `STOP_WORDS`. LRU-cached fingerprints, stats capped at 20k entries |
| `src/sentinel/llm_client.py` | 841 | `GemmaLLMClient`: Google AI Studio REST client, dynamic model discovery, fallback chain, key rotation, capped backoff, fail-open. `get_candidate_facts()` builds the candidate factsheet |

### Browser & Session Management

| File | Lines | Purpose |
|---|---|---|
| `src/sentinel/session_manager.py` | 103 | `SessionManager`: page crash/inactivity tracking, reload/re-navigate recovery, max 3 crashes |
| `src/sentinel/ui_error_detector.py` | 723 | `UIErrorDetector` + `UIErrorRecovery`: per-platform validation/modal error detection, `ErrorType` enum, ARIA invalid checks, recovery suggestions |
| `src/sentinel/rate_limiter.py` | 78 | `RateLimiter`: per-platform delays (Naukri 1.5s, LinkedIn 2.0s, Instahyre 1.5s), exponential backoff capped at 60s, jitter |
| `src/sentinel/human_behavior.py` | 396 | Human-like mouse movement (bezier), scrolling, clicking, typing, input resync, random delays |
| `src/sentinel/form_state_validator.py` | 106 | `FormStateValidator`: before/after form snapshots, expected-change and required-field validation |

### Scripts

| File | Purpose |
|---|---|
| `scripts/import_qa_results.py` | Imports QA results from CSV into qa_patterns.json |
| `scripts/repair_qa_patterns.py` | Repairs/validates qa_patterns.json structure |
| `scripts/audit_qa_input_types.py` | Audits every pattern's `input_type_defaults` for control incompatibilities |
| `scripts/generate_50k_patterns.py` + `scripts/taxonomy_data.py` | Generates the synthetic tech × feature pattern families (571 technologies × 25 features × 5 families) |
| `scripts/run_live_linkedin_test.py` | Live LinkedIn form-filling test |

### Tests

| Directory | Files | Purpose |
|---|---|---|
| `tests/unit/qa/` | 76 | Q&A-specific unit tests (CSV audits, input-type matrix, JS parity, ...) |
| `tests/unit/platforms/` | 25 | LinkedIn/Naukri/Instahyre/Hirist/Indeed handlers |
| `tests/unit/sentinel/` | 10 | Agent-level components (CSV coverage, radio/checkbox, modal logging, LLM, session) |
| `tests/unit/patterns/` | 6 | Pattern loader/matcher/validator/resolver |
| `tests/unit/browser/` | 3 | Browser background mode + human behavior |
| `tests/unit/core/` | 3 | Config + profile store |
| `tests/unit/` (root) | 3 | Infrastructure + experience-radio enhancements |
| `tests/integration/` | 2 | Pattern pipeline integration |

Test configuration: `pytest.ini` (asyncio auto mode, `--tb=short`, `--strict-markers`), markers: `unit`, `integration`, `slow`.

---

## Debugging Guide

### Runtime Artifacts (`~/Desktop/sentinel_errors/`)

| File | Contents |
|---|---|
| `qa_results.csv` | Every answered/prefilled/skipped/rejected question. Columns: `timestamp, platform, url, question, answer, input_type, options, selected_option, confidence, status, error_message, source, job_id_or_url` |
| `failure_log.jsonl` | Structured failures (see below) |
| `learned_patterns.json` | Persisted `LearnedPattern` store |
| `pattern_stats.json` | `SuccessTracker` per-fingerprint/answer statistics |
| `unknown_questions.log` | Questions no tier could answer |
| `all_questions.log` | Legacy full question log |
| `metrics.jsonl` | Per-task metrics written by `_save_metrics()` |
| Screenshots / HTML dumps | Captured on failures |

### Analyzing qa_results.csv

```bash
# Rows with no answer
awk -F',' '$5==""' ~/Desktop/sentinel_errors/qa_results.csv | head

# Status and source distributions
python3 - <<'PY'
import csv, collections
rows = list(csv.DictReader(open('/Users/siddhant/Desktop/sentinel_errors/qa_results.csv')))
print(collections.Counter(r['status'] for r in rows).most_common())
print(collections.Counter(r['source'] for r in rows).most_common(10))
PY
```

### Common Error Patterns

| Symptom | Cause | Fix |
|---|---|---|
| Experience question returns "9" | Yes/No proficiency question matched rating check | Ensure `is_yes_no_proficiency` is checked BEFORE `is_rating_question` in PHASE 1 |
| CTC question returns only expected | Compound CTC pattern missing | Add the compound pattern (e.g. "current & expected ctc") to both JSON and JS handlers |
| Experience question returns "5" | `project_count` or `rating_scale_dsa` matched | Add `negative_patterns` like "years of experience", "how many years" |
| LinkedIn form skips a field | Shadow DOM not traversed | Use `queryDeep`/`queryAllDeep` |
| Naukri chatbot stuck | Modal not detected | Check for `chatbot_DrawerContentWrapper` |
| Template leak (`{{TECH_EXP_YEARS}}`) | Fingerprint match returned early before post-processing | Always apply post-processing on early-return paths |
| Pattern never wins | An exact-match or higher-priority pattern owns the question | Inspect with `matcher.get_all_matches(question)` |

### Environment Variables for Debugging

| Variable | Purpose |
|---|---|
| `SENTINEL_JS_DEBUG=1` | Enable JS-side debug logging (`window.__SENTINEL_DEBUG__`) |
| `SENTINEL_FOREGROUND_BROWSER=1` | Show Chrome in the foreground (disable background mode) |

### Failure Log

`~/Desktop/sentinel_errors/failure_log.jsonl` — one `FailureRecord` per line:
```json
{
  "timestamp": "2026-03-02T10:30:00",
  "question": "How many years of Java experience?",
  "attempted_answer": "9",
  "input_type": "radio",
  "options": ["Yes", "No"],
  "platform": "linkedin",
  "url": "https://www.linkedin.com/jobs/...",
  "error_type": "input_mismatch",
  "fingerprint": "a1b2c3d4e5f6g7h8"
}
```

---

## Git & Workflow

### Commit Conventions

Mixed style (no strict enforcement):
- **Imperative mood** (dominant): "Add unit tests for QA updates", "Refactor Instahyre task prompts"
- **Conventional Commits** (some): `feat:`, `fix:`, `refactor:` prefixes
- Multi-part messages separated by semicolons
- No issue/ticket references

### Branch Strategy

Single-branch development. The current checkout is `main`; older notes refer to `master` (local) / `main` (remote). No feature branches.

### Key Lessons Learned

1. **Template resolution at EVERY return path** — `{{TECH_EXP_YEARS}}` leaked because fingerprint matching returned early before post-processing.
2. **Never use `data-view-name` as a unique identifier** — identical across all cards. Use truly unique attributes (numeric IDs, href paths).
3. **Adding parent elements as card selectors creates hidden duplicates** — target the element carrying data attributes, not its parent wrapper.
4. **`querySelector` on `queryAllDeep` results may miss nested elements** — use `.closest('li')?.querySelector(...)` as fallback.
5. **Pattern edits belong in the JSON** — the JS matchers receive the corpus from `qa_patterns.json` at runtime; hardcoded JS fallbacks only matter for paths that run before pattern injection.

---

## Common Pitfalls (Critical)

1. **Yes/No proficiency before rating** — "Strong proficiency in Java?" must answer "Yes", not "9". The `is_yes_no_proficiency` check MUST come before `is_rating_question` in PHASE 1.

2. **Compound CTC patterns** — "current and expected CTC" must return both values, not just expected.

3. **Negative patterns on broad matchers** — `project_count` and `rating_scale_dsa` need `negative_patterns` like "years of experience", "how many years".

4. **Platform-specific formatting** — only LinkedIn wants whole numbers (truncated `4`); the other platforms want `"4.5 Years"` (numeric controls `4.5`); Instahyre wants LPA strings (23 LPA). Always check `self._current_platform`.

5. **JSON → JS sync is automatic; embedded fallbacks are not** — new patterns reach the JS via `_get_patterns_for_js()`. If you change hardcoded JS heuristics, mirror them in both the LinkedIn/universal literal and the Naukri chatbot literal.

6. **Dynamic placeholders** — use `__DYNAMIC_*__` markers (see the table above) for date fields; they are resolved by `_resolve_dynamic()`.

7. **Shadow DOM** — LinkedIn uses Shadow DOM extensively. Always use `queryDeep`/`queryAllDeep`.

8. **React state desync** — after filling a field, React state may not update. Use the backspace-and-retype protocol (`resync_input_state` in `human_behavior.py`) with the native value setter + manual event dispatch.

9. **Bare tech-name triggers steal how-to questions** — `"spring boot"` as a trigger makes `springboot_experience` win on "How do you test and verify Spring Boot dependency injection in CI/CD?". `PatternMatcher._resolve_question_intent()` keeps an open-ended carve-out (`is_procedural_q`) so such prompts get an essay on text/textarea and `"Yes"` on radio/checkbox; rating prompts are excluded so they stay numeric.

10. **Every fill path must emit a CSV row** — a new platform handler that returns without calling `_log_qa_result()` (or `_log_qa_entries()` for a JS payload) silently drops the audit trail. Failed clicks and rejected fills belong in the CSV too, with `status='validation_error'`.

11. **Input-type audit is a test gate** — `tests/unit/qa/test_input_type_defaults_matrix.py` audits all 67k patterns. A new pattern with `radio: "Yes"` on a numeric default, a bogus `number`, or a list value on a checkbox will fail the suite. Run `python scripts/audit_qa_input_types.py` after bulk edits.

---

## Known Inconsistencies (Audit 2026-12-07)

Documented, not fixed (logic changes are out of scope for pattern work):

1. **`platform_defaults` / `platform_specific_rules` in `qa_patterns.json` are unused metadata** and disagree with the code: e.g. Instahyre/Indeed/Hirist experience `numeric_only "4"` (the classifier returns 4.5 Years for Instahyre and the default 4.5 Years for Indeed/Hirist), and LinkedIn notice example `7` (code uses 15).
2. **`profiles/resume.json`** has `personal.location = Bengaluru` but its Everbridge work-history entry says `Noida`; `agent.py`/`llm_client.py` use Bangalore/Bengaluru.
3. **LinkedIn URL** differs: `/in/siddhant-singh/` in `agent.py`, `llm_client.py` and the corpus vs `/in/siddhant3646/` in `resume.json`.
4. **Academic percentages** differ across sources: corpus/matcher use 10th 88% / 12th 70% (one matcher branch says 12th 85%), while `llm_client.get_candidate_facts()` says 12th 88% / 10th 70%.
5. **`HEADLESS`** is not read anywhere; `headless=False` is hardcoded in the runner.
6. **`sentinel` launcher** is not executable (`-rw-r--r--`), so `./sentinel` fails until `chmod +x sentinel`.
