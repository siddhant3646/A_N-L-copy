# Sentinel Deep Audit + Q&A Variation Coverage — 2026-12-07

## Scope and snapshot

- Working tree audited as-is, including the uncommitted in-progress work found
  on arrival (education-completion intercepts/patterns in `agent.py` +
  `config/qa_patterns.json`, LinkedIn label-extraction and strict-prefill
  changes, and the untracked
  `tests/unit/qa/test_linkedin_education_prefill_radio.py`). Nothing was
  discarded; all changes below are layered on top.
- Runtime evidence: `~/Desktop/sentinel_errors/qa_results.csv`, snapshot
  13:07 IST 2026-12-07 — 3,075 rows (2026-12-04 11:17 → 2026-12-07 13:07),
  970 distinct questions. A live `run.py` (started 12:58) was appending rows
  during the audit; counts below are from the snapshot.
- Method: CSV cluster analysis; Node probe of the extracted LinkedIn JS
  `fuzzyMatch`/`isLikelyYesNoQuestion`/`shouldDefaultToNo` over the 46 blank
  phrasings + a 59-question paraphrase battery (105 total, run before and
  after fixes); Python `_fuzzy_match_question` and `PatternMatcher` probes
  over the same set; `scripts/audit_qa_input_types.py`; targeted and full
  test receipts at the end.

## Project understanding (verified against the code, not just AGENTS.md)

Sentinel is a single-process Playwright bot (`src/sentinel/run.py`, one shared
`SentinelAgent` in `src/sentinel/agent.py`, ~29k lines) applying to jobs on
LinkedIn, Naukri, Instahyre, Hirist and Indeed (Indeed disabled in the task
table). The Q&A core is three parallel implementations of the same policy,
and most residual failures are **layer disagreements**, not missing data:

1. **Python** `SentinelAgent._fuzzy_match_question()` — PHASE 0 skip phrases →
   0.05 skill/experience gates → 0.1 hardcoded compliance/intent intercepts →
   0.5 fingerprints → 0.6 learned patterns → 1 keyword rules → 2
   `PatternMatcher` over `config/qa_patterns.json` → 3 `QuestionClassifier`
   → Gemma LLM fallback (Instahyre always; Indeed/Hirist on failure).
2. **LinkedIn/generic JS** injected via `page.evaluate()` — its own
   `fuzzyMatch` (exact → substring → contains-words → keyword-overlap →
   Pass-5 smart defaults → Pass-6 platform overrides) plus helper predicates
   `isLikelyYesNoQuestion` / `shouldDefaultToNo` and several radio-handler
   copies that default Yes/No when the fuzzy answer cannot be mapped onto
   the radio options. Pattern tables are injected once from the JSON corpus
   (`window.__SENTINEL_PATTERNS__`, `..._WITH_DEFAULTS__`).
3. **Naukri chatbot JS** — a second, input-type-aware `fuzzyMatch(question,
  chatLayer)` with its own pre-check intercepts; it also consumes the
  injected JSON patterns.

Every fill path must reach `qa_results.csv` through `_log_qa_result()` /
`_log_qa_entries()`; the JS additionally pushes to `window.__SENTINEL_QA_LOG__`
and an end-of-modal audit scan (`auditModalQuestions`) logs anything still
empty as `missing_pattern`/`unknown`. That audit scan is why some
"missing pattern" rows are not Q&A failures at all (see F2).

The corpus (`config/qa_patterns.json`, 75 MB) now holds **67,876 groups /
227,999 question variants**; `skills` alone is 52,409 groups (77%). The Nov 23
audit already established that volume is saturated and generated filler is
the main collision risk — this audit confirms it again: of 970 distinct real
questions, the failures are concentrated in a handful of *forms*, not in
missing tech×skill combinatorics.

Candidate facts used throughout (from `AGENTS.md`/`profiles/resume.json`):
Siddhant Singh, Bengaluru, 4.5 years total experience (LinkedIn numeric
fields: truncated `4`), current CTC 23 LPA / expected 30 LPA (raw INR
2300000/3000000 on LinkedIn/Naukri/Indeed/Hirist), 15-day notice (serving),
B.Tech CSE VIT Bhopal 2022, Everbridge SDE-2, willing to relocate anywhere.

## Findings

### F1. Status mix in the snapshot

`submitted` 1,805 · `prefilled` 1,166 · `unknown` 92 · `validation_error` 12.
Sources: `js_form_fill` 1,197 · `profile_prefilled` 1,173 ·
`pattern_match` 322 · `default_rule` 146 · `missing_pattern` **108** ·
`naukri_chatbot_fuzzy` 67 · `compliance_no` 20 · `fingerprint` 16 ·
`llm_gemma` 11 · `prefill_validation` 5 · `safe_fallback` 3.
The `confidence` column is unusable for triage (mostly `0`/text).

### F2. The 108 `missing_pattern` blanks are four different problems

46 distinct phrasings. Clustered by probe evidence:

- **Profile-editor noise (36 rows, not stuck agent):**
  `I currently work here` (32×) and `I currently attend this institution`
  (4×) are LinkedIn experience/education editor checkboxes that
  `isCheckboxRequired` already excludes; the audit scan still logs them.
  A blanket pattern would be wrong (the box must only be checked for the
  *current* employer / a current institution). Left as logging noise —
  recommend suppressing these labels in `auditModalQuestions` (follow-up,
  not done here to keep this change set off the DOM layer).
- **Bullet affirmation statements on Yes/No radios (~35 rows):**
  `• Proficiency in SQL…`, `• Experience with…`, `• Working knowledge of:…`
  etc. Pre-fix JS probe: `fuzzyMatch` returned `'9'` (rating misfire for
  proficiency) or `'4'` (years default), neither maps onto Yes/No radio
  options, and `isLikelyYesNoQuestion` returned `False` for statement form,
  so the radio handlers' Yes-default branch never fired. **Fixed** (below).
- **Numeric questions logged against Yes/No options (~10 rows):**
  `Mention your total work experience in years:`, `If selected, in how many
  days can you join?`, `What is your notice period ?` — patterns for all of
  these already exist and both probes answer correctly (`4`/`15`). The log
  shows `options='Yes, No'` because the audit scan substitutes `['Yes','No']`
  when label extraction yields no options (agent.py audit section) — i.e.
  the December 6 label-extraction failures, which the in-progress
  `extractInputLabelText` rewrite addresses. Not a pattern gap.
- **Consent/opt-in statements (10 rows):** `Email me about other job
  openings…`, three `I give … my consent to collect and process…`,
  `I agree to be considered for other positions.` Both probes already
  returned `Yes` pre-fix, so these blanks are fill-layer/audit artefacts;
  generic variants were still added to the corpus (below) so every layer
  answers them at tier-1 instead of relying on intercepts alone.

Dec 07 (today) blanks are only 6 rows / 5 distinct — the tail is shrinking
as the in-progress label fix beds in; the remaining four are the
hands-on-React years question, backend-description, both-ends full-stack,
and the AI-tools workflow question (all covered below).

### F3. Threshold gate missed the `N years +` word order

`shouldDefaultToNo` (LinkedIn JS) recognised `6+ years`, `at least 6 years`,
`6 years or more`, ranges — but not **`6 years +`** (plus *after* the unit),
so `• 6 years + experience in JAVA Full Stack` defaulted *toward Yes*
instead of No (candidate has 4.5). Python's PatternMatcher already returned
`No` for these via its threshold pattern; JS returned `'4'`. **Fixed** in
the regex (both branches are used — the capture-group chain was extended
to 5 groups accordingly) and locked with exact-statement patterns.

### F4. `Are you an Ex-Cognizant?` was answered Yes on LinkedIn

Pre-fix JS probe: `fuzzyMatch → None`, `shouldDefaultToNo → False`,
`isLikelyYesNoQuestion → True` ⇒ radio handler defaulted **Yes** (the log
row indeed shows Yes; Python replay correctly answers No). The negative
list only contains specific companies and the bare phrase `ex-employee`.
**Fixed** with a generic ex-employee rule (`an ex-<word>`, `former employee
of …`) in `shouldDefaultToNo`, a `fuzzyMatch` pre-check, the Naukri
chatbot intercepts, and a corpus group — all guarded so
`Have you worked with Spring Boot?` still defaults Yes-side.

### F5. Descriptive questions had answers for the wrong control type

| Question | Python (pre) | LinkedIn JS (pre) | PatternMatcher (pre) |
|---|---|---|---|
| Role category most closely matches… | ✅ Software Eng. & Dev. | ❌ `Backend` | ✅ (via agent) |
| Which option best describes your backend experience? | ❌ `4` (skill-years gate steals it) | ❌ `4` | `4.5 Years` |
| Work generally divided between frontend/backend? | classifier fallback | ❌ `None` → logged `safe_fallback` Yes | ❌ `None` |
| How do you currently use AI tools…workflow? | `Yes` (bare) | `Yes` (bare) | weak one-liner |
| Have you worked on features in both frontend and backend? | ✅ Yes | long essay | ❌ `None` |
| Onsite Baner 3 days/week, able to meet this requirement? | Yes @0.4 | ✅ Yes | ❌ `None` |

**Fixed in all three layers** (intercepts + corpus groups; see Changes).
The backend-description Python fix needed one extra step: excluding
`best describes`/`describe your` asks from `_is_skill_years_question`, whose
"which … experience" question-form rule was stealing the question before
PHASE 1 could answer it.

### F6. PatternMatcher rating patterns steal proficiency statements

`• Proficiency in SQL and relational databases` → pm `9` (score 0.98) for
both radio and text. Python `_fuzzy_match_question` masks this with its
0.95 Yes intercept, but Hirist/Indeed paths that consult the matcher
directly inherit the `9`. **Fixed** with a dedicated statement-confirmation
group (priority 19, exact logged variants + common skills) guarded by
`negative_patterns` (`rate your`, `rating`, `out of 5/10`, `1-5`, `1-10`,
`scale…`) — verified: `Rate your proficiency in Java (1-5)` still returns
the rating answer (`Advanced`), not Yes.

### F7. Cross-layer inconsistencies found, deliberately NOT papered over

These need a human/policy decision; inventing pattern answers would submit
fabricated facts to real employers:

- **People management:** "Experience in hiring and building engineering
  teams and direct people management." → Python `0` (zero-skill gate),
  JS/PatternMatcher essay *"Yes, I have managed and mentored teams of
  5-10 developers…"*. The candidate profile shows no formal direct-report
  management. The JS statement handling added here makes this *more*
  likely to click Yes on radios. Decide the canonical fact, then align
  all layers (the Dec-07 audit test already locks `0`-via-Python for the
  "leading or managing teams" years phrasing).
- **Academic percentages** differ by layer (10th 88%/85%, 12th 85%/82%,
  graduation 8.51 CGPA vs 8.4) — pre-existing (see AGENTS.md §Known
  Inconsistencies); untouched.
- **LinkedIn URL** `siddhant-singh` (code/corpus) vs `siddhant3646`
  (resume.json); `platform_defaults` in the JSON is unused metadata that
  disagrees with code. Untouched.

### F8. `validation_error` rows (12) are option-format issues, not answers

Country select answered `India` (option labels differ), Hirist notice
`pill` answered `Immediately Available`, `Are you currently living in
Pune/Noida?` Yes radios, `How immediate you can join?(in days)` answered
`Yes`. The Q&A layer now answers all four probe forms correctly
(`India`, `15`, `15`, city-confirmation Yes per relocation policy); the
residual risk is option-label matching in the pickers, which the
in-progress prefill-validation work (strict prefill gating) targets.

## Changes made

### `config/qa_patterns.json` — 12 new groups + education variants

Appended at the end of the `patterns` object (house indent, all six core
`input_type_defaults` keys, priority 15–19):

| Group | Answer shape | Covers |
|---|---|---|
| `statement_proficiency_confirmation` | Yes / 1 | The three logged `• Proficiency in …` statements (bare `proficiency in X` intentionally left to the existing rating groups); rating-guarded |
| `statement_experience_affirmation` | Yes (text `4.5 Years`) | All logged `• Experience with/in…`, working-knowledge, strong-skills bullets |
| `statement_experience_threshold_no` | No / 0 | `6 years +` Java Full Stack statements |
| `ai_tools_workflow_usage` | essay (radio Yes) | AI-tools workflow essay |
| `frontend_backend_work_split` | ~70% backend text | Frontend/backend split |
| `backend_experience_description` | descriptive text | Backend-experience description |
| `role_category_software_engineering` | `Software Engineering & Development` | Role-category selects |
| `fullstack_both_ends_confirmation` | Yes (+ essay textarea) | Both-ends feature work |
| `onsite_schedule_confirmation` | Yes | Onsite 3-day and 6-day-week confirmations |
| `consent_recruitment_variants` | Yes | Consent/newsletter/contact opt-ins |
| `ex_employee_other_company` | No | `Ex-<Company>` / former-employee forms |
| education variants (into the 3 WIP groups) | Yes/No by level | Associate's/B.Tech; MBA/PhD/Doctorate/"do you have a master's…" |

### LinkedIn JS (`_handle_scripted_fallback` literal)

- `shouldDefaultToNo`: generic ex-employee rule; experience-minimum regex
  now also matches `N years +`.
- `isLikelyYesNoQuestion`: statement-form recognition (bullet-prefixed and
  bare `Experience/Proficiency with|in…`, hands-on, working-knowledge,
  familiarity/understanding/knowledge-of, strong/extensive/good … skills)
  with a rating-scale hard guard.
- `fuzzyMatch`: ex-employee pre-check → `No`; Pass-5 intercepts for role
  category, frontend/backend split, AI-tools usage essay, backend
  description (all placed before the `isExpQ` years branch).

### Naukri chatbot JS (`_handle_chatbot_loop` literal)

Type-aware mirrors of the above: ex-employee → `No`/`0`, threshold
statements (`>4.5` → No, else Yes / `4.5 Years` on text), affirmation
statements (text → `4.5 Years`, choice controls → `Yes`), role category,
work split, AI-tools usage (radio `Yes`, text essay), backend description.

### Python (`agent.py`)

- AI-tools workflow essay intercept (next to the existing "worked with"
  list intercept, which requires `worked with` and never fired here).
- Frontend/backend split and backend-description intercepts in PHASE 1.
- `_is_skill_years_question`: `best describes` / `describe your` asks are
  no longer treated as years questions.

### Tests

New `tests/unit/qa/test_qa_variations_dec07.py` (6 tests): PatternMatcher
covering every new group + rating neighbours; Python intercepts + years
neighbours; LinkedIn JS `fuzzyMatch` + both helper predicates; Naukri JS
intercepts per detected input type.

## Verification

- `scripts/audit_qa_input_types.py` — **67,876 groups scanned, 0 violations**
  (one initial flag on the new affirmation group's numeric default was
  fixed to the boolean encoding `1`).
- Normalized-duplicate check of every new variant against the
  pre-existing corpus: **0 duplicates** (after removing the 18 described
  in next-steps §4).
- New tests: **6 passed**. Targeted regressions
  (`test_qa_csv_audit_dec07`, `test_linkedin_education_prefill_radio`,
  `test_input_type_defaults_matrix`): **62 passed**.
- Post-fix JS probe diff: statement questions now `isLikelyYesNoQuestion=
  true`, `6 years +` statements `shouldDefaultToNo=true`, Ex-Cognizant
  `No`, role category/split/AI/backend-description all return the new
  descriptive answers; no neighbour regressions in the 105-question battery.
- Full `tests/unit/qa/` suite (1,429 tests, xdist −n4): first run
  **1,427 passed, 2 failed**. Both failures were traced to the
  duplicate-variant removal landing mid-run (trigger-conflict test read
  the pre-removal corpus) and to the Java proficiency statement losing
  its JS substring key (comma variant since added, mirroring the Oracle
  variant). After those fixes the affected files re-run clean:
  new variations tests + trigger-conflict test + input-type matrix =
  **46 passed**, and the standalone audit script again reports
  67,876 groups / 0 violations on the final corpus.

## Recommended next steps (priority order)

1. **Restart the live runner** to pick up code + patterns (the running
   process injected the pattern tables once at startup; edits apply on
   next launch). Then watch `missing_pattern` rows: the bullet-statement
   and descriptive clusters should disappear; profile-editor noise (F2)
   will remain until the audit scan suppresses those two labels.
2. Decide the **people-management fact** (F7) and align Python `0` vs
   JS/pm fabricated essay; same for the academic-score splits.
3. Replay cost: PatternMatcher tier-3 (global difflib over ~228k variants)
   runs ~10 s on unmatched questions and minutes on the consent-variant
   battery — the Dec-07 full replay was abandoned for this reason. A
   candidate pre-filter (keyword index) would make full CSV replays
   routine again.
4. Corpus conflict sweep (`repair_qa_patterns.py report`) before any
   further variant additions — duplicates across groups still exist from
   the generated-filler era. (This change initially re-added 18 variants
   already owned by `req_stmt_*` / `proficiency_*` /
   `previous_employee_of_company` groups; a normalized-duplicate check
   caught them and they were removed — the shipped groups have **0**
   normalized duplicates against the pre-existing corpus. The one
   intentional intra-group pair is the comma/no-comma Oracle proficiency
   variants, which normalize identically in Python but are both needed
   for the JS substring pass.)
