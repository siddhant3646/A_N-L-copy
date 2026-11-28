import pytest
from src.patterns.pattern_matcher import create_matcher
from src.patterns.input_aware_resolver import InputAwareResolver
from src.sentinel.agent import SentinelAgent


@pytest.fixture(scope="module")
def matcher():
    return create_matcher()


@pytest.fixture(scope="module")
def resolver():
    return InputAwareResolver()


@pytest.fixture(scope="module")
def agent():
    return SentinelAgent(browser=None)


class TestQACsvFixesNov23:
    """Verify Q&A fixes for patterns identified from the Nov 23 audit."""

    def test_preferred_name(self, matcher, agent):
        # 1. "Preferred name" must resolve to "Siddhant", not location string or "N/A"
        questions = [
            "Preferred name",
            "Preferred first name",
            "What is your preferred name?",
            "Preferred Name / Nickname",
        ]
        for q in questions:
            m_ans, m_conf = matcher.fuzzy_match(q, input_type="text")
            assert m_ans == "Siddhant", f"Matcher failed for '{q}': got {m_ans}"
            assert m_conf >= 0.8

            a_ans, a_conf = agent._fuzzy_match_question(q)
            assert a_ans == "Siddhant", f"Agent failed for '{q}': got {a_ans}"
            assert a_conf >= 0.95

    def test_visa_sponsorship_followup(self, matcher, agent):
        # 2. Visa sponsorship follow-up details should answer "N/A", not "Serving Notice Period"
        questions = [
            "If you answered yes, what is your current visa status?",
            "If you answered yes to requiring sponsorship, what is your current status?",
            "If yes, what is your current visa status?",
        ]
        for q in questions:
            m_ans, m_conf = matcher.fuzzy_match(q, input_type="text")
            assert m_ans == "N/A", f"Matcher failed for '{q}': got {m_ans}"

            a_ans, a_conf = agent._fuzzy_match_question(q)
            assert a_ans == "N/A", f"Agent failed for '{q}': got {a_ans}"
            assert a_conf >= 0.95

    def test_ex_employee_infoedge(self, matcher, agent):
        # 3. InfoEdge full-time employee question must answer "No", never "Yes"
        questions = [
            "Have you worked as a full-time employee with InfoEdge?",
            "Have you worked as a full time employee with InfoEdge?",
            "Worked as a full-time employee with InfoEdge",
        ]
        for q in questions:
            m_ans, m_conf = matcher.fuzzy_match(q, input_type="radio")
            assert m_ans == "No", f"Matcher failed for '{q}': got {m_ans}"

            a_ans, a_conf = agent._fuzzy_match_question(q)
            assert a_ans == "No", f"Agent failed for '{q}': got {a_ans}"
            assert a_conf >= 0.95

    def test_employee_code_followup(self, matcher, agent):
        # 4. Employee code follow-up should answer "NA", never "Yes"
        questions = [
            "If Yes, Please share the Employee Code",
            "If yes, please share the employee code",
            "Please share the Employee Code",
        ]
        for q in questions:
            m_ans, m_conf = matcher.fuzzy_match(q, input_type="text")
            assert m_ans in ("NA", "N/A"), f"Matcher failed for '{q}': got {m_ans}"

            a_ans, a_conf = agent._fuzzy_match_question(q)
            assert a_ans in ("NA", "N/A"), f"Agent failed for '{q}': got {a_ans}"

    def test_currently_residing_and_preferred_location(self, matcher, agent):
        # 5. Combined residing & preferred location (including "preffered" typo)
        questions = [
            "What is your currently residing Location & Preffered Location",
            "What is your currently residing location & preferred location",
            "Currently residing location & preferred location",
            "Residing location & preferred location",
        ]
        for q in questions:
            a_ans, a_conf = agent._fuzzy_match_question(q)
            assert a_ans is not None, f"Agent returned None for '{q}'"
            assert a_ans != "Yes", f"Agent returned 'Yes' for location question '{q}'"
            assert "Bengaluru" in a_ans or "Bangalore" in a_ans
            assert a_conf >= 0.8

    def test_notice_period_with_lwd_question(self, matcher, agent):
        # 6. Notice period question mentioning LWD must answer with notice period, not LWD day "08"
        q = "What is your notice period? If you are serving notice, please mention your(LWD). Note -Kindly provide the exact and accurate notice period"
        a_ans, a_conf = agent._fuzzy_match_question(q)
        assert a_ans is not None
        assert "15" in a_ans, f"Expected 15 in notice period answer: got {a_ans}"
        assert a_ans != "08" and a_ans != "8"

    def test_regular_employee_does_not_steal_ex_employee_questions(self, matcher):
        # 7. Ensure regular_employee negative_patterns prevent matching previous/worked with
        q = "Have you worked as a full-time employee with InfoEdge?"
        pattern = matcher.match_with_details(q)
        assert pattern.get("answer") != "Yes", f"Should not match affirmative regular_employee: got {pattern}"
