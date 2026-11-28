"""Unit tests for QA pattern fixes identified from the Nov 25 qa_results.csv deep audit.

Covers:
1. 'I currently work here' checkbox resolution (Checked)
2. 'Cover letter Be sure to include an updated cover letter' radio prompt (Yes)
3. 'Email me about other job openings within the Booking Holding’s entities and recruitment-related newsletters' (Yes)
4. 'If yes, please indicate how you know the employee?' select options mapping (Colleague)
5. 'Which backend languages have you used in production for 3+ years?' (Yes)
6. 'In Avaloq we are proud to have colleagues from over 70 different nationalities...' (Yes / Indian)
7. 'In Avaloq we operate a Hybrid working week...' hybrid work commitment (Yes)
8. 'You declare that you have read and understand the privacy notice of The Nielsen Company.' (Yes)
9. 'How many years of work experience do you have with Fast API' numeric / radio (4.5 / Yes)
10. '• Expertise in RESTful APIs & Web Services' bullet item (Yes)
11. '• Expertise in CI/CD (Jenkins, Docker, Kubernetes)' bullet item (Yes)
12. '• Expertise in Microservices Architecture' bullet item (Yes)
13. 'If selected, can you join on 27th Nov 2026? (Virtual onboarding)' availability (Yes)
"""

import pytest
from src.patterns.pattern_matcher import create_matcher
from src.patterns.input_aware_resolver import InputAwareResolver


@pytest.fixture(scope="module")
def matcher():
    return create_matcher()


@pytest.fixture(scope="module")
def resolver():
    return InputAwareResolver()


class TestQACSVFixesNov25Audit:
    def test_currently_work_here_checkbox(self, matcher, resolver):
        q = "I currently work here"
        ans, score = matcher.fuzzy_match(q, input_type="checkbox")
        assert ans == "Checked"
        assert score >= 0.85

        res = resolver.resolve(ans, "checkbox", options=["Checked", "Unchecked"], question=q)
        assert res.matched_option.value == "Checked"

    def test_cover_letter_include_prompt(self, matcher, resolver):
        q = "Cover letter Be sure to include an updated cover letter"
        ans, score = matcher.fuzzy_match(q, input_type="radio")
        assert ans == "Yes"
        assert score >= 0.90

        res = resolver.resolve(ans, "radio", options=["Yes", "No"], question=q)
        assert res.matched_option.value == "Yes"

    def test_booking_holdings_newsletter(self, matcher, resolver):
        q = "Email me about other job openings within the Booking Holding’s entities and recruitment-related newsletters"
        ans, score = matcher.fuzzy_match(q, input_type="radio")
        assert ans == "Yes"
        assert score >= 0.90

        res = resolver.resolve(ans, "radio", options=["Yes", "No"], question=q)
        assert res.matched_option.value == "Yes"

    def test_referral_relationship_dropdown(self, matcher, resolver):
        q = "If yes, please indicate how you know the employee?"
        ans, score = matcher.fuzzy_match(q, input_type="select")
        assert ans == "Colleague"
        assert score >= 0.90

        options = ["Spouse/Domestic Partner", "Family member", "Friend", "Colleague", "Other"]
        res = resolver.resolve(ans, "select", options=options, question=q)
        assert res.matched_option.value == "Colleague"

    def test_backend_languages_production(self, matcher, resolver):
        q = "Which backend languages have you used in production for 3+ years?"
        ans, score = matcher.fuzzy_match(q, input_type="radio")
        assert ans == "Yes"
        assert score >= 0.90

        res = resolver.resolve(ans, "radio", options=["Yes", "No"], question=q)
        assert res.matched_option.value == "Yes"

    def test_avaloq_nationality_declaration(self, matcher, resolver):
        q = "In Avaloq we are proud to have colleagues from over 70 different nationalities working with us as Avaloqers. We would love if you would let us know what nationality/nationalities you are by selecting from the list below:"
        # Radio with Yes/No
        ans_radio, score_radio = matcher.fuzzy_match(q, input_type="radio")
        assert ans_radio == "Yes"
        assert score_radio >= 0.90
        res = resolver.resolve(ans_radio, "radio", options=["Yes", "No"], question=q)
        assert res.matched_option.value == "Yes"

        # Select with Indian
        ans_sel, score_sel = matcher.fuzzy_match(q, input_type="select")
        assert ans_sel == "Indian"

    def test_avaloq_hybrid_work_commitment(self, matcher, resolver):
        q = "In Avaloq we operate a Hybrid working week made up of a mix of working both in the office and from home. Are you happy with working in a hybrid environment and able to commit to working in the office part of the week?"
        ans, score = matcher.fuzzy_match(q, input_type="radio")
        assert ans == "Yes"
        assert score >= 0.90

        res = resolver.resolve(ans, "radio", options=["Yes", "No"], question=q)
        assert res.matched_option.value == "Yes"

    def test_nielsen_privacy_notice(self, matcher, resolver):
        q = "You declare that you have read and understand the privacy notice of The Nielsen Company."
        ans, score = matcher.fuzzy_match(q, input_type="radio")
        assert ans == "Yes"
        assert score >= 0.90

        res = resolver.resolve(ans, "radio", options=["Yes", "No"], question=q)
        assert res.matched_option.value == "Yes"

    def test_fastapi_experience_radio_and_number(self, matcher, resolver):
        q = "How many years of work experience do you have with Fast API"
        ans_num, score_num = matcher.fuzzy_match(q, input_type="number")
        assert "4.5" in ans_num
        assert score_num >= 0.90

        ans_radio, score_radio = matcher.fuzzy_match(q, input_type="radio")
        assert "4.5" in ans_radio
        res = resolver.resolve(ans_radio, "radio", options=["Yes", "No"], question=q)
        assert res.matched_option.value == "Yes"

    def test_bullet_point_technical_expertise_questions(self, matcher, resolver):
        questions = [
            "• Expertise in RESTful APIs & Web Services",
            "• Expertise in CI/CD (Jenkins, Docker, Kubernetes)",
            "• Expertise in Microservices Architecture",
        ]
        for q in questions:
            ans, score = matcher.fuzzy_match(q, input_type="radio")
            assert ans == "Yes", f"Failed for '{q}': got '{ans}'"
            assert score >= 0.90

            res = resolver.resolve(ans, "radio", options=["Yes", "No"], question=q)
            assert res.matched_option.value == "Yes"

    def test_virtual_onboarding_join_date(self, matcher, resolver):
        q = "If selected, can you join on 27th Nov 2026? (Virtual onboarding)"
        ans, score = matcher.fuzzy_match(q, input_type="radio")
        assert ans == "Yes"
        assert score >= 0.90

        res = resolver.resolve(ans, "radio", options=["Yes", "No"], question=q)
        assert res.matched_option.value == "Yes"
