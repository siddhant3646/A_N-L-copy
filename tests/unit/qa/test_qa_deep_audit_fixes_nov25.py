import pytest
from src.patterns.pattern_matcher import create_matcher
from src.sentinel.agent import SentinelAgent
from src.sentinel import prompts


@pytest.fixture(scope="module")
def matcher():
    return create_matcher()


@pytest.fixture(scope="module")
def agent():
    return SentinelAgent(browser=None)


class TestDeepAuditFixesNov25:
    """Regression and verification tests for fixes identified in the Nov 25 deep audit."""

    def test_state_management_not_karnataka(self, agent):
        """Ensure state management questions return frontend libraries, NOT the Indian state 'Karnataka'."""
        questions = [
            "Which state management solutions have you worked with?",
            "What state management libraries have you used in React or Angular?",
            "Experience with state management (Redux, NgRx)",
            "Which state management tools do you prefer?",
        ]
        for q in questions:
            ans, conf = agent._fuzzy_match_question(q)
            assert ans is not None
            assert "karnataka" not in ans.lower(), f"Failed for '{q}': answered '{ans}'"
            assert any(lib in ans for lib in ("Redux", "NgRx", "Zustand", "Context API")), f"Failed for '{q}': got '{ans}'"
            assert conf >= 0.95

    def test_location_state_still_karnataka(self, agent):
        """Ensure geographic state questions still correctly return 'Karnataka'."""
        questions = [
            "Which state do you currently reside in?",
            "What state are you located in?",
            "State of residence?",
        ]
        for q in questions:
            ans, conf = agent._fuzzy_match_question(q)
            assert ans == "Karnataka", f"Failed for '{q}': got '{ans}'"
            assert conf >= 0.95

    def test_angular_performance_optimization_not_yes(self, matcher, agent):
        """Ensure open-ended performance optimization questions do NOT return boolean 'Yes'."""
        q = "What techniques have you used to optimize Angular application performance?"
        
        m_ans, m_conf = matcher.fuzzy_match(q, input_type="text")
        assert m_ans != "Yes", f"Matcher returned 'Yes' for '{q}'"
        assert any(term in m_ans.lower() for term in ("onpush", "lazy", "trackby", "concurrency", "optimize")), f"Got: {m_ans}"

        a_ans, a_conf = agent._fuzzy_match_question(q)
        assert a_ans != "Yes", f"Agent returned 'Yes' for '{q}'"
        assert any(term in a_ans.lower() for term in ("onpush", "lazy", "trackby", "concurrency", "optimize")), f"Got: {a_ans}"

    def test_relocation_timeframe_not_yes(self, matcher, agent):
        """Ensure 'How soon can you relocate' questions answer with availability timeframe, NOT boolean 'Yes'."""
        questions = [
            "How soon you can relocate to Australia",
            "How soon can you relocate to Australia?",
            "When can you relocate?",
            "How quickly can you relocate",
        ]
        for q in questions:
            a_ans, a_conf = agent._fuzzy_match_question(q)
            assert a_ans != "Yes", f"Agent answered 'Yes' to timeframe question '{q}'"
            assert any(term in a_ans.lower() for term in ("15", "days", "notice", "month")), f"Got: {a_ans}"
            assert a_conf >= 0.90

    def test_contact_info_resolution(self, agent):
        """Ensure email and mobile inquiries resolve to candidate facts."""
        email_q = "Your email address please"
        ans_email, conf_email = agent._fuzzy_match_question(email_q)
        assert ans_email == "siddhant3646@gmail.com"
        assert conf_email >= 0.95

        phone_q = "Please enter your contact mobile number"
        ans_phone, conf_phone = agent._fuzzy_match_question(phone_q)
        assert "7905828880" in ans_phone

    def test_chatbot_js_prechecks_and_lwd(self, agent):
        """Verify Naukri chatbot script includes pre-checks for email, phone, state management, and LWD."""
        import inspect
        source = inspect.getsource(agent._handle_chatbot_loop)
        assert "siddhant3646@gmail.com" in source
        assert "7905828880" in source
        assert "Redux, NgRx, Context API" in source
        assert "last working date" in source

    def test_linkedin_genuine_easy_apply_guard(self, agent):
        """Verify LinkedIn JS script includes isGenuineEasyApply guard against sidebar and external apply buttons."""
        import inspect
        source = inspect.getsource(agent._handle_scripted_fallback)
        assert "isGenuineEasyApply" in source
        assert "jobs-search-results-list" in source
        assert "!txt.includes('apply on')" in source

    def test_prompts_dynamic_dates(self):
        """Verify prompts contain non-empty dynamic date strings instead of frozen January dates."""
        assert "Date: " in prompts.COMMON_CONTEXT
        assert "Joining: " in prompts.COMMON_CONTEXT
        assert "2026" in prompts.COMMON_CONTEXT
        assert "Last Working Day (LWD): " in prompts.NAUKRI_JOB_APPLY_TASK
        assert "LWD: " in prompts.LINKEDIN_JOB_APPLY_TASK
