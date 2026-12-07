from difflib import SequenceMatcher
from typing import Dict, Any, List, Tuple, Optional
import re
from collections import defaultdict
from datetime import datetime, timedelta

from .pattern_loader import PatternLoader
from .answer_validator import AnswerValidator
from .input_type_sanitizer import sanitize_answer, sanitize_answer_structural


def _lwd_numeric(days: int = 15) -> str:
    """Return the last working day as DDMMYYYY (notice period + 15 days)."""
    return (datetime.now() + timedelta(days=days)).strftime('%d%m%Y')


CATEGORY_KEYWORDS = {
    'salary': ['ctc', 'salary', 'compensation', 'package', 'lpa', 'inr', 'pay', 'cctc', 'ectc', 'per annum', 'annual', 'fixed', 'variable', 'take home', 'monthly', 'expectation', 'expectations'],
    'experience': ['experience', 'years', 'months', 'worked', 'tenure', 'yrs', 'exp', 'total exp'],
    'notice_period': ['notice', 'serving', 'join', 'availability', 'np', 'lwd', 'last working day', 'buyout', 'negotiable'],
    'location': ['location', 'city', 'relocate', 'preferred location', 'based in', 'located in', 'commute', 'relocation', 'locality', 'zone', 'residential', 'neighborhood', 'residing', 'reside', 'bangalore', 'bengaluru', 'where in'],
    'skills': ['proficiency', 'rate', 'scale', 'tech stack', 'libraries', 'database', 'dsa', 'algorithms', 'knowledge', 'framework', 'siem', 'soc', 'threat'],
    'yes_no': ['willing', 'comfortable', 'open to', 'are you', 'do you', 'have you', 'can you', 'ok to', 'okay'],
    'work_mode': ['remote', 'hybrid', 'wfh', 'wfo', 'work from', 'days working', 'office'],
    'availability': ['interview', 'available', 'join date', 'start date', 'joining', 'f2f', 'walk-in', 'walk in', 'drive'],
    'data_consent': ['consent', 'privacy', 'data', 'collect', 'store', 'process'],
    'education': ['degree', 'graduation', 'university', 'college', 'gpa', 'qualification', 'academic', '10th', '12th', 'cgpa', 'percentage', 'marks', 'backlog', 'arrears', 'gap', 'regular'],
    'personal_info': ['name', 'email', 'phone', 'address', 'gender', 'dob', 'date of birth', 'passport', 'pronouns'],
    'employment': ['current company', 'current organization', 'employer', 'designation', 'role', 'title', 'payroll', 'permanent', 'contract', 'which company', 'working at', 'work for', 'company'],
    'self_identification': ['disability', 'veteran', 'gender', 'race', 'ethnicity', 'identity', 'hispanic', 'latino', 'pronouns'],
    'work_authorization': ['authorized', 'visa', 'work permit', 'legally', 'citizenship', 'sponsorship', 'citizen'],
    'compliance': ['criminal', 'background', 'bond', 'nda', 'conflict', 'felony', 'conviction', 'non-compete', 'non compete', 'cooling', 'applied in the past', 'disciplinary', 'bgv', 'drug screen'],
}


class PatternMatcher:
    DEFAULT_THRESHOLD = 0.65
    # Longest corpus pattern string is 45 words; windows must cover every
    # pattern or tier 1 goes blind to them and lower tiers pick looser matches.
    MAX_SUBSTRING_WORDS = 48

    # id(patterns dict) -> index bundle.  Building the normalized index for the
    # 61k-group corpus takes ~2s; tests construct many matchers over the same
    # loaded dict, so the bundle is shared instead of rebuilt.  The bundle keeps
    # a strong reference to its dict, which makes the id() key safe.
    _INDEX_CACHE: Dict[int, Dict[str, Any]] = {}
    _INDEX_CACHE_LIMIT = 3

    def __init__(self, patterns: Dict[str, Any], threshold: float = DEFAULT_THRESHOLD):
        self.patterns = patterns
        self.threshold = threshold
        cached = PatternMatcher._INDEX_CACHE.get(id(patterns))
        if cached is not None and cached['patterns_ref'] is patterns:
            self._pattern_cache = cached['pattern_cache']
            self._norm_pattern_cache = cached['norm_pattern_cache']
            self._negative_cache = cached['negative_cache']
            self._category_index = cached['category_index']
            self._exact_match_ids = cached['exact_match_ids']
            self._norm_owner_index = cached['norm_owner_index']
            self._priority_cache = cached['priority_cache']
            return
        self._reset_caches()
        self._build_index()
        PatternMatcher._INDEX_CACHE[id(patterns)] = {
            'patterns_ref': patterns,
            'pattern_cache': self._pattern_cache,
            'norm_pattern_cache': self._norm_pattern_cache,
            'negative_cache': self._negative_cache,
            'category_index': self._category_index,
            'exact_match_ids': self._exact_match_ids,
            'norm_owner_index': self._norm_owner_index,
            'priority_cache': self._priority_cache,
        }
        while len(PatternMatcher._INDEX_CACHE) > PatternMatcher._INDEX_CACHE_LIMIT:
            PatternMatcher._INDEX_CACHE.pop(next(iter(PatternMatcher._INDEX_CACHE)))

    def _reset_caches(self):
        self._pattern_cache: Dict[str, List[str]] = {}
        self._norm_pattern_cache: Dict[str, List[str]] = {}
        self._negative_cache: Dict[str, List[str]] = {}
        self._category_index: Dict[str, List[str]] = defaultdict(list)
        self._exact_match_ids: set = set()
        self._norm_owner_index: Dict[str, List[str]] = {}
        self._priority_cache: Dict[str, int] = {}

    def _build_index(self):
        if 'patterns' not in self.patterns:
            return
        self._norm_owner_index.clear()
        for pattern_id, pattern_data in self.patterns['patterns'].items():
            strs = pattern_data.get('patterns', [])
            if strs:
                self._pattern_cache[pattern_id] = strs
                norms = [n for n in (self._normalize(s) for s in strs) if n]
                self._norm_pattern_cache[pattern_id] = norms
                for norm in norms:
                    self._norm_owner_index.setdefault(norm, []).append(pattern_id)
                cat = pattern_data.get('category', 'unknown')
                self._category_index[cat].append(pattern_id)
            self._priority_cache[pattern_id] = pattern_data.get('priority', 5)
            if pattern_data.get('requires_exact_match'):
                self._exact_match_ids.add(pattern_id)
            negs = pattern_data.get('negative_patterns', [])
            if negs:
                self._negative_cache[pattern_id] = [n.lower() for n in negs]

    def _normalize(self, text: str) -> str:
        text = text.lower().strip()
        # Preserve programming language symbols before stripping punctuation
        text = re.sub(r'\bc\+\+(?!\w)', 'cpp', text)
        text = re.sub(r'\bc#(?!\w)', 'csharp', text)
        text = re.sub(r'(?<!\w)\.net(?!\w)', 'dotnet', text)
        # Normalize common abbreviations and typos in experience questions
        text = re.sub(r'\b(expr|experince|experiance)\b', 'experience', text)
        # Strip common form label boilerplates
        text = re.sub(r'\b(this field is required|required|optional)\b', '', text)
        text = re.sub(r'[^\w\s]', ' ', text)
        text = ' '.join(text.split())
        return text.strip()

    def _similarity(self, a: str, b: str) -> float:
        return SequenceMatcher(None, a, b).ratio()

    def _detect_categories(self, question: str) -> List[Tuple[str, int]]:
        q = question.lower()
        scores = []
        for cat, keywords in CATEGORY_KEYWORDS.items():
            score = 0
            for kw in keywords:
                if kw == 'city':
                    if re.search(r'\bcity\b', q) and not any(w in q for w in ('elasticity', 'capacity', 'velocity', 'electricity', 'authenticity', 'simplicity')):
                        score += 1
                elif kw == 'exp':
                    if re.search(r'\bexp\b', q) and not any(w in q for w in ('expect', 'expectation', 'expectations', 'expertise', 'explain', 'expense', 'explorer')):
                        score += 1
                elif kw in q:
                    score += 1
            if score > 0:
                scores.append((cat, score))
        scores.sort(key=lambda x: -x[1])
        return scores

    def _passes_negative(self, pattern_id: str, question_lower: str) -> bool:
        negs = self._negative_cache.get(pattern_id, [])
        if not negs:
            return True
        for neg in negs:
            if neg in question_lower:
                return False
        return True

    def _resolve_question_intent(self, question: str, answer: Optional[str], score: float, input_type: str = None) -> Tuple[Optional[str], float]:
        if not answer or score <= 0.0:
            return answer, score

        ql = question.lower().strip()
        al = answer.strip()
        is_rate_self_q = bool(re.search(r'\b(?:rate\s+(?:your|yourself)|self[- ]?assess)\b', ql))

        # LinkedIn / Microsoft ex-employee corporate email & last date prompts -> N/A
        if (
            ('linkedin or microsoft' in ql or 'microsoft or linkedin' in ql or 'user@linkedin' in ql or 'user@microsoft' in ql)
            and any(w in ql for w in ('full email', 'email address', 'last date of employment', 'if applicable', 'previously worked'))
        ):
            return 'N/A', max(score, 0.99)

        # 0. Detect LWD (Official Last Working Day / Date) questions.
        # "How many days are left/until your last working day?" asks for a day
        # COUNT, not the date itself — the answer must stay '15' instead of
        # collapsing into the LWD date (2026-11-03 qa_results.csv fix).
        is_lwd = bool(re.search(r'\b(last working day|last working date|official last working|official last working day|lwd)\b', ql))
        asks_day_count = bool(re.search(r"\bhow\s+many\s+days\b|\bdays\s+(?:are\s+|were\s+|is\s+)?(?:left|remaining|until)s?\b", ql))
        if is_lwd and not asks_day_count:
            lwd_date = datetime.now() + timedelta(days=15)
            lwd_formatted = lwd_date.strftime('%d %b %Y')
            if re.search(r'serving\s*notice\s*period\?\s*\(yes/no\)|yes:\s*last\s*working', ql):
                return f"Yes: {lwd_formatted}", max(score, 0.98)
            # Pure LWD field ("Last Working Day if serving Notice Period",
            # "LWD", "Last working date ...") wants the date only. Collapse an
            # upstream composite answer (e.g. the notice_period_and_lwd fingerprint
            # "15 Days, LWD: ...") to the bare date, otherwise a date control gets
            # the notice-period duration prefix. Regression from the 2026-12-03
            # qa_patterns.json rewrite; test_hirist_lwd_fuzzy_match. The
            # ``'lwd:'`` guard leaves raw markers (__DYNAMIC_LWD__) and plain
            # dates untouched so ISO/numeric date derivation still works.
            if ql.strip().startswith(('last working day', 'last working date', 'lwd')) and 'lwd:' in al.lower():
                return lwd_formatted, max(score, 0.98)
            # Multi-part notice period and LWD inquiry (e.g. "What is your current notice period / If serving notice period, mention your last working day")
            if not ql.strip().startswith(('last working day', 'last working date', 'lwd')) and ('notice' in ql or 'np' in ql) and any(w in ql for w in ('if serving', 'if on notice', 'if currently', 'mention your last working', 'kindly mention')):
                if input_type in ('text', 'textarea', None):
                    return f"Currently serving notice period (15 days), LWD: {lwd_formatted}", max(score, 0.98)
            if al.lower() in ('15', '15 days', 'yes', 'no', 'serving notice period', 'currently serving notice period') or not re.search(r'\d{4}|[A-Za-z]{3}', al):
                return lwd_formatted, max(score, 0.98)

        # 0.1e Government employment / public agency check
        is_govt_employed = bool(
            re.search(r'\b(government|govt|government agency|public sector)\b', ql)
            and re.search(r'\b(employed|employment|capacity|official|civil servant|worked in the last|employed in the last)\b', ql)
            and not re.search(r'\b(id proof|government id|govt id|aadhar|pan|passport|driving license)\b', ql)
        )
        if is_govt_employed:
            return 'No', max(score, 0.99)

        # 0.1f Integration middleware tools check (IBM IIB, Boomi, Talend, SAP CPI)
        if any(w in ql for w in ('boomi', 'talend', 'iib', 'data power', 'datapower', 'pipo', 'sap integration')) and any(w in ql for w in ('integration tools', 'at-least one', 'at least one')):
            return 'Yes', max(score, 0.99)

        # 0.1 Work authorization status (e.g. for India)
        is_work_auth_status = bool(re.search(r'\b(work authorization status|authorization status for india|authorization status in india)\b', ql))
        if is_work_auth_status:
            return 'I can work here without any restrictions', max(score, 0.99)

        # 0.1b Proof of identity / eligibility to work without sponsorship (Indian citizen in India)
        if ('without sponsorship' in ql or 'without any sponsorship' in ql) and any(
            w in ql for w in ('proof', 'eligibility', 'eligible', 'identity', 'authorized', 'work in india', 'legally')
        ):
            return 'Yes', max(score, 0.99)

        # 0.1c US work authorization gate (candidate does not have US work visa/auth)
        is_us_auth_gate = bool(
            re.search(r'\b(?:united\s+states|u\.?s\.?|in\s+the\s+u\.?s\.?|in\s+the\s+united\s+states)(?!\w)', ql)
            and re.search(r'\b(?:authorized\s+to\s+work|able\s+to\s+work|eligible\s+to\s+work|work\s+authorization|work\s+permit)\b', ql)
            and not re.search(r'\b(?:overlap|hours|timezone|time\s*zone|shift)\b', ql)
        )
        if is_us_auth_gate:
            return ('No' if (input_type in ('radio', 'select', 'checkbox') or al.lower() in ('yes', 'not applicable', 'true')) else 'No - authorized to work in India only'), max(score, 0.99)

        # 0.1d US hours acceptability
        if 'working us hours' in ql or 'work us hours' in ql or ('us hours' in ql and any(w in ql for w in ('acceptable', 'comfortable', 'ready', 'willing', 'okay', 'ok', 'fine'))):
            return 'Yes', max(score, 0.99)

        # 0.1g Ex-employee inquiries (candidate only worked at Everbridge)
        if (
            re.search(r'\b(?:worked\s+with|employed\s+with|been\s+employed\s+(?:with|by))\b', ql)
            and any(w in ql for w in ('ever before', 'subsidiary', 'associate', 'wipro', 'exlservice', 'exl'))
            and 'everbridge' not in ql
        ):
            return 'No', max(score, 0.99)

        # 0.2 When can you start / earliest availability
        is_when_can_start = bool(re.search(r'\b(when can you start|when could you start|how soon can you start|how quickly can you start|when are you available to start)\b', ql))
        if is_when_can_start:
            if al.lower() in ('yes', 'no', 'true', 'false') or not al:
                if input_type in ('radio', 'select'):
                    return 'Within two weeks', max(score, 0.99)
                else:
                    return '15 days (serving notice period)', max(score, 0.99)
            if input_type in ('radio', 'select') and al in ('15', '15 days', 'Serving Notice Period', 'Immediate'):
                return 'Within two weeks', max(score, 0.98)

        # 0a. Privacy & Data Consent safety guard (prevent number hijacking e.g. "for up to 2 years")
        is_privacy_consent = bool(re.search(r'\b(privacy policy|data consent|allowing .* contact|contact me about future|future job opportunities|personal data|use of personal data)\b', ql))
        if is_privacy_consent:
            return ('Yes' if (input_type in ('radio', 'checkbox', 'select') or al in ('4', '4.5', '5', '50', '2')) else answer), max(score, 0.98)

        # 0b. Offers in Hand safety guard (prevent current CTC hijacking e.g. "mention if any with CTC offered")
        is_offers_in_hand = bool(re.search(r'\b(offers? in hand|competing offers?|other offers?)\b', ql))
        if is_offers_in_hand:
            if 'else 0' in ql or 'else mention 0' in ql or 'amount in lpa' in ql:
                return '0', max(score, 0.98)
            if al in ('23', '23 LPA', '2300000', '30', '30 LPA') or al.isdigit():
                return ('None' if input_type in ('text', 'textarea', None) else 'No'), max(score, 0.98)

        # 0c. Industry / Domain Project inquiry (prevent CTC hijacking)
        is_industry_project = bool(re.search(r'\b(industry|domain)\b', ql) and re.search(r'\b(life science|banking|insurance|finance|telecom|retail)\b', ql) and re.search(r'\b(project|projects|mention name)\b', ql))
        if is_industry_project:
            return 'BFSI - Dispute Expert Toolkit & Real-time Settlement Reporting System (Everbridge)', max(score, 0.98)

        # 0d. Salary cut below minimum acceptable threshold guardrail (e.g. "ok with 12 to 13 lpa")
        is_low_salary_offer = bool(re.search(r'\b(ok with|comfortable with|accept)\b.*?\b(\d{1,2})\s*(?:to|-)\s*(\d{1,2})\s*lpa\b', ql))
        if is_low_salary_offer:
            m = re.search(r'\b(\d{1,2})\s*(?:to|-)\s*(\d{1,2})\s*lpa\b', ql)
            if m and float(m.group(2)) < 20:
                return 'No', max(score, 0.98)

        # 0e. Fresher / Graduation in 2025/2026 guardrail
        is_fresher_grad = bool(re.search(r'\b(completing|graduating|bachelor\'?s?)\b', ql) and re.search(r'\b(2025|2026)\b', ql))
        if is_fresher_grad:
            return 'No', max(score, 0.98)

        # 0f. System Design - URL shortener (TinyURL) high-level architecture
        if bool(re.search(r'\b(tinyurl|url shortener)\b', ql)):
            tinyurl_ans = (
                "A high-level URL shortener system (TinyURL) comprises: "
                "1) API: POST /api/v1/shorten (accepts longURL, returns shortURL) and GET /{shortCode} (HTTP 301/302 redirect). "
                "2) Short Code Generation: Base62 encoding (using unique 64-bit distributed IDs from Snowflake/Zookeeper) or MurmurHash3 truncated to 7 characters (handling collisions via DB lookup/salt). "
                "3) Storage: Distributed NoSQL/Key-Value store (DynamoDB/Cassandra) or PostgreSQL (sharded by shortCode hash) storing {short_code, original_url, user_id, created_at, expires_at}. "
                "4) High-Throughput Read Caching: Redis cluster caching top 20% most accessed URLs with LRU eviction. "
                "5) Scalability & Availability: Stateless application servers behind an API Gateway with rate limiting (Token Bucket), Kafka for asynchronous analytics/click-tracking ingestion, and global CDN caching."
            )
            return tinyurl_ans, max(score, 0.98)

        # 0g. Scalable Backend System / High-Traffic Architecture
        if bool(re.search(r'\b(scalable backend system|architecture would you choose|design a scalable|design scalable backend)\b', ql)):
            return (
                "I would choose an event-driven microservices architecture using Java/Spring Boot for core domain services, "
                "PostgreSQL with read replicas and connection pooling (HikariCP) for ACID transaction data (orders/payments), "
                "Redis for low-latency distributed caching, and Apache Kafka for asynchronous order/payment event streams. "
                "The architecture incorporates an API Gateway with token-bucket rate limiting, load balancing, idempotent API endpoints, "
                "and horizontal pod autoscaling on Kubernetes with multi-AZ deployment to guarantee high availability, fault tolerance, "
                "and sub-second latency under peak traffic."
            ), max(score, 0.98)

        # 0h. Robust & Secure REST APIs in Spring Boot Best Practices
        if bool(re.search(r'\b(robust and secure rest apis|best practices do you follow.*spring boot|spring boot.*best practices)\b', ql)) or ('secure rest apis' in ql and 'spring boot' in ql):
            return (
                "I implement RESTful principles with versioned endpoints, Spring Security with OAuth2/JWT for stateless authentication, "
                "and role-based access control (RBAC). Key best practices include: 1) Strict input validation via Hibernate Validator (@Valid), "
                "2) Centralized exception handling via @RestControllerAdvice returning standardized RFC 7807 problem details, "
                "3) DTO separation with MapStruct to prevent entity leakage, 4) Idempotent endpoints with unique idempotency keys for mutations, "
                "5) Connection pooling (HikariCP) and pagination for data retrieval, 6) Structured logging with correlation IDs (MDC/Micrometer) for distributed tracing, "
                "and 7) OpenAPI/Swagger documentation and OWASP top 10 security headers."
            ), max(score, 0.98)

        # 0h2. Backend Technologies Hands-on / Worked With
        if (
            ('backend' in ql or 'back-end' in ql or 'back end' in ql)
            and any(w in ql for w in ('technologies', 'technology', 'tools', 'languages', 'stack', 'frameworks'))
            and any(w in ql for w in ('worked', 'hands-on', 'hands on', 'experience', 'used', 'proficient', 'list'))
            and not is_rate_self_q
            and not bool(re.search(r'\b(?:how\s+many|how\s+much|what\s+is\s+your|number\s+of\s+years|total\s+years)\b', ql))
            and not bool(re.search(r'\b\d+\s*(?:[-–—to]|\+)\s*\d*\s*(?:years?|yrs?)\b', ql))
        ):
            return 'Java, Spring Boot, Node.js, Python, PostgreSQL, MongoDB, Kafka, Redis, AWS, Microservices, REST APIs', max(score, 0.98)

        # 0h3. Low-Code / No-Code / RAD Tools / Workflow Builders
        if ('low-code' in ql or 'no-code' in ql or 'low code' in ql or 'no code' in ql or 'rad tools' in ql or 'workflow builders' in ql or 'visual editors' in ql) and any(w in ql for w in ('describe', 'contribution', 'experience', 'platform', 'designing', 'building')):
            return (
                "At Everbridge, I designed and developed core backend execution engines and configurable workflow builders. "
                "I built JSON-schema-driven workflow execution pipelines that allowed business and ops teams to model automated "
                "dispute resolution and alerting sequences without code changes. My contribution included designing the BPMN/state-machine "
                "engine, integrating asynchronous task executors with Apache Kafka and Spring Boot, and creating intuitive visual config interfaces "
                "with drag-and-drop node chaining in React."
            ), max(score, 0.98)

        # 0h4. Metadata-Driven / Schema-Driven Architecture
        if ('metadata-driven' in ql or 'schema-driven' in ql or 'metadata driven' in ql or 'schema driven' in ql or 'configuration contracts' in ql) and any(w in ql for w in ('architecture', 'engine', 'execution', 'design', 'practical experience', 'experience')):
            return (
                "Yes, extensive experience designing metadata-driven execution engines using JSON Schema contracts for dynamic form rendering, "
                "configurable business rule evaluation, and event routing pipelines in Spring Boot."
            ), max(score, 0.98)

        # 0i. Equity / ESOP in Current Company (prevent false positives on CTC breakdown questions)
        is_equity_q = bool(re.search(r'\b(hold(ing)?\s+(any\s+)?equity|equity\s+in(\s+the)?\s+current|stock\s+options?\s+in)\b', ql) or
                           ('equity' in ql and ('current company' in ql or 'employer' in ql or 'hold' in ql)) or
                           ('esop' in ql and any(w in ql for w in ('hold', 'grant', 'vested', 'have any', 'do you have')))) and not any(w in ql for w in ['ctc', 'salary', 'compensation', 'package', 'fixed', 'variable', 'details', 'breakup', 'break-up'])
        if is_equity_q:
            return 'No', max(score, 0.98)

        # 0j. Rating on scale of (0-5)
        if ('(0-5)' in ql or '0-5' in ql or '0 to 5' in ql) and any(w in ql for w in ('scale', 'rating', 'rate')):
            ai_topics = any(w in ql for w in ('ai agent', 'ai agents', 'agentic', 'llm', 'genai', 'generative ai', 'machine learning', 'ai/ml', 'evals', 'eval tool', 'langchain'))
            return ('3' if ai_topics else '4'), max(score, 0.98)

        # 0j2. Primary base confirmations answer Yes for any city (Nov 28
        # policy: candidate is 100% open to relocation)
        if ('primary base' in ql or 'base is' in ql) and any(c in ql for c in ('chennai', 'mumbai', 'pune', 'hyderabad', 'delhi', 'noida', 'gurgaon', 'ahmedabad', 'kolkata')) and not any(w in ql for w in ('relocate', 'willing', 'open to')):
            return 'Yes', max(score, 0.98)

        # 0j3. Notice period question containing "years" ("How many years of notice period do you have?")
        if 'notice period' in ql and any(w in ql for w in ('years of notice', 'years notice', 'how many years')):
            return ('15' if input_type == 'number' else '15 Days'), max(score, 0.98)

        # 0j4. Official notice period
        if 'official notice' in ql or ('official' in ql and 'notice' in ql):
            if any(w in ql for w in ('in days', 'mention in days', 'how many days', 'whats your official')):
                return ('15' if input_type in ('number', 'text') else '15 Days'), max(score, 0.98)

        # 0j5. Eligible and authorized to work on indefinite basis (Navan)
        if ('eligible to work' in ql or 'authorized to work' in ql) and any(w in ql for w in ('indefinite', 'ongoing indefinite', 'country outlined', 'navan')):
            return 'Yes', max(score, 0.99)

        # 0j6. Shift preference
        if 'shift preference' in ql or 'share your shift' in ql:
            return 'Day Job', max(score, 0.98)

        # 0j7. Mobile phone number
        if re.search(r'\b(?:mobile\s*phone(?:\s*number)?|phone\s*number|mobile\s*number|contact\s*number|cell\s*phone)\b', ql) and not any(w in ql for w in ('country code', 'code', 'dial', 'prefix', 'years', 'experience', 'emergency', 'email')):
            return '7905828880', max(score, 0.99)

        # 0j8. Which institution / college / university
        if re.search(r'\b(?:which\s*institution|name\s*of\s*(?:the\s*)?institution|institution\s*did\s*you|which\s*college|which\s*university|institution\s*name)\b', ql):
            return 'VIT Bhopal University', max(score, 0.99)

        # 0j9. System Design years of experience
        if re.search(r'(?:no\.?\s*of\s*years?|years?|yoe|exp|experience)\b.*(?:system\s*design|hld|lld)|(?:system\s*design|hld|lld).*(?:no\.?\s*of\s*years?|years?|yoe|exp|experience)', ql) and not any(w in ql for w in ('do you have', 'have you', 'are you')):
            return ('4.5' if input_type == 'number' else '4.5 Years'), max(score, 0.98)

        # 0j10. Software development practices / lifecycle
        if re.search(r'(?:software\s*development|sdlc)\s*(?:practices|lifecycle|methodolog)', ql) or ('practices' in ql and 'lifecycle' in ql):
            return 'Agile, Scrum, CI/CD, Test-Driven Development (TDD), Microservices Architecture, Code Reviews, GitOps', max(score, 0.98)

        # 0j11. Shift job starting 4pm
        if 'shift job' in ql and any(w in ql for w in ('4.00pm', '4pm', '4:00 pm', '4:00pm')):
            return 'Yes', max(score, 0.98)

        # 0k. CTC threshold gate ("Is your CTC up to X LPA?")
        if any(w in ql for w in ('up to', 'upto', 'within', 'less than', 'below', 'maximum', 'max')) and any(w in ql for w in ('ctc', 'salary', 'compensation', 'lpa')):
            is_value_inquiry = bool(re.search(r'\b(?:what|what\'s|whats|enter|mention|specify|provide|share|how\s+much)\b', ql)) and not bool(re.search(r'\b(?:comfortable|agree|okay|open|acceptable)\b', ql))
            if is_value_inquiry:
                return ('3000000' if input_type in ('number', 'text_inr') else ('30' if input_type == 'text_lpa' else '30 LPA')), max(score, 0.98)
            # The bridge between the threshold keyword and the number may hold
            # words ("maximum ctc of Rs 15 LPA").  It must stay digit-free so it
            # can never skip past a first number to a second one.
            m = re.search(r'(?:up\s*to|upto|within|less\s+than|below|maximum|max\.?|not\s+more\s+than|no\s+more\s+than)[^0-9]{0,40}?(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*(lpa|lakhs?|lacs?|inr)?', ql)
            if m:
                t = float(m.group(1))
                u = (m.group(2) or '').lower()
                if u == 'inr' or (not u and t >= 100000):
                    t = t / 100000.0
                if input_type in ('text', 'textarea') and re.match(r'\s*(yes|no|true|false)\b', al, re.IGNORECASE):
                    # A textual gate already carries the verdict (and usually
                    # the reason); keep it instead of collapsing to bare Yes/No.
                    return answer, max(score, 0.98)
                return ('Yes' if 30.0 <= t else 'No'), max(score, 0.98)

        # 0l. Legal age requirement (18+)
        if '18 years of age' in ql or '18 years old' in ql or 'at least 18' in ql or '18 or older' in ql or re.search(r'\b(?:18\s*(?:years?\s*(?:old|of\s+age)|or\s+older|\+)|at\s+least\s+18|legal\s+age)\b', ql):
            return 'Yes', max(score, 0.98)

        # 0m. Experience threshold gate ("Do you have 5+ years...", "candidates with 10-15 years...", etc.)
        if re.search(r'\b(?:managing\s+(?:frontend|backend|platform|engineering\s+teams)|engineering\s+management)\b', ql):
            return 'No', max(score, 0.98)

        is_age_q = bool(re.search(r'\b(?:years?|yrs?)\s+(?:old|of\s+age)\b|\blegal\s+age\b|\b18\+\s*(?:years?\s*)?(?:old|of\s+age)\b|\bat\s+least\s+18\b|\b18\s+or\s+older\b', ql))
        asks_quantity = bool(re.search(r'\b(?:how\s+many|how\s+much|what\s+is\s+your|number\s+of\s+years|total\s+years)\b', ql.strip()))
        has_range = bool(re.search(r'(\d+(?:\.\d+)?)\s*(?:-|–|—|to)\s*(\d+(?:\.\d+)?)\s*(\+)?\s*(?:years?|yrs?)\b', ql))
        gate_context = (
            bool(re.search(r'(?:do\s+you|have\s+you|are\s+you|can\s+you|will\s+you|you\s+have|you\s+possess|we\s+are\s+looking|candidates?\s+with|looking\s+for|required|requirement|only|eligible|qualify|pl\s+confirm|confirm\s+if)', ql))
            or input_type in ('radio', 'checkbox')
            or ql.strip().endswith('?')
            or (has_range and 'experience' in ql)
            or ql.startswith(('•', '-', '*'))
        )
        if not is_age_q and gate_context and (not asks_quantity or (input_type in ('radio', 'checkbox') and re.search(r'(?:candidates?\s+with|we\s+are\s+looking|only|required|must\s+have)', ql))):
            reqs = []
            for m in re.finditer(r'(\d+(?:\.\d+)?)\s*(?:-|–|—|to)\s*(\d+(?:\.\d+)?)\s*(\+)?\s*(?:years?|yrs?)\b', ql):
                upper = float('inf') if m.group(3) else float(m.group(2))
                reqs.append(('range', float(m.group(1)), upper))
            for m in re.finditer(r'(?:at\s+least|minimum(?:\s+of)?|min\.?|more\s+than|over|above|greater\s+than)\s*(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)', ql):
                reqs.append(('min', float(m.group(1)), float('inf')))
            for m in re.finditer(r'(\d+(?:\.\d+)?)\s*(?:\+|\bplus\b)\s*(?:years?|yrs?)', ql):
                reqs.append(('min', float(m.group(1)), float('inf')))
            for m in re.finditer(r'(\d+(?:\.\d+)?)\s*(?:years?|yrs?)\s*(?:\+|plus|or\s+more|or\s+above|and\s+above)', ql):
                reqs.append(('min', float(m.group(1)), float('inf')))
            for m in re.finditer(r'(\d+(?:\.\d+)?)\s+or\s+(?:more|above|greater)\s*(?:years?|yrs?)', ql):
                reqs.append(('min', float(m.group(1)), float('inf')))
            for m in re.finditer(r'(?:less\s+than|fewer\s+than|under|below)\s*(\d+(?:\.\d+)?)\s*(?:years?|yrs?)', ql):
                reqs.append(('max', 0.0, float(m.group(1))))

            if reqs:
                candidate_years = 4.5
                gate_passed = True
                for kind, lower, upper in reqs:
                    if kind == 'range':
                        if not (lower <= candidate_years <= upper):
                            gate_passed = False
                            break
                    elif kind == 'min':
                        if candidate_years < lower:
                            gate_passed = False
                            break
                    else:
                        if candidate_years >= upper:
                            gate_passed = False
                            break
                return ('Yes' if gate_passed else 'No'), max(score, 0.98)

        # Guard against returning numeric "4.5 Years" / "4" for "Do you have ... experience" questions that expect a descriptive or Yes/No answer
        if al in ('4', '4.5', '4.5 Years', '4 Years') and not asks_quantity:
            if re.match(r'^(?:do\s+you|have\s+you|are\s+you|can\s+you|will\s+you|would\s+you)\b', ql.strip()):
                if input_type in ('text', 'textarea'):
                    return 'Yes, extensive hands-on experience in production environments.', max(score, 0.95)
                return 'Yes', max(score, 0.95)

        # 0j. Address
        is_address_q = bool(ql in ('address', 'current address', 'permanent address', 'residential address', 'street address', 'address line 1', 'address line 2') or
                            (ql.startswith('address') and len(ql) <= 20 and not any(k in ql for k in ['email', 'ip', 'mac', 'web'])))
        if is_address_q:
            return 'Bengaluru, Karnataka, India', max(score, 0.98)

        # 0k. Tools & Platforms Proficiency
        is_tools_proficient = bool(re.search(r'\b(tools.*platforms.*technologies.*proficient|tools, platforms, or technologies|technologies are you proficient in|tools and platforms you are proficient)\b', ql) or
                                   ('proficient in' in ql and ('jira' in ql or 'tools' in ql or 'platforms' in ql)))
        if is_tools_proficient:
            return 'Git, GitHub, Jira, Docker, Kubernetes, AWS, Postman, IntelliJ IDEA, VS Code, CI/CD', max(score, 0.98)

        # 0l. Resume Attachment Prompt in Text Input
        if bool(re.search(r'\b(attach (your )?updated resume|upload (your )?resume|resume link|share your resume)\b', ql)) and not any(kw in ql for kw in ['experience', 'years', 'how many']):
            return 'https://siddhant3646.github.io/Portfolio/', max(score, 0.98)

        # 0l2. Resume attached + CTC details confirmation.  "Have you attached
        # your resume and added your current & expected CTC details?" is a
        # yes/no acknowledgement, not a request for the CTC values themselves.
        if re.search(r'\b(attached|uploaded)\b', ql) and 'resume' in ql and re.search(r'\b(ctc|compensation|salary)\b', ql):
            return 'Yes', max(score, 0.98)

        # 0m. Offer in hand / Holding offers / Competing offers
        if bool(re.search(r'\b(offer\s+in\s+hand|holding\s+(any\s+)?offers?|competing\s+offers?|existing\s+offers?)\b', ql)):
            if 'else 0' in ql or 'else mention 0' in ql or 'amount in lpa' in ql:
                return '0', max(score, 0.98)
            if input_type in ('number', 'numeric'):
                return '0', max(score, 0.98)
            return 'No', max(score, 0.98)

        # 0n. Side Projects & GitHub URL
        if ('personal or side projects' in ql or 'side projects' in ql) and ('github' in ql or 'share' in ql or 'link' in ql):
            return 'Yes, GitHub: https://github.com/siddhant3646 | Portfolio: https://siddhant3646.github.io/Portfolio/', max(score, 0.98)

        # 0o. Visa Sponsorship Requirement
        if 'sponsorship' in ql or 'visa sponsorship' in ql:
            if any(kw in ql for kw in ['require', 'need', 'future require', 'visa status', 'employment visa', 'sponsorship for employment']):
                return 'No', max(score, 0.98)

        # 0p. Accommodation requirement / preference
        if 'accommodation' in ql and any(kw in ql for kw in ('require', 'need', 'special accommodation')):
            return 'Not required', max(score, 0.98)

        # 0q. Direct GitHub Profile / Repo link (distinct from portfolio)
        is_github_direct = bool(re.search(r'\b(github\s+(profile|link|url|username|handle|id)|link\s+to\s+github|your\s+github)\b', ql) or ql in ('github', 'github link', 'github url', 'github profile'))
        if is_github_direct and not any(kw in ql for kw in ['portfolio', 'website', 'personal site', 'side projects']):
            return 'https://github.com/siddhant3646', max(score, 0.98)

        # 0r. Rating scale (1-5) bounded proficiency (guard against 1-10 or experience overrides)
        is_rating_scale_5 = bool(re.search(r'\b(rate\s+(your\s+)?proficiency|proficiency\s*\(1[-–]5\)|rate\s+(yourself\s+)?(1[-–]5|1\s+to\s+5)|scale\s+of\s+(?:1\s*(?:to|[-–])\s*)?5|out\s+of\s+5|\/5|rating\s*\(1[-–]5\)|scale\s+1[-–]5)\b', ql) or ('scale of 1-5' in ql) or ('scale of 1 to 5' in ql) or ('scale of 5' in ql) or ('out of 5' in ql))
        if is_rating_scale_5 and not bool(re.search(r'\b(how many years)\b', ql)):
            if al in ('8/10', '9/10', '10/10', '7/10', '8', '9', '10', '4.5', '4.5 Years', '4 Years', 'Yes', 'No') or '/' in al or not al:
                return '5', max(score, 0.98)

        # 0r2. Generic proficiency rating dropdowns/radios should never return tech essays or skill lists
        if is_rate_self_q and not is_rating_scale_5 and 'how many years' not in ql:
            if len(al) > 60 or (input_type in ('select', 'radio') and ',' in al):
                return ('8/10' if input_type in ('select', 'radio', 'text', None) else '8'), max(score, 0.98)

        # 0b. Restrictive covenants / Non-compete compliance.
        # Duration/length questions ("non-compete duration") are not yes/no
        # acknowledgements: with no restrictive covenant in force the correct
        # answer is "Not applicable", which the owning pattern already carries.
        if (any(w in ql for w in ('restrictive covenant', 'restrictive covenants', 'noncompete', 'non-compete', 'non-solicitation')) or (
            'confidentiality agreement' in ql and any(r in ql for r in ('restrict', 'bound', 'covenant', 'employer', 'perform'))
        )) and not any(w in ql for w in ('duration', 'period', 'how long', 'length')):
            return 'No', max(score, 0.99)

        # 0g. Career gaps
        if 'gap' in ql and any(w in ql for w in ('education to job', 'between jobs', 'what are your gap')):
            return 'None of the above and not much gap', max(score, 0.98)

        # 0e. Agentic AI / AI Agent use case and contribution
        if ('agentic ai' in ql or 'ai agent' in ql) and any(w in ql for w in ('explain', 'use case', 'contribution', 'describe')):
            essay = 'Yes, I have architected and deployed autonomous Agentic AI systems using LangChain, LangGraph, and LLM APIs. In my implementations, I designed a multi-agent workflow featuring specialized planning, tool execution, self-healing reflection, and deterministic validation stages. My primary contribution was building the resilient tool orchestration layer, integrating schema-aware browser automation and fuzzy entity resolution with dynamic retry logic, and optimizing latency and token usage through structured JSON outputs and prompt caching.'
            return essay, max(score, 0.99)

        # 0t. AI technologies, tools, or concepts worked with (select all that apply)
        if ('ai technologies' in ql or 'ai tools' in ql or 'ai concepts' in ql) and 'worked with' in ql:
            ai_ans = 'Open AI, OpenAI, Azure Open AI, Azure OpenAI, Claude, Anthropic Claude, Gemini, Google Gemini, Github Copilot, GitHub Copilot, Cursor, Retrieval-Augmented Generation (RAG), RAG, AI agents, Prompt Engineering, LangChain, ChatGPT, LLMs, Large Language Models, Generative AI, Vector Databases'
            if input_type in ('radio', 'select'):
                return 'Open AI', max(score, 0.98)
            return ai_ans, max(score, 0.99)


        # 0u. Spring Boot modules worked with
        if 'spring boot modules' in ql or ('spring boot' in ql and 'modules' in ql and any(w in ql for w in ('which', 'worked with', 'what'))):
            return 'Spring Boot, Spring MVC, Spring Data JPA/Hibernate, Spring Security (OAuth2/JWT), Spring Cloud (Config/Eureka), Spring Kafka, and Spring Boot Actuator for health checks and observability.', max(score, 0.98)

        # 0v. REST API types developed
        if ('rest api' in ql or 'rest apis' in ql) and any(w in ql for w in ('what type', 'types of rest', 'which type', 'have you developed')):
            return 'Designed and developed secure, scalable RESTful microservices, event-driven APIs (Kafka/RabbitMQ), public-facing webhook listeners, asynchronous batch processing APIs, and CRUD endpoints with OAuth2/JWT security.', max(score, 0.98)

        # 0w. Complex PostgreSQL query example
        if 'postgresql' in ql and any(w in ql for w in ('complex query', 'example of a complex', 'query you have written', 'written a complex')):
            return 'At Everbridge, I wrote complex queries utilizing Common Table Expressions (CTEs), window functions (ROW_NUMBER(), RANK(), LEAD/LAG) for financial settlement calculations, partitioned table scans, and optimized execution using EXPLAIN ANALYZE and composite B-tree/GIN indexes.', max(score, 0.98)

        # 0x. Database optimization techniques
        if 'database' in ql and any(w in ql for w in ('optimization technique', 'optimization techniques', 'techniques have you used', 'optimisation technique')):
            return 'Database indexing (B-Tree, GIN, composite indexes), query plan analysis with EXPLAIN ANALYZE, connection pooling tuning (HikariCP), database partitioning, query refactoring to avoid N+1 queries, and multi-level caching with Redis.', max(score, 0.98)

        # 0y. JWT authentication implementations
        if 'jwt' in ql and any(w in ql for w in ('authentication implementation', 'authentication implementations', 'implementations have you', 'worked on')):
            return 'Implemented stateless authentication using Spring Security and Nimbus/JJWT libraries, RSA/HMAC signing, refresh token rotation with Redis storage, claims-based authorization, and custom OncePerRequestFilter for token validation.', max(score, 0.98)

        # 0z. Docker experience descriptive
        if 'docker' in ql and any(w in ql for w in ('describe your experience', 'development or deployment', 'experience with docker')) and not is_rate_self_q:
            if input_type in ('textarea', 'text') or len(ql) > 40:
                return 'Extensive experience containerizing Spring Boot and Node.js microservices with multi-stage Dockerfiles, optimizing image sizes, managing local multi-service environments with Docker Compose, and deploying containers to AWS ECS/EKS.', max(score, 0.98)

        # 0aa. Git repository tools
        if 'git' in ql and any(w in ql for w in ('repository tools', 'repository tool', 'github, gitlab', 'which git')):
            return 'GitHub, GitLab, Bitbucket', max(score, 0.98)

        # 0ab. JavaScript frameworks or libraries
        if ('javascript' in ql or 'js' in ql) and any(w in ql for w in ('frameworks or libraries', 'frameworks and libraries', 'libraries have you worked', 'frameworks have you worked')):
            return 'React.js, Node.js, Express.js, TypeScript, Next.js, Redux, and Jest', max(score, 0.98)

        # 0ac. Most complex backend application
        if ('complex backend application' in ql or 'most complex backend' in ql) and any(w in ql for w in ('describe', 'developed', 'architected')):
            return 'At Everbridge, I architected and built a real-time settlement and dispute management microservices engine handling thousands of transactions per second, utilizing Java, Spring Boot, Kafka, Redis, and PostgreSQL with 99.99% uptime.', max(score, 0.98)

        # 0ad. Role in designing application architecture
        if ('designing application architecture' in ql or 'application architecture' in ql) and any(w in ql for w in ('what was your role', 'role in designing', 'your role')):
            return 'As a Software Engineer 2, I led the architectural design for microservices, defining API contracts (OpenAPI), schema design in PostgreSQL, Kafka event topics and partition strategies, Redis caching layers, and high-availability patterns.', max(score, 0.98)

        # 0ae. Fit for Kotlin & Java Developer role
        if ('kotlin' in ql or 'java developer' in ql) and any(w in ql for w in ('strong fit', 'why you believe you are a strong fit', 'fit for this')):
            return 'With 4+ years of professional backend software engineering experience building scalable microservices in Java and Spring Boot, combined with strong OOP, clean architecture principles, and JVM ecosystem proficiency, I quickly adapt to and excel in Kotlin and modern backend environments.', max(score, 0.98)

        # 0af. FE fundinfo / Zenith Investment Partners
        if 'fe fundinfo' in ql or 'zenith investment' in ql:
            if any(w in ql for w in ('unique id', '7-digit', 'id number', 'if currently employed')):
                return 'N/A', max(score, 0.98)
            return 'No', max(score, 0.98)

        # 0ag. Reusable software components and libraries example
        if 'reusable software components' in ql or 'reusable software components, libraries' in ql:
            return 'Yes, at Everbridge I designed and developed reusable Java Spring Boot starters and shared libraries for authentication/authorization filters, standardized error handling, and distributed Redis caching used by 4+ engineering teams.', max(score, 0.98)

        # 0ah. CI/CD pipelines and automated testing contract gates
        if ('ci/cd' in ql or 'cicd' in ql) and any(w in ql for w in ('automated testing', 'contract and quality', 'quality gates', 'unit, integration')):
            return 'Yes, extensive experience designing and maintaining CI/CD pipelines with GitLab CI/GitHub Actions, automated testing using JUnit 5, Mockito, Testcontainers for integration tests, contract testing with Spring Cloud Contract / Pact, and SonarQube quality gates.', max(score, 0.98)

        # 0ai. Endava competitor, supplier, client financial interest or personal relationships
        if ('endava' in ql or 'competitor' in ql or 'supplier' in ql or 'client' in ql) and any(w in ql for w in ('financial interest', 'personal or family relationships', 'personal relationships', 'family relationships')):
            return 'No', max(score, 0.98)

        # 0aj. Azure certifications (if yes, specify)
        if 'azure certification' in ql or 'azure certifications' in ql:
            if 'specify' in ql or 'if yes' in ql:
                return 'Yes, Azure Fundamentals (AZ-900)', max(score, 0.98)

        # 0p. Yes/No experience questions (numeric threshold or specific tech stack)
        is_yn_num_exp = bool(re.search(r'^(do you have|have you|are you|can you|will you|would you)\b.*?\b\d+[-–+]?\s*(?:to\s*\d+)?\s*(?:\+)?\s*(?:years?|yoe)\b.*?\bexperience\b', ql))
        is_yn_tech_exp = (
            bool(re.search(r'^(do you have|have you|are you)\b.*?\b(java(?:/j2ee)?|j2ee|react|angular|angularjs|rest apis?|microservices?|spring|node|sql|docker|kubernetes|git)\b.*?\b(experience|hands-on|knowledge)\b', ql)) or
            bool(re.search(r'^(do you have|have you|are you)\b.*?\b(experience|hands-on|knowledge)\b.*?\b(in|with|developing|working with)\b.*?\b(java(?:/j2ee)?|j2ee|react|angular|angularjs|rest apis?|microservices?|spring|node|sql|docker|kubernetes|git)\b', ql))
        )
        is_descriptive_exp = any(w in ql for w in ('which ones', 'explain', 'describe', 'details', 'cloud', 'bfsi', 'fintech', 'banking', 'production', 'on-call', 'oncall', 'support'))
        if (is_yn_num_exp or is_yn_tech_exp) and not is_descriptive_exp and not any(w in ql for w in ('how many', 'how much', 'what is your', 'total years', 'number of years', 'rate your', 'scale of')):
            return 'Yes', max(score, 0.98)

        # Fastest ETA achieved from BRD to live in days
        if 'fastest eta' in ql or ('brd' in ql and 'live' in ql and 'eta' in ql):
            return ('14' if input_type == 'number' else '14 Days'), max(score, 0.98)

        # Role / Roles applying for (a numeric ask such as "how many years of
        # experience ... in the role you're applying for" wants years, not a title)
        if ('role' in ql or 'roles' in ql) and any(w in ql for w in ('applying for', 'you are applying', 'applied for')) and not re.search(r'\bhow many (?:years|months)\b', ql):
            return 'Software Engineer 2 (SDE-2)', max(score, 0.98)

        # Relevant full-time experience excluding internship
        if 'excluding internship' in ql or ('full-time experience' in ql and 'internship' in ql):
            return ('4' if input_type == 'number' else '4-8 Years'), max(score, 0.98)

        # Leading large-scale technical initiatives
        if 'technical initiatives' in ql or ('leading' in ql and 'initiatives' in ql):
            return ('2' if input_type == 'number' else '2-4 Years of technical initiatives'), max(score, 0.98)

        # Employee referral name or relationship
        if ('employee' in ql or 'referral' in ql) and any(w in ql for w in ("name", "who referred", "how you know", "indicate how", "put n/a", "enter n/a", "type n/a", "write n/a", "put na", "enter na", "if not referred", "list their name")):
            if input_type in ('select', 'radio'):
                return 'Colleague', max(score, 0.98)
            return 'N/A', max(score, 0.98)

        # Deloitte auditor association
        if 'deloitte' in ql or 'independent auditor' in ql:
            return 'No, I am not a current/an ex-employee of Deloitte (or its Subsidiary companies)', max(score, 0.98)

        # Booking Holdings newsletters / future job openings
        if 'recruitment-related newsletters' in ql or 'recruitment newsletters' in ql or ('other job openings' in ql and 'booking' in ql):
            return 'Yes', max(score, 0.98)

        # SMS / Text updates consent
        if any(w in ql for w in ('text/sms updates', 'sms updates', 'text updates', 'provide you text/sms')):
            return 'Yes', max(score, 0.98)


        # Locations willing to relocate to
        if ('relocate' in ql or 'relocating' in ql) and any(w in ql for w in ('which of these locations', 'which locations', 'locations are you willing', 'city you are currently residing or willing')):
            if 'gurugram' in ql or 'gurgaon' in ql:
                if input_type in ('select', 'radio'):
                    return 'Gurugram', max(score, 0.98)
                return 'Bengaluru (Willing to relocate to Gurugram)', max(score, 0.98)
            if input_type in ('text', 'textarea'):
                return 'Bengaluru, Bangalore, Hyderabad, Pune, Remote', max(score, 0.98)
            return 'Bengaluru', max(score, 0.98)

        # Gurgaon relocation & hybrid
        if ('relocate' in ql or 'relocation' in ql or 'working from' in ql) and ('gurgaon' in ql or 'gurugram' in ql):
            return 'Yes', max(score, 0.98)

        # Country currently based
        if any(w in ql for w in ('country/region are you currently based', 'country are you currently based', 'which country/region')):
            return 'India', max(score, 0.98)

        # Company affiliations / former employee (Agoda, Booking Holdings, Strategy, Nextiva, Simplify360)
        if any(c in ql for c in ('agoda', 'booking holdings', 'strategy', 'nextiva', 'simplify360')) and any(w in ql for w in ('personal relationship', 'employed by', 'former employee', 'subsidiaries', 'affiliated', 'associated')):
            return 'No', max(score, 0.98)

        # Veteran status
        if any(w in ql for w in ('veteran', 'military service', 'military spouse', 'protected veteran')):
            return 'No', max(score, 0.98)

        # Visa sponsorship
        if ('sponsorship' in ql or 'visa' in ql) and any(w in ql for w in ('require', 'need', 'now or in the future', 'will you require')):
            return 'No', max(score, 0.98)

        # AI coding tools adoption and impact (exclude quantity "how many years" queries)
        if (
            'ai coding tools' in ql
            or ('coding tools' in ql and any(w in ql for w in ('adopted', 'adoption', 'velocity', 'copilot')))
        ) and not re.search(r'\b(?:how\s+many|how\s+much|years?|yrs?|yoe|months?)\b', ql):
            essay = 'I actively drove the adoption of GitHub Copilot and Claude within our backend engineering workflows. By establishing clear prompt engineering guidelines, pair-programming patterns, and automated test generation templates, we increased sprint velocity by over 25% while maintaining strict code quality and test coverage standards.'
            return essay, max(score, 0.98)

        # Cloud & AI Platform Architecture
        if 'architecture' in ql and ('cloud' in ql or 'ai platform' in ql) and any(w in ql for w in ('what', 'which', 'worked on', 'describe')):
            essay = 'Architected and built scalable cloud-native microservices on AWS (ECS, Lambda, S3, RDS PostgreSQL, DynamoDB, Kafka) and integrated LLM-based Agentic workflows using LangChain, LangGraph, and Amazon Bedrock with robust observability via CloudWatch and distributed tracing.'
            return essay, max(score, 0.98)


        # Education discipline / field of study
        if ql in ('discipline', 'field of study', 'major') or ('discipline' in ql and 'education' in ql):
            return 'Computer Science', max(score, 0.98)

        # Currently attend institution
        if 'currently attend' in ql and 'institution' in ql:
            return 'No', max(score, 0.98)

        # Bengaluru office location alignment
        if 'bengaluru office' in ql and any(w in ql for w in ('align with your location', 'ability to work', 'onsite four days', 'location alignment', 'alignment')):
            return 'I live in Bengaluru and can work onsite/hybrid', max(score, 0.98)

        # WFO Bangalore HSR Layout + F2F interview + location readiness
        if ('wfo' in ql or 'face to face' in ql or 'f2f' in ql) and ('bangalore' in ql or 'hsr' in ql) and any(w in ql for w in ('ready', 'located', 'location')):
            if input_type in ('radio', 'select', 'checkbox'):
                return 'Yes', max(score, 0.98)
            return 'Yes, I am ready for face-to-face interviews and WFO at Bangalore office (HSR layout). Currently located in Bangalore, India.', max(score, 0.98)

        # Data Structures & Algorithms experience brief
        if any(d in ql for d in ('data structures', 'dsa', 'algorithms', 'data structure')) and any(b in ql for b in ('give brief', 'brief on', 'give a brief', 'describe', 'briefly explain', 'briefly describe', 'summary of')) and 'lru' not in ql:
            if input_type in ('radio', 'select', 'checkbox'):
                return 'Yes', max(score, 0.98)
            return 'Yes, strong foundation in Data Structures and Algorithms with 4.5 years of backend engineering experience. Proficient in Trees, Graphs, Dynamic Programming, Hash Maps, Heaps, and optimizing time and space complexity in distributed systems.', max(score, 0.98)

        # Experience in Java / Go / Rust
        if 'java' in ql and any(l in ql for l in ('go', 'rust')) and any(e in ql for e in ('experience', 'years')):
            if input_type == 'number':
                return '4.5', max(score, 0.98)
            return '4.5 Years', max(score, 0.98)

        # Joining timeline with explicit mention in days
        if any(w in ql for w in ('how soon', 'how quickly', 'when')) and 'join' in ql and any(d in ql for d in ('in days', 'mention in days', 'number of days')):
            if input_type == 'number':
                return '15', max(score, 0.98)
            return '15', max(score, 0.98)

        # Expected CTC in number - LPA (example: 7 if its 7 LPA)
        if any(w in ql for w in ('expected ctc', 'expected salary', 'ectc')) and any(u in ql for u in ('in number- lpa', 'in number - lpa', 'in number lpa', 'example- 7', 'example 7')):
            return '30', max(score, 0.98)

        # Flexible working from location / open to location
        if ('flexible working' in ql or 'comfortable working' in ql or 'willing to work' in ql) and any(loc in ql for loc in ('hyderabad', 'bangalore', 'bengaluru', 'pune', 'chennai', 'gurgaon', 'delhi', 'mumbai', 'noida')):
            return 'Yes', max(score, 0.98)

        # 0k. Email and contact number combined
        is_email_and_contact = bool(re.search(r'\b(email)\b', ql) and re.search(r'\b(phone|contact number|contact no|mobile)\b', ql))
        if is_email_and_contact:
            return 'siddhant3646@gmail.com, 7905828880', max(score, 0.98)

        # 0n. City and state of residence
        if any(w in ql for w in ('city and state', 'city & state', 'city and state of residence', 'current city and state')):
            return 'Bangalore, Karnataka', max(score, 0.98)

        # 0s. Interview time slot availability
        if any(w in ql for w in ('9- 3 pm', '9-3 pm', '9 to 3 pm', '9 am to 3 pm')):
            return 'Anytime between 10 AM - 2 PM', max(score, 0.98)
        if any(w in ql for w in ('time slot in between', 'mention the time slot', 'available time slot', 'time slot for interview', 'what time you will be available', 'at what time you will be available')):
            return 'Anytime between 10 AM - 4 PM', max(score, 0.98)

        # 0s2. Specific numeric LWD date format request (e.g. "enter as 19102026")
        if any(w in ql for w in ('19102026', 'enter as', 'if not serving enter')):
            if any(w in ql for w in ('serving', 'lwd', 'last working day', 'notice')):
                return _lwd_numeric(), max(score, 0.98)

        # 0t. Notice period and LWD combined (both asked in one question, e.g. "Notice period and LWD", "NP & Last Working Day")
        is_composite_np_lwd = (
            ('notice' in ql or 'np' in ql)
            and any(w in ql for w in ('lwd', 'last working day', 'ldw'))
            and any(sep in ql for sep in (' and ', ' & ', ' / ', ' + ', ', lwd', ', last working'))
            and not any(cond in ql for cond in ('if serving', 'if on notice', 'if you are', 'if currently', 'in case of', 'if applicable', 'if any'))
        )
        if is_composite_np_lwd:
            if any(w in ql for w in ('19102026', 'enter as', 'if not serving enter')):
                return _lwd_numeric(), max(score, 0.98)
            if input_type == 'number':
                return '15', max(score, 0.98)
            lwd_date = datetime.now() + timedelta(days=15)
            return f"15 Days, LWD: {lwd_date.strftime('%d %b %Y')}", max(score, 0.98)

        # 1. Disability safety guard: Candidate has NO disability
        if 'disability' in ql or 'differently abled' in ql or 'pwd' in ql:
            if any(w in ql for w in ('percent', '%', 'specify your disability percentage')):
                # A checkbox cannot hold a percentage; its meaningful value is
                # "No" (not disabled). Numeric/radio/select controls keep "0".
                if input_type == 'checkbox':
                    return 'No', max(score, 0.98)
                return '0', max(score, 0.98)
            if any(w in ql for w in ('what kind', 'type of', 'disability type', 'nature of', 'kind of', 'type')):
                return 'None', max(score, 0.98)
            if input_type in ('button', 'radio', 'select'):
                return 'I don’t have a disability', max(score, 0.98)
            return 'No', max(score, 0.98)

        # 1b. Variable compensation, bonus, RSU, stock options: Candidate has 0 variable (100% fixed)
        if any(w in ql for w in ('variable compensation', 'variable pay', 'unvested options', 'rsu value', 'stock rsu', 'bonus component', 'annual variable bonus', 'unvested stock', 'stock options value')) and not any(k in ql for k in ('expected', 'desired', 'gross total', 'total compensation', 'total yearly', 'base plus')):
            if any(w in ql for w in ('please mention if', 'frequency of recieving', 'frequency of receiving')):
                return 'No variable pay, 100% fixed salary (23 LPA Fixed)', max(score, 0.98)
            if input_type in ('radio', 'checkbox'):
                return 'No', max(score, 0.98)
            return '0', max(score, 0.98)

        # 1c. City presence confirmations ("Are you currently living in
        # Hyderabad?", "Are you based in Gurgaon?") answer Yes for ANY city —
        # the candidate is 100% open to relocation (Nov 28 policy).
        is_multipart_summary = bool(re.search(r'\b(ctc|expected ctc|notice period|total years of experience)\b', ql) and ('fintech' in ql or 'domain' in ql or 'high-scale' in ql or 'managerial' in ql))
        if not is_multipart_summary and not ('bangalore' in ql or 'bengaluru' in ql):
            is_living_q = any(w in ql for w in ('currently living in', 'currently residing in', 'living in', 'residing in', 'staying in', 'are you currently in', 'currently in', 'currently based in', 'based in', 'live in', 'stay in'))
            if is_living_q and any(c in ql for c in ('gurgaon', 'gurugram', 'hyderabad', 'pune', 'mumbai', 'delhi', 'noida', 'chennai', 'kolkata')):
                return 'Yes', max(score, 0.98)

        # 1d. Job location is [City] and work from office. Are you interested?
        if ('job location' in ql or 'work from office' in ql or 'wfo' in ql) and any(w in ql for w in ('are you interested', 'interested in', 'interested?')):
            return 'Yes', max(score, 0.98)

        # 2. Relocation willingness in city presence questions (e.g. "residing in Chennai or willing to relocate")
        is_reloc_willing = bool(re.search(r'\b(relocat|willing to|open to|ready to|willing)\b', ql))
        if is_reloc_willing and any(city in ql for city in ('chennai', 'hyderabad', 'pune', 'mumbai', 'delhi', 'gurgaon', 'gurugram', 'noida', 'kolkata')):
            if input_type in ('radio', 'checkbox', 'select', None) or al.lower() in ('no', 'false', '0'):
                return 'Yes', max(score, 0.98)

        # 3. Company interest questions (e.g. "Are You really interested work with TECH Mahindra")
        is_interest_work = bool(re.search(r'\b(interested work with|interested to work|interested in working|interested for .* proceedings|fulltime proceedings|full time proceedings)\b', ql))
        if is_interest_work:
            return 'Yes', max(score, 0.98)

        # 4. Currency and Unit Detection for Salary / CTC questions
        is_multi_topic = bool(re.search(r'\b(notice|location|fintech|managerial|mentoring|lead modules)\b', ql) and re.search(r'\b(experience|years)\b', ql))
        is_consent_disclosure = bool(re.search(r'\b(consent|privacy\s+(?:notice|policy)|collect\s+and\s+process|evaluating\s+my\s+application|i\s+give\s+)\b', ql))
        is_salary_q = bool(re.search(r'\b(salary|ctc|compensation|pay|package|remuneration|cctc|ectc)\b', ql)) and not is_consent_disclosure
        if is_salary_q and not is_multi_topic:
            is_combined_ctc = bool(re.search(r'\b(current|present|cctc|c-ctc)\b', ql) and re.search(r'\b(expected|expectation|ectc|exp ctc|ex-ctc)\b', ql))
            if is_combined_ctc:
                return 'Current CTC: 23 LPA, Expected CTC: 30 LPA', max(score, 0.98)
            is_current = bool(re.search(r'\b(current|present|cctc)\b', ql))
            is_raw_inr_example = bool(re.search(r'\b(700000|mention as \d{6,}|example.*\d{6,})\b', ql))
            is_take_home = bool(re.search(r'\b(take[- ]home|in[- ]hand|net pay)\b', ql))
            is_compliance_yes_no = bool(re.search(r'^(does|is|can|are|do|will|have)\b', ql) and re.search(r'\b(match|agree|confirm|credit|payslip)\b', ql))
            is_monthly = bool(re.search(r'\b(monthly compensation|fixed monthly|monthly salary|gross monthly|per month)\b', ql) or ('monthly' in ql and 'compensation' in ql))
            if not is_take_home and not is_compliance_yes_no:
                if is_raw_inr_example:
                    return ('2300000' if is_current else '3000000'), max(score, 0.98)
                elif is_monthly and (al in ('0.5', '15', '23', '30', '3000000', '2300000') or not al or '0.5' in al or 'month' in al.lower()):
                    return ('191667' if is_current else '250000'), max(score, 0.98)
            is_gbp = bool(re.search(r'\b(gbp|pounds?|uk\s+pounds?|sterling)\b', ql) or '£' in ql)
            is_eur = bool(re.search(r'\b(eur|euros?)\b', ql) or '€' in ql)
            is_usd = bool(re.search(r'\b(usd|dollars?|\$)\b', ql) or '$' in ql)
            is_in_lakhs = bool(re.search(r'\b(lakhs?|lacs?|lpa)\b', ql))
            if not is_take_home and not is_compliance_yes_no:
                if is_gbp:
                    if is_monthly or 'per month' in ql or 'monthly' in ql:
                        return ('4500' if is_current else '6250'), max(score, 0.98)
                    return ('55000' if is_current else '75000'), max(score, 0.98)
                elif is_eur:
                    if is_monthly or 'per month' in ql or 'monthly' in ql:
                        return ('5400' if is_current else '7100'), max(score, 0.98)
                    return ('65000' if is_current else '85000'), max(score, 0.98)
                elif is_usd:
                    if is_monthly or 'per month' in ql or 'monthly' in ql:
                        return ('3500' if is_current else '5000'), max(score, 0.98)
                    return ('40000' if is_current else '60000'), max(score, 0.98)
                elif is_in_lakhs:
                    return ('23' if is_current else '30'), max(score, 0.98)

        # 5. Textarea Technical Essay & Conceptual Architecture Handling (avoid short digits in open-ended technical essays)
        is_yes_no_q = bool(
            re.search(r'\b(are you|would you|do you|can you|could you|will you|should you|is there|is it|willing|comfortable|aligned with|okay with|agree|consent|opt[- ]in|authorized|sponsorship|visa|eligible|permit|clearance|conflict of interest|non[- ]compete|disciplinary|convicted|criminal|crime|ex-employee|previously employed)\b', ql) or
            re.search(r'^(have you|were you|did you|will you|should you|is it|can we|shall we)\b', ql)
        )
        is_notice_q = bool(re.search(r'\b(notice|how soon|how quickly|joining|join us|available to start|start date|earliest start|lwd|official last)\b', ql))
        is_salary_q = bool(re.search(r'\b(salary|ctc|compensation|pay\b|package|remuneration|gross|net pay|fixed pay|variable pay|take home)\b', ql))
        is_location_q = bool(re.search(r'\b(location|city|country|state|reside|relocate|relocation|based in|where do you live|bengaluru|bangalore)\b', ql))
        is_conditional_q = bool(re.search(r'\b(if\s+(yes|any|applicable|so)|details\s+if\s+any|please\s+(specify|describe|explain)\s+if)\b', ql))
        # Procedural "how do you test/verify/architect ..." prompts are open-ended
        # essays even though they contain "do you".  Without this carve-out a bare
        # technology-name pattern ("spring boot") answers them with "4.5 Years".
        # "rate" is excluded so rating scales keep their numeric answer.
        is_procedural_q = bool(re.search(
            r'\bhow (?:do|would|will|can|should) you\b.{0,60}\b'
            r'(?:test|verif|architect|design|implement|debug|troubleshoot|optimi[sz]e|'
            r'ensure|handle|manage|monitor|deploy|migrate|scale|secure|write|build|'
            r'approach|measure|automate|review|document|integrat|containeri[sz]e|instrument)\w*\b',
            ql,
        )) and not re.search(r'\b(rate|rating|scale of|scale from|out of \d|self[- ]assess)\b', ql)
        is_simple_field_q = (is_yes_no_q and not is_procedural_q) or is_notice_q or is_salary_q or is_location_q or is_conditional_q

        is_conceptual_q = bool(re.search(r'\b(explain|architecture|design an?|how does|what steps|stabilize and scale|internal working|trade-offs)\b', ql))
        is_open_ended_q = ((is_conceptual_q or is_procedural_q) or bool(re.search(
            r'\b(describe\s+(your|a\s+|how|the|yourself|what|situations?|projects?)|tell us about|walk through|hands-on experience working with|experience taking over|cover\s*letter|why\s*(should\s*we\s*hire|hire\s*you|work\s*here|join)|background(?!\s*(?:check|verification|screening|clearance|bgv|test|record))|summary\s*of\s*(your\s*)?experience|elevator\s*pitch|overview|aspirations|motivation)\b',
            ql
        ))) and not is_conditional_q and not is_rate_self_q

        # Never overwrite intentional non-applicable answers ('N/A', 'None', etc.)
        is_na_answer = al.strip().lower() in ('n/a', 'none', 'na', 'not applicable', 'not required')

        is_textarea_essay = is_open_ended_q and not is_simple_field_q and not is_na_answer
        if is_textarea_essay and (al in ('4', '4.5', '5', '9', '10', '4.5 Years', '5 Years', 'Yes', 'No') or len(al) < 15):
            if input_type in ('radio', 'checkbox'):
                # An essay cannot be selected from fixed options; these controls
                # only ever offer an affirmative choice for a "how do you ..." prompt.
                return 'Yes', max(score, 0.95)
            tech_summary = (
                "4+ years of professional full-stack software engineering experience specializing in distributed systems, "
                "RESTful microservices, and modern web architectures. Hands-on expertise in backend services (Java/Spring Boot, Python, Node.js), "
                "scalable cloud infrastructure (AWS, Docker, Kubernetes), and intuitive frontend integrations. Experienced in end-to-end SDLC, "
                "designing resilient database architectures (PostgreSQL, MongoDB), building automated CI/CD pipelines, and troubleshooting complex production issues."
            )
            return tech_summary, max(score, 0.98)

        # 6. Detect if the question is asking for meeting requirements or eligibility
        is_meet_req = bool(re.search(r'\b(meet (the )?requirements|meet all requirements|eligible for (this )?(position|role))\b', ql) or
                          ('qualifications and technical skills' in ql and 'meet' in ql))
        if is_meet_req:
            return 'Yes', max(score, 0.98)

        # 7. Detect 12th/10th Board percentage / aggregate
        is_board_pct = bool(re.search(r'\b(12th|10th|hsc|ssc|intermediate)\b', ql) and re.search(r'\b(%|percent|percentage|marks|aggregate)\b', ql))
        if is_board_pct:
            if any(w in ql for w in ('passed out year', 'passing year', 'year of passing', 'year and percentage')):
                if 'for example' in ql and re.search(r'\b(10th|ssc)\b', ql):
                    return '2016 and 90%', max(score, 0.98)
                return ('10th - 2015 to 2016 - 88%' if re.search(r'\b(10th|ssc)\b', ql) else '12th - 2017 to 2018 - 85%'), max(score, 0.98)
            return ('88' if re.search(r'\b(10th|ssc)\b', ql) else '70'), max(score, 0.98)

        # 7b. Graduation / highest educational qualification passed out year & percentage
        is_grad_pct = bool(
            re.search(r'\b(?:graduation|highest\s+(?:educational\s+)?qualification)\b', ql)
            and re.search(r'\b(%|percent|percentage|cgpa|marks|aggregate)\b', ql)
            and any(w in ql for w in ('passed out year', 'passing year', 'year of passing', 'year and percentage'))
        )
        if is_grad_pct:
            return 'B.Tech - 2018 to 2022 - 8.51 CGPA', max(score, 0.98)

        # 7c. Specific passing year inquiry (Graduation -> 2022, 12th -> 2018, 10th -> 2016)
        if re.search(r'\b(?:passing\s+year|passed\s+out\s+year|year\s+of\s+passing)\b', ql):
            if re.search(r'\b(?:graduation|b\.?tech|degree)\b', ql):
                return '2022', max(score, 0.98)
            if re.search(r'\b(?:12th|diploma|hsc)\b', ql):
                return '2018', max(score, 0.98)
            if re.search(r'\b(?:10th|sslc|ssc)\b', ql):
                return '2016', max(score, 0.98)

        # 7d. Professional category & primary expertise
        if re.search(r'\b(?:current\s+)?professional\s+category\b', ql):
            return 'Experienced', max(score, 0.98)

        if re.search(r'\bprimary\s+(?:area\s+of\s+)?(?:technical\s+)?expertise\b', ql):
            if input_type in ('select', 'radio'):
                return ('Back End 100%' if input_type == 'select' else 'Back End'), max(score, 0.98)
            return 'Backend Development (Java, Spring Boot, Microservices, Cloud)', max(score, 0.98)

        if re.search(r'\b(?:additional|remaining|extra)\s+months\s+(?:of\s+experience)?\b', ql):
            return ('6 months' if input_type == 'select' else '6'), max(score, 0.98)

        # 8. Detect company / payroll company questions vs numeric / salary false positives
        is_company_q = bool(re.search(r'\b(current company|payroll company|which company|working at|current payroll|current employer)\b', ql) and
                           not re.search(r'\b(relative|family|experience|years|how many|early release|resign|notice|buy ?out|negotiable|equity|stock|shares|esop|bonus|holding|hold|noc|relieving|payslip|salary slip|letter|form 16|tax|document|can you provide|provide)\b', ql))
        if is_company_q:
            if re.search(r'^\d+$', al) or al.lower() in ('yes', 'no', '4.5', '4.5 years', '4 years'):
                return 'Everbridge', max(score, 0.98)

        # 9. Detect GitHub / portfolio link in text inputs
        is_portfolio_link = bool((re.search(r'\b(portfolio link|portfolio url|online portfolio|repo link|portfolio or best work|best work link|add your portfolio|work link)\b', ql) or
                                 (re.search(r'\b(github url|github link|github profile)\b', ql) and not re.search(r'\b(tools|platforms|technologies|proficient|e\.?g\.?)\b', ql))) and
                                 not is_tools_proficient)
        if is_portfolio_link:
            if input_type in ('radio', 'checkbox'):
                return 'Yes', max(score, 0.98)
            if al.lower() in ('yes', 'true', '4', '4.5', '4.5 years', '5') or not al.startswith('http'):
                return 'https://siddhant3646.github.io/Portfolio/', max(score, 0.98)
            return al, max(score, 0.98)

        # 10. Detect if the question is asking for numeric years of experience
        has_years_word = bool(re.search(
            r'\b(how many years|how many yrs|how much experience|experience you hold|years of experience|yrs of experience|relevant years|total years|experience in years|how long have you|number of years|no\.?\s*of\s*years|years of exp|total exp|working expr|total working|total expr|working experience)\b',
            ql
        ))
        has_exp_and_years = bool(re.search(r'\b(expr|experience)\b', ql) and re.search(r'\b(total|years|yrs)\b', ql))
        is_num_years = has_years_word or has_exp_and_years
        if is_num_years and re.search(r'^(do you|have you|are you|can you|would you)\b', ql) and not re.search(r'\b(how many|number of|how much|in years|\(in years\))\b', ql):
            is_num_years = False

        # 11. Detect if the question is a Yes/No boolean question
        is_yes_no = bool(
            re.search(r'^(do you|have you|are you|can you|is it|did you|would you|will you|willing to|comfortable with|open to|do you have|have you worked|are you familiar|do you know)\b', ql) or
            re.search(r'\b(are you on notice|are you currently on notice|currently serving (your )?notice|serving (your )?notice|are you based in|are you located in|are you in|do you stay in)\b', ql) or
            (input_type in ('radio', 'checkbox') and not is_num_years)
        )

        is_purely_numeric = bool(re.fullmatch(r'\s*([<>]?\s*\d+(?:\.\d+)?(?:\s*-\s*\d+)?|\d+\+?)\s*(?:years?|yrs?|months?|days?)?\s*', al, re.IGNORECASE))

        # Numeric value questions keep their number even on radio/checkbox
        # controls. A radio listing salary bands, notice-period days,
        # experience ranges, ratings, or disability percentages is a value
        # choice, not a boolean confirmation. Genuine boolean radios (raw
        # "Yes"/"No", or proficiency prompts such as "Strong proficiency in
        # Java?") still fall through to the Yes/No conversion below.
        is_boolean_start = bool(re.search(
            r'^(do you|have you|are you|can you|could you|would you|will you|should you|did you)\b', ql
        ))
        is_experience_value_q = bool(re.search(r'\b(experience|exp)\b', ql)) and not is_boolean_start
        is_quantity_q = bool(
            is_salary_q
            or is_num_years
            or re.search(r'\b(notice|np)\b', ql)
            or re.search(r'\b(rate|rating|scale)\b', ql)
            or is_experience_value_q
            # Day/month counts ("how many days are left", "days remaining")
            # are measured quantities too; without this a radio/checkbox
            # flips the honest '15' into 'Yes' (2026-11-03 qa_results fix).
            or re.search(r"\b(?:days?|weeks?|months?)\s+(?:are\s+|is\s+|were\s+)?(?:left|remaining|until)s?\b", ql)
            # Percentage/score questions ("percentage expertise", "CGPA",
            # "aggregate marks") are measured values, not confirmations.  The
            # raw numeric answer must survive on radio/checkbox controls.
            or re.search(r'\b(percentage|percent|cgpa|gpa|marks|aggregate|score|grade)\b', ql)
            or ('disability' in ql and re.search(r'\b(percent|percentage)\b', ql))
        )

        if is_num_years:
            if input_type in ('radio', 'checkbox') and al.lower() in ('yes', 'no'):
                return answer, score
            # A bare "1" is a legitimate numeric answer (e.g. 1 year leading a
            # team), so only treat it as boolean when the question is actually
            # a yes/no question.
            if al.lower() in ('yes', 'true') or (al == '1' and is_yes_no) or (
                not re.search(r'\d', al) and len(al) <= 20
            ):
                return '4.5 Years', max(score, 0.95)
            return answer, score

        if input_type in ('radio', 'checkbox'):
            if is_purely_numeric:
                if is_quantity_q or not is_boolean_start:
                    # Preserve the numeric quantity so salary/CTC, notice-day,
                    # experience, rating, percentage, date and expertise values
                    # keep a usable radio/checkbox value.  Only a genuine
                    # yes/no question may turn "4"/"15" into Yes.
                    return answer, max(score, 0.95)
                num_m = re.search(r'\d+(\.\d+)?', al)
                val = float(num_m.group(0)) if num_m else 0.0
                return ('Yes' if val > 0 else 'No'), max(score, 0.95)
            if al.lower().startswith(('no', 'never', 'none', 'not')):
                return answer, score
            if 'select all' in ql:
                return answer, max(score, 0.98)
            if al.lower() not in ('yes', 'no') and (al.startswith('http') or len(al) > 20):
                # Status/identity questions ("what is your visa status",
                # "nationality", "work authorization") carry a valid long-form
                # radio option as their answer; collapsing it to "Yes" would
                # tick the wrong choice.  Only genuine boolean prompts get the
                # long-answer-to-Yes conversion.
                if not re.search(
                    r'\b(visa|citizenship|nationality|status|permit|'
                    r'work authorization|work authorisation|immigration)\b',
                    ql,
                ):
                    return 'Yes', max(score, 0.95)

        if is_yes_no and not is_num_years:
            # If answer is purely numeric experience (e.g. "4.5", "4.5 Years", "<5 years", "4-5 years") or notice period days ("15")
            if is_purely_numeric:
                if is_quantity_q or not is_boolean_start:
                    # Same rule as the radio/checkbox branch above: keep the
                    # numeric value unless the prompt is a literal "Do you /
                    # Are you" boolean, which is the only case where a bare
                    # number means "Yes".
                    return answer, max(score, 0.95)
                num_m = re.search(r'\d+(\.\d+)?', al)
                val = float(num_m.group(0)) if num_m else 0.0
                return ('Yes' if val > 0 else 'No'), max(score, 0.95)
            if al == '15' and 'notice' in ql and not is_lwd:
                return 'Yes', max(score, 0.95)
            if 'bangalore' in ql or 'bengaluru' in ql:
                if 'based' in ql or 'located' in ql or 'currently in' in ql or 'stay' in ql:
                    return 'Yes', max(score, 0.95)

        if not is_yes_no and ('notice period' in ql or 'notice' in ql) and al.lower() in ('yes', 'true', '1') \
                and not is_lwd and not re.search(r'\b(negotia|buy ?out|early release|resign)\w*', ql) \
                and not any(p in ql for p in ('gdpr', 'privacy', 'legal', 'consent', 'cookie', 'terms', 'personnel notice', 'admt', 'aedt', 'opt-out', 'opt out', 'h&m', 'h&amp;m', 'nielsen')):
            return '15', max(score, 0.95)

        return answer, score

    def _pattern_context(self, pattern_id: Optional[str]) -> Tuple[str, str]:
        """Return ``(category, canonical_default)`` for a matched pattern."""
        if not pattern_id:
            return "", ""
        pattern = self.patterns["patterns"].get(pattern_id) or {}
        return str(pattern.get("category", "")), str(pattern.get("default", ""))

    def _sanitize_result(
        self,
        question: str,
        answer: Optional[str],
        score: float,
        input_type: Optional[str],
        category: str = "",
        default: str = "",
    ) -> Tuple[Optional[str], float]:
        """Make the final answer structurally safe for the target control.

        Only the stored/build-time derived value is passed here; semantic
        re-derivation would overwrite intentional choices (``"Fluent"`` on a
        "rate your English" radio).  ``default`` is the pattern's canonical
        answer, never the answer itself, so truncation detection stays honest.
        """
        if answer is None or not input_type:
            return answer, score
        safe = sanitize_answer_structural(
            answer,
            input_type,
            question=question,
            category=category,
            default=default,
        )
        if isinstance(safe, str):
            safe = self._resolve_dynamic(safe)
        return safe, score

    def _finalize_match(
        self,
        question: str,
        result: Tuple[Optional[str], float, Optional[str]],
        input_type: Optional[str],
    ) -> Tuple[Optional[str], float]:
        answer, score, pattern_id = result
        answer, score = self._resolve_question_intent(question, answer, score, input_type)
        category, default = self._pattern_context(pattern_id)
        answer, score = self._sanitize_result(
            question, answer, score, input_type, category=category, default=default
        )
        if answer is not None:
            # Serialise control-specific markers, then resolve them.  A
            # missing input_type skips the structural step, so resolution must
            # still happen here for plain (untyped) callers.
            answer = self._resolve_dynamic(answer)
        return answer, score

    def fuzzy_match(self, question: str, input_type: str = None) -> Tuple[Optional[str], float]:
        if not question or not question.strip():
            return None, 0.0

        question_lower = question.lower()
        if any(tp in question_lower for tp in (
            'thank you for your response',
            'thank you for your responses',
            'your response has been recorded',
            'responses have been recorded',
        )):
            return '', 1.0

        normalized_q = self._normalize(question)

        # Tier 1: Exact/word-boundary match (fast, reliable)
        result = self._tier1_match(normalized_q, question_lower, question, input_type)
        if result[0]:
            return self._finalize_match(question, result, input_type)

        # Tier 2: Category-scoped fuzzy match
        result = self._tier2_match(normalized_q, question_lower, question, input_type)
        if result[0]:
            return self._finalize_match(question, result, input_type)

        # Tier 3: Global fuzzy fallback
        result = self._tier3_match(normalized_q, question_lower, question, input_type)
        answer, score = self._finalize_match(question, result, input_type)
        if input_type and answer is not None and not str(answer).strip():
            # A deliberately blank control answer (e.g. a number field on an
            # open-ended question) is a non-answer; fall through to the next tier.
            return None, score
        return answer, score

    def _tier1_match(self, normalized_q: str, question_lower: str, question: str, input_type: str) -> Tuple[Optional[str], float, Optional[str]]:
        q_words = normalized_q.split()
        n = len(q_words)

        # 1. Exact match: whole normalized question against the owner index.
        exact_id = None
        exact_priority = -1
        exact_len = -1
        for pattern_id in self._norm_owner_index.get(normalized_q, ()):
            if not self._passes_negative(pattern_id, question_lower):
                continue
            priority = self._priority_cache.get(pattern_id, 5)
            if priority > exact_priority or (priority == exact_priority and len(normalized_q) > exact_len):
                exact_id = pattern_id
                exact_priority = priority
                exact_len = len(normalized_q)

        if exact_id:
            answer = self._get_answer(exact_id, input_type, question=question, sanitize=False)
            cat = self.patterns['patterns'][exact_id].get('category', '')
            is_valid, _ = AnswerValidator.validate(answer or '', cat, question)
            confidence = 0.98 if is_valid else 0.85
            return answer, confidence, exact_id

        # 2. Word-boundary substring match (only if no exact match exists).
        #    Normalized patterns never contain spaces, so every word-boundary
        #    occurrence in the question is a whole word-substring: index
        #    lookup beats scanning 200k pattern strings per question.
        best_id = None
        best_priority = -1
        best_len = -1
        seen: set = set()
        for i in range(n):
            for j in range(i + 1, n + 1):
                if j - i > self.MAX_SUBSTRING_WORDS:
                    break
                sub = ' '.join(q_words[i:j])
                if len(sub) < 2 or sub in seen:
                    continue
                if len(sub) <= 3 and not re.search(rf"\b{re.escape(sub)}\b", normalized_q):
                    continue
                seen.add(sub)
                for pattern_id in self._norm_owner_index.get(sub, ()):
                    if pattern_id in self._exact_match_ids:
                        # PII/sensitive answers must never be chosen by
                        # substring/fuzzy matching; only an exact match is safe.
                        continue
                    if not self._passes_negative(pattern_id, question_lower):
                        continue
                    priority = self._priority_cache.get(pattern_id, 5)
                    if priority > best_priority or (priority == best_priority and len(sub) > best_len):
                        best_id = pattern_id
                        best_priority = priority
                        best_len = len(sub)

        if best_id:
            answer = self._get_answer(best_id, input_type, question=question, sanitize=False)
            cat = self.patterns['patterns'][best_id].get('category', '')
            is_valid, _ = AnswerValidator.validate(answer or '', cat, question)
            confidence = 0.98 if is_valid else 0.85
            return answer, confidence, best_id

        return None, 0.0, None

    def _tier2_match(self, normalized_q: str, question_lower: str, question: str, input_type: str) -> Tuple[Optional[str], float, Optional[str]]:
        detected_cats = self._detect_categories(question)
        if not detected_cats:
            return None, 0.0, None

        best_id = None
        best_score = 0.0
        best_priority = -1
        q_words = set(normalized_q.split())

        for cat, cat_score in detected_cats:
            pattern_ids = self._category_index.get(cat, [])
            for pid in pattern_ids:
                if pid in self._exact_match_ids:
                    continue
                if not self._passes_negative(pid, question_lower):
                    continue
                pdata = self.patterns['patterns'].get(pid, {})
                for norm_p in self._norm_pattern_cache.get(pid, []):
                    p_words = set(norm_p.split())
                    if not (q_words & p_words) and norm_p not in normalized_q and normalized_q not in norm_p:
                        continue
                    sim = self._similarity(normalized_q, norm_p)
                    if len(norm_p) >= 4 and (f" {norm_p} " in f" {normalized_q} " or re.search(rf"\b{re.escape(norm_p)}\b", normalized_q)):
                        coverage = len(norm_p) / max(len(normalized_q), 1)
                        if coverage >= 0.5 or len(norm_p.split()) >= 3:
                            sim = max(sim, 0.85)
                        elif coverage >= 0.25:
                            sim = max(sim, 0.70)
                    if sim >= self.threshold:
                        priority = pdata.get('priority', 5)
                        if sim > best_score or (sim == best_score and priority > best_priority):
                            best_score = sim
                            best_id = pid
                            best_priority = priority

        if best_id:
            answer = self._get_answer(best_id, input_type, question=question, sanitize=False)
            return answer, best_score, best_id

        return None, 0.0, None

    def _tier3_match(self, normalized_q: str, question_lower: str, question: str, input_type: str) -> Tuple[Optional[str], float, Optional[str]]:
        best_id = None
        best_score = 0.0
        best_priority = -1
        q_words = set(normalized_q.split())

        for pattern_id, norm_patterns in self._norm_pattern_cache.items():
            if pattern_id in self._exact_match_ids:
                continue
            if not self._passes_negative(pattern_id, question_lower):
                continue
            pattern_data = self.patterns['patterns'].get(pattern_id, {})
            for norm_p in norm_patterns:
                p_words = set(norm_p.split())
                if not (q_words & p_words) and norm_p not in normalized_q and normalized_q not in norm_p:
                    continue
                sim = self._similarity(normalized_q, norm_p)
                if len(norm_p) >= 4 and (f" {norm_p} " in f" {normalized_q} " or re.search(rf"\b{re.escape(norm_p)}\b", normalized_q)):
                    coverage = len(norm_p) / max(len(normalized_q), 1)
                    if coverage >= 0.5 or len(norm_p.split()) >= 3:
                        sim = max(sim, 0.85)
                    elif coverage >= 0.25:
                        sim = max(sim, 0.70)
                if sim >= self.threshold:
                    priority = pattern_data.get('priority', 5)
                    if sim > best_score or (sim == best_score and priority > best_priority):
                        best_score = sim
                        best_id = pattern_id
                        best_priority = priority

        if best_id:
            answer = self._get_answer(best_id, input_type, question=question, sanitize=False)
            return answer, best_score, best_id

        return None, 0.0, None

    @staticmethod
    def _resolve_dynamic(answer: Optional[str]) -> Optional[str]:
        """Resolve dynamic date markers like __DYNAMIC_LWD__ or __DYNAMIC_START_DATE__."""
        if not answer or not isinstance(answer, str):
            return answer
        now = datetime.now()
        lwd_date = now + timedelta(days=15)
        if '__DYNAMIC_LWD_DDMMYYYY__' in answer:
            answer = answer.replace('__DYNAMIC_LWD_DDMMYYYY__', lwd_date.strftime('%d%m%Y'))
        if '__DYNAMIC_TODAY_DDMMYYYY__' in answer:
            answer = answer.replace('__DYNAMIC_TODAY_DDMMYYYY__', now.strftime('%d%m%Y'))
        if '__DYNAMIC_LWD_ISO__' in answer:
            answer = answer.replace('__DYNAMIC_LWD_ISO__', lwd_date.strftime('%Y-%m-%d'))
        if '__DYNAMIC_LWD__' in answer:
            answer = answer.replace('__DYNAMIC_LWD__', lwd_date.strftime('%d %b %Y'))
        if '__DYNAMIC_LWD_SHORT__' in answer:
            lwd_date = now + timedelta(days=15)
            answer = answer.replace('__DYNAMIC_LWD_SHORT__', lwd_date.strftime('%d-%b-%y'))
        if '__DYNAMIC_START_DATE__' in answer:
            start_date = now + timedelta(days=15)
            answer = answer.replace('__DYNAMIC_START_DATE__', start_date.strftime('%d/%m/%Y'))
        if '__DYNAMIC_START_DATE_US__' in answer:
            start_date = now + timedelta(days=15)
            answer = answer.replace('__DYNAMIC_START_DATE_US__', start_date.strftime('%m/%d/%Y'))
        if '__DYNAMIC_TODAY_US__' in answer:
            answer = answer.replace('__DYNAMIC_TODAY_US__', now.strftime('%m/%d/%Y'))
        if '__DYNAMIC_TODAY__' in answer:
            answer = answer.replace('__DYNAMIC_TODAY__', now.strftime('%d/%m/%Y'))
        if '__DYNAMIC_TODAY_ISO__' in answer:
            answer = answer.replace('__DYNAMIC_TODAY_ISO__', now.strftime('%Y-%m-%d'))
        if '__DYNAMIC_TODAY_TEXT__' in answer:
            answer = answer.replace('__DYNAMIC_TODAY_TEXT__', now.strftime('%d %b %Y'))
        return answer

    def _get_answer(
        self,
        pattern_id: str,
        input_type: str = None,
        question: str = "",
        sanitize: bool = True,
    ) -> Optional[str]:
        """Return the answer for a pattern, optionally typed for a control.

        When ``input_type`` is supplied the answer is taken from
        ``input_type_defaults`` (or ``numeric_default`` for numbers) and, by
        default, passed through :func:`sanitize_answer_structural` so callers
        that bypass ``fuzzy_match`` still receive a usable value.  Structural
        sanitisation is idempotent with ``_sanitize_result``; internal tiers
        pass ``sanitize=False`` because they sanitise exactly once after
        intent resolution.
        """
        pattern = self.patterns['patterns'].get(pattern_id)
        if not pattern:
            return None
        category = pattern.get('category', '')

        if input_type:
            input_type = input_type.lower().strip()
            itd = pattern.get('input_type_defaults', {})
            if itd and input_type in itd:
                answer = itd[input_type]
            elif input_type == 'number':
                answer = pattern.get('numeric_default') or pattern.get('default')
            else:
                answer = pattern.get('default')
        else:
            answer = pattern.get('default')

        if input_type and sanitize and answer is not None:
            answer = sanitize_answer_structural(
                answer,
                input_type,
                question=question,
                category=category,
                default=str(pattern.get('default', '') or answer),
            )

        # Internal tiers pass ``sanitize=False`` and let ``_finalize_match``
        # serialise markers for the control type before resolving them; only
        # external callers get a fully-resolved value here.
        if sanitize:
            return self._resolve_dynamic(answer)
        return answer

    def match_with_details(self, question: str) -> Dict[str, Any]:
        answer, confidence = self.fuzzy_match(question)
        return {
            'question': question,
            'answer': answer,
            'confidence': confidence,
            'matched': answer is not None
        }

    def get_all_matches(
        self,
        question: str,
        min_confidence: float = 0.5,
        input_type: str = None,
    ) -> List[Tuple[str, str, float]]:
        """Return every pattern above ``min_confidence`` for ``question``.

        Patterns that require an exact question match (PII/sensitive data) are
        excluded here because this is an exploratory/fuzzy listing API; only
        ``fuzzy_match`` may return those values after an exact hit.  Patterns
        whose ``negative_patterns`` appear in the question are excluded as
        well.  When ``input_type`` is supplied, each answer is resolved and
        sanitized for that control type.
        """
        matches = []
        normalized_q = self._normalize(question)
        question_lower = question.lower()
        for pattern_id, norm_strings in self._norm_pattern_cache.items():
            if pattern_id in self._exact_match_ids:
                continue
            if not self._passes_negative(pattern_id, question_lower):
                continue
            pattern = self.patterns['patterns'].get(pattern_id)
            if not pattern:
                continue
            best_sim = 0.0
            for normalized_p in norm_strings:
                sim = self._similarity(normalized_q, normalized_p)
                best_sim = max(best_sim, sim)
            if best_sim >= min_confidence:
                if input_type:
                    answer = self._get_answer(
                        pattern_id, input_type, question=question, sanitize=False
                    )
                    answer, _ = self._resolve_question_intent(
                        question, answer, best_sim, input_type
                    )
                    answer, _ = self._sanitize_result(
                        question,
                        answer,
                        best_sim,
                        input_type,
                        category=str(pattern.get("category", "")),
                        default=str(pattern.get("default", "")),
                    )
                    if answer is not None:
                        answer = self._resolve_dynamic(answer)
                else:
                    answer = pattern.get('default', '')
                matches.append((pattern_id, answer, best_sim))
        matches.sort(key=lambda x: x[2], reverse=True)
        return matches

    def update_patterns(self, patterns: Dict[str, Any]):
        self.patterns = patterns
        self._reset_caches()
        self._build_index()

    def detect_duplicate_patterns(self, new_pattern_id: str, similarity_threshold: float = 0.85) -> List[Tuple[str, float]]:
        """
        Check if a newly added pattern is too similar to existing patterns.

        Returns list of (existing_pattern_id, similarity_score) tuples above threshold.
        """
        new_patterns = self._pattern_cache.get(new_pattern_id, [])
        if not new_patterns:
            return []
        duplicates = []
        norm_new = [self._normalize(p) for p in new_patterns]
        for pid, pat_strings in self._pattern_cache.items():
            if pid == new_pattern_id:
                continue
            for np in norm_new:
                for ps in pat_strings:
                    sim = self._similarity(np, self._normalize(ps))
                    if sim >= similarity_threshold:
                        duplicates.append((pid, sim))
                        break
                else:
                    continue
                break
        duplicates.sort(key=lambda x: x[1], reverse=True)
        return duplicates


def create_matcher(json_path: Optional[str] = None, threshold: float = PatternMatcher.DEFAULT_THRESHOLD) -> PatternMatcher:
    loader = PatternLoader(json_path)
    patterns = loader.load()
    return PatternMatcher(patterns, threshold)