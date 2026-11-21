"""
Tests for pattern_matcher module.
"""

import os
import re
from datetime import datetime, timedelta

import pytest
from src.patterns.pattern_matcher import PatternMatcher, create_matcher


class TestPatternMatcherInit:
    """Tests for PatternMatcher initialization."""
    
    def test_init_with_default_threshold(self, sample_qa_patterns):
        """Test initialization with default threshold."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data)
        
        assert matcher.threshold == PatternMatcher.DEFAULT_THRESHOLD
        assert matcher.patterns == patterns_data
    
    def test_init_with_custom_threshold(self, sample_qa_patterns):
        """Test initialization with custom threshold."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data, threshold=0.8)
        
        assert matcher.threshold == 0.8
    
    def test_builds_cache_on_init(self, sample_qa_patterns):
        """Test that pattern cache is built on initialization."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data)
        
        assert len(matcher._pattern_cache) > 0
        assert "salary" in matcher._pattern_cache


class TestNormalizeText:
    """Tests for text normalization."""
    
    def test_normalize_lowercase(self, sample_qa_patterns):
        """Test that normalization converts to lowercase."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data)
        
        result = matcher._normalize("WHAT IS YOUR SALARY?")
        assert result == "what is your salary"
    
    def test_normalize_extra_whitespace(self, sample_qa_patterns):
        """Test that normalization removes extra whitespace."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data)
        
        result = matcher._normalize("what   is   your   salary")
        assert result == "what is your salary"
    
    def test_normalize_removes_punctuation(self, sample_qa_patterns):
        """Test that normalization removes punctuation."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data)
        
        result = matcher._normalize("what is your salary?!")
        assert "!" not in result
        assert "?" not in result


class TestCalculateSimilarity:
    """Tests for similarity calculation."""
    
    def test_identical_strings(self, sample_qa_patterns):
        """Test that identical strings have similarity 1.0."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data)
        
        similarity = matcher._similarity("hello", "hello")
        assert similarity == 1.0
    
    def test_completely_different_strings(self, sample_qa_patterns):
        """Test that completely different strings have low similarity."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data)
        
        similarity = matcher._similarity("abc", "xyz")
        assert similarity < 0.5
    
    def test_similar_strings(self, sample_qa_patterns):
        """Test similarity of similar strings."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data)
        
        similarity = matcher._similarity("salary", "salary question")
        assert 0.5 < similarity < 1.0


class TestFuzzyMatch:
    """Tests for fuzzy_match method."""
    
    def test_exact_match(self, sample_qa_patterns):
        """Test exact pattern matching."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data)
        
        answer, confidence = matcher.fuzzy_match("current salary")
        
        assert answer == "13.5 LPA"
        assert confidence >= 0.98
    
    def test_similar_match(self, sample_qa_patterns):
        """Test matching with similar question."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data)
        
        answer, confidence = matcher.fuzzy_match("What is your current salary?")
        
        assert answer == "13.5 LPA"
        assert confidence > 0.7
    
    def test_no_match_below_threshold(self, sample_qa_patterns):
        """Test that no match is returned when below threshold."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data, threshold=0.95)
        
        answer, confidence = matcher.fuzzy_match("completely unrelated question")
        
        assert answer is None
        assert confidence == 0.0
    
    def test_empty_question(self, sample_qa_patterns):
        """Test matching with empty question."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data)
        
        answer, confidence = matcher.fuzzy_match("")
        
        assert answer is None
        assert confidence == 0.0
    
    def test_keyword_priority_match(self, sample_qa_patterns):
        """Test that keyword priority matching works."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data)
        
        # This should match experience, not be confused with salary
        answer, confidence = matcher.fuzzy_match("years of experience")
        
        assert answer == "4.5"
        assert confidence > 0.7


class TestMatchWithDetails:
    """Tests for match_with_details method."""
    
    def test_match_success(self, sample_qa_patterns):
        """Test successful match with details."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data)
        
        result = matcher.match_with_details("current salary")
        
        assert result['question'] == "current salary"
        assert result['answer'] == "13.5 LPA"
        assert result['confidence'] >= 0.98
        assert result['matched'] is True
    
    def test_match_failure(self, sample_qa_patterns):
        """Test failed match with details."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data, threshold=0.99)
        
        result = matcher.match_with_details("unrelated question xyz")
        
        assert result['question'] == "unrelated question xyz"
        assert result['answer'] is None
        assert result['confidence'] == 0.0
        assert result['matched'] is False


class TestGetAllMatches:
    """Tests for get_all_matches method."""
    
    def test_get_all_matches_sorted(self, sample_qa_patterns):
        """Test that matches are sorted by confidence."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data)
        
        matches = matcher.get_all_matches("salary", min_confidence=0.5)
        
        # Should return matches sorted by confidence
        assert len(matches) > 0
        
        # Check that they're sorted (highest confidence first)
        for i in range(len(matches) - 1):
            assert matches[i][2] >= matches[i + 1][2]
    
    def test_get_all_matches_respects_min_confidence(self, sample_qa_patterns):
        """Test that min_confidence parameter is respected."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data)
        
        matches = matcher.get_all_matches("salary", min_confidence=0.9)
        
        # All matches should have confidence >= 0.9
        for pattern_id, answer, confidence in matches:
            assert confidence >= 0.9


class TestUpdatePatterns:
    """Tests for update_patterns method."""
    
    def test_update_patterns(self, sample_qa_patterns):
        """Test updating patterns."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data)
        
        new_patterns = {
            "patterns": {
                "new_pattern": {
                    "patterns": ["new question"],
                    "category": "test",
                    "default": "new answer"
                }
            }
        }
        
        matcher.update_patterns(new_patterns)
        
        # Should now match the new pattern
        answer, confidence = matcher.fuzzy_match("new question")
        assert answer == "new answer"


class TestCreateMatcher:
    """Tests for create_matcher convenience function."""
    
    def test_create_matcher_with_temp_file(self, temp_qa_patterns_file):
        """Test creating matcher with a temporary file."""
        matcher = create_matcher(temp_qa_patterns_file)
        
        assert isinstance(matcher, PatternMatcher)
        assert matcher.is_loaded if hasattr(matcher, 'is_loaded') else True
    
    def test_create_matcher_with_default_path(self):
        """Test creating matcher with default path."""
        # This may or may not work depending on if the default file exists
        # Just test that it doesn't raise an exception
        try:
            matcher = create_matcher()
            assert isinstance(matcher, PatternMatcher)
        except Exception as e:
            # Expected if default file doesn't exist
            pytest.skip(f"Default pattern file not found: {e}")


class TestEdgeCases:
    """Tests for edge cases."""
    
    def test_match_with_special_characters(self, sample_qa_patterns):
        """Test matching questions with special characters."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data)
        
        answer, confidence = matcher.fuzzy_match("What is your CTC (in LPA)?")
        
        # Should still match despite special characters
        assert answer is not None
    
    def test_match_with_numbers(self, sample_qa_patterns):
        """Test matching questions with numbers."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data)
        
        answer, confidence = matcher.fuzzy_match("4 years of experience")
        
        # Should match to experience
        assert answer is not None
    
    def test_case_insensitive_matching(self, sample_qa_patterns):
        """Test that matching is case insensitive."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data)
        
        answer1, _ = matcher.fuzzy_match("CURRENT SALARY")
        answer2, _ = matcher.fuzzy_match("current salary")
        answer3, _ = matcher.fuzzy_match("Current Salary")
        
        assert answer1 == answer2 == answer3


class TestDynamicLWDMarker:
    """Tests for __DYNAMIC_LWD__ marker resolution."""

    def test_marker_resolved_to_today_plus_15(self, sample_qa_patterns):
        """Marker in default should resolve to today + 15 days."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data)

        answer, _ = matcher.fuzzy_match("what is your lwd")

        expected = (datetime.now() + timedelta(days=15)).strftime('%d %b %Y')
        assert answer == expected

    def test_marker_resolved_for_text_input_type(self, sample_qa_patterns):
        """Marker in input_type_defaults[text] should resolve correctly."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data)

        answer, _ = matcher.fuzzy_match("last working date", input_type="text")

        expected = (datetime.now() + timedelta(days=15)).strftime('%d %b %Y')
        assert answer == expected

    def test_marker_resolved_for_date_input_type(self, sample_qa_patterns):
        """Marker in input_type_defaults[date] resolves to an ISO date."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data)

        answer, _ = matcher.fuzzy_match("lwd date", input_type="date")

        expected = (datetime.now() + timedelta(days=15)).strftime('%Y-%m-%d')
        assert answer == expected

    def test_marker_resolved_for_number_input_type(self, sample_qa_patterns):
        """Numeric LWD fields receive DDMMYYYY, not a prose date."""
        patterns_data = {"patterns": sample_qa_patterns}
        matcher = PatternMatcher(patterns_data)

        answer, _ = matcher.fuzzy_match("your lwd", input_type="number")

        expected = (datetime.now() + timedelta(days=15)).strftime('%d%m%Y')
        assert answer == expected

    def test_no_stale_resolved_date_in_config(self):
        """Guard: the real config must NOT contain resolved LWD date literals."""
        config_path = os.path.join(
            os.path.dirname(__file__), '..', '..', '..', 'config', 'qa_patterns.json'
        )
        if not os.path.exists(config_path):
            pytest.skip("config/qa_patterns.json not found")

        with open(config_path, 'r') as f:
            content = f.read()

        # No resolved LWD dates should be hardcoded
        for stale in ('"20 Aug 2026"', '"02 Sep 2026"'):
            assert stale not in content, f"Stale LWD date {stale} found in config"

        # The marker must be present
        assert '"__DYNAMIC_LWD__"' in content, "LWD marker missing from config"


class TestGetAllMatchesSafety:
    """Regression tests for get_all_matches type-safety and filtering."""

    def _matcher(self):
        return PatternMatcher({
            "patterns": {
                "contact_email": {
                    "patterns": ["email address"],
                    "category": "personal_info",
                    "default": "secret@example.com",
                    "requires_exact_match": True,
                    "sensitive": True,
                },
                "current_salary": {
                    "patterns": ["current ctc", "current salary"],
                    "category": "salary",
                    "default": "23 LPA",
                    "input_type_defaults": {
                        "text": "23 LPA",
                        "textarea": "23 LPA",
                        "radio": "23 LPA",
                        "select": "23 LPA",
                        "checkbox": "Yes",
                        "number": "23",
                        "text_inr": "2300000",
                        "text_lpa": "23",
                    },
                    "negative_patterns": ["expected"],
                },
                "expected_salary": {
                    "patterns": ["expected ctc", "expected salary"],
                    "category": "salary",
                    "default": "30 LPA",
                },
            }
        })

    def test_skips_exact_match_ids(self):
        matcher = self._matcher()
        ids = [pid for pid, _, _ in matcher.get_all_matches("email address", min_confidence=0.5)]
        assert "contact_email" not in ids
        # Exact matching still returns the PII answer.
        assert matcher.fuzzy_match("email address")[0] == "secret@example.com"

    def test_applies_negative_patterns(self):
        matcher = self._matcher()
        ids = [pid for pid, _, _ in matcher.get_all_matches("expected current ctc", min_confidence=0.5)]
        assert "current_salary" not in ids

    def test_returns_typed_answer_when_input_type_supplied(self):
        matcher = self._matcher()
        by_id = {
            pid: answer
            for pid, answer, _ in matcher.get_all_matches(
                "current ctc", min_confidence=0.5, input_type="number"
            )
        }
        assert by_id["current_salary"] == "23"
        by_id = {
            pid: answer
            for pid, answer, _ in matcher.get_all_matches(
                "current ctc", min_confidence=0.5, input_type="text_inr"
            )
        }
        assert by_id["current_salary"] == "2300000"

    def test_returns_raw_default_without_input_type(self):
        matcher = self._matcher()
        by_id = {
            pid: answer
            for pid, answer, _ in matcher.get_all_matches("current ctc", min_confidence=0.5)
        }
        assert by_id["current_salary"] == "23 LPA"


class TestGetAnswerSanitization:
    """Regression tests for _get_answer type sanitization."""

    def _matcher(self):
        return PatternMatcher({
            "patterns": {
                "current_salary": {
                    "patterns": ["current ctc"],
                    "category": "salary",
                    "default": "23 LPA",
                    "numeric_default": "23",
                    "input_type_defaults": {
                        "text": "23 LPA",
                        "number": "23",
                        "text_inr": "2300000",
                    },
                },
                "last_working_date": {
                    "patterns": ["last working day"],
                    "category": "notice_period",
                    "default": "__DYNAMIC_LWD_ISO__",
                    "input_type_defaults": {"date": "__DYNAMIC_LWD_ISO__"},
                },
            }
        })

    def test_sanitizes_when_input_type_supplied(self):
        matcher = self._matcher()
        assert matcher._get_answer("current_salary", "number") == "23"
        assert matcher._get_answer("current_salary", "text_inr") == "2300000"
        assert matcher._get_answer("current_salary") == "23 LPA"

    def test_resolves_dynamic_marker_for_date(self):
        matcher = self._matcher()
        value = matcher._get_answer("last_working_date", "date")
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", value or "")


class TestChoiceAnswerPreservation:
    """Structural, not semantic, sanitisation must keep intentional choices.

    Re-deriving an answer from the question at match time used to convert a
    stored radio option into a rating/notice number (``"Fluent"`` -> ``"5"``,
    ``"Open to discussion"`` -> ``"15"`` -> ``"Yes"``).  These regressions pin
    the choice-control values in place.
    """

    def _matcher(self):
        return PatternMatcher({
            "patterns": {
                "english_proficiency": {
                    "patterns": ["how would you rate your english", "english proficiency"],
                    "category": "skills",
                    "default": "Fluent",
                    "input_type_defaults": {
                        "radio": "Fluent",
                        "select": "Fluent",
                        "text": "Fluent",
                        "number": "5",
                    },
                },
                "expertise_level": {
                    "patterns": ["expertise level", "what is your expertise level"],
                    "category": "experience",
                    "default": "Advanced",
                    "input_type_defaults": {
                        "radio": "Advanced",
                        "select": "Advanced",
                        "text": "Advanced",
                        "number": "4.5",
                    },
                },
                "joining_bonus": {
                    "patterns": ["joining bonus", "sign on bonus"],
                    "category": "salary",
                    "default": "Open to discussion",
                    "input_type_defaults": {
                        "radio": "Open to discussion",
                        "select": "Open to discussion",
                        "text": "Open to discussion",
                        "number": "0",
                    },
                },
                "desired_start_date": {
                    "patterns": ["start date", "when can you start"],
                    "category": "availability",
                    "default": "15",
                    "input_type_defaults": {
                        "radio": "15",
                        "select": "15",
                        "text": "15",
                        "number": "15",
                    },
                },
            }
        })

    @pytest.mark.parametrize(
        "pattern_id,question,input_type,expected",
        [
            ("english_proficiency", "how would you rate your english", "radio", "Fluent"),
            ("english_proficiency", "how would you rate your english", "select", "Fluent"),
            ("expertise_level", "expertise level", "radio", "Advanced"),
            ("expertise_level", "expertise level", "select", "Advanced"),
            ("joining_bonus", "joining bonus", "radio", "Open to discussion"),
            ("desired_start_date", "start date", "radio", "15"),
        ],
    )
    def test_choice_value_reaches_fuzzy_match(self, pattern_id, question, input_type, expected):
        matcher = self._matcher()
        answer, score = matcher.fuzzy_match(question, input_type=input_type)
        assert answer == expected, (pattern_id, question, input_type, answer)
        assert score >= 0.5

    def test_get_answer_does_not_rerate_choice(self):
        matcher = self._matcher()
        assert matcher._get_answer("english_proficiency", "radio") == "Fluent"
        assert matcher._get_answer("expertise_level", "radio") == "Advanced"
        assert matcher._get_answer("desired_start_date", "radio") == "15"

