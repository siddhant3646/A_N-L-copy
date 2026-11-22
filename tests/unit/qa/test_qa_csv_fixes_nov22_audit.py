import pytest
from src.patterns.pattern_matcher import create_matcher
from src.patterns.input_aware_resolver import InputAwareResolver, Option, InputType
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


class TestQACsvFixesNov22Audit:
    """Verify deep audit fixes for patterns identified from qa_results.csv."""

    def test_eligible_without_visa_sponsorship(self, matcher, agent):
        # 1. Candidate is Indian citizen in India; eligible to work without visa sponsorship
        q = "Are you currently eligible to work in the country where this role is posted without visa sponsorship"
        m_ans, m_conf = matcher.fuzzy_match(q, input_type="radio")
        assert m_ans == "Yes"
        assert m_conf >= 0.8

        a_ans, a_conf = agent._fuzzy_match_question(q)
        assert a_ans == "Yes"
        assert a_conf >= 0.95

    def test_oci_card_holder_status(self, matcher, agent):
        # 2. Candidate is Indian citizen, NOT an OCI card holder
        q = "Are you an OCI (Overseas Citizenship of India) Card Holder?"
        m_ans, m_conf = matcher.fuzzy_match(q, input_type="radio")
        assert m_ans == "No"
        assert m_conf >= 0.8

        a_ans, a_conf = agent._fuzzy_match_question(q)
        assert a_ans == "No"
        assert a_conf >= 0.95

    def test_academic_scores_10th_12th_graduation(self, matcher, agent):
        # 3. Composite academic scores question for 10th, 12th, and graduation
        q = "How much did you score (% or CGPA) in Class 10th, 12th and Graduation?"
        m_ans, m_conf = matcher.fuzzy_match(q, input_type="text")
        assert m_ans is not None
        assert "10th" in m_ans and "12th" in m_ans and "Graduation" in m_ans
        assert m_ans != "Yes"

        a_ans, a_conf = agent._fuzzy_match_question(q)
        assert a_ans is not None
        assert "10th" in a_ans and "12th" in a_ans and "Graduation" in a_ans
        assert a_ans != "Yes"

    def test_five_or_more_years_gate(self, matcher, agent):
        # 4. Strict gate requiring 5 or more years; candidate has 4.5 years total
        q = "Do you have 5 or more years of hands-on experience utilizing Java 8+, Spring Boot, Angular 7+, and A"
        m_ans, m_conf = matcher.fuzzy_match(q, input_type="radio")
        assert m_ans == "No"

        a_ans, a_conf = agent._fuzzy_match_question(q)
        assert a_ans == "No"

    def test_apply_only_if_high_exp_gate(self, matcher, agent):
        # 5. Gate strictly requiring 6-9 yrs exp; candidate has 4.5 years total
        q = "APPLY ONLY IF YES TO ALL: You hold 6-9 yrs exp, 6+ yrs PF history, match all core skills/degree, and"
        m_ans, m_conf = matcher.fuzzy_match(q, input_type="radio")
        assert m_ans == "No"

        a_ans, a_conf = agent._fuzzy_match_question(q)
        assert a_ans == "No"

    def test_contract_based_position_comfort(self, matcher, agent):
        # 6. Candidate seeks full-time permanent roles only; contract-based should be No
        q = "Are you comfortable working in a contract-based position?"
        m_ans, m_conf = matcher.fuzzy_match(q, input_type="radio")
        assert m_ans == "No"

        a_ans, a_conf = agent._fuzzy_match_question(q)
        assert a_ans == "No"

    def test_relocate_with_preferred_location(self, matcher, agent):
        # 7. Open to relocate with preferred location specification in text field
        q = "Are you open to relocate? If yes, please mention your preferred location."
        m_ans, m_conf = matcher.fuzzy_match(q, input_type="text")
        assert m_ans is not None
        assert "Bangalore" in m_ans or "Bengaluru" in m_ans or "Pune" in m_ans or "Hyderabad" in m_ans
        assert m_ans != "Yes"

        a_ans, a_conf = agent._fuzzy_match_question(q)
        assert a_ans is not None
        assert "Bangalore" in a_ans or "Bengaluru" in a_ans or "Pune" in a_ans or "Hyderabad" in a_ans
        assert a_ans != "Yes"

    def test_offers_in_hand_with_joining_date(self, matcher, agent):
        # 8. Offers in hand inquiry should answer No/No offers, not dynamic LWD date
        q = "Do you have any offers in hand? If yes, please share the offered CTC and expected joining date."
        m_ans, m_conf = matcher.fuzzy_match(q, input_type="textarea")
        assert m_ans is not None
        assert "no" in m_ans.lower()
        # Must not be just a date string like '05 Dec 2026'
        assert not (len(m_ans) < 15 and any(m in m_ans for m in ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]))

        a_ans, a_conf = agent._fuzzy_match_question(q)
        assert a_ans is not None
        assert "no" in a_ans.lower()

    def test_orm_frameworks_and_sql_databases(self, matcher, agent):
        # 9. Technical multi-framework textarea question
        q = "Which ORM frameworks (Hibernate / JPA) and SQL databases (MySQL / PostgreSQL / Oracle) have you worked with, and for how many years?"
        m_ans, m_conf = matcher.fuzzy_match(q, input_type="textarea")
        assert m_ans is not None
        assert "Hibernate" in m_ans and ("PostgreSQL" in m_ans or "MySQL" in m_ans)
        assert m_ans != "4.5 Years"

        a_ans, a_conf = agent._fuzzy_match_question(q)
        assert a_ans is not None
        assert "Hibernate" in a_ans and ("PostgreSQL" in a_ans or "MySQL" in a_ans)
        assert a_ans != "4.5 Years"

    def test_solution_architect_tech_lead_role_experience(self, matcher, agent):
        # 10. Role experience as Solution Architect / Technical Lead is 1 year (IC SDE-2)
        q = "How many years of experience do you have in a Solution Architect, Technical Lead, or equivalent senior engineering role, with ownership of system architecture?"
        m_ans, m_conf = matcher.fuzzy_match(q, input_type="number")
        assert m_ans in ["1", "1 Year"]

        a_ans, a_conf = agent._fuzzy_match_question(q)
        assert a_ans in ["1", "1 Year"]

    def test_expected_yearly_gross_total_compensation(self, matcher, agent):
        # 11. Expected yearly gross total compensation including variable pay is 30 LPA / 3000000, never 0
        q = "What is your expected yearly gross total compensation for this position in your local currency (base plus any variable pay)?"
        m_ans, m_conf = matcher.fuzzy_match(q, input_type="text")
        assert m_ans in ["3000000", "30 LPA"]
        assert m_ans != "0"

        a_ans, a_conf = agent._fuzzy_match_question(q)
        assert a_ans in ["3000000", "30 LPA"]
        assert a_ans != "0"
