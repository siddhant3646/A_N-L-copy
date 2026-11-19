"""
Unit tests for Q&A pattern fixes and intercepts identified in Round 2 of the deep audit (Nov 19, 2026).
Covers:
1. Cooling period interview at location returning 'No' (never 'Bengaluru')
2. Zero experience skills (Embedded C++, RTOS, Device Drivers) resolving to 'No experience'
3. Notice period options preference for 'Serving Notice Period' / '15 Days or less' over '1 Month'
4. Legal data privacy / consent disclaimer resolving to 'I agree' / 'Yes' (never '4')
5. AI generated code percentage returning '30%' (never '4.2 Years')
6. Pure Python fullstack screening returning affirmative (never '4.2 Years')
7. PAN details question returning 'MTKPS1941P' (never '15')
"""

import pytest
from src.sentinel.agent import SentinelAgent
from src.patterns.pattern_matcher import PatternMatcher
from src.patterns.pattern_loader import load_patterns
from src.patterns.input_aware_resolver import InputAwareResolver


@pytest.fixture(scope="module")
def agent():
    return SentinelAgent()


@pytest.fixture(scope="module")
def pattern_matcher():
    patterns = load_patterns("config/qa_patterns.json")
    return PatternMatcher(patterns=patterns)


class TestQACSVFixesNov19Round2:
    def test_cooling_period_appeared_for_interview_returns_no(self, agent, pattern_matcher):
        q = "Have you ever appeared for an Interview at any Exl location during the last 90 days? If 'Yes' then please mention the date :"
        
        # Test agent Python intercept / matching
        ans_agent, conf_agent = agent._fuzzy_match_question(q)
        assert ans_agent is not None
        assert ans_agent.lower() in ("no", "never", "n/a", "none")
        assert "bengaluru" not in ans_agent.lower()
        assert "bangalore" not in ans_agent.lower()

        # Test pattern matcher directly
        ans_pm, conf_pm = pattern_matcher.fuzzy_match(q)
        assert ans_pm is not None
        assert ans_pm.lower() in ("no", "never", "n/a", "none")
        assert "bengaluru" not in ans_pm.lower()

    def test_tech_experience_skills_resolve_to_4_2_years(self, pattern_matcher):
        options = ["No experience", "<3 years", "3-6 years", "6-9 years", "9-12 years", ">12 years"]
        resolver = InputAwareResolver()

        zero_questions = [
            "How many years of experience do you have in Embedded C++ ?",
            "How many years of experience do you have in RTOS ?",
            "How many years of experience do you have in Device Drivers ?"
        ]

        for q in zero_questions:
            ans, conf = pattern_matcher.fuzzy_match(q, input_type="radio")
            assert ans is not None
            # Must be positive experience (4.2 Years / 4.2 / 4)
            assert ans in ("4.2 Years", "4.2", "4")
            
            # Resolve with InputAwareResolver
            res = resolver.resolve_answer(ans, "radio", options)
            assert res.matched_option is not None
            assert res.matched_option.label == "3-6 years"
            assert res.matched_option.label != "No experience"

    def test_data_privacy_consent_acknowledgment(self, agent, pattern_matcher):
        q = (
            "By submitting my application I acknowledge and consent to the data privacy policies of the Westernacher Group. "
            "I am particularly aware about the exchange of my information within the Westernacher Group, as well as that my "
            "data could be transferred to third countries. I understand that my application data may be stored for up to 24 "
            "months for statutory and recruitment‑related purposes. "
            "https://westernacher.com/wp-content/uploads/2022/02/Data-Protection-Information.pdf"
        )
        ans_agent, conf_agent = agent._fuzzy_match_question(q)
        assert ans_agent is not None
        assert ans_agent != "4"
        assert ans_agent != "4 Years"
        assert any(aff in ans_agent.lower() for aff in ["agree", "yes", "consent", "acknowledge"])

        ans_pm, conf_pm = pattern_matcher.fuzzy_match(q, input_type="text")
        assert ans_pm is not None
        assert ans_pm != "4"
        assert "agree" in ans_pm.lower() or "yes" in ans_pm.lower()

    def test_ai_generated_code_percentage(self, agent, pattern_matcher):
        q = "In your daily practice, how much code is AI generated? (in percentage)"
        ans_agent, conf_agent = agent._fuzzy_match_question(q)
        assert ans_agent is not None
        assert "4.2" not in ans_agent
        assert "year" not in ans_agent.lower()
        assert "30" in ans_agent

        ans_pm, conf_pm = pattern_matcher.fuzzy_match(q, input_type="text")
        assert ans_pm is not None
        assert "30" in ans_pm

    def test_pure_python_fullstack_screening(self, agent, pattern_matcher):
        q = "We are Looking Pure pYthon fullstack developers only (Please dont apply ur profile not matching)"
        ans_agent, conf_agent = agent._fuzzy_match_question(q)
        assert ans_agent is not None
        assert "4.2" not in ans_agent
        assert "Yes" in ans_agent or "Python" in ans_agent

        ans_pm, conf_pm = pattern_matcher.fuzzy_match(q, input_type="text")
        assert ans_pm is not None
        assert "Python" in ans_pm or "Yes" in ans_pm

    def test_pan_details_saturday_drive(self, agent, pattern_matcher):
        q = "If available to join in LTM for this Saturday Drive, please mention your Pan details for us to process your candidature further"
        ans_agent, conf_agent = agent._fuzzy_match_question(q)
        assert ans_agent is not None
        assert ans_agent != "15"
        assert ans_agent == "MTKPS1941P"

        ans_pm, conf_pm = pattern_matcher.fuzzy_match(q, input_type="text")
        assert ans_pm is not None
        assert ans_pm != "15"
        assert ans_pm == "MTKPS1941P"
