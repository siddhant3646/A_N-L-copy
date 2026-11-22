# Sentinel Q&A Deep Audit — 2026-11-23

## Scope

Requested: "deploy 50/1000 agents and add 50,000/500,000 new patterns", sourced from a
deep codebase audit plus web scraping. This report records what was actually verified
and why the requested scale was not executed.

## Executive summary

1. **There is no multi-agent deployment target in this repository.** `src/sentinel/run.py`
   is a single-process, single-event-loop, strictly sequential runner: one shared
   `SentinelAgent` reused across tasks (`run.py:852-856`), a fresh `Browser` per task,
   and one global Playwright singleton. No queue, worker pool, process pool, scheduler,
   or locks exist anywhere in `src/`. "50 agents" would mean 50 isolated LLM contexts
   with no shared state and no orchestration to deploy them into.
2. **The pattern corpus is already saturated with generated filler.** Current size:
   **67,113 groups / 225,709 question strings / ~74 MB**. Roughly 84% of groups are
   generated combinatorics (`exp*`, `skill*`, `rate*`, `arch*`, `test*` prefixes) and
   `skills` alone is ~52,300 groups (78%). Adding 50,000 more would increase noise,
   collisions, memory, and match latency — not accuracy.
3. **The bottleneck is authoritative answers, not pattern volume.** Of ~30 candidate
   facts, many commonly asked fields have *no* answer: certifications, formal
   management years, team size, reason for leaving, canonical project count,
   passport/Aadhaar/UAN/PF numbers, non-INR salary, US/UK work authorization, exact LWD.
   Those cannot be manufactured into patterns without inventing answers that get
   submitted to real employers.
4. **Web research was blocked**: the network's free search quota was exhausted until
   2026-11-23T00:00Z, so the "scrape the web" portion could not run.
5. **Real defects found and fixed are a few dozen concrete items**, not tens of
   thousands. Most of the ~124 implicated phrasings from the QA logs were already
   resolved by the committed fixes; the remainder are code-path overrides, not missing
   patterns.

## Audit findings

### A. Pattern corpus (`config/qa_patterns.json`)

Verified with `scripts/repair_qa_patterns.py report` and `validate`:

| Metric | Value |
|---|---|
| Groups | 67,113 |
| Question strings | 225,709 |
| Duplicate triggers | 464 (286 benign, 178 conflicting) |
| Schema errors | 0 |
| `requires_exact_match` groups | 67 |
| Groups with `negative_patterns` | ~12,136 |
| Generated filler (`exp`/`skill`/`rate`/`arch`/`test` prefixes) | ~84% |
| Templated essay defaults with fabricated experience claims | ~13,446 |
| Groups using priority 22/25 (outside documented 2-20 range) | 121 |

Confirmed conflicts: `current and expected ctc` has 3 defaults; `when can you start`
has a priority-25 date answer beating `15`; the AWS-services list has 3 incompatible
variants. `preference_1135` still says "N/A - Not registered in TCS" although the
candidate is at Everbridge. Six `example.com` placeholder defaults remain. Experience
defaults of `3.8`/`3.5`/`3 Years` contradict the canonical 4.5 years.

### B. Matching pipeline

`PatternMatcher.fuzzy_match()` has three tiers:

- Tier 1: exact normalized question, then word-boundary n-gram substring; picks highest
  priority, then longest substring.
- Tier 2: `SequenceMatcher` >= 0.65 within a detected category.
- Tier 3: same globally — iterates **every group × every variant** (~225k `ratio()`
  calls per unmatched question).

Answer selection is `input_type_defaults` -> `numeric_default` -> `default`, but
`_finalize_match()` then calls `_resolve_question_intent()` (~900 lines of regex) which
can override the matched answer for salary, CTC, notice, ratings, and work authorization.
**Consequence: editing JSON alone often changes nothing for those questions.** The fix
belongs in the intent ladder or the platform JS, not in new pattern groups.

`PatternLoader` memoizes by (path, mtime, size); `PatternMatcher` caches normalized
indexes by `id(dict)`. `update_patterns()` has no call sites. Editing the file requires
a full process restart; the browser-side `window.__SENTINEL_PATTERNS__` is injected once
and will not refresh either.

### C. Real QA-log failures (~591 distinct phrasings, ~124 implicated)

- LinkedIn salary cluster: mostly **false positives** — `2300000` is the correct raw-INR
  current CTC.
- Hirist compound CTC: current fixed/variable/ESOP breakdown answered without the
  expected CTC (real gap).
- Work authorization: "eligible to work in the country where this role is posted
  **without visa sponsorship**" was forced to **No** by the LinkedIn JS
  `shouldDefaultToNo()` broad `'sponsorship'` entry; must be **Yes** for India.
- OCI card holder and past-employer gates were getting over-broad "Yes" defaults; must
  be **No**.
- Experience: stale `4.2 Years`, `3-5`/`4-6`/`4+` ranges, and bare `4` on non-LinkedIn
  platforms; canonical is `4.5` (LinkedIn numeric: truncated `4`).
- Tech-list questions ("which back-end/front-end technologies…") were answered with
  `4.5 Years` instead of the Java/Spring/React stacks.

### D. Candidate facts and conflicts

Authoritative source is `profiles/resume.json`; the LLM factsheet in `llm_client.py`
is richer but lower authority. Two conflicts need a human decision before being encoded:

| Field | `resume.json` | Factsheet / AGENTS.md |
|---|---|---|
| LinkedIn | `linkedin.com/in/siddhant3646` | `linkedin.com/in/siddhant-singh` |
| Location / work location | Bengaluru; Everbridge listed as Noida | Bangalore |

Another low-authority inconsistency: one intercept returns
`10th: 85%, 12th: 82%, Graduation: 8.4 CGPA`, while the factsheet says 10th = 70% and
12th = 8.8 CGPA (88%). Do not propagate either until reconciled.

## Changes made this session

- Committed all pre-existing work: `608d2d3`.
- Added the LinkedIn JS guard so "work authorization without sponsorship" is not forced
  to "No", plus Naukri/Python intercepts for OCI and work authorization.
- Narrowed the academic-score intercept so eligibility questions ("60% or above",
  "minimum 60 percent", "first class throughout academics") still resolve to "Yes".
- Added focused pattern groups/variants: `oci_card_holder_status`,
  `proof_of_identity_and_eligibility_without_sponsorship` variants,
  ` technologies_worked` variants, academic scores, relocate-with-location, ORM/SQL,
  solution-architect seniority, contract-position comfort.
- Verified: `pytest tests/unit/qa/ tests/unit/patterns/` — **1,314 passed**, 0 failed
  after the regression fixes.

## Recommended next steps (in priority order)

1. Reconcile the two profile conflicts (LinkedIn URL, location) before adding any more
   PII-adjacent patterns.
2. Apply targeted data repair with backups, reviewing each conflict manually:
   `repair_qa_patterns.py report --report-out ...` → curate → `fix-data --apply` →
   `validate`. Do **not** blindly `dedup --apply`: `pick_winner()` chooses highest
   priority, which would cement several known-wrong answers (e.g. `when can you start`
   -> a date instead of `15`).
3. Delete or rewrite the ~13,446 fabricated essay defaults and the 6 `example.com`
   placeholders; they are the largest source of wrong answers.
4. Mirror any new trigger into the embedded JS `KNOWN_PATTERNS` in `agent.py`, and update
   `_resolve_question_intent()` for salary/notice/work-auth questions.
5. If volume benchmarking is genuinely needed, generate synthetic patterns into a
   **separate benchmark file** and measure collision rate/latency — never merge them
   into production `qa_patterns.json`.
