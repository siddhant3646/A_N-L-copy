"""
Unit tests for Q&A pattern fixes and intercepts identified in Round 3 of the deep audit (Nov 19, 2026).
Covers:
1. Terraform remote state & infrastructure modules (authoring reusable modules, never location 'Karnataka')
2. Project management methodologies (Agile, Scrum, Kanban, never '4.2 Years')
3. AI experiments, curiosity, and explorations (RAG pipelines & agentic frameworks, never '4.2 Years' or 'Yes')
4. Complex SQL query frequency (Daily, never 'Yes')
5. CITI project experience (No, never '48' or '4.2 Years')
6. MLOps feature stores and data versioning (0 / 0 Years, never '4.2 Years')
7. Notice period explicit 2-digit number prompt (15, never '0.5')
8. Product vs Service based company (Product Based, never 'Yes')
9. Kafka & RabbitMQ use cases (Kafka event streaming / 10M+ events, not just generic 'Yes')
10. CTC spelling typo 'excepted CTC' (3000000 / 30 LPA, never current CTC 2300000)
11. Ex-employee associate/subsidiary inquiries (No, never 'Looking for long-term opportunity')
12. Employee ID if no enter NA (NA / N/A, never 'Yes')
"""

import pytest
from src.sentinel.agent import SentinelAgent
from src.patterns.pattern_matcher import PatternMatcher
from src.patterns.pattern_loader import load_patterns


@pytest.fixture(scope="module")
def agent():
    return SentinelAgent()


@pytest.fixture(scope="module")
def pattern_matcher():
    patterns = load_patterns("config/qa_patterns.json")
    return PatternMatcher(patterns=patterns)


class TestQACSVFixesNov19Round3:
    def test_terraform_remote_state_modules(self, agent, pattern_matcher):
        q = "Have you written reusable Terraform modules with remote state for multiple environments?"
        ans_agent, conf_agent = agent._fuzzy_match_question(q)
        assert ans_agent is not None
        assert "karnataka" not in ans_agent.lower()
        assert "bangalore" not in ans_agent.lower()
        assert any(kw in ans_agent.lower() for kw in ("terraform", "s3", "dynamodb", "modules", "yes"))
        assert conf_agent >= 0.90

        ans_pm, conf_pm = pattern_matcher.fuzzy_match(q, input_type="textarea")
        assert ans_pm is not None
        assert "karnataka" not in ans_pm.lower()
        assert any(kw in ans_pm.lower() for kw in ("terraform", "s3", "dynamodb", "modules", "yes"))

    def test_project_management_methodologies(self, agent, pattern_matcher):
        questions = [
            "What project management methodologies have you used (Waterfall, Agile, Hybrid Agile, etc.)?",
            "What project management methodologies have you used?",
            "Project management methodologies have you used",
        ]
        for q in questions:
            ans_agent, conf_agent = agent._fuzzy_match_question(q)
            assert ans_agent is not None
            assert "year" not in ans_agent.lower()
            assert "agile" in ans_agent.lower() or "scrum" in ans_agent.lower()
            assert conf_agent >= 0.90

            ans_pm, conf_pm = pattern_matcher.fuzzy_match(q, input_type="text")
            assert ans_pm is not None
            assert "year" not in ans_pm.lower()
            assert "agile" in ans_pm.lower() or "scrum" in ans_pm.lower()

    def test_ai_experiments_and_curiosity(self, agent, pattern_matcher):
        questions = [
            "What are your AI experiments/explorations? We want to understand your AI curiosity/readiness here.",
            "What are your AI experiments/explorations?",
            "What are your AI experiments explorations",
        ]
        for q in questions:
            ans_agent, conf_agent = agent._fuzzy_match_question(q)
            assert ans_agent is not None
            assert "4.2" not in ans_agent
            assert ans_agent != "Yes"
            assert any(kw in ans_agent.lower() for kw in ("rag", "langchain", "llm", "agent"))
            assert conf_agent >= 0.90

            ans_pm, conf_pm = pattern_matcher.fuzzy_match(q, input_type="textarea")
            assert ans_pm is not None
            assert "4.2" not in ans_pm
            assert ans_pm != "Yes"
            assert any(kw in ans_pm.lower() for kw in ("rag", "langchain", "llm", "agent"))

    def test_complex_sql_query_frequency(self, agent, pattern_matcher):
        questions = [
            "How frequently do you write complex SQL queries?",
            "How frequently do you write complex SQL queries",
        ]
        for q in questions:
            ans_agent, conf_agent = agent._fuzzy_match_question(q)
            assert ans_agent is not None
            assert ans_agent.lower() == "daily"
            assert conf_agent >= 0.90

            ans_pm, conf_pm = pattern_matcher.fuzzy_match(q, input_type="text")
            assert ans_pm is not None
            assert ans_pm.lower() == "daily"

    def test_citi_project_experience_returns_no(self, agent, pattern_matcher):
        questions = [
            "Have you got experience in working in CITI project(When and how many months)",
            "Have you got experience in working in CITI project",
            "Experience in working in CITI project",
        ]
        for q in questions:
            ans_agent, conf_agent = agent._fuzzy_match_question(q)
            assert ans_agent is not None
            assert ans_agent.lower() == "no"
            assert "48" not in ans_agent
            assert conf_agent >= 0.90

            ans_pm, conf_pm = pattern_matcher.fuzzy_match(q, input_type="text")
            assert ans_pm is not None
            assert ans_pm.lower() == "no"

    def test_mlops_feature_stores_and_versioning_zero(self, agent, pattern_matcher):
        q = "Years of exp in implementing feature stores (like Feast or Tecton) or data versioning tools (like DVC or LakeFS)?"
        ans_agent, conf_agent = agent._fuzzy_match_question(q)
        assert ans_agent is not None
        assert "4.2" not in ans_agent
        assert "0" in ans_agent
        assert conf_agent >= 0.90

        ans_pm, conf_pm = pattern_matcher.fuzzy_match(q, input_type="text")
        assert ans_pm is not None
        assert "4.2" not in ans_pm
        assert "0" in ans_pm

    def test_notice_period_bracket_two_digit_number(self, agent, pattern_matcher):
        q = "Please confirm the notice period(7 days, 15 days, 30, 60 or 90 days Just put 2 digit number)? 2 or 3 months candidates can ignore this role?"
        ans_agent, conf_agent = agent._fuzzy_match_question(q)
        assert ans_agent == "15"
        assert conf_agent >= 0.90

        ans_pm, conf_pm = pattern_matcher.fuzzy_match(q, input_type="text")
        assert ans_pm == "15"

    def test_product_or_service_based_current_company(self, agent, pattern_matcher):
        questions = [
            "Are your currently working in Product Base or Service Based Company?",
            "Are you currently working in Product Base or Service Based Company",
            "Product Base or Service Based Company?",
        ]
        for q in questions:
            ans_agent, conf_agent = agent._fuzzy_match_question(q)
            assert ans_agent is not None
            assert ans_agent.lower() != "yes"
            assert "product" in ans_agent.lower()
            assert conf_agent >= 0.90

            ans_pm, conf_pm = pattern_matcher.fuzzy_match(q, input_type="textarea")
            assert ans_pm is not None
            assert ans_pm.lower() != "yes"
            assert "product" in ans_pm.lower()

    def test_kafka_rabbitmq_use_cases(self, agent, pattern_matcher):
        questions = [
            "Have you worked on Apache Kafka or RabbitMQ? Provide use cases.",
            "Have you worked on Apache Kafka or RabbitMQ? Provide use cases",
            "Kafka or RabbitMQ? Provide use cases",
        ]
        for q in questions:
            ans_agent, conf_agent = agent._fuzzy_match_question(q)
            assert ans_agent is not None
            assert ans_agent != "Yes"
            assert "kafka" in ans_agent.lower()
            assert "10m" in ans_agent.lower() or "events" in ans_agent.lower()
            assert conf_agent >= 0.90

            ans_pm, conf_pm = pattern_matcher.fuzzy_match(q, input_type="textarea")
            assert ans_pm is not None
            assert ans_pm != "Yes"
            assert "kafka" in ans_pm.lower()

    def test_excepted_ctc_spelling_typo(self, agent, pattern_matcher):
        questions = [
            "What is excepted CTC?",
            "What is excepted ctc",
            "Excepted CTC?",
            "What is your excepted salary?",
        ]
        for q in questions:
            ans_agent, conf_agent = agent._fuzzy_match_question(q)
            assert ans_agent is not None
            assert "30" in ans_agent
            assert "23" not in ans_agent
            assert conf_agent >= 0.90

            ans_pm, conf_pm = pattern_matcher.fuzzy_match(q, input_type="text")
            assert ans_pm is not None
            assert "30" in ans_pm
            assert "23" not in ans_pm

    def test_associate_subsidiary_company_ever_before(self, agent, pattern_matcher):
        q = "Have you Worked with exlservice.com (I) Pvt. Ltd. Or any Associate / Subsidiary Company ever before : If 'Yes' then please mention your Employee ID : Tenure : From (DD/MM/YY) _______________ To (DD/MM/YY) _________________"
        ans_agent, conf_agent = agent._fuzzy_match_question(q)
        assert ans_agent is not None
        assert ans_agent.lower() == "no"
        assert "looking for" not in ans_agent.lower()
        assert conf_agent >= 0.90

        ans_pm, conf_pm = pattern_matcher.fuzzy_match(q, input_type="text")
        assert ans_pm is not None
        assert ans_pm.lower() == "no"

    def test_employee_id_if_no_enter_na(self, agent, pattern_matcher):
        questions = [
            "If response to above question is yes, please provide your Employee ID. If no, enter NA",
            "Please provide your Employee ID. If no, enter NA",
        ]
        for q in questions:
            ans_agent, conf_agent = agent._fuzzy_match_question(q)
            assert ans_agent is not None
            assert ans_agent.upper() in ("NA", "N/A")
            assert ans_agent.lower() != "yes"
            assert conf_agent >= 0.90

            ans_pm, conf_pm = pattern_matcher.fuzzy_match(q, input_type="text")
            assert ans_pm is not None
            assert ans_pm.upper() in ("NA", "N/A")
