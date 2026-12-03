"""Regression tests for the LinkedIn duplicate-success recount bug.

Symptom: after a single real Easy Apply submission, the loop kept re-detecting
a lingering post-submit success screen and inflated ``linkedin_applications``
(e.g. "Reports 5 apps, only 1 real"). The counter is now deduped by the resolved
LinkedIn job id, so a success can only be counted once per job.
"""

import inspect
from unittest.mock import MagicMock

from src.sentinel.agent import SentinelAgent


class TestLinkedInDuplicateSuccess:
    def setup_method(self):
        self.agent = SentinelAgent()

    # ── Job-id resolution ────────────────────────────────────────────────

    def test_page_job_id_from_standalone_view_path(self):
        """Direct Easy Apply lands on /jobs/view/<id>/ — no currentJobId query param."""
        page = MagicMock()
        page.url = "https://www.linkedin.com/jobs/view/4497622643/?refId=abc"
        self.agent._page = page
        assert self.agent._linkedin_page_job_id() == "4497622643"

    def test_page_job_id_from_search_current_job_param(self):
        page = MagicMock()
        page.url = "https://www.linkedin.com/jobs/search/?currentJobId=4102938477&keywords=java"
        self.agent._page = page
        assert self.agent._linkedin_page_job_id() == "4102938477"

    def test_page_job_id_strips_urn_prefix(self):
        page = MagicMock()
        page.url = "https://www.linkedin.com/jobs/search/?currentJobId=urn:li:jobPosting:123456"
        self.agent._page = page
        assert self.agent._linkedin_page_job_id() == "123456"

    def test_page_job_id_empty_for_unrelated_url(self):
        page = MagicMock()
        page.url = "https://www.linkedin.com/feed/"
        self.agent._page = page
        assert self.agent._linkedin_page_job_id() == ""

    def test_page_job_id_empty_without_page(self):
        self.agent._page = None
        assert self.agent._linkedin_page_job_id() == ""

    # ── Counting / dedupe ────────────────────────────────────────────────

    def test_counts_a_new_job(self):
        page = MagicMock()
        page.url = "https://www.linkedin.com/jobs/view/111/"
        self.agent._page = page
        assert self.agent._count_linkedin_success(source="t") is True
        assert self.agent.linkedin_applications == 1
        assert self.agent._linkedin_last_counted_job_id == "111"
        assert self.agent.metrics["applications_submitted"] == 1

    def test_duplicate_same_job_not_recounted(self):
        page = MagicMock()
        page.url = "https://www.linkedin.com/jobs/view/111/"
        self.agent._page = page
        assert self.agent._count_linkedin_success(source="first") is True
        # Stale success re-detected for the same job -> ignored.
        assert self.agent._count_linkedin_success(source="stale") is False
        assert self.agent.linkedin_applications == 1

    def test_duplicate_ignored_even_after_guard_reset(self):
        """The old boolean guard reset on JOB_SELECTED/EASY_APPLY_CLICKED.

        The job-id dedupe must survive that reset so a stale success screen is
        never recounted.
        """
        page = MagicMock()
        page.url = "https://www.linkedin.com/jobs/view/111/"
        self.agent._page = page
        assert self.agent._count_linkedin_success() is True

        # Simulate the guard resets that happen on JOB_SELECTED / EASY_APPLY_CLICKED
        self.agent._linkedin_suppress_duplicate_success = False

        assert self.agent._count_linkedin_success() is False
        assert self.agent.linkedin_applications == 1

    def test_two_different_jobs_both_counted(self):
        page = MagicMock()
        page.url = "https://www.linkedin.com/jobs/view/111/"
        self.agent._page = page
        assert self.agent._count_linkedin_success() is True

        page.url = "https://www.linkedin.com/jobs/view/222/"
        self.agent._linkedin_suppress_duplicate_success = False
        assert self.agent._count_linkedin_success() is True
        assert self.agent.linkedin_applications == 2

    def test_falls_back_to_boolean_guard_without_job_id(self):
        page = MagicMock()
        page.url = "https://www.linkedin.com/feed/"
        self.agent._page = page
        assert self.agent._count_linkedin_success() is True
        # No usable id -> boolean guard blocks an immediate recount.
        assert self.agent._count_linkedin_success() is False
        assert self.agent.linkedin_applications == 1

    def test_reset_per_task_state_clears_dedupe(self):
        page = MagicMock()
        page.url = "https://www.linkedin.com/jobs/view/111/"
        self.agent._page = page
        self.agent._count_linkedin_success()
        self.agent.reset_per_task_state()
        assert self.agent.linkedin_applications == 0
        assert self.agent._linkedin_last_counted_job_id == ""
        assert self.agent._linkedin_active_job_id == ""
        assert self.agent._linkedin_suppress_duplicate_success is False

    # ── Injected JS carries the /jobs/view path fallback ─────────────────

    def test_injected_js_has_jobs_view_path_fallback(self):
        # The injected JS regex literal is written with escaped slashes, so the
        # Python source text contains a double backslash before each slash.
        needle = r"\\/jobs\\/view\\/"
        assert needle in inspect.getsource(self.agent._handle_scripted_fallback)
        assert needle in inspect.getsource(self.agent._cleanup_linkedin_post_submit_dialog)
        assert needle in inspect.getsource(self.agent._select_next_job_card)
