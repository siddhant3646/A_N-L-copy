import pytest
from src.patterns.pattern_matcher import create_matcher
from src.patterns.input_aware_resolver import InputAwareResolver, Option, InputType


@pytest.fixture(scope="module")
def matcher():
    return create_matcher()


@pytest.fixture(scope="module")
def resolver():
    return InputAwareResolver()


class TestQACsvFixesNov21:
    """Verify all 16 audit findings from qa_results.csv deep audit (Nov 21, 2026)."""

    def test_las_working_day_typo(self, matcher):
        # 1. Typo in question: 'las working day'
        q = "What is your las working day?"
        ans, conf = matcher.fuzzy_match(q, input_type="text")
        assert ans is not None
        assert conf >= 0.8
        # Dynamic LWD resolves to DD/MM/YYYY or date
        assert ans != "Yes"

    def test_notice_period_2_weeks_option(self, resolver):
        # 2. Options include 2 weeks; candidate serving 15 days notice
        opts = [
            Option(value=o, label=o, index=i)
            for i, o in enumerate([
                'Available now', '1 week', '2 weeks', '3 weeks',
                '1 month', '1.5 month', '2 months', '3 months'
            ])
        ]
        res = resolver.resolve(
            answer="15 days",
            input_type=InputType.RADIO,
            options=opts,
            question="What is your Notice Period?"
        )
        assert res.matched_option is not None
        assert res.matched_option.label == "2 weeks"
        assert res.matched_option.label != "1.5 month"

    def test_where_in_bangalore_residing(self, matcher):
        # 3. Where in Bangalore residing -> location, not boolean Yes
        q = "Where in Bangalore are you currently residing?"
        ans, conf = matcher.fuzzy_match(q, input_type="textarea")
        assert ans is not None
        assert conf >= 0.8
        assert "Bengaluru" in ans or "Bangalore" in ans
        assert ans != "Yes"

    def test_ai_coding_assistants_agents(self, matcher):
        # 4. Which AI coding assistants or development agents regularly used
        q = "Which AI coding assistants or development agents do you regularly use"
        ans, conf = matcher.fuzzy_match(q, input_type="text")
        assert ans is not None
        assert conf >= 0.8
        assert "Copilot" in ans or "Claude" in ans or "Cursor" in ans
        assert ans != "Yes"

    def test_comfortable_picking_up_ruby_on_rails(self, matcher):
        # 5. Java developer comfort picking up Ruby on Rails in 2-4 weeks (textarea)
        q = "You know Java. How comfortable are you picking up Ruby on Rails in 2–4 weeks?"
        ans, conf = matcher.fuzzy_match(q, input_type="textarea")
        assert ans is not None
        assert conf >= 0.8
        assert len(ans) > 10
        assert ans != "4"
        assert "comfortable" in ans.lower()

    def test_primary_teck_stack_typo(self, matcher):
        # 6. Typo 'teck stack'
        q = "Mention your Primary Teck Stack ?"
        ans, conf = matcher.fuzzy_match(q, input_type="text")
        assert ans is not None
        assert conf >= 0.8
        assert "Java" in ans and "Spring Boot" in ans
        assert ans != "Yes"

    def test_current_and_expected_ctc_fixed_variable_esops(self, matcher):
        # 7. Composite question asking for both current and expected CTC with breakup
        q = "What is your current and expected CTC: fixed /variable/ESOPs"
        ans, conf = matcher.fuzzy_match(q, input_type="textarea")
        assert ans is not None
        assert conf >= 0.8
        # Must contain both 23 and 30
        assert "23" in ans and "30" in ans

    def test_core_java_experience_range_selection(self, matcher, resolver):
        # 8. Core Java experience with options ['1 - 2 years', '3 - 4 years', '5+ years']
        q = "How many years of experience do you have in Core Java Development?"
        ans, conf = matcher.fuzzy_match(q, input_type="checkbox")
        assert ans is not None
        assert ans != "Yes"
        opts = [
            Option(value=o, label=o, index=i)
            for i, o in enumerate(['1 - 2 years', '3 - 4 years', '5+ years'])
        ]
        res = resolver.resolve(
            answer=ans,
            input_type=InputType.CHECKBOX,
            options=opts,
            question=q
        )
        assert res.matched_option is not None
        # Candidate has 4.5 years experience; should never pick '1 - 2 years'
        assert res.matched_option.label in ['3 - 4 years', '5+ years']
        assert res.matched_option.label != "1 - 2 years"

    def test_distributed_systems_explain_project(self, matcher):
        # 9. Distributed systems explanation
        q = "Have you worked on Distributed Systems? Briefly explain your project"
        ans, conf = matcher.fuzzy_match(q, input_type="text")
        assert ans is not None
        assert conf >= 0.8
        assert ans != "4 Years"
        assert "Kafka" in ans or "Everbridge" in ans or "pipeline" in ans

    def test_startup_speed_vs_scalability(self, matcher):
        # 10. Startup speed vs scalability
        q = "How do you decide between speed vs scalability in a startup?"
        ans, conf = matcher.fuzzy_match(q, input_type="textarea")
        assert ans is not None
        assert conf >= 0.8
        assert ans != "Yes"
        assert "speed" in ans.lower() or "scalability" in ans.lower()

    def test_loan_disbursal_system_design(self, matcher):
        # 11. Loan disbursal system architecture
        q = "How would you design a loan disbursal system handling 1M+ users per month?"
        ans, conf = matcher.fuzzy_match(q, input_type="textarea")
        assert ans is not None
        assert conf >= 0.8
        assert "disbursal" in ans.lower() or "saga" in ans.lower() or "kafka" in ans.lower()
        assert "HikariCP" not in ans

    def test_offers_in_hand_with_joining_date(self, matcher):
        # 12. Offers in hand with offered CTC and expected joining date
        q = "Do you have any offers in hand? If yes, please share the offered CTC and expected joining date."
        ans, conf = matcher.fuzzy_match(q, input_type="textarea")
        assert ans is not None
        assert conf >= 0.8
        assert "no offers" in ans.lower() or ans == "No"

    def test_golang_performance_optimization(self, matcher):
        # 13. Golang performance optimization
        q = "Name three Golang performance optimization techniques you've actually used"
        ans, conf = matcher.fuzzy_match(q, input_type="textarea")
        assert ans is not None
        assert conf >= 0.8
        assert "sync.Pool" in ans or "goroutine" in ans.lower() or "pprof" in ans.lower()

    def test_technical_lead_experience(self, matcher):
        # 14. Experience as technical lead
        q = "What is your experience as a Technical Lead ?"
        ans, conf = matcher.fuzzy_match(q, input_type="number")
        assert ans is not None
        assert conf >= 0.8
        assert ans == "1"

    def test_improved_product_metric(self, matcher):
        # 15. Improved product metric
        q = "Have you ever improved a product metric (conversion, latency, drop-offs)? What did you change technically?"
        ans, conf = matcher.fuzzy_match(q, input_type="textarea")
        assert ans is not None
        assert conf >= 0.8
        assert ans != "Yes"
        assert "latency" in ans.lower() or "kafka" in ans.lower()

    def test_contract_based_position_disqualification(self, matcher):
        # 16. Contract-based position comfort
        q = "Are you comfortable working in a contract-based position?"
        ans, conf = matcher.fuzzy_match(q, input_type="radio")
        assert ans is not None
        assert conf >= 0.8
        assert ans == "No"
