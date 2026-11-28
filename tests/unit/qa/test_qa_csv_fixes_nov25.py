import pytest
from src.patterns.pattern_matcher import create_matcher
from src.patterns.input_aware_resolver import InputAwareResolver


@pytest.fixture(scope="module")
def matcher():
    return create_matcher()


@pytest.fixture(scope="module")
def resolver():
    return InputAwareResolver()


class TestQACsvFixesNov25:
    """Verify Q&A fixes for patterns identified from the Nov 25 deep audit."""

    def test_ai_use_cases_production_no_kafka_collision(self, matcher):
        q = "Have you deployed and operated AI use cases in production environments?"
        ans, score = matcher.fuzzy_match(q, input_type="textarea")
        assert ans is not None
        assert "kafka" not in ans.lower()
        assert "ai" in ans.lower() or "llm" in ans.lower()
        assert score >= 0.85

    def test_company_ex_employee_checks_return_no(self, matcher):
        questions = [
            "Are you currently employed by Nielsen or have you previously worked for the company as an employee,",
            "Are you a previous employee of Aptiv as contractor full time",
            "Have you worked at G-P in the past?",
            "Have you worked as a full-time employee with InfoEdge?",
            "Have you registered in LTI Mindtree already?",
        ]
        for q in questions:
            ans, score = matcher.fuzzy_match(q, input_type="radio")
            assert ans == "No", f"Expected 'No' for '{q}', got '{ans}'"
            assert score >= 0.85

    def test_email_address_prompt(self, matcher):
        questions = [
            "Your email address please",
            "Please share your email address",
            "Your email id please",
        ]
        for q in questions:
            ans, score = matcher.fuzzy_match(q, input_type="text")
            assert ans == "siddhant3646@gmail.com", f"Failed for '{q}': got '{ans}'"
            assert score >= 0.85

    def test_pan_number_mandatory(self, matcher):
        questions = [
            "PAN Number (Mandatory for uploading your profile in TCS)",
            "PAN Number (Mandatory for uploading your profile)",
            "Mention your PAN",
        ]
        for q in questions:
            ans, score = matcher.fuzzy_match(q, input_type="text")
            assert ans == "MTKPS1941P", f"Failed for '{q}': got '{ans}'"
            assert score >= 0.85

    def test_state_management_solutions(self, matcher):
        questions = [
            "Which state management solutions have you worked with?",
            "What state management solutions have you worked with",
        ]
        for q in questions:
            ans, score = matcher.fuzzy_match(q, input_type="text")
            assert ans is not None
            assert "Redux" in ans
            assert score >= 0.85

    def test_angular_performance_optimization(self, matcher):
        q = "What techniques have you used to optimize Angular application performance?"
        ans, score = matcher.fuzzy_match(q, input_type="text")
        assert ans is not None
        assert "OnPush" in ans or "lazy loading" in ans.lower()
        assert score >= 0.85

    def test_how_soon_relocate(self, matcher):
        questions = [
            "How soon you can relocate to Australia",
            "How soon can you relocate",
        ]
        for q in questions:
            ans, score = matcher.fuzzy_match(q, input_type="text")
            assert ans is not None
            assert "15" in ans or "30" in ans
            assert score >= 0.85

    def test_immediate_join_respond_1(self, matcher):
        q = "How soon can you join? Respond '1' if you are an immediate joiner."
        ans, score = matcher.fuzzy_match(q, input_type="text")
        assert ans == "1", f"Expected '1', got '{ans}'"
        assert score >= 0.85

    def test_residing_and_preferred_location(self, matcher):
        questions = [
            "What is your currently residing Location & Preffered Location",
            "What is your currently residing Location & Preferred Location",
            "Current and preferred location",
        ]
        for q in questions:
            ans, score = matcher.fuzzy_match(q, input_type="text")
            assert ans is not None
            assert "Bengaluru" in ans
            assert score >= 0.85

    def test_salary_currency(self, matcher):
        questions = [
            "Currency",
            "Salary currency",
            "Currency of salary",
        ]
        for q in questions:
            ans, score = matcher.fuzzy_match(q, input_type="select")
            assert ans == "INR", f"Expected 'INR' for '{q}', got '{ans}'"
            assert score >= 0.80

    def test_phone_type(self, matcher):
        questions = [
            "Phone Type",
            "Phone type*",
            "Type of phone",
        ]
        for q in questions:
            ans, score = matcher.fuzzy_match(q, input_type="select")
            assert ans == "Mobile", f"Expected 'Mobile' for '{q}', got '{ans}'"
            assert score >= 0.85

    def test_rtos_bare_metal_knowledge(self, matcher):
        questions = [
            "Rate your knowledge in RTOS/Bare Metal",
            "Rate your skills in Low Level Design & device driver development?",
        ]
        for q in questions:
            ans, score = matcher.fuzzy_match(q, input_type="select")
            assert ans == "Beginner", f"Expected 'Beginner' for '{q}', got '{ans}'"
            assert score >= 0.85

    def test_primary_stack(self, matcher):
        questions = [
            "Your primary stack:",
            "Primary stack",
        ]
        for q in questions:
            ans, score = matcher.fuzzy_match(q, input_type="text")
            assert ans is not None
            assert "Java" in ans
            assert score >= 0.85

    def test_additional_patterns(self, matcher):
        tests = [
            ("Job location, Bangalore (Onsite). Kindly apply if that works?", "radio", "Yes"),
            ("Have you worked hands-on with CNN, YOLOv5/v8, OCR, ReID, or RNN models?", "radio", "Yes"),
            ("Have you worked with Embedded Linux, Yocto, CMake, and cross-compilation toolchains?", "radio", "Yes"),
            ("Have you built rules or rating logic in OpenL Tablets?", "radio", "Yes"),
            ("Are you ready for Hyderabad - Hybrid - 3 Days WFO Mandatory?", "radio", "Yes"),
            ("Do you have Strong understanding of REST APIs, HTTP, internet protocols and API-first design?", "radio", "Yes"),
            ("Are you able to work in office 5-days a week in adherance to our RTO (return to office) policy?", "select", "Yes"),
            ("Have you built / integrated AI Agents using Amazon Bedrock?", "radio", "Yes"),
            ("Have you built RAG applications and tool-enabled agents using frameworks such as LangGraph, LangChain", "radio", "Yes"),
            ("Resigned ?", "radio", "Yes"),
            ("Consent to use of Automated Employment Decision Tools", "select", "I consent"),
            ("We must fill this position urgently. Can you start immediately?", "radio", "Yes"),
            ("Are you an OCI (Overseas Citizenship of India) Card Holder?", "radio", "No"),
        ]
        for q, itype, expected in tests:
            ans, score = matcher.fuzzy_match(q, input_type=itype)
            assert ans == expected, f"Expected '{expected}' for '{q}', got '{ans}'"
            assert score >= 0.85
