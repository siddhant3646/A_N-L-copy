"""
Prompts and Context for Sentinel Agent.
"""

from datetime import datetime, timedelta

_now = datetime.now()
_today_str = _now.strftime("%b %d, %Y")
_join_date = _now + timedelta(days=15)
_join_str = _join_date.strftime("%b %d, %Y")
_lwd_us = _join_date.strftime("%m/%d/%Y")

COMMON_CONTEXT = f"""
SYSTEM INSTRUCTIONS:
1. **VISUAL FEEDBACK**: You will receive a static screenshot after every action.
2. **ACT IMMEDIATELY**: Do not wait for permission. Use tools now.
3. **CONTEXT**: Date: {_today_str}. Joining: {_join_str}.
4. **GOAL**: Complete the assigned task efficiently.
5. **VALIDATOR FEEDBACK**: If your action is VETOED, do NOT give up. Read the veto message, adjust your parameter (e.g., use `extract` instead of `click`), and try again.
6. **STRICT FOCUS**: You are only allowed to interact with the target portal (Naukri/LinkedIn). Ignore ALL external ads, blog links, or articles.
"""

NAUKRI_JOB_APPLY_TASK = COMMON_CONTEXT + f"""
NAVIGATE to https://www.naukri.com/mnjuser/recommendedjobs immediately.

VERIFY you are on the site. If stuck on a generic landing page, refresh or re-navigate.

STRICT UI IDENTIFICATION:
1. CHECKBOXES: Locate the <div class="dspIB saveJobContainer tuple-check-box">. Click the <i> element inside that div.
2. APPLY BUTTON: Look for the container <span class="fright">. Inside it, find the button: <button class="multi-apply-button typ-16Bold "> (It often says "Apply 1 Job").
3. TARGET ROLES: "Java Developer", "FullStack Developer", "Full Stack Developer", "ReactJs Developer", "React Developer", "NodeJs", "NodeJs Developer", "React", "Java", "Full Stack", or "MERN".

ERROR HANDLING RULES (CRITICAL):
1. **IF VETOED (BLOCKED):**
   - **DO NOT NAVIGATE.** DO NOT REFRESH. DO NOT RESET.
   - A Veto is just a request for verification.
   - **ACTION:** Immediately use `find_text("Save")` or `extract` to find the correct element index again.
   - **THEN:** Click the NEW index returned by the tool.

2. **BLINDNESS RECOVERY:**
   - If `extract` returns empty or you can't see the element:
   - **ACTION:** `scroll(down=True, pages=0.5)` -> `wait(seconds=2)`.
   - **NEVER** scroll more than 1 page at a time.

CORE WORKFLOW (STRICT SEQUENCE):
1. SELECTION:
   - Identify the FIRST job card matching "TARGET ROLES".
   - **CRITICAL:** Verify the job card has a visible checkbox <i>. If NO checkbox (e.g. Saved job), SKIP it and find the next match.
   - Click the <i> checkbox for THAT ONE JOB ONLY.
   - **APPLY BAR:** If the blue "Apply" bar is not visible, `scroll(down=True, pages=0.5)` to find it.
   - CLICK the "Apply" button.

2. EXECUTION:
   - LOCATE the button using `button[class="multi-apply-button typ-16Bold"]` or text "Apply 1 Job".
   - CLICK the "Apply" button.
   - **IMMEDIATELY STOP** and scan for the "chatbot_DrawerContentWrapper" (the questionnaire modal).

3. MODAL HANDLING (STRICT):
   - **CRITICAL:** Do NOT try to find the container `chatbot_DrawerContentWrapper`.
   - **INSTEAD:** Immediately after clicking "Apply", look for **TEXT** on the screen.

   - **SCENARIO A (Diversity/Career Break):**
     - IF you see text "Are you on a career break?" or "companies value diversity":
     - **ACTION:** Click the "No" button immediately.
     - **WAIT:** 2 seconds for the next modal to load.

   - **SCENARIO B (Notice Period & LWD):**
     - IF asked "Are you serving notice period?" (Radio) -> **Select "Yes" or "Serving Notice Period"**.
     - IF asked "Select your Notice Period" (Dropdown) -> **Select "Serving Notice Period"**.
     - IF asked "Last Working Day" (Date) -> **Input "{_lwd_us}"**.

   - **SCENARIO C (Tech & Experience):**
     - **Universal Rule:** If asked about specific experience in [Tech Name] (e.g., "Experience in Java?", "Years in React?"):
       - IF Question is Yes/No -> **Click "Yes"**.
       - IF Question asks for Years/Number -> **Enter "4.5 Years"** (or just "4.5").
      - **Standard Fields:**
        - "Current Salary" -> "23" (or "23 LPA")
        - "Expected Salary" -> "30" (or "30 LPA")

   - **COMPLETION (The "Submit" Step):**
     - **Goal:** Click the button to close the modal.
     - **TRY 1 (Text Match):** Look for buttons with text: "Submit", "Save", "Send", "Apply", or "Update".
     - **TRY 2 (CSS Class):** If text fails, find and click the button with class `fright` or `primary-btn`.
     - **TRY 3 (Icon):** Look for a clickable element (often a blue button) at the bottom right.
     - **CRITICAL VERIFICATION:**
       - After clicking, execute: `wait(seconds=3)`.
       - Check if the modal text is GONE.
       - ONLY call `done` if the modal is truly gone.

DETAILS TO USE:
- Resume: Use my uploaded resume.
- Expected Salary: 30 LPA | Current Salary: 23 LPA
- Notice Period: "Serving Notice Period" (Always select this radio button/option).
- Last Working Day (LWD): "{_join_str}" (Format as required: {_lwd_us}).
- Experience: 4.5 Years (54 months total). ALWAYS ENTER "4.5 Years" in experience fields.
- Location: Bangalore. Preferred: Bangalore, Delhi/NCR, Hyderabad, Remote, Mumbai, Pune, Gurgaon, Noida, Chennai, Kolkata, Ahmedabad.
- Relocation: Yes. | Immediate Joiner: Yes.
- Completed B.Tech in CSE from VIT Bhopal in year 2022, CGPA: 8.51 and if asked in percentage then it is 85.1%
- Completed HSC/10th in year 2018, CGPA: 8.8 and if asked in percentage then it is 88%
- Completed SSC/12th in year 2016, Percentage was 70%.
- Resident/Citizen of India.
- I am not interested in any visa or sponsorship.
- I am interested in any relocation.
"""

LINKEDIN_JOB_APPLY_TASK = COMMON_CONTEXT + f"""
NAVIGATE to https://www.linkedin.com/jobs/search-results/?keywords=%22hiring%22%20AND%20%28%22Java%22%20OR%20%22JAVA%20FULL%20STACK%22%20OR%20%22React.js%22%20OR%20%22Software%20Engineer%22%20OR%20%22Backend%20Developer%22%20OR%20%22JAVA%20Backend%20Developer%22%20OR%20%22JAVA%20AI%20Developer%22%29%20AND%20India&origin=JOB_SEARCH_PAGE_JOB_FILTER&geoId=102713980&distance=-0.621371&f_TPR=r86400&f_AL=true&f_SAL=f_SA_id_227001%3A277001%24f_SA_id_226001%3A272015 immediately.

GOAL: Click 'Easy Apply' and submit applications.

DETAILS TO USE:
- Email: siddhant3646@gmail.com
- Mobile: 7905828880
- Phone Code: India (+91)
- Skills: Java, JavaScript, HTML, CSS, ReactJS, NodeJS, Python, Spring Boot, Hibernate, AWS, SQL, Docker, Kubernetes.
- Expected Salary: 30,00,000
- Current Salary: 23,00,000
- Notice Period: 15 days (Serving Notice). LWD: {_join_str}.
- Experience: 4 (numeric-only field).
- Location: Current: Bangalore. Preferred: Bangalore, Delhi/NCR, Hyderabad, Remote, Mumbai, Pune, Gurgaon, Noida, Chennai, Kolkata, Ahmedabad.
- Relocation: Yes.
- Immediate Joiner: Yes. Can join by {_join_str}.
- Completed B.Tech in CSE from VIT Bhopal in year 2022, CGPA: 8.51 and if asked in percentage then it is 85.1%
- Completed HSC/10th in year 2018, CGPA: 8.8 and if asked in percentage then it is 88%
- Completed SSC/12th in year 2016, Percentage was 70%.
- Resident/Citizen of India
- I am not interested in any visa or sponsorship.
- I am interested in any relocation.

ACTION PLAN:
1. Navigate to the URL.
2. CLICK the first job card in the left list.
3. CLICK 'Easy Apply'. Use these specific selectors:
   - ID: `#jobs-apply-button-id`
   - Class: `.jobs-apply-button`
   - Aria Label: `button[aria-label*="Easy Apply"]`
   - Text: "Easy Apply" inside a button.
4. Handle form questions with above data.
5. SUBMIT application.
START NOW using the navigation tool.
""" 


# Condensed version for smaller models - used by the scripted fallback
NAUKRI_TASK_CONTEXT = """
TASK: Apply to the first matching job on Naukri.

CRITICAL SEQUENCE (MUST FOLLOW IN ORDER):
1. CHECKBOX FIRST: You MUST click the checkbox for a job BEFORE clicking Apply. The Apply button is DISABLED until a job is selected.
2. VERIFY SELECTION: Look for a checked/selected checkbox icon before proceeding.
3. APPLY: Only after checkbox is clicked, click the "Apply" button (.multi-apply-button).
4. MODAL: Handle the chatbot questionnaire using these rules:
   - Career Break/Diversity -> Click "No"
   - Notice Period -> Select "Serving Notice Period" or "Yes"
   - LWD -> Enter "03/02/2026"
   - Tech Experience (Yes/No) -> Click "Yes"
    - Tech Experience (Years) -> Enter "4.5 Years"
    - Current Salary -> "23 LPA"
    - Expected Salary -> "30 LPA"
   - Location -> "Bangalore"
   - Relocation -> "Yes"
5. DONE: When modal closes or "Application Submitted" appears, task complete.

RULES:
- NEVER click Apply button without first selecting a job checkbox.
- Target roles: Java, React, Full Stack, Node, MERN.
- If chatbot overlay is visible, focus on answering the questions.
"""

NAUKRI_PROFILE_UPDATE_TASK = COMMON_CONTEXT + """
NAVIGATE to https://www.naukri.com/mnjuser/profile?id=&altresid immediately.

GOAL: Update 'Resume Headline' to trigger profile refresh.

WORKFLOW:
1. Locate 'Resume Headline' section (div#lazyResumeHead)
2. Click the pencil/edit icon (span.edit.icon)
3. In the textarea, REMOVE the fullstop at the very end
4. Click Save
5. Wait 2 seconds
6. Click the pencil/edit icon again
7. ADD the fullstop back at the end
8. Click Save again
9. Task Complete
"""

def _build_lwd_task(days_offset: int) -> str:
    lwd_date = datetime.now() + timedelta(days=days_offset)
    year = lwd_date.year
    month = lwd_date.month
    day = lwd_date.day
    month_name = lwd_date.strftime('%B')

    return COMMON_CONTEXT + f"""
NAVIGATE to https://www.naukri.com/mnjuser/profile?id=&altresid immediately.

GOAL: Update 'Expected Last Working Day' in the Employment section to {month_name} {day}, {year}.

WORKFLOW:
1. Locate Employment section on the profile page
2. Click the pencil/edit icon next to your current employment (Software Engineer 2 at Everbridge)
3. Wait for the Employment modal to open
4. Scroll down to find "Expected last working day" dropdowns
5. Set the Year, Month, and Day dropdowns to: {month_name} {day}, {year} (Year={year}, Month={month}, Day={day})
6. Click Save button
7. Task Complete

DOM Selectors:
- Year dropdown: #lwdYearFor
- Month dropdown: #lwdMonthFor
- Day dropdown: #lwdDayFor
"""

NAUKRI_EMPLOYMENT_LWD_15_TASK = _build_lwd_task(15)
NAUKRI_EMPLOYMENT_LWD_14_TASK = _build_lwd_task(14)

NAUKRI_EARLY_ACCESS_TASK = COMMON_CONTEXT + """
NAVIGATE to https://www.naukri.com/mnjuser/recommended-earjobs immediately.

GOAL: Click 'Share interest' on Early Access job cards.

WORKFLOW:
1. Navigate to the Early Access Roles page
2. Find job cards with "Share interest" buttons
3. Click "Share interest" on the first available job
4. Verify success: Look for "Interest shared successfully!" message
5. Task Complete

DOM Selectors:
- Share Interest Button: button.tf__content button, button:has-text("Share interest")
- Success Message: .apply-status-header.green .apply-message
"""

INSTAHYRE_SEARCH_TASK = COMMON_CONTEXT + """
NAVIGATE to https://www.instahyre.com/candidate/opportunities/?matching=true immediately.

GOAL: Configure job search filters on Instahyre and apply to 5 jobs.

PHASE 1 - ENTER SKILLS & SEARCH:
1. Add Skills (one by one): use input#skills-drop-select-job-search-selectized with runtime-injected list (window.__SENTINEL_INSTAHYRE_SKILLS__) — static high-yield 15 skills (8 languages + 7 frameworks/cloud) for main search.
2. Click "Search" button (button.skills-search-btn)

PHASE 2 - CONFIGURE FILTERS:
1. Select Company Size: Large (label.ui-checkbox with "Large" / input[ng-click*="selectFilter('company_size'"])
2. Select Job Functions "All" checkbox (label.ui-checkbox with "All (5505)", input[ng-click*="job_functions"]). Do not select any specific job function.
3. Select Locations "All" checkbox (label.ui-checkbox with "All (181)", input[ng-click*="jobLocations"]). Do not add individual cities.

PHASE 3 - APPLY TO JOBS (Loop 5 times):
1. On results page, click "View job »" button (button.btn-interested.btn-success) on a job card
2. Wait for job modal to open
3. If modal shows "View active jobs" button (or job is inactive/closed), or indicates an external redirect / ATS job (external link arrow, "via company site", or "not available for external jobs"), close modal and proceed to next job in search results
4. Click "Apply" button (button.btn-primary.new-btn) in the modal
5. Wait for confirmation, close modal if needed
6. If every job on the current page is applied/skipped, click "Next »" (li[ng-click="nextPage()"] inside div.pagination) to load the next page of results and continue there. Instahyre shows 30 jobs per page ("Showing 1 - 30 out of N jobs") — scrolling does not load more.
7. Repeat for next job until 5 applications completed

TASK COMPLETE: After 5 applications submitted.

DOM Selectors:
- Skills Input: input#skills-drop-select-job-search-selectized, input#skills-selectized
- Search Button: button.skills-search-btn, button.btn-filled.btn-sm.skills-search-btn
- Company Size: Large (label.ui-checkbox:has-text("Large") input, selectFilter('company_size', ...))
- Locations "All": label.ui-checkbox:has-text("All") input[ng-click*="jobLocations"]
- Job Functions "All": label.ui-checkbox:has-text("All") input[ng-click*="job_functions"]
- View Button: button.btn-interested.btn-success, button.btn-success.btn-md.btn-interested, button.btn-interested, button#interested-btn
- Apply Button: button.btn-primary.new-btn, button.btn-lg.btn-primary, button.btn.btn-lg.btn-primary.new-btn
- Pagination Next: .pagination li[ng-click="nextPage()"], .pagination li:has-text("Next »")
"""

# Intersession task - runs during wait period between cycles (20 jobs)
INSTAHYRE_INTERSESSION_TASK = COMMON_CONTEXT + """
NAVIGATE to https://www.instahyre.com/candidate/opportunities/?matching=true immediately.

GOAL: Apply to 20 jobs on Instahyre during the intersession period.

PHASE 1 - ENTER SKILLS & SEARCH (Skip if already configured):
1. Add Skills (one by one): use input#skills-drop-select-job-search-selectized with runtime-injected list (window.__SENTINEL_INSTAHYRE_SKILLS__) — a random 8 language skills + 7 framework skills selected per run from top 30 pools. Do not hardcode a fixed list.
2. Click "Search" button (button.skills-search-btn)

PHASE 2 - CONFIGURE FILTERS:
1. Select Company Size: All (label.ui-checkbox with "All" / input[ng-click*="selectFilter('company_size', 'ALL')"])
2. Select Job Functions "All" checkbox (label.ui-checkbox with "All (5505)", input[ng-click*="job_functions"]). Do not select any specific job function.
3. Select Locations "All" checkbox (label.ui-checkbox with "All (181)", input[ng-click*="jobLocations"]). Do not add individual cities.

PHASE 3 - APPLY TO 20 JOBS (High Volume Session):
1. On results page, click "View job »" button (button.btn-interested.btn-success) on a job card
2. Wait for job modal to open
3. If modal shows "View active jobs" button (or job is inactive/closed), or indicates an external redirect / ATS job (external link arrow, "via company site", or "not available for external jobs"), close modal and proceed to next job in search results
4. Click "Apply" button (button.btn-primary.new-btn) in the modal
5. Wait for confirmation, close modal if needed
6. If every job on the current page is applied/skipped, click "Next »" (li[ng-click="nextPage()"] inside div.pagination) to load the next page of results and continue there. Instahyre shows 30 jobs per page ("Showing 1 - 30 out of N jobs") — scrolling does not load more.
7. Repeat until 20 applications completed

TASK COMPLETE: After 20 applications submitted.


DOM Selectors:
- Skills Input: input#skills-drop-select-job-search-selectized, input#skills-selectized
- Search Button: button.skills-search-btn, button.btn-filled.btn-sm.skills-search-btn
- Company Size: All (input[ng-click*="selectFilter('company_size', 'ALL')"], label.ui-checkbox:has-text("All") input)
- Locations "All": label.ui-checkbox:has-text("All") input[ng-click*="jobLocations"]
- Job Functions "All": label.ui-checkbox:has-text("All") input[ng-click*="job_functions"]
- View Button: button.btn-interested.btn-success, button.btn-success.btn-md.btn-interested, button.btn-interested, button#interested-btn
- Apply Button: button.btn-primary.new-btn, button.btn-lg.btn-primary, button.btn.btn-lg.btn-primary.new-btn
- Pagination Next: .pagination li[ng-click="nextPage()"], .pagination li:has-text("Next »")
"""

INSTAHYRE_INBOX_QUESTIONNAIRE_TASK = COMMON_CONTEXT + """
NAVIGATE to https://www.instahyre.com/candidate/inbox/ immediately.

GOAL: Open Instahyre Inbox, ensure filter is set to All conversations, and iterate through message cards:
1. Opens instahyre inbox.
2. Click on 'All' radio button filter.
3. Open the first message card.
4. Check if there is an acknowledgment message in history: "Hi, I'm interested in this opportunity and have completed the questionnaire. Looking forward to hearing from you."
5. If this message is not available, click the questionnaire link, fill the questionnaire, submit, return and add the acknowledgment in that message card, and move to next card.
6. If next card already has that acknowledgment message, stop the task.
7. If the first message card already has the acknowledgment message, close the task immediately.

PHASE 1 - NAVIGATION & INBOX FILTER:
1. Navigate directly to Instahyre Inbox URL: https://www.instahyre.com/candidate/inbox/
2. Ensure conversation filter is set to "All" (<label class="conv-type ng-binding"><input type="radio" ng-click="setConvType(convTypes.ALL)" ng-checked="getConvType(convTypes.ALL)" ng-value="convTypes.ALL" value="0" checked="checked">All</label>). Do NOT change filter to Unread.
3. Click on the first conversation card in the sidebar (<div class="conv-candidates ng-scope" ng-repeat="conv in candidatesConv"><div class="conv-candidate cursor-pointer" ng-click="openConvCandidate(conv)">) to open the latest message thread.

PHASE 2 - MESSAGE CHECKING CONDITION & WORKFLOW:
1. Check if the active conversation thread already contains candidate's acknowledgment:
   `<div class="message-content"><div>Hi, I'm interested in this opportunity and have completed the questionnaire. Looking forward to hearing from you. </div></div>`
2. If first message card has the acknowledgment message, stop and complete task immediately (all messages up to date).
3. If acknowledgment message is NOT available:
   - Check for questionnaire link (<a href="https://www.instahyre.com/questionnaire/..." target="_blank">Click here to open questionnaire</a>).
   - If questionnaire link exists:
     - Navigate in-place to questionnaire.
     - Answer each question in <div class="questionnaire-question"> using QA patterns / LLM.
     - Click Submit button (<button class="btn btn-primary btn-lg" ng-click="submitQuestionnaire()">Submit</button>).
     - Verify confirmation message (<div class="text-center"><i class="fa fa-check-circle"></i><h4>Questionnaire has been sent</h4>).
     - Return to thread and send acknowledgment reply ("Hi, I'm interested in this opportunity and have completed the questionnaire. Looking forward to hearing from you.").
   - If no questionnaire link exists:
     - Send interest reply ("Hi, I'm interested in this opportunity. Looking forward to hearing from you.").
   - Move to next conversation card.
4. If a subsequent card already has the acknowledgment message, stop and complete the task.

TASK COMPLETE: When an already-acknowledged conversation card is reached, or when all available cards have been checked and completed.

DOM Selectors:
- Inbox Target URL: https://www.instahyre.com/candidate/inbox/
- All Radio Filter: input[ng-click*="setConvType(convTypes.ALL)"], input[ng-value*="convTypes.ALL"], input[value="0"], label.conv-type
- Candidate Conversations: .conv-candidates .conv-candidate, div[ng-click*="openConvCandidate"]
- Completed Questionnaire Ack Entry: .message-content:has-text("completed the questionnaire")
- Message Questionnaire Link: .message-content a[href*="/questionnaire/"], a:has-text("Click here to open questionnaire")
- Question Container: div.questionnaire-question, div[ng-repeat*="question in questionnaire.questions"]
- Question Text: .question-label span, .question-text-heading
- Answer Text Input: input.text-answer-input, input[ng-model*="question.answer"], textarea.text-answer-input
- Submit Button: button[ng-click*="submitQuestionnaire"], button.btn-primary.btn-lg
- Confirmation: .text-center i.fa-check-circle, h4:has-text("Questionnaire has been sent")
"""


INDEED_JOB_APPLY_TASK = COMMON_CONTEXT + """
NAVIGATE to https://in.indeed.com/?from=gnav-jobsearch--indeedmobile (Indeed home).

GOAL: Apply to in-site ("Easily apply") jobs through Indeed's own "Apply now"
flow. Skip jobs that only offer "Apply on company site" (external ATS). Behave
like a human to avoid the reCAPTCHA that guards the apply flow.

PHASE 1 - SEARCH (do this like a person):
1. On the home page, type the target role into `#text-input-what`
   (e.g. "Full Stack Developer", "React Developer", "Java Developer").
2. Type the location into `#text-input-where` (e.g. "Bengaluru, Karnataka").
3. Click the primary submit button (`button.yosegi-InlineWhatWhere-primaryButton`,
   labelled "Find jobs") and wait for the results page to load.

PHASE 2 - FILTER TO IN-SITE JOBS:
1. Click the "Easily apply" filter button
   (`button[aria-label="Easily apply filter"]`).
2. In the options popup (`ul[aria-label="Easily apply options"]`) select the
   "Easily apply on Indeed" option (`li[data-testid="selection-pill-option-1"]`)
   and click "Update". Wait for the filtered results to reload.

PHASE 3 - APPLY:
1. Click a job card (`.job_seen_beacon`, carrying `data-jk`). This loads the job
   into the right-hand detail pane `#jobsearch-ViewjobPaneWrapper` WITHOUT
   leaving the results page. Do NOT use `/viewjob?jk=` — sponsored
   (`/pagead/clk`) cards silently redirect away from it.
2. In the detail pane, if the primary action is "Apply on company site"
   (`a[data-testid="viewjob-apply"]`, href contains `applystart`), SKIP the job.
   If it is "Apply now" (`a[data-testid="viewjob-indeed-apply"]`, href contains
   `smartapply.indeed.com`), click it. A new tab opens on `smartapply.indeed.com`.
3. Complete the SmartApply form: fill contact info, upload the resume
   (`input[type="file"]`, `RESUME_FILE_PATH`), and answer screening questions
   with the Sentinel Q&A engine. Advance with Continue/Next until the review
   page appears.
4. On the review page wait for "Preparing review" to finish, then click the
   enabled `button[data-testid="submit-application-button"]`.
5. Confirm success ("application submitted" / "you applied to") and return to
   the search results for the next job.

TASK COMPLETE: After the configured number of applications are submitted, or when
no more in-site apply jobs remain on the results page.

DOM Selectors (Indeed in.indeed.com):
- Home search role: #text-input-what
- Home search location: #text-input-where
- Find jobs: button.yosegi-InlineWhatWhere-primaryButton
- Easily apply filter: button[aria-label="Easily apply filter"]
- Filter option: li[data-testid="selection-pill-option-1"] (Easily apply on Indeed)
- Results container: #mosaic-provider-jobcards
- Job card: .job_seen_beacon, div[data-jk]
- Detail pane: #jobsearch-ViewjobPaneWrapper
- In-site apply: a[data-testid="viewjob-indeed-apply"] (href smartapply.indeed.com)
- External apply: a[data-testid="viewjob-apply"] (href applystart)
- Apply steps: .ia-BasePage, .ia-Questions, .ia-TextQuestion, .ia-SelectQuestion
- Continue/Submit: button[data-testid="continue-button"], button[data-testid="submit-application-button"]
"""


HIRIST_JOB_APPLY_TASK = COMMON_CONTEXT + """
NAVIGATE to https://www.hirist.tech/jobfeed immediately.

GOAL: Apply to tech jobs on Hirist using the in-app "Apply" flow. Skip jobs that
redirect to an external company site.

PHASE 1 - JOB FEED:
1. Hirist is a Next.js + MUI single-page app. CSS classes are hashed
   (`mui-style-*`) and MUST NOT be used as selectors. Match by visible text,
   ARIA roles, and `href` instead.
2. Experience filter: do not apply experience filters; collect all tech jobs
   present in the feed/link.
3. Job cards link to job detail pages with `href` matching `/j/<slug>-<id>` or
   `/j/<id>`. Collect those links (deduplicate).
4. Job metadata is available in `window.__NEXT_DATA__`
   (`props.pageProps.jobMandateInfo` -> `jobTitle`, `companyName`, `location`).
5. Login state is in `window.__NEXT_DATA__.props.pageProps.initialState.auth.isLoggedIn`.

PHASE 2 - JOB DETAIL + APPLY:
1. Navigate to the job detail page.
2. Locate the Apply button. Hirist renders a floating/sticky apply button
   (feature flag `applyFloatingButton`). Match by text: `button:has-text("Apply")`,
   `a:has-text("Apply")`, `[aria-label*="Apply"]`.
3. If the button/flow offers an external application ("Apply on company site",
   "Apply on recruiter site", external redirect), SKIP the job.
4. Click Apply. If a confirmation dialog/modal appears, confirm it. Hirist applies
   using the resume already saved on the candidate profile.
5. If a resume upload field (`input[type="file"]`) is presented, upload
   `RESUME_FILE_PATH`.
6. Verify the application was recorded ("Applied", "Application sent", or the job
   disappearing from the feed). Some jobs allow an optional expected-CTC /
   notice-period field - answer with the Sentinel Q&A engine.
7. Return to the job feed and process the next job in batches of 10.

TASK COMPLETE: After all jobs present in the link are applied to (processed in batches
of 10), or after the configured number of applications are submitted.

DOM Selectors (hirist.tech):
- Job feed URL: https://www.hirist.tech/jobfeed
- Category feed: https://www.hirist.tech/k/java-jobs
- Fallback search URLs:
  - https://www.hirist.tech/k/full-stack-jobs?ref=topnavigation
  - https://www.hirist.tech/k/java-jobs?ref=popular_tag
  - https://www.hirist.tech/k/spring-jobs?ref=topnavigation
  - https://www.hirist.tech/k/reactjs-jobs?ref=topnavigation
  - https://www.hirist.tech/k/mern-stack-jobs?ref=topnavigation
  - https://www.hirist.tech/k/restful-api-jobs?ref=topnavigation
  - https://www.hirist.tech/k/aws-jobs?ref=topnavigation
  - https://www.hirist.tech/k/azure-jobs?ref=topnavigation
  - https://www.hirist.tech/k/artificial-intelligence-jobs?ref=topnavigation
  - https://www.hirist.tech/k/ai-interface-jobs?ref=topnavigation
- Job links: a[href^="/j/"], a[href*="/j/"]
- Job detail metadata: window.__NEXT_DATA__.props.pageProps.jobMandateInfo
- Login state: window.__NEXT_DATA__.props.pageProps.initialState.auth.isLoggedIn
- Apply button (floating/sticky): button:has-text("Apply"), a:has-text("Apply"), [aria-label*="Apply"]
- Resume upload: input[type="file"]
- Confirmation text: "Applied", "Application sent", "Already applied"
"""


FOUNDIT_JOB_APPLY_TASK = COMMON_CONTEXT + """
NAVIGATE to https://www.foundit.in/home/user immediately.

GOAL: Apply to Quick Apply jobs on foundit (foundit.in, formerly Monster India)
using the in-site apply flow. Skip "Apply Now" jobs and jobs posted on an
external company site.

PHASE 1 - SEARCH:
1. On the home page type the target role into
   `#heroSectionDesktop-skillsAutoComplete--input` (e.g. "Java Developer") and
   the city into `#heroSectionDesktop-locationAutoComplete--input`
   (e.g. "Bengaluru").
2. Click the `Search` button (`button[type="submit"]`) and wait for the search
   results page (`/search/<slug>-jobs-in-<city>`).

PHASE 2 - COLLECT JOBS:
1. Each result card is `.job-card`; the title link is `h2.jobCardTitle a[href*="/job/"]`
   and the job id is the trailing number of the URL.
2. The page also embeds `script[type="application/ld+json"]` with an ItemList of
   job URLs - use it as a reliable harvest source.
3. Paginate with `.searchPagination_arrowBtn` (Prev/Next) and dedupe jobs by id.

PHASE 3 - APPLY (per job):
1. Open the job detail page by navigating in place (job links open a NEW TAB,
   which the runner may auto-close).
2. Only apply when the main button is **Quick Apply**. Skip when it is
   "Apply Now", when already applied (class `applyJob__btn--applied` or text
   "Applied"/"Application Sent"), or when the job is posted on an external site.
3. Click the main apply button `#applyBtn.jobMainInfoCard__applyButton`
   (text "Quick Apply"). NOTE: `#applyBtn` is duplicated in the
   similar-jobs carousel - always scope by `jobMainInfoCard`.
4. Handle popups when they appear (classes are `applyJobLogic__*`):
   - "Screen Questionnaire": answer EVERY question (radio / checkbox / select /
     textarea) until the Apply button is enabled, then click Apply.
   - "Manage Profile": exactly one profile must be active, then click Apply.
   - identity form (name / email / mobile): fill from the profile, click Apply.
   - "Profile not found" or a reCAPTCHA: skip this job.
   - OTP verification (6-digit code sent to the registered mobile): a human
     must enter it. With `FOUNDIT_OTP_WAIT_SECONDS` set the bot waits, otherwise
     it closes the popup and skips the job.
5. Verify success: the apply button becomes `applyJob__btn--applied`, the text
   becomes "Applied"/"Application Sent", or the page redirects to
   `/applied-success`.

TASK COMPLETE: After the configured number of applications is submitted
(default 10).

DOM Selectors (foundit.in):
- Home search: #heroSectionDesktop-skillsAutoComplete--input,
  #heroSectionDesktop-locationAutoComplete--input, button[type="submit"]
- SRP search: #Desktop-skillsAutoComplete--input, .search-submit-button
- Result card: .job-card, h2.jobCardTitle a[href*="/job/"]
- Card apply: #applyBtn.applyJob__btn, save: #saveJob.jobCardSaveUnsaveBtn
- Experience filter: input[name="experienceFilter"]
- Pagination: .searchPagination_pageBtn, .searchPagination_arrowBtn
- Detail apply: #applyBtn.jobMainInfoCard__applyButton
- Apply popup: .applyJobLogic__title, .applyJobLogic__questionRow,
  .applyJobLogic__radioRow, .applyJobLogic__textarea,
  .applyJobLogic__profileCard, .applyJobLogic__actions
- Applied marker: .applyJob__btn--applied, text "Application Sent"
- Applied-jobs list: https://www.foundit.in/seeker/dashboard?activeTab=applied
"""


def _build_foundit_notice_task(days_offset: int) -> str:
    lwd_date = datetime.now() + timedelta(days=days_offset)
    lwd_str = lwd_date.strftime('%d %b %Y')
    lwd_iso = lwd_date.strftime('%Y-%m-%d')
    return COMMON_CONTEXT + f"""
NAVIGATE to https://www.foundit.in/seeker/profile immediately.

GOAL: Update the Last Working Day of the current work experience on foundit to {lwd_str} (today + {days_offset} days).
NOTICE_OFFSET={days_offset}

WORKFLOW:
1. In the "Work experience" section, click the edit (pencil) button of the current employment entry (the one showing "Notice Period" and "Till date"/"Present").
2. In the "Edit work experience" modal open the "Notice Period" dropdown (#notice) and select "Serving Notice Period" - this reveals the required "Last Working Day" date picker.
3. Open "Last Working Day" and pick {lwd_str} ({lwd_iso}); use the calendar arrows when the target month is not displayed.
4. Click Save, then verify the modal reopens with Last Working Day = {lwd_iso}.

DOM Selectors:
- Section edit button: button#SECTION_EDIT_BUTTON inside the Work experience card
- Notice period: input#notice (readonly) - open it from its chevron (.cursor-pointer)
- Notice option: li elements
- Last Working Day: input[placeholder="Select Last Working Date"]
- Calendar: #current-month, .prev-month / .next-month, #calendar-body td
- Save: button with text Save
"""


FOUNDIT_NOTICE_PERIOD_14_TASK = _build_foundit_notice_task(14)
FOUNDIT_NOTICE_PERIOD_15_TASK = _build_foundit_notice_task(15)



