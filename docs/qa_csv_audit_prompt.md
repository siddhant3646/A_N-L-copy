# Prompt: audit `qa_results.csv` and fix incorrectly answered questions

Paste the block below to a coding agent. Replace `START_AND_END` with the date
range you care about (e.g. the run date shown in the CSV `timestamp` column).
Nothing else needs editing.

---

## The prompt

```
You are auditing Sentinel's live Q&A log. Goal: find every question in
~/Desktop/sentinel_errors/qa_results.csv (rows with timestamp START_AND_END)
that was answered WRONG by the real pipeline, and fix it by editing
config/qa_patterns.json (or a minimal guard in src/sentinel/agent.py), without
breaking any existing behaviour. Report both the fixed and the deliberately
unfixed rows and why.

### Ground rules
- Work in the repo root. Use .venv/bin/python (plain `python` may be absent).
- Only "fix patterns, and if needed add new patterns." Do not rewrite the
  matcher architecture.
- DO NOT trust the logged `selected_option` on its own. It is often an artifact.
- You MUST replay each row through the real code path, never a raw matcher:
  `SentinelAgent._fuzzy_match_question(question)` with
  `agent._current_platform` set from the row's `platform`, then feed the raw
  answer through `agent._match_answer_to_options(answer, options, question,
  input_type)` to get what the form would actually select.
  (Note: `_match_answer_to_options` returns a `(label, confidence)` tuple.)
- `_fuzzy_match_question` prints resume/fingerprint lines — suppress with
  `contextlib.redirect_stdout(io.StringIO())` and `2>/dev/null`.
- The CSV keeps growing while the bot runs; re-read it right before/after your
  audit and note the row count. Header:
  timestamp,platform,url,question,answer,input_type,options,selected_option,
  confidence,status,error_message,source,job_id_or_url
  `options` is comma-joined with ", "; `selected_option` uses "; ".

### Step 1 — replay every answered row
For each row that has a question and a non-empty selected option, run the real
pipeline and compare (case/whitespace-insensitive) your resolved label to the
logged `selected_option`. Collect the mismatches. Also list rows where the
logged answer was blank/"unknown" but the pipeline now produces an answer.

### Step 2 — drop the artifacts (these are NOT bugs)
Do not "fix" any of the following; confirm them, then exclude:
- Profile-prefill rows: `selected_option` is `on`, `true`, a phone country
  code, or a field's own label (`from`, `to`, `city`, `company`, your title,
  first/last name, `email address*`, `mobile phone number`). Source
  `profile_prefilled` / `default_rule` fills these before Q&A runs.
- `options` that are all `on` (checkbox/optgroup bookkeeping) or an empty
  `options` list used only to log a label.
- Known platform policy conversions: LinkedIn whole-number experience ("4"),
  raw-INR salary in JS vs "23" in the Python harness, `4 years`/`4`/`6 months`
  display truncation, and portfolio-vs-resume-link preference.
- Time-relative values logged on a different day (`__DYNAMIC_LWD__` is
  today+15, so a run yesterday logs yesterday+15).
- Rows where the logged value is a longer/more specific sibling of your answer
  and both are valid for that control (e.g. a multi-select joins with "; ").
- Truncated `options` fields (a country list cut before "India").

### Step 3 — judge the survivors against intent + platform policy
For each genuine mismatch decide the correct answer, then check it against the
candidate facts in AGENTS.md (4.5 years / 54 months; LinkedIn numeric-only =
bare truncated "4"; Naukri/Instahyre/Indeed/Hirist = "4.5 Years"; CTC 23 LPA
current / 30 LPA expected, 100% fixed; notice 15 days).
Two failure modes to hunt for explicitly:
- Broad groups stealing a specific question (e.g. a generic
  "will you be able to ..." yes/no group answering a join-window question).
- A specific group over-matching (e.g. an employer-name pattern capturing a
  headcount/"size of your last organization" question).

### Step 4 — fix, preferring existing groups
1. First look for the group that SHOULD own the question and ask why it lost
   (usually an over-broad `negative_patterns` entry, or a lower `priority` than
   the thief). Repair that group before adding a new one.
   - Real example: `joining_date` had a bare `"offer"` negative_pattern that
     also matched "offered the role", disqualifying the join question.
   - Real example: `organization_size` just lacked the "last organization"
     phrasings and sat below `previous_employer` on priority.
2. Only add a new group when none exists. New groups need: lowercased
   `patterns`, `category`, `default`, `priority`, `input_type_defaults` for the
   controls that will see it, and `negative_patterns` that hand genuine
   neighbours back to their owners.
3. Edit `config/qa_patterns.json` by targeted byte/text replacement, not a full
   `json.dumps` round-trip (the file is `indent=2`, `ensure_ascii=True`, trailing
   newline and byte-identical formatting matters). Validate it parses.
4. If the question is also handled by injected JS (`KNOWN_PATTERNS` in
   agent.py for LinkedIn/Naukri), add the same triggers there. Note
   `_get_patterns_for_js()` injects every non-synthetic JSON group into
   `window.__SENTINEL_PATTERNS__`, so JSON additions usually cover the JS too.
5. Never return early with an unresolved `{{PLACEHOLDER}}`; apply post-
   processing on every return path.

### Step 5 — prove it
- Add a regression test in tests/unit/qa/test_qa_csv_audit_<date>.py that
  asserts each fixed trigger now resolves to the intended answer AND that the
  neighbouring questions it must not steal still resolve correctly.
- Run at minimum:
    .venv/bin/python -m pytest tests/unit/qa tests/unit/patterns -q
    .venv/bin/python -m pytest tests/unit/platforms -q
    .venv/bin/python scripts/audit_qa_input_types.py      # expect Violations: 0
    .venv/bin/python -c "from src.patterns.pattern_loader import load_patterns, validate_patterns as v; print(v(load_patterns('config/qa_patterns.json')))"
  (the full qa/patterns suite takes ~5 min)
- Re-run Step 1's replay over the same rows and confirm the fixed rows now
  match. A fix that passes unit tests but not the replay is not done.

### Step 6 — report (required format)
1. Totals: rows scanned, exact matches, genuine mismatches, artifacts excluded,
   previously-blank rows now answered.
2. FIXED table: CSV row # | platform | question | was | now | group touched.
3. UNFIXED table: CSV row # | question | logged | why it is correct/artifact.
4. Every file changed, and the commit.
```
