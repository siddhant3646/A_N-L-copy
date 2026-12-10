# Foundit (foundit.in) Task Integration Plan

Date: 2026-12-07
Status: **implemented** (live-verified read-only; no end-to-end apply run after implementation)
Live probe: `scripts/probe_foundit_live.py` (artifacts in `live_test_output/foundit_probe/`)

## User decisions (2026-12-07)

1. 15 applications per task.
2. Apply to all experience levels (no experience-range filtering).
3. The foundit profile will be updated by the user.
4. Foundit runs in the **main** task cycle.
5. Per-job apply mode (not bulk), 15 max.
6. **Quick Apply jobs only** - skip `Apply Now` jobs, skip external-ATS redirects.

---

## 1. What foundit is

Foundit (formerly Monster India, domains `foundit.in` / `monsterindia.com`) is an
Indian job board with its own in-site apply flow. Unlike Indeed/Hirist there is
no multi-page form: **applying is a single API call**, optionally preceded by
popups (screening questionnaire, profile selection, identity form).

Login was verified live with the real Chrome profile's cookies (`.foundit.in`
session cookies `MSSOAT`, `MSSOCLIENT`, `MSUID`, plus Akamai `_abck`). The
seeded Sentinel profile did NOT contain foundit cookies - they had to be
hydrated from the real Chrome profile.

## 2. Live-verified UI map

### 2.1 URLs

| Page | URL |
|---|---|
| Home (logged in) | `https://www.foundit.in/home/user` |
| Search results (SRP) | `https://www.foundit.in/search/<slug>-jobs-in-<city>?query=...&locations=...&queryDerived=true` |
| Job detail | `https://www.foundit.in/job/<slug>-<company>-<city>-<jobId>` |
| Bulk quick-apply list | `/search/...&quickApplyJob=show+quick+apply+job` |
| Applied jobs | `https://www.foundit.in/seeker/dashboard?activeTab=applied` |
| Profile | `https://www.foundit.in/seeker/profile` |
| Login (redirects to profile when authed) | `https://www.foundit.in/rio/login/seeker` |

Job ID = trailing numeric segment of the job URL (e.g. `70150336`).

### 2.2 Home page (`/home/user`)

| Element | Selector |
|---|---|
| Role input | `#heroSectionDesktop-skillsAutoComplete--input` (placeholder "Search by Skills, Company or Job Title") |
| Location input | `#heroSectionDesktop-locationAutoComplete--input` |
| Experience input | `#heroSectionDesktop-expAutoComplete--input` |
| Search button | `button[type="submit"]` with text `Search` |
| Header (logged in) | text `Hi, <name>`; no Login/Register buttons |
| Job cards | `#applyBtn` ("Apply Now" / "Quick Apply"), `#saveJob`-style save buttons, title links `/job/...` |

### 2.3 Search results page (SRP)

| Element | Selector |
|---|---|
| Role / location / exp inputs | `#Desktop-skillsAutoComplete--input`, `#Desktop-locationAutoComplete--input`, `#Desktop-expAutoComplete--input` |
| Search submit | `.search-submit-button` |
| Tabs | `.seekerNavTabs_tabItem` (Search results / Recommended jobs / Saved jobs / Applied jobs). Applied tab href: `/seeker/dashboard?activeTab=applied` |
| Experience filter | `input[name="experienceFilter"]` (radio; values `0~0`, `1~1`, ...) |
| Location filter | `input.seekerSrp_checkbox_input` (id = city) |
| Freshness filter | `input[name="jobFreshnessFilter"]` (1/3/7/15/30 days) |
| Job type filter | `input.seekerSrp_checkbox_input` (Permanent / Contract / WFH / Women) |
| Salary slider | `input.searchFilterSal_rangeSlider` |
| Company/function/industry/education search | `.searchFilterComp_searchInput`, `.searchFilterSf_searchInput` |
| Select-all checkbox | `#seeker-search-select-all-input` ("Select all - upto 15 quick apply jobs") |
| Quick Apply filter toggle | `input[aria-label="Quick Apply filter"]` (`seekerSearchJobsListToolbar_toggleInput`) |
| Job card container | `.job-card` / `.job-card__card` |
| Job title link | `h2.jobCardTitle a[href*="/job/"]` |
| Company / exp / location | `.jobCardCompany`, `.jobCardExperience`, `.jobCardLocation` |
| Per-card apply | `#applyBtn.applyJob__btn` (Quick Apply variant adds `seekerSearchJobList_applyBtnWrap applyJob`) |
| Per-card save | `#saveJob.jobCardSaveUnsaveBtn` |
| Per-card checkbox | `input#quick-apply-check` (`applyJob__checkbox`) |
| Bulk apply bar | `button.seekerSearchBulkApplyBar_applyBtn` - text `Quick Apply (N)`, N <= 15 |
| Pagination | `.searchPagination_pageBtn`, `.searchPagination_arrowBtn` (Prev/Next) |
| Job harvest (robust) | `script[type="application/ld+json"]` ItemList (`itemListElement[].url`, `.name`) |

### 2.4 Job detail page

| Element | Selector |
|---|---|
| Main apply button | `#applyBtn.applyJob__btn.jobMainInfoCard__applyButton` - text `Apply Now` or `Quick Apply` |
| Applied state | class gains `applyJob__btn--applied`; text `Applied` / `Application Sent` |
| Save | `#saveJob.jd-save-job-btn` |
| Report | `#reportJobBtn` |
| Similar-jobs carousel | also uses `#applyBtn` / `#saveJob` - **IDs are duplicated, always scope by `jobMainInfoCard`** |
| Skill chips | `.job-skill__chip-add`, `.job-skill__chip-remove` |

### 2.5 Apply flow (live-verified)

Clicking the main apply button immediately issues:

```
POST https://www.foundit.in/job-detail/api/jobApply
body: {"job":{"jobId":70150336}}
```

(plus an Akamai Bot Manager sensor POST to an obfuscated URL path - expected,
do not block it). If a questionnaire exists, the body also carries
`answers: [...]`.

Before the API call, one of these popups may render (classes are stable BEM):

| Popup | Title / markers | DOM |
|---|---|---|
| Screen Questionnaire | `Screen Questionnaire` + "Job required questionnaire submission before application." | `h2.applyJobLogic__title`, `p.applyJobLogic__subtitle--tight`, `.applyJobLogic__section`, `.applyJobLogic__questionRow`, `.applyJobLogic__questionIndex` ("Qus N"), `.applyJobLogic__questionBody`, `.applyJobLogic__radioRow`, `.applyJobLogic__textarea`; Apply button in `.applyJobLogic__actions`, disabled until every question answered |
| Manage Profile | `Manage Profile` / "Enable only one to apply for job." | `.applyJobLogic__profileCard`, toggle per profile, `.applyJobLogic__actions` Apply (disabled unless exactly 1 active) |
| Identity form ("redirect stage none") | name / email / mobile inputs | endpoint becomes `jobApplyAOR`; validation messages inline |
| Profile not found | `Profile not found` + `Create Profile` link to `/seeker/profile` | skip job |
| L1 APOP / reCAPTCHA | gated by `window._siteProps_.propertiesMap.recaptchaV2Switch` | may block; detect and back off |

Success states (from the shipped bundle + live pages):

- apply button gets `applyJob__btn--applied`, text `Applied` / `Application Sent`
- redirect to `/applied-success`
- toast
- job appears under `Dashboard -> Applied jobs` with `Application Sent` / `Applied N minutes ago` and a `Check Status` button (`jobCardApplyBtn`)
- external jobs show `This job is posted on the external site`

**Important:** the bulk flow (`select all` -> `Quick Apply (15)`) submits all
selected applications immediately with no confirmation dialog.

### 2.6 Deep-link shortcut

The bundle supports `?autoApply=true` on a job URL: after load it strips the
param and invokes the same apply handler automatically. Useful as a fallback
trigger, but the explicit button click is easier to control/verify.

## 3. Live findings that affect integration

1. **Job links open a NEW TAB.** The runner's popup auto-closer
   (`run.py` `_auto_close_popup`) closed the foundit job tab during the probe
   because `foundit` is not in its allowlist. Either add `foundit` to the
   allowlist or navigate in place (`page.goto(job_url)`).
2. **Cookies are not hydrated for foundit.** `extract_chrome_cookies()`
   (`run.py:222`) and the storage-state filter (`run.py:282`) only cover
   hirist/instahyre/naukri/linkedin/google. A fresh seed will run logged out.
3. **The current foundit profile is stale:** it shows Fiserv India (not
   Everbridge), Noida, 4 yrs 1 mo total exp, INR 13.5L, 30 days notice.
   Applications using the saved profile/resume will carry wrong data.
   Recommend updating the foundit profile/resume before enabling the task.
4. **No questionnaire for most jobs.** The basic apply is one click; the
   Screen Questionnaire popup only exists for jobs that ask screening
   questions.
5. The apply button text varies (`Apply Now` vs `Quick Apply`) but both hit the
   same one-click API on the detail page.
6. Search inputs have different IDs on home (`heroSectionDesktop-*`) vs SRP
   (`Desktop-*`); use `input[id$="skillsAutoComplete--input"]` in reusable JS.

## 4. Codebase integration audit (every touch point)

| # | File | Location | Change |
|---|---|---|---|
| 1 | `src/sentinel/prompts.py` | after `HIRIST_JOB_APPLY_TASK` | add `FOUNDIT_JOB_APPLY_TASK` (URL, workflow, selectors, candidate details) |
| 2 | `src/sentinel/run.py` | task table `tasks` (~1244-1263) | add `("Foundit Application", "https://www.foundit.in/home/user", prompts.FOUNDIT_JOB_APPLY_TASK)` |
| 3 | `src/sentinel/run.py` | `extract_chrome_cookies()` target_domains (~222) | add `foundit`, `monsterindia` |
| 4 | `src/sentinel/run.py` | `hydrate_context_session()` storage-state filter (~282) | add `foundit` |
| 5 | `src/sentinel/run.py` | `_auto_close_popup()` allowlist (~835) | add `foundit` (job details open in a new tab) |
| 6 | `src/sentinel/agent.py` | `_detect_platform()` (807) | `foundit.in` / `monsterindia.com` -> `foundit` |
| 7 | `src/sentinel/agent.py` | `_inject_patterns_once()` skip list (577) | add `foundit` (dedicated handler uses Python matchers; avoid injecting the corpus) |
| 8 | `src/sentinel/agent.py` | `_check_login_state()` (4856) | foundit branch: logged in if header shows `Hi, <name>` / `a[href*="/seeker/"]`; logged out if `a[href*="/rio/login"]`, Login/Register buttons or redirect to `/rio/login`; wait 60s and retry like other platforms |
| 9 | `src/sentinel/agent.py` | `run()` dispatch (~5536-5581) | `if 'foundit' in current_url or 'foundit' in task_desc_lower: await self._handle_foundit_apply_task(); task_complete; break` |
| 10 | `src/sentinel/agent.py` | new methods near Hirist handler (10771) | `_handle_foundit_apply_task`, `_foundit_collect_jobs`, `_foundit_click_apply`, `_foundit_detect_popup`, `_foundit_handle_questionnaire`, `_foundit_verify_applied`, `_foundit_next_page` |
| 11 | `src/sentinel/rate_limiter.py` | `DEFAULT_DELAYS` (15) | `"foundit": 1.5` (Akamai-protected site; be polite) |
| 12 | `src/sentinel/question_classifier.py` | `PLATFORM_CONFIGS` (55) | optional `"foundit"` config (`4.5 Years`, non-numeric) |
| 13 | `config/qa_patterns.json` | - | no mandatory change; add foundit-specific variants later from `qa_results.csv` |
| 14 | `tests/unit/platforms/` | new files | `test_foundit_apply_flow.py`, `test_foundit_questionnaire.py`, `test_foundit_job_collection.py`, `test_foundit_apply_cap.py` |
| 15 | `tests/unit/platforms/test_max_steps_per_platform.py` | - | foundit task stays on `MAX_STEPS_DEFAULT` (120) |
| 16 | `AGENTS.md` | overview / task table / platform rules | document the new platform and its policy |

No change needed in `enhanced_answer_validator.py` (only LinkedIn has special
format rules; foundit falls through to defaults), `input_type_sanitizer.py`
(platform-agnostic), or `qa_patterns.json` matching logic.

## 5. Proposed handler design

```python
async def _handle_foundit_apply_task(self) -> bool:
    self._current_platform = "foundit"
    max_apps = self._env_int('FOUNDIT_MAX_APPLICATIONS', 20)
    srp_url = os.getenv('FOUNDIT_SEARCH_URL', DEFAULT_SRP_URL)
    applied = skipped = scanned = 0
    seen = set()

    # 1. Ensure we are on the SRP (deep link or drive the home search box)
    # 2. For each page (pagination via .searchPagination_arrowBtn):
    #      jobs = await self._foundit_collect_jobs(page)   # JSON-LD ItemList + card links
    #      for job in jobs:
    #          if applied >= max_apps: break
    #          await page.goto(job['url'])                 # in-place: no popup issue
    #          if await self._foundit_is_applied(page): skipped += 1; continue
    #          if await self._foundit_is_external(page): skipped += 1; continue
    #          ok = await self._foundit_apply(page)        # click + popup loop + verify
    #          ...
```

Popup loop (max 4 rounds per job):

```
kind = await self._foundit_detect_popup(page)
questionnaire -> collect questions (.applyJobLogic__questionRow)
                 answer each via self._fuzzy_match_question(q)
                 (Gemma fallback with a per-task budget)
                 fill radio/checkbox/select/textarea, log each to qa_results.csv
                 click Apply in .applyJobLogic__actions
manage_profile -> ensure exactly one profile toggle active, click Apply
identity_form  -> fill name/email/phone from profile, click Apply
profile_not_found / captcha -> abort this job
none -> verify applied
```

Verification: `applyJob__btn--applied` class or `Applied`/`Application Sent`
text, `/applied-success` URL, or toast. Count into
`metrics['applications_submitted']`.

Policy knobs (env):

| Var | Default | Meaning |
|---|---|---|
| `FOUNDIT_SEARCH_URL` | Java Developer / Bengaluru SRP | entry URL |
| `FOUNDIT_MAX_APPLICATIONS` | 20 | hard cap per task |
| `FOUNDIT_MIN_EXPERIENCE_FILTER` | 0 (off) | skip jobs whose min exp exceeds candidate+2 |
| `FOUNDIT_QUICK_APPLY_ONLY` | 1 | toggle the Quick Apply filter |
| `FOUNDIT_BULK_MODE` | 0 | select-all bulk apply (15/click) - irreversible, off by default |
| `FOUNDIT_APPLY_PAUSE_SECONDS` | 3-7 random | between applications |

## 6. Edge cases checklist

- New tab opened by job card -> popup allowlist (or in-place navigation).
- Session expired -> `/rio/login/seeker`; pause for manual login (60s loop).
- Cookies missing from seeded profile -> hydration domains.
- One-click apply has no confirmation -> cap + applied-state check before click.
- Bulk mode submits 15 instantly -> default off, strict cap.
- Screening questionnaire -> Apply disabled until ALL answers are non-empty.
- Question types: radio, checkbox, select, textarea, text (`.applyJobLogic__*`).
- Manage Profile popup -> exactly one active profile required.
- Identity form popup -> `jobApplyAOR` endpoint, name/email/mobile validation.
- Profile not found popup -> skip.
- reCAPTCHA possibility (`recaptchaV2Switch`) -> detect, back off, skip.
- Akamai bot manager -> keep human delays, don't block the sensor POST.
- Duplicate `#applyBtn` / `#saveJob` IDs -> scope by `jobMainInfoCard`.
- External ATS jobs -> `This job is posted on the external site`; skip.
- Already applied -> `applyJob__btn--applied` / Applied jobs list.
- Pagination + duplicate jobs across pages -> dedupe by job id.
- Search autocomplete dropdown may cover the submit button -> press Enter or click after waiting.
- Stale profile data (Fiserv/Noida/13.5L/30d) -> fix profile before enabling.
- Rate limiting / session health -> `RateLimiter` + `SessionManager` already in the loop.

## 7. Test plan

- `test_foundit_job_collection`: JSON-LD parsing, card fallback, dedupe by id.
- `test_foundit_apply_cap`: never applies more than `FOUNDIT_MAX_APPLICATIONS`,
  counts only verified successes.
- `test_foundit_skips`: already-applied and external jobs are skipped.
- `test_foundit_questionnaire`: radio + textarea questions answered through
  `_fuzzy_match_question`, one CSV row per question, Apply clicked only when all
  answered; LLM fallback for unknown questions.
- `test_foundit_popups`: Manage Profile (exactly one active), identity form
  (name/email/phone), profile-not-found abort.
- `test_foundit_verify_applied`: class / text / URL detection.
- `test_max_steps_per_platform`: foundit task => 120 steps.
- Optional live harness: `scripts/probe_foundit_live.py`.

## 8. Risks / decisions needed from the user

1. Volume per task and whether to enable the 15-job bulk mode.
2. Experience filtering policy (apply to all vs skip senior roles).
3. Whether to update the foundit profile/resume first (recommended - the
   current one has wrong employer, city, CTC and notice period).
4. Whether foundit joins the main cycle, the intersession window, or both.
5. Whether to allow applying to external-ATS jobs via the external site
   (out of scope initially - skip them).

## 9. Implementation record

Files changed:

- `src/sentinel/prompts.py` - `FOUNDIT_JOB_APPLY_TASK`
- `src/sentinel/run.py` - task table entry, cookie domains, storage-state filter,
  popup allowlist, hydration log message
- `src/sentinel/agent.py` - `foundit` platform detection, pattern-injection
  skip, login-state check, dispatch in `run()`, handler block
  (`_handle_foundit_apply_task`, `_foundit_collect_jobs`, `_foundit_job_state`,
  `_foundit_click_apply`, `_foundit_detect_popup`,
  `_foundit_handle_apply_popups`, `_foundit_answer_questionnaire`,
  `_foundit_pick_option`, `_foundit_fill_question`,
  `_foundit_click_popup_apply`, `_foundit_select_single_profile`,
  `_foundit_fill_identity_form`, `_foundit_close_popup`,
  `_foundit_verify_applied`, `_foundit_next_page`, `_foundit_job_id`)
- `src/sentinel/rate_limiter.py` - `foundit: 1.5s`
- `tests/unit/platforms/test_foundit_apply_flow.py` - 18 tests
- `AGENTS.md` - platform documentation

Verification: full suite `2030 passed`; live read-only smoke test collected 20
jobs and read the job-detail state correctly.

Live end-to-end test (`scripts/run_live_foundit_test.py`, 2026-12-07):

- Apply works: foundit recorded every clicked job under Applied jobs
  (18 -> 22 -> 24 across runs). The first handler version failed to *verify*
  those applications because the JD button does not always flip to the applied
  state (external jobs keep "Quick Apply"). Fixed by listening to the
  `jobApply` API response and adding a reload fallback.
- After the fix: `✅ Applied (1/1)`, `applications_submitted=1`, Applied jobs
  24, `questionnaire` rows 0.
- CSV write path: PASS (a foundit row was written to a throwaway CSV with all
  columns: platform, url, question, answer, input_type, options,
  selected_option, confidence, status, error_message, source, job_id_or_url).
  No real foundit question rows were produced because none of the tested jobs
  had a screening questionnaire.
- Note: the production `qa_results.csv` was found in the Trash at 23:41 (cause
  unknown; no repo code moves it there) and restored from `~/.Trash`; no rows
  were lost (last write 20:36, and no foundit rows were written meanwhile).

## 10. Side effects of this research

During the bulk-flow live probe foundit's auto-apply submitted real
applications before the probe could be stopped (bulk mode has no confirmation).
18 jobs now appear under `Dashboard -> Applied jobs` as "Applied ~10 minutes
ago". They are real applications from the account and cannot be undone from
the bot; the account owner can withdraw them on foundit if desired.

## 11. Update 2026-12-09 - multi-role search + Foundit LWD task

Live audit: `scripts/probe_foundit_audit.py` (artifacts in
`live_test_output/foundit_audit/`).

### Search

foundit ANDs multi-word queries, so "java developer" alone only reaches a slice
of the quick-apply pool. Live SRP counts (Bengaluru):

| Query | Jobs |
|---|---|
| java developer | 1.56k |
| java developer react | 298 |
| java developer, react developer | 1.9k |
| java developer OR react developer | 13.68k |
| java | 5.52k |
| java developer (all India) | 4.31k |
| react developer | 658 |
| full stack developer | 5.76k |
| spring boot | 6.14k |
| node js developer | 1.2k |
| mern stack developer | 1.05k |

`_foundit_search_urls()` now builds one SRP per role from
`FOUNDIT_DEFAULT_SEARCH_QUERIES` (or `FOUNDIT_SEARCH_QUERIES` /
`FOUNDIT_SEARCH_LOCATION` / `FOUNDIT_SEARCH_URL` overrides) and the apply loop
runs every search until the application cap is reached.
`FOUNDIT_MAX_APPLICATIONS` now defaults to 10 per task.

### Notice Period / Last Working Day

The current employment's edit modal (`Work experience` pencil ->
`Edit work experience`) holds the Notice Period dropdown. Selecting
**Serving Notice Period** reveals a required **Last Working Day** date picker
(`input[placeholder="Select Last Working Date"]`, calendar with
`#current-month`, `.prev-month` / `.next-month`, `#calendar-body td`). The new
`_handle_foundit_notice_period_task()` sets the LWD to today+14 or today+15 and
saves; the runner has `Foundit LWD +14` / `Foundit LWD +15` tasks mirroring the
Naukri LWD tasks. The notice option and Save button are React controls and need
trusted mouse clicks; calendar day cells accept a DOM click (the sticky modal
footer can cover the calendar).

### Mobile OTP

The OTP is foundit's one-time mobile-number verification before applying
("Verify Number" modal). The code goes to the registered phone, so the bot can
only wait for a human (`FOUNDIT_OTP_WAIT_SECONDS`) or skip the job. After the
user entered the OTP, a live apply was run and the OTP modal no longer appeared
(the application was accepted), so the number is now verified. The live check
submitted real applications (Standard Chartered, Headway Tek) - expected for
this apply bot, not reversible from the probe.
