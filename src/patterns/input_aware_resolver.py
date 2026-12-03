"""
Input-Aware Answer Resolver - Matches answers to available options.

This module provides intelligent answer resolution that considers:
1. Input type (text, select, radio, checkbox)
2. Available options for select/radio/checkbox elements
3. Numeric range matching for experience/salary dropdowns
4. Fuzzy matching of answer text to option labels
"""

from difflib import SequenceMatcher
from typing import List, Optional, Tuple, Union, Dict, Any
from dataclasses import dataclass
from enum import Enum
import re


class InputType(Enum):
    TEXT = "text"
    NUMBER = "number"
    SELECT = "select"
    RADIO = "radio"
    CHECKBOX = "checkbox"
    TEXTAREA = "textarea"
    DATE = "date"
    EMAIL = "email"
    TEL = "tel"


@dataclass
class Option:
    value: str
    label: str
    index: int = 0
    is_selected: bool = False


@dataclass
class MatchResult:
    matched_option: Optional[Option]
    confidence: float
    match_type: str
    original_answer: str
    alternatives: List[Tuple['Option', float]] = None
    
    def __post_init__(self):
        if self.alternatives is None:
            self.alternatives = []

    @property
    def selected_option(self) -> str:
        return self.matched_option.label if self.matched_option else ""


class NumericRangeMatcher:
    """Matches numeric values to range options like '3-5 years'."""
    
    RANGE_PATTERNS = [
        (r'(\d+(?:\.\d+)?)\s*(?:[-–—]|\bto\b|\s+)\s*(\d+(?:\.\d+)?)', 'range'),
        (r'(\d+(?:\.\d+)?)\s*(?:lpa|lakhs?|lac|cr|years?|yrs?|months?|days?)?\s*\+', 'min'),
        (r'(?:more\s+than|over|above|>|^>\s*)\s*(\d+(?:\.\d+)?)', 'min'),
        (r'(?:less\s+than|under|below|<|^<\s*|upto\s*|up\s+to\s*)\s*(\d+(?:\.\d+)?)', 'max'),
        (r'(\d+(?:\.\d+)?)\s*(?:days?|months?|weeks?|years?|yrs?|lpa|lakhs?|lac|cr)?\s*(?:or\s+less|or\s+below|and\s+below|and\s+less)\b', 'max'),
        (r'(\d+(?:\.\d+)?)\s*(?:days?|months?|weeks?|years?|yrs?|lpa|lakhs?|lac|cr)?\s*(?:or\s+more|or\s+above|and\s+above|and\s+more)\b', 'min'),
        (r'(\d+(?:\.\d+)?)\s*\+\s*(?:years?|yrs?|lpa|lakhs?|lac|cr)?', 'min'),
    ]
    
    @classmethod
    def extract_range(cls, option_text: str) -> Optional[Tuple[float, float, str]]:
        if not option_text:
            return None
        # Normalize decimal commas (e.g., "1-3,5 years", "3,5-5") before range parsing without altering "1,000" / "23,00,000"
        text = re.sub(r'(\d),(\d)(?!\d|,\d)', r'\1.\2', option_text.lower().strip())
        
        for pattern, range_type in cls.RANGE_PATTERNS:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                if range_type == 'range':
                    return (float(match.group(1)), float(match.group(2)), 'range')
                elif range_type == 'min':
                    return (float(match.group(1)), float('inf'), 'min')
                elif range_type == 'max':
                    return (0, float(match.group(1)), 'max')
        
        return None
    
    @classmethod
    def value_in_range(cls, value: float, range_info: Tuple[float, float, str]) -> bool:
        if range_info is None:
            return False
        min_val, max_val, _ = range_info
        return min_val <= value <= max_val


class OptionExtractor:
    """Extracts options from form elements."""
    
    @staticmethod
    def extract_select_options(element_html: str) -> List[Option]:
        options = []
        pattern = r'<option[^>]*value=["\']([^"\']*)["\'][^>]*>([^<]*)</option>'
        placeholder_re = re.compile(
            r'\b(select|choose|pick|please\s+select|make\s+a\s+selection|selecciona|seleccione|seleccionar|elegir|opci[oó]n|opci[oó]nes|selecione|s[eé]lectionne[rz]?|choisir|w[aä]hlen|ausw[aä]hlen|seleziona|selezionare|kies|kiezen)\b',
            re.IGNORECASE
        )
        for i, match in enumerate(re.finditer(pattern, element_html, re.IGNORECASE)):
            value = match.group(1).strip()
            label = match.group(2).strip()
            val_lower = value.lower()
            lbl_lower = label.lower()
            if (
                value and label
                and val_lower not in ['', 'select', 'choose', '-', '--', '---']
                and not placeholder_re.search(lbl_lower)
                and not (i == 0 and ('select' in lbl_lower or 'choose' in lbl_lower or 'selecc' in lbl_lower or 'option' in lbl_lower))
            ):
                options.append(Option(value=value, label=label, index=i))
        return options
    
    @staticmethod
    def extract_radio_options(elements_html: List[str]) -> List[Option]:
        options = []
        for i, html in enumerate(elements_html):
            value_match = re.search(r'value=["\']([^"\']*)["\']', html, re.IGNORECASE)
            label_match = re.search(r'<label[^>]*>([^<]*)</label>', html, re.IGNORECASE)
            
            value = value_match.group(1).strip() if value_match else ""
            label = label_match.group(1).strip() if label_match else value
            
            if label:
                options.append(Option(value=value, label=label, index=i))
        return options


class InputAwareResolver:
    """
    Main resolver that matches answers to available options.
    """
    
    OPTION_SYNONYMS = {
        'yes': ['yes', 'yeah', 'yep', 'y', 'true', '1', 'agree', 'accept', 'ok', 'okay'],
        'no': ['no', 'nope', 'n', 'false', '0', 'decline', 'reject', 'not'],
        
        'fresher': ['0', 'fresher', 'fresh graduate', 'no experience', 'entry level'],
        'junior': ['1', '1-2', 'junior', 'entry'],
        'mid': ['2', '2-3', '3', '3-4', 'mid', 'intermediate'],
        'senior': ['4', '4-5', '5', '5+', 'senior', 'lead'],
        
        'immediate': ['0', 'immediate', 'now', 'immediately', 'immediate joiner'],
        'short': ['15', '15 days', '2 weeks', 'two weeks', 'within two weeks', 'within 2 weeks', 'short notice', 'less than 15 days', '15-30', '15-30 days', '15 - 30 days', '15 to 30 days', 'less than a month', 'less than 1 month', '< 1 month', '<= 1 month', 'under a month', 'within a month', 'less than 30 days', 'less than 30', '< 30 days', '<= 30 days', 'within 30 days', 'serving notice', 'serving notice period', 'currently serving'],
        'standard': ['30', '30 days', '1 month', 'one month', 'standard'],
        'long': ['60', '60 days', '2 months', '90', '90 days', '3 months'],
        
        'remote': ['remote', 'work from home', 'wfh', 'virtual'],
        'hybrid': ['hybrid', 'flexible', 'mixed'],
        'onsite': ['onsite', 'work from office', 'wfo', 'in-office'],
        
        'gender_male': ['male', 'man', 'he/him', 'he/him/his', 'cisgender male', 'hombre', 'masculino', 'homme', 'homem', 'männlich'],
        'gender_female': ['female', 'woman', 'she/her', 'she/her/hers', 'cisgender female', 'mujer', 'femenino', 'femme', 'mulher', 'weiblich'],
        'race_asian': ['asian', 'asian (indian)', 'south asian', 'asian indian', 'indian'],
        'work_auth': ['citizen', 'citizen (india)', 'authorized', 'indian citizen', 'yes, authorized', 'yes, citizen', 'lawfully authorized', 'i can work here without any restrictions', 'without any restrictions', 'without restrictions', 'no restrictions', 'can work without restrictions'],
        'employment_permanent': ['permanent', 'direct payroll', 'full-time regular', 'full-time', 'full time', 'regular'],
        "bachelor's": ["bachelor's", 'bachelors', 'b.tech', 'b.e', 'undergraduate', 'bachelor of technology', 'bachelor of engineering', 'ug', 'graduate'],
        "master's": ["master's", 'masters', 'm.tech', 'm.e', 'postgraduate', 'pg', 'post graduate'],
        'phd': ['phd', 'doctorate', 'doctoral'],
        
        'beginner': ['beginner', 'novice', 'entry', 'low', '1', '2', '3',
                     '1 out of 10', '2 out of 10', '3 out of 10',
                     '1/10', '2/10', '3/10'],
        'intermediate': ['intermediate', 'mid', 'medium', 'average', '4', '5', '6',
                         '4 out of 10', '5 out of 10', '6 out of 10',
                         '4/10', '5/10', '6/10'],
        'advanced': ['advanced', 'expert', 'senior', 'high', 'design and build', 'production ready', 'architect', '7', '8', '9', '10',
                     '7 out of 10', '8 out of 10', '9 out of 10', '10 out of 10',
                     '7/10', '8/10', '9/10', '10/10'],
    }
    
    def __init__(self, threshold: float = 0.6):
        self.threshold = threshold
        self.range_matcher = NumericRangeMatcher()
    
    def resolve_answer(
        self,
        answer: str,
        input_type: Union[InputType, str] = "radio",
        options: List[Union[Option, str]] = None,
        question: str = ""
    ):
        """Convenience method returning an object with .selected_option and .matched_option."""
        norm_options = []
        if options:
            for i, opt in enumerate(options):
                if isinstance(opt, Option):
                    norm_options.append(opt)
                else:
                    norm_options.append(Option(value=str(opt), label=str(opt), index=i))
        match_res = self.resolve(answer, input_type, norm_options, question=question)
        
        class _AnswerResult:
            def __init__(self, mr):
                self.matched_option = mr.matched_option
                self.selected_option = mr.matched_option.label if (mr and mr.matched_option) else answer
                self.confidence = mr.confidence if mr else 0.5
                self.match_type = mr.match_type if mr else "fallback"
                self.original_answer = mr.original_answer if mr else answer
        return _AnswerResult(match_res)

    def resolve(
        self,
        answer: str,
        input_type: Union[InputType, str],
        options: List[Union[Option, str]] = None,
        question: str = ""
    ) -> MatchResult:
        if isinstance(input_type, str):
            try:
                input_type = InputType(input_type.lower())
            except ValueError:
                input_type = InputType.RADIO

        if input_type in [InputType.TEXT, InputType.TEXTAREA, InputType.EMAIL, InputType.TEL]:
            return MatchResult(
                matched_option=Option(value=answer, label=answer),
                confidence=1.0,
                match_type='text',
                original_answer=answer
            )
        
        if input_type == InputType.NUMBER:
            numeric_answer = self._extract_number(answer)
            return MatchResult(
                matched_option=Option(value=numeric_answer, label=numeric_answer),
                confidence=0.95,
                match_type='numeric',
                original_answer=answer
            )
        
        if options is None or len(options) == 0:
            return MatchResult(
                matched_option=Option(value=answer, label=answer),
                confidence=0.5,
                match_type='fallback',
                original_answer=answer
            )

        resolved_options = [
            Option(value=str(o), label=str(o), index=i) if not isinstance(o, Option) else o
            for i, o in enumerate(options)
        ]
        
        return self._match_to_options(answer, resolved_options, question)
    
    def _match_to_options(
        self,
        answer: str,
        options: List[Option],
        question: str = ""
    ) -> MatchResult:
        answer_lower = answer.lower().strip()
        ql = question.lower().strip() if question else ""

        # Check if options represent Yes/No choices and evaluate question guardrails first
        has_yes_opt = None
        has_no_opt = None
        for opt in options:
            lbl = opt.label.lower().strip()
            val = opt.value.lower().strip()
            if lbl in ['yes', 'y', 'true', 'agree', 'accept'] or val in ['yes', 'y', 'true', 'agree', 'accept']:
                has_yes_opt = opt
            elif lbl in ['no', 'n', 'false', 'decline', 'reject'] or val in ['no', 'n', 'false', 'decline', 'reject']:
                has_no_opt = opt

        if has_yes_opt and has_no_opt and ql:
            # Privacy & Consent guard
            if bool(re.search(r'\b(privacy policy|data consent|allowing .* contact|contact me about future|future job opportunities)\b', ql)):
                return MatchResult(
                    matched_option=has_yes_opt,
                    confidence=0.98,
                    match_type='consent_boolean',
                    original_answer=answer
                )
            # Salary cut below minimum acceptable threshold guard
            if bool(re.search(r'\b(ok with|comfortable with|accept)\b.*?\b(\d{1,2})\s*(?:to|-)\s*(\d{1,2})\s*lpa\b', ql)):
                m = re.search(r'\b(\d{1,2})\s*(?:to|-)\s*(\d{1,2})\s*lpa\b', ql)
                if m and float(m.group(2)) < 20:
                    return MatchResult(
                        matched_option=has_no_opt,
                        confidence=0.98,
                        match_type='salary_guard_boolean',
                        original_answer=answer
                    )
            # Fresher graduation guard
            if bool(re.search(r'\b(completing|graduating|bachelor\'?s?)\b', ql) and re.search(r'\b(2025|2026)\b', ql)):
                return MatchResult(
                    matched_option=has_no_opt,
                    confidence=0.98,
                    match_type='fresher_guard_boolean',
                    original_answer=answer
                )
            # Compliance & Past Employment Guard
            if bool(re.search(r'\b(worked (?:with|at|for|in)|employed by|ex-employee|prior employee|worked previously|ever worked)\b', ql)):
                _tech_allow = (
                    'java', 'spring', 'python', 'react', 'aws', 'docker', 'kafka', 'kubernetes', 'node',
                    'sql', 'microservices', 'redis', 'cloud', 'frontend', 'backend', 'fullstack', 'full-stack',
                    'llm', 'llms', 'rag', 'large language', 'splunk', 'observability', 'opentelemetry',
                    'prometheus', 'grafana', 'opensearch', 'elasticsearch', 'genai', 'gen ai', 'mcp',
                    'langchain', 'langgraph', 'agentic', 'openai', 'anthropic', 'claude', 'copilot',
                    'databricks', 'snowflake', 'spark', 'etl', 'airflow', 'terraform', 'ansible',
                    'ci/cd', 'cicd', 'devops', 'linux', 'graphql', 'grpc', 'trpc', 'rest', 'api', 'apis',
                    'postgres', 'postgresql', 'mysql', 'mongodb', 'typescript', 'javascript', 'angular',
                    'golang', 'c++', 'git', 'github', 'gitlab', 'bitbucket', 'maven', 'gradle', 'jenkins',
                    'oauth', 'saml', 'sso', 'rbac', 'keycloak', 'distributed', 'system design',
                    'pipeline', 'pipelines', 'framework', 'database', 'architecture', 'production',
                )
                _employer_compliance_kw = (
                    'company', 'employer', 'subsidiar', 'affiliat', 'contractor', 'in the past',
                    'previously', 'former', 'nielsen', 'deloitte', 'okta', 'western digital', 'wd',
                    'agoda', 'adani', 'ltm', 'ltmindtree', 'infoedge', 'info edge', 'visa', 'navan',
                    'reed', 'vendor', 'client', 'microsoft', 'linkedin', 'with us', 'us before',
                    'organization', 'organisation', 'firm',
                )
                _worked_with_only = (
                    'worked with' in ql
                    and not bool(re.search(r'\b(worked (?:at|for|in)|employed by|ex-employee|prior employee|worked previously|ever worked)\b', ql))
                )
                _ans_is_yes = answer.lower().strip() in ('yes', 'y', 'true')
                _has_employer_kw = any(ek in ql for ek in _employer_compliance_kw)
                if (
                    not any(comp in ql for comp in ['everbridge', 'fiserv'])
                    and not any(tk in ql for tk in _tech_allow)
                    and not (_worked_with_only and _ans_is_yes and not _has_employer_kw)
                ):
                    return MatchResult(
                        matched_option=has_no_opt,
                        confidence=0.98,
                        match_type='compliance_company_boolean',
                        original_answer=answer
                    )
            # Conflict of interest / Criminal / Sponsorship required / Holding offers / Restrictive covenants guard
            if bool(re.search(r'\b(conflict of interest|close relative|relatives in company|relatives working|family member|criminal record|convicted|cooling period|applied in (?:the )?past|require (?:visa )?sponsorship|holding (?:counter )?offer|competing offer|restrictive covenant|restrictive covenants|noncompete|non-compete|confidentiality agreement)\b', ql)):
                return MatchResult(
                    matched_option=has_no_opt,
                    confidence=0.98,
                    match_type='compliance_negative_boolean',
                    original_answer=answer
                )

        # Checkbox state options (Checked/Unchecked): an affirmative answer means the
        # box should be checked (e.g. LinkedIn "I currently work here", "I agree ...").
        _checked_opt = next(
            (o for o in options if o.label.lower().strip() in ('checked', 'check', 'tick', 'ticked', 'selected')),
            None,
        )
        _unchecked_opt = next(
            (o for o in options if o.label.lower().strip() in ('unchecked', 'uncheck', 'not checked', 'deselect', 'deselected')),
            None,
        )
        if _checked_opt is not None and _unchecked_opt is not None:
            if answer_lower in ('yes', 'y', 'true', 'checked', 'check', 'tick', 'on', '1', '1.0'):
                return MatchResult(
                    matched_option=_checked_opt,
                    confidence=0.97,
                    match_type='checkbox_checked',
                    original_answer=answer,
                )
            if answer_lower in ('no', 'n', 'false', 'unchecked', 'off', '0', '0.0'):
                return MatchResult(
                    matched_option=_unchecked_opt,
                    confidence=0.97,
                    match_type='checkbox_unchecked',
                    original_answer=answer,
                )

        # Career / Education gap option matching
        if ql and bool(re.search(r'\b(gap|gaps)\b', ql)):
            for opt in options:
                lbl = opt.label.lower().strip()
                if any(k in lbl for k in ['none of the above', 'no gap', 'not much gap', '0 gap', 'no career gap', 'never had any gap', "don't have any gap", 'do not have any gap']):
                    return MatchResult(
                        matched_option=opt,
                        confidence=0.98,
                        match_type='gap_negative_option',
                        original_answer=answer
                    )

        # Notice period / availability option matching
        if ql and ('notice' in ql or 'join' in ql or 'availability' in ql):
            for opt in options:
                lbl = opt.label.lower().strip()
                if any(k in lbl for k in ['serving notice', 'currently serving', 'serving np', 'on notice']):
                    return MatchResult(
                        matched_option=opt,
                        confidence=0.98,
                        match_type='notice_serving',
                        original_answer=answer
                    )
            for opt in options:
                lbl = opt.label.lower().strip()
                if any(k in lbl for k in ['15 days or less', '<= 15 days', 'less than 15 days', '< 15 days', 'within 15 days', '15 days', '15-30 days', '15-30', '2 weeks', 'two weeks', 'within 2 weeks', 'within two weeks', '1-2 weeks', '2-3 weeks']):
                    return MatchResult(
                        matched_option=opt,
                        confidence=0.98,
                        match_type='notice_short',
                        original_answer=answer
                    )
            for opt in options:
                lbl = opt.label.lower().strip()
                if any(k in lbl for k in ['< 1 month', '<= 1 month', 'less than a month', 'less than 1 month', '1 month or less', 'within a month', 'less than 30 days', 'less than 30', '< 30 days', '<= 30 days', 'within 30 days']):
                    return MatchResult(
                        matched_option=opt,
                        confidence=0.98,
                        match_type='notice_short',
                        original_answer=answer
                    )
            for opt in options:
                lbl = opt.label.lower().strip()
                if any(k in lbl for k in ['immediate joiner', 'immediately available', 'immediate', 'available now', 'within 15 days', 'within two weeks']):
                    return MatchResult(
                        matched_option=opt,
                        confidence=0.96,
                        match_type='notice_immediate',
                        original_answer=answer
                    )
            for opt in options:
                lbl = opt.label.lower().strip()
                if any(k in lbl for k in ['1 month', '30 days', 'upto 30 days', 'up to 30 days']):
                    if '1.5' not in lbl and '2 month' not in lbl:
                        return MatchResult(
                            matched_option=opt,
                            confidence=0.95,
                            match_type='notice_1month',
                            original_answer=answer
                        )
            ans_str = str(answer).lower()
            if any(k in ans_str for k in ['immediate', '0 day', '0 month', 'ready']):
                for opt in options:
                    lbl = opt.label.lower().strip()
                    if any(k in lbl for k in ['immediate joiner', 'immediately available', 'immediate', 'available now']):
                        return MatchResult(
                            matched_option=opt,
                            confidence=0.98,
                            match_type='notice_immediate',
                            original_answer=answer
                        )

        for opt in options:
            if opt.label.lower() == answer_lower:
                return MatchResult(
                    matched_option=opt,
                    confidence=1.0,
                    match_type='exact',
                    original_answer=answer
                )

        if ',' in answer or ';' in answer:
            def _norm_city_item(val: str) -> str:
                return 'bangalore' if val == 'bengaluru' else val

            ans_items = [re.sub(r'[^a-z0-9+#.]+', ' ', it.lower()).strip() for it in re.split(r'[,;]\s*', answer)]
            ans_items = [it for it in ans_items if it]
            for item in ans_items:
                item_norm = _norm_city_item(item)
                for opt in options:
                    clean_opt = re.sub(r'[^a-z0-9+#.]+', ' ', opt.label.lower()).strip()
                    if clean_opt and _norm_city_item(clean_opt) == item_norm:
                        return MatchResult(
                            matched_option=opt,
                            confidence=0.98,
                            match_type='list_item_match',
                            original_answer=answer
                        )

        # Zero experience / none matching (e.g. answer is "0" or "0 Years" for team management)
        if answer_lower in ('0', '0 years', '0 yrs', '0.0', 'none', 'no experience') or (answer.strip() == '0'):
            for opt in options:
                lbl = opt.label.lower().strip()
                val = opt.value.lower().strip()
                if re.search(r'\b(no experience|none|0 years|0 yrs|zero years|fresher|not experienced|never)\b', lbl) or val in ('none', 'no', '0', 'no experience'):
                    return MatchResult(
                        matched_option=opt,
                        confidence=0.98,
                        match_type='zero_option',
                        original_answer=answer
                    )

        answer_num = self._extract_number(answer)

        # Threshold screening: "How many years ... (Looking for 7+)" presented with
        # Yes/No controls must compare the candidate's numeric answer to the asked bar.
        # Without this, any positive number (4.5) is treated as "Yes" and wrongly
        # claims a 7+ year bar is satisfied.
        if has_yes_opt and has_no_opt and answer_num is not None and ql and re.search(r'\b(years?|yrs?|yoe|experience)\b', ql):
            _bars = [float(m.group(1)) for m in re.finditer(r'(\d{1,2}(?:\.\d)?)\s*\+', ql)]
            _bars += [
                float(m.group(1))
                for m in re.finditer(
                    r'(?:looking for|at least|minimum|min\.?|more than|over)\s*(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?|yoe)\b',
                    ql,
                )
            ]
            if _bars:
                try:
                    _val = float(answer_num)
                except (TypeError, ValueError):
                    _val = None
                if _val is not None:
                    return MatchResult(
                        matched_option=has_yes_opt if _val >= max(_bars) else has_no_opt,
                        confidence=0.95,
                        match_type='threshold_boolean',
                        original_answer=answer,
                    )

        if answer_num:
            raw_val = float(answer_num)
            is_exp_context = (
                bool(re.search(r'\b(experience|expr|years|yoe|hands-on|worked)\b', ql)) or
                (3.5 <= raw_val <= 5.5) or
                ('year' in answer_lower)
            )
            # Candidate profile has 4.5 years of experience
            target_num = 4.5 if (is_exp_context and 3.5 <= raw_val <= 5.5) else raw_val

            is_sal_context = (
                bool(re.search(r'\b(salary|ctc|compensation|pay|package|remuneration|lpa|lakh|inr)\b', ql)) or
                any(re.search(r'\b(lpa|lakhs?|lac|lacs|inr)\b', opt.label.lower()) for opt in options)
            )
            if is_sal_context:
                options_has_lpa = any(re.search(r'\b(lpa|lakhs?|lac|lacs)\b', opt.label.lower()) for opt in options)
                ranges = [self.range_matcher.extract_range(opt.label) for opt in options]
                valid_ranges = [r for r in ranges if r]
                options_max_val = max([r[0] for r in valid_ranges] or [0])
                if (options_has_lpa or options_max_val < 1000) and target_num >= 100000:
                    # Convert raw INR to LPA (e.g. 3000000 -> 30.0, 2300000 -> 23.0)
                    target_num = target_num / 100000.0
                elif not options_has_lpa and options_max_val >= 100000 and target_num < 1000:
                    # Convert LPA to raw INR (e.g. 30.0 -> 3000000)
                    target_num = target_num * 100000.0

            # Pre-scan options for candidate experience (~4.5 years):
            # Check if any range option starts at 4 or covers target_num with max > 4
            has_min_4_or_covering = False
            if target_num >= 4.0:
                for opt in options:
                    r_info = self.range_matcher.extract_range(opt.label)
                    if r_info:
                        min_v, max_v, _ = r_info
                        if (min_v == 4.0 or (target_num >= min_v and target_num <= max_v)) and max_v > 4.0:
                            has_min_4_or_covering = True
                            break

            matching_ranges = []
            all_ranges = []
            for opt in options:
                range_info = self.range_matcher.extract_range(opt.label)
                if range_info:
                    min_val, max_val, _ = range_info

                    # If candidate experience is >= 4.0 (4.5 years) and a bracket starting at 4 or covering 4.5 exists,
                    # strictly NEVER select any bracket where 4 is the upper bound (e.g. 2-4, 0-4, <= 4, < 4)!
                    if is_exp_context and target_num >= 4.0 and max_val <= 4.0 and has_min_4_or_covering:
                        continue

                    # Exact bracket match
                    if self.range_matcher.value_in_range(target_num, range_info):
                        # Priority rank:
                        # 0: Bracket starts exactly at 4 (e.g. 4-6, 4-7, 4+) - ideal for 4.5 years
                        # 1: Other brackets covering target_num
                        priority_rank = 0 if (is_exp_context and target_num >= 4.0 and min_val == 4.0) else 1
                        distance_from_min = abs(target_num - min_val)
                        matching_ranges.append((opt, priority_rank, distance_from_min))

                    # Distance tracking for closest fallback
                    dist = 0 if (min_val <= target_num <= max_val) else min(abs(target_num - min_val), abs(target_num - max_val))
                    if is_exp_context and target_num >= 4.0 and max_val <= 4.0:
                        # Heavily penalize brackets with upper bound <= 4.0 so forward brackets win
                        dist += 100.0
                    priority_rank = 0 if (is_exp_context and target_num >= 4.0 and min_val == 4.0) else 1
                    all_ranges.append((opt, priority_rank, dist))

            if matching_ranges:
                matching_ranges.sort(key=lambda x: (x[1], x[2]))
                return MatchResult(
                    matched_option=matching_ranges[0][0],
                    confidence=0.95,
                    match_type='numeric_range',
                    original_answer=answer
                )
            elif all_ranges:
                all_ranges.sort(key=lambda x: (x[1], x[2]))
                return MatchResult(
                    matched_option=all_ranges[0][0],
                    confidence=0.90,
                    match_type='numeric_range_closest',
                    original_answer=answer
                )

        for opt in options:
            if opt.value.lower() == answer_lower:
                return MatchResult(
                    matched_option=opt,
                    confidence=1.0,
                    match_type='exact_value',
                    original_answer=answer
                )

        for opt in options:
            if self._is_synonym_match(answer_lower, opt.label.lower()):
                return MatchResult(
                    matched_option=opt,
                    confidence=0.9,
                    match_type='synonym',
                    original_answer=answer
                )

        if has_yes_opt and has_no_opt:
            if answer_num is not None:
                try:
                    val = float(answer_num)
                    chosen = has_yes_opt if val > 0 else has_no_opt
                    return MatchResult(
                        matched_option=chosen,
                        confidence=0.92,
                        match_type='numeric_boolean',
                        original_answer=answer
                    )
                except ValueError:
                    pass
            if any(p in answer_lower for p in ['advance', 'expert', 'proficient', 'fluent', 'intermediate', 'strong', 'good', 'experienced', 'native']):
                return MatchResult(
                    matched_option=has_yes_opt,
                    confidence=0.92,
                    match_type='proficiency_boolean',
                    original_answer=answer
                )
        
        best_match = None
        best_score = 0.0
        all_scores = []
        
        for opt in options:
            value_sim = self._similarity(answer_lower, opt.value.lower())
            label_sim = self._similarity(answer_lower, opt.label.lower())
            score = max(value_sim, label_sim)
            
            all_scores.append((opt, score))
            
            if score > best_score:
                best_score = score
                best_match = opt
        
        if best_match and best_score >= self.threshold:
            return MatchResult(
                matched_option=best_match,
                confidence=best_score,
                match_type='fuzzy',
                original_answer=answer,
                alternatives=[(o, s) for o, s in all_scores if o != best_match and s >= 0.5]
            )
        
        return MatchResult(
            matched_option=None,
            confidence=best_score,
            match_type='none',
            original_answer=answer,
            alternatives=sorted(all_scores, key=lambda x: x[1], reverse=True)[:3]
        )
    
    def _extract_number(self, text: str) -> Optional[str]:
        if not text:
            return None
        normalized = re.sub(r'(\d),(\d)(?!\d|,\d)', r'\1.\2', text)
        match = re.search(r'(\d+\.?\d*)', normalized.replace(',', ''))
        return match.group(1) if match else None
    
    def _is_synonym_match(self, answer: str, option: str) -> bool:
        def match_syn(text: str, syn: str) -> bool:
            if not text or not syn:
                return False
            if len(syn) <= 2:
                return bool(re.search(r'\b' + re.escape(syn) + r'\b', text))
            return syn == text or bool(re.search(r'\b' + re.escape(syn) + r'\b', text))

        for canonical, synonyms in self.OPTION_SYNONYMS.items():
            answer_in_group = any(match_syn(answer, s) for s in synonyms)
            option_in_group = any(match_syn(option, s) for s in synonyms)
            if answer_in_group and option_in_group:
                # If canonical is 'yes' or 'no', don't treat numeric range options (e.g. '1 - 2 years') as matching 'yes'
                if canonical in ('yes', 'no') and ('-' in option or 'to' in option or 'year' in option or 'month' in option):
                    continue
                return True
        return False
    
    def _similarity(self, s1: str, s2: str) -> float:
        return SequenceMatcher(None, s1, s2).ratio()
    
    def get_best_option_for_value(
        self,
        value: float,
        options: List[Option],
        value_type: str = "years"
    ) -> Optional[Option]:
        target_val = 4.5 if (value_type == "years" and 3.5 <= value <= 5.5) else value
        # Scan if any option starts at 4 or covers target_val with max > 4
        has_min_4_or_covering = False
        for opt in options:
            range_info = self.range_matcher.extract_range(opt.label)
            if range_info:
                min_v, max_v, _ = range_info
                if (min_v == 4.0 or (target_val >= min_v and target_val <= max_v)) and max_v > 4.0:
                    has_min_4_or_covering = True
                    break

        best_opt = None
        best_score = -1
        for opt in options:
            range_info = self.range_matcher.extract_range(opt.label)
            if range_info:
                min_val, max_val, _ = range_info
                if value_type == "years" and target_val >= 4.0 and max_val <= 4.0 and has_min_4_or_covering:
                    continue
                if max_val == float('inf'):
                    if target_val >= min_val:
                        score = 95
                        if min_val == 4.0:
                            score += 10
                        if score > best_score:
                            best_score = score
                            best_opt = opt
                elif min_val <= target_val <= max_val:
                    score = 100
                    if min_val == 4.0:
                        score += 10
                    if score > best_score:
                        best_score = score
                        best_opt = opt
        return best_opt

    resolve_answer = resolve

