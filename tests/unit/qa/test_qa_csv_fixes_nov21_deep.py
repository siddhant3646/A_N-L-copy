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


class TestQACsvFixesNov21Deep:
    """Verify deep audit fixes from qa_results.csv (Nov 21, 2026 Deep Audit)."""

    def test_expected_yearly_gross_total_compensation(self, matcher, agent):
        # 1. Total compensation with variable pay mentioned in parentheses
        q = "What is your expected yearly gross total compensation for this position in your local currency (base plus any variable pay)?"
        ans, conf = matcher.fuzzy_match(q, input_type="text")
        assert ans is not None
        assert conf >= 0.8
        assert ans in ["3000000", "30 LPA"]
        assert ans != "0"
        assert "No variable pay" not in ans

        # Test in agent
        agent_ans, agent_conf = agent._fuzzy_match_question(q)
        assert agent_ans in ["3000000", "30 LPA"]
        assert agent_ans != "0"

    def test_work_authorization_us(self, matcher, agent):
        # 2. US work authorization with regex spacing like 'U.S ?'
        questions = [
            "Are you legally authorized to work in the U.S ?",
            "Are you legally authorized to work in the U.S.?",
            "Are you authorized to work in the US?",
            "Are you legally authorized to work in United States?",
        ]
        for q in questions:
            ans, conf = matcher.fuzzy_match(q, input_type="radio")
            assert ans == "No", f"Matcher failed for {q}: got {ans}"

            agent_ans, agent_conf = agent._fuzzy_match_question(q)
            assert agent_ans == "No", f"Agent failed for {q}: got {agent_ans}"

    def test_team_management_experience(self, matcher, agent, resolver):
        # 3. Team management / people management -> 0 years (IC SDE-2)
        q = "How many years of experience do you have in team management?"
        ans, conf = matcher.fuzzy_match(q, input_type="number")
        assert ans == "0"

        agent_ans, agent_conf = agent._fuzzy_match_question(q)
        assert agent_ans in ["0", "0 Years"]

        # Option selection should pick 'No experience' or '0 years'
        opts = [
            Option(value=o, label=o, index=i)
            for i, o in enumerate(["No experience", "1-2 years", "3-5 years", "5+ years"])
        ]
        res = resolver.resolve(
            answer="0",
            input_type=InputType.RADIO,
            options=opts,
            question=q,
        )
        assert res.matched_option is not None
        assert res.matched_option.label == "No experience"

    def test_previous_employee_of_company(self, matcher, agent):
        # 4. Previous employee check shouldn't match 'full time'
        q = "Are you a previous employee of Aptiv as contractor full time"
        ans, conf = matcher.fuzzy_match(q, input_type="radio")
        assert ans == "No"

        agent_ans, agent_conf = agent._fuzzy_match_question(q)
        assert agent_ans == "No"

    def test_what_is_your_full_name(self, matcher):
        # 5. Full name questions
        for q in ["What is your full name?", "What is your name?"]:
            ans, conf = matcher.fuzzy_match(q, input_type="text")
            assert ans == "Siddhant Singh"

    def test_las_working_day_agent(self, agent):
        # 6. Typo 'las working day' in agent should resolve to date
        q = "What is your las working day?"
        ans, conf = agent._fuzzy_match_question(q)
        assert ans is not None
        assert ans != "Yes"
        # Must contain digits or year
        assert any(c.isdigit() for c in ans)

    def test_minimum_qualification(self, matcher):
        # 7. Minimum qualification question
        q = "What is your minimum Qualification"
        ans, conf = matcher.fuzzy_match(q, input_type="text")
        assert ans in ["B.Tech in Computer Science", "Bachelor's Degree", "B.Tech"]
        assert ans != "Yes"

    def test_backend_technologies_worked_with(self, matcher, resolver):
        # 8. Backend technologies list question
        q = "Which back-end technologies do you have extensive hands-on experience with? (Select all that apply)"
        ans, conf = matcher.fuzzy_match(q, input_type="text")
        assert ans is not None
        assert conf >= 0.8
        assert "Java" in ans or "Spring Boot" in ans
        assert ans != "4.5 Years"

        # Resolver matching for multi-select
        opts = [
            Option(value=o, label=o, index=i)
            for i, o in enumerate(["Go", "Java", "Node.js", "Rust", "No backend experience"])
        ]
        res = resolver.resolve(
            answer=ans,
            input_type=InputType.CHECKBOX,
            options=opts,
            question=q,
        )
        assert res.matched_option is not None
        assert res.matched_option.label in ["Java", "Node.js"]

    def test_frontend_technologies_worked_with(self, matcher):
        # 9. Frontend technologies list question
        q = "Which front-end technologies do you have extensive hands-on experience with? (Select all that apply)"
        ans, conf = matcher.fuzzy_match(q, input_type="text")
        assert ans is not None
        assert conf >= 0.8
        assert "React" in ans
        assert ans != "4.5 Years"

    def test_cpp_development_experience(self, matcher):
        # 10. C++ 14 Version experience
        q = "What is Experience in C++ 14 Version?"
        ans, conf = matcher.fuzzy_match(q, input_type="text")
        assert ans is not None
        assert "4.5" in ans or "4" in ans
        assert ans != "Yes"

    def test_edge_ai_hardware_worked_on(self, matcher):
        # 11. Edge AI hardware experience
        q = "Which Edge AI hardware have you worked on (Hailo, NVIDIA Jetson, Intel Movidius, ARM Ethos-U, Google Coral)?"
        ans, conf = matcher.fuzzy_match(q, input_type="text")
        assert ans is not None
        assert ans in ["None / NA", "None", "NA", "No"]
        assert ans != "Yes"

    def test_instahyre_current_ctc(self, matcher):
        # 12. Instahyre Current CTC text format
        q = "What is your Current CTC?"
        ans, conf = matcher.fuzzy_match(q, input_type="text")
        assert ans == "23 LPA"

    def test_hirist_pick_option_immediately_available(self, agent):
        # 13. Hirist options where 15 days candidate should pick Immediately Available before 1 month
        opts = ["Immediately Available", "1 month", "2 months", "3 months"]
        picked = agent._hirist_pick_option("15 days", opts, "Notice Period")
        assert picked == "Immediately Available"
