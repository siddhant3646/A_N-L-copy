"""
Question Classifier Module - Smart categorization and platform-specific answer generation.

This module provides:
1. Question categorization using keyword and regex patterns
2. Platform-specific defaults (Naukri vs LinkedIn experience values)
3. Smart fallback answers for unknown questions
4. Input type detection (text, radio, checkbox, select)
"""

import re
from typing import Optional, Dict, List, Tuple, Any
from dataclasses import dataclass
from enum import Enum


class QuestionCategory(Enum):
    """Categories of job application questions."""
    SALARY = "salary"
    EXPERIENCE = "experience"
    NOTICE_PERIOD = "notice_period"
    LOCATION = "location"
    SKILLS = "skills"
    YES_NO = "yes_no"
    PERSONAL_INFO = "personal_info"
    EDUCATION = "education"
    AVAILABILITY = "availability"
    PREFERENCE = "preference"
    UNKNOWN = "unknown"


class InputType(Enum):
    """Types of form inputs."""
    TEXT = "text"
    NUMBER = "number"
    RADIO = "radio"
    CHECKBOX = "checkbox"
    SELECT = "select"
    TEXTAREA = "textarea"
    DATE = "date"
    EMAIL = "email"
    TEL = "tel"


@dataclass
class PlatformConfig:
    """Platform-specific configuration."""
    name: str
    experience_years: str
    experience_months: str
    numeric_only_experience: bool


# Platform-specific defaults
PLATFORM_CONFIGS = {
    "naukri": PlatformConfig(
        name="naukri",
        experience_years="4.5 Years",
        experience_months="54",
        numeric_only_experience=False
    ),
    "linkedin": PlatformConfig(
        name="linkedin",
        experience_years="4",
        experience_months="54",
        numeric_only_experience=True
    ),
    "instahyre": PlatformConfig(
        name="instahyre",
        experience_years="4.5 Years",
        experience_months="54",
        numeric_only_experience=False
    ),
    "default": PlatformConfig(
        name="default",
        experience_years="4.5 Years",
        experience_months="54",
        numeric_only_experience=False
    )
}


# Category detection patterns
CATEGORY_PATTERNS = {
    QuestionCategory.SALARY: {
        "keywords": [
            "ctc", "salary", "compensation", "package", "lpa", "pay",
            "income", "remuneration", "stipend", "wage", "cctc", "ectc"
        ],
        "regex_patterns": [
            r"current\s+ctc",
            r"expected\s+salary",
            r"compensation\s+expect",
            r"ctc\s+in\s+lakhs",
            r"salary\s+expectation",
            r"pay\s+range",
            r"what\s+is\s+your\s+ctc",
            r"mention\s+your\s+ctc"
        ],
        "input_type_hints": ["number", "text"],
        "requires_numeric": True
    },
    QuestionCategory.EXPERIENCE: {
        "keywords": [
            "experience", "years", "exp", "expr", "tenure", "yrs",
            "work experience", "professional experience", "total exp",
            "working expr", "total working expr", "working experience",
            "total working experience", "how long", "duration", "period"
        ],
        "regex_patterns": [
            r"\d+\+?\s*years?\s*of\s*experience",
            r"total\s*(?:working\s*)?(?:exp|expr|experience)",
            r"working\s*(?:expr|experience)",
            r"overall\s*experience",
            r"years?\s*of\s*work",
            r"experience\s*in\s*years",
            r"how\s+many\s+years",
            r"work\s+experience"
        ],
        "input_type_hints": ["number", "text"],
        "requires_numeric": True
    },
    QuestionCategory.NOTICE_PERIOD: {
        "keywords": [
            "notice", "serving", "lwd", "last working", "join",
            "joining", "np", "notice period"
        ],
        "regex_patterns": [
            r"notice\s*period",
            r"last\s*working\s*day",
            r"lwd",
            r"serving\s*notice",
            r"when\s*can\s*you\s*join",
            r"joining\s*date"
        ],
        "input_type_hints": ["number", "text", "radio", "select"],
        "requires_numeric": False
    },
    QuestionCategory.LOCATION: {
        "keywords": [
            "location", "city", "relocate", "based", "stay", "place",
            "where", "address", "reside", "live", "currently in",
            "currently located", "where are you", "locality", "zone", "residential"
        ],
        "regex_patterns": [
            r"current\s*location",
            r"where\s*are\s*you\s*based",
            r"based\s*in",
            r"located\s*in",
            r"preferred\s*location",
            r"willing\s*to\s*relocate",
            r"current\s*city",
            r"locality",
            r"current\s*locality"
        ],
        "input_type_hints": ["text", "select"],
        "requires_numeric": False
    },
    QuestionCategory.SKILLS: {
        "keywords": [
            "skills", "proficiency", "expertise", "knowledge", "tech stack",
            "technologies", "tools", "programming", "languages", "frameworks",
            "libraries", "competencies"
        ],
        "regex_patterns": [
            r"tech\s*stack",
            r"programming\s*languages",
            r"skills\s*do\s*you",
            r"proficiency\s*in",
            r"expertise\s*in",
            r"rate\s*yourself",
            r"rate\s*your\s*proficiency",
            r"how\s*good\s*are\s*you"
        ],
        "input_type_hints": ["text", "select", "radio"],
        "requires_numeric": False
    },
    QuestionCategory.YES_NO: {
        "keywords": [
            "willing", "comfortable", "available", "ready", "interested",
            "agree", "accept", "confirm", "authorized", "eligible",
            "open to", "fine with", "okay with", "do you have",
            "have all", "educational and professional", "lawfully authorized",
            "consent", "collect", "process", "data", "1825 days", "730 days", "highradius",
            "ai apis", "openai", "anthropic", "ci/cd", "cicd", "cloud servers",
            "database architecture", "leading architecture", "conflict of interest",
            "cooling period", "non-compete", "sponsorship"
        ],
        "regex_patterns": [
            r"willing\s*to\s*relocate",
            r"available\s*for",
            r"comfortable\s*with",
            r"ready\s*to",
            r"interested\s*in",
            r"do\s*you\s*have",
            r"have\s*you\s*ever",
            r"have\s*you\s*worked",
            r"worked\s+(?:with|for|at|in)",
            r"employed\s+(?:by|at|with)",
            r"are\s*you",
            r"have\s*your\s*all\seducational",
            r"educational\s*and\s*professional",
            r"integrated\s*any\s*ai",
            r"deployed\s*applications\s*to\s*cloud",
            r"designed\s*database\s*architecture",
            r"worked\s*with\s*ci/cd"
        ],
        "input_type_hints": ["radio", "checkbox", "select"],
        "requires_numeric": False
    },
    QuestionCategory.PERSONAL_INFO: {
        "keywords": [
            "phone", "mobile", "email", "dob", r"date\s*of\s*birth",
            "pan", "aadhar", "name", "gender", "marital", "nationality"
        ],
        "regex_patterns": [
            r"phone\s*number",
            r"mobile\s*number",
            r"email\s*address",
            r"date\s*of\s*birth",
            r"pan\s*card",
            r"aadhar",
            r"full\s*name",
            r"first\s*name",
            r"last\s*name"
        ],
        "input_type_hints": ["text", "tel", "email", "date"],
        "requires_numeric": False,
        "requires_exact_match": True
    },
    QuestionCategory.EDUCATION: {
        "keywords": [
            "education", "degree", "university", "college", "graduation",
            "cgpa", "percentage", "marks", "qualification", "academic"
        ],
        "regex_patterns": [
            r"highest\s*education",
            r"educational\s*qualification",
            r"graduation\s*year",
            r"cgpa",
            r"percentage",
            r"university",
            r"college\s*name"
        ],
        "input_type_hints": ["text", "select", "number"],
        "requires_numeric": False
    },
    QuestionCategory.AVAILABILITY: {
        "keywords": [
            "interview", "assessment", "schedule", "time", "slot",
            "date", "when", r"available\s*on", "available", "availability",
            "virtual", "f2f", "face to face", "telephonic", "video interview"
        ],
        "regex_patterns": [
            r"available\s*for\s*interview",
            r"interview\s*slot",
            r"assessment\s*date",
            r"when\s*can\s*we",
            r"preferred\s*time",
            r"time\s*slot",
            r"when\s*are\s*you\s*available",
            r"virtual\s*interview",
            r"f2f\s*interview",
            r"face\s*to\s*face\s*interview"
        ],
        "input_type_hints": ["text", "select", "radio"],
        "requires_numeric": False
    },
    QuestionCategory.PREFERENCE: {
        "keywords": [
            "prefer", "choice", "option", "select", "which",
            "role", "position", "domain", "department"
        ],
        "regex_patterns": [
            r"preferred\s*position",
            r"which\s*role",
            r"frontend\s*or\s*backend",
            r"preferred\s*domain"
        ],
        "input_type_hints": ["select", "radio"],
        "requires_numeric": False
    }
}


# Default answers by category
CATEGORY_DEFAULTS = {
    QuestionCategory.SALARY: {
        "current": "23 LPA",
        "expected": "30 LPA",
        "numeric": "30"  # For fields requiring just numbers
    },
    QuestionCategory.EXPERIENCE: {
        "years": "4.5 Years",  # Will be overridden by platform config
        "months": "54",
        "numeric": "4.5"  # Will be overridden by platform config
    },
    QuestionCategory.NOTICE_PERIOD: {
        "period": "15 days",
        "days": "15",
        "serving": "Yes",
        "lwd": None  # Calculated dynamically
    },
    QuestionCategory.LOCATION: {
        "current": "Bangalore",
        "preferred": "Bangalore, Delhi NCR, Hyderabad, Mumbai, Pune, Noida",
        "relocate": "Yes"
    },
    QuestionCategory.SKILLS: {
        "tech_stack": "Java, Spring Boot, React, Node.js, Python, AWS, Docker, Kubernetes, PostgreSQL, MongoDB, Kafka, Redis",
        "languages": "Java, Python, JavaScript",
        "proficiency": "9",
        "dsa": "9"
    },
    QuestionCategory.YES_NO: "Yes",
    QuestionCategory.PERSONAL_INFO: {
        "phone": "7905828880",
        "email": "siddhant3646@gmail.com",
        "dob": "17/12/2000",
        "pan": "MTKPS1941P",
        "name": "Siddhant Singh"
    },
    QuestionCategory.EDUCATION: {
        "degree": "B.Tech Computer Science",
        "university": "VIT Bhopal University",
        "year": "2022",
        "cgpa": "8.51"
    },
    QuestionCategory.AVAILABILITY: {
        "interview": "Yes, available for interview",
        "assessment": "Any weekday works - flexible",
        "time": "Flexible with timing"
    },
    QuestionCategory.PREFERENCE: {
        "role": "Backend",
        "domain": "Backend Development",
        "work_mode": "Hybrid"
    }
}


class QuestionClassifier:
    """Classifies questions and provides smart default answers."""
    
    def __init__(self, platform: str = "default"):
        """
        Initialize classifier with platform-specific settings.
        
        Args:
            platform: One of 'naukri', 'linkedin', 'instahyre', or 'default'
        """
        self.platform = platform.lower()
        self.config = PLATFORM_CONFIGS.get(self.platform, PLATFORM_CONFIGS["default"])
    
    def classify(self, question: str) -> Tuple[QuestionCategory, float]:
        """
        Classify a question into a category.
        
        Args:
            question: The question text to classify
            
        Returns:
            Tuple of (category, confidence_score)
        """
        if not question:
            return QuestionCategory.UNKNOWN, 0.0
            
        question_lower = question.lower().strip()
        scores = {}
        
        for category, patterns in CATEGORY_PATTERNS.items():
            score = 0.0
            
            # Check keywords
            keywords = patterns.get("keywords", [])
            for keyword in keywords:
                if keyword.lower() in question_lower:
                    score += 0.3  # Keyword match weight
            
            # Check regex patterns
            regex_patterns = patterns.get("regex_patterns", [])
            for pattern in regex_patterns:
                if re.search(pattern, question_lower, re.IGNORECASE):
                    score += 0.5  # Regex match weight
            
            # Bonus for exact phrase matches
            for keyword in keywords:
                if keyword.lower() == question_lower:
                    score += 0.2
            
            scores[category] = min(score, 1.0)  # Cap at 1.0
        
        # Get best matching category
        if scores:
            best_category = max(scores, key=scores.get)
            best_score = scores[best_category]
            
            if best_score >= 0.3:  # Minimum threshold
                return best_category, best_score
        
        return QuestionCategory.UNKNOWN, 0.0
    
    def get_answer(
        self, 
        question: str, 
        category: Optional[QuestionCategory] = None,
        input_type: Optional[InputType] = None
    ) -> Tuple[str, float]:
        """
        Get a smart default answer for a question.
        
        Args:
            question: The question text
            category: Optional pre-determined category
            input_type: Type of input field (affects answer format)
            
        Returns:
            Tuple of (answer, confidence)
        """
        if category is None:
            category, cat_confidence = self.classify(question)
        else:
            cat_confidence = 0.9
        
        if category == QuestionCategory.UNKNOWN:
            return "", 0.0
        
        question_lower = question.lower()
        defaults = CATEGORY_DEFAULTS.get(category, "")
        
        # Handle EXPERIENCE with platform-specific values
        if category == QuestionCategory.EXPERIENCE:
            return self._get_experience_answer(question_lower, input_type), cat_confidence
        
        # Handle SALARY
        if category == QuestionCategory.SALARY:
            return self._get_salary_answer(question_lower, input_type), cat_confidence
        
        # Handle NOTICE PERIOD
        if category == QuestionCategory.NOTICE_PERIOD:
            return self._get_notice_answer(question_lower, input_type), cat_confidence
        
        # Handle LOCATION
        if category == QuestionCategory.LOCATION:
            return self._get_location_answer(question_lower), cat_confidence
        
        # Handle SKILLS
        if category == QuestionCategory.SKILLS:
            return self._get_skills_answer(question_lower, input_type), cat_confidence
        
        # Handle YES_NO
        if category == QuestionCategory.YES_NO:
            return self._get_yes_no_answer(question_lower), cat_confidence
        
        # Handle PERSONAL_INFO
        if category == QuestionCategory.PERSONAL_INFO:
            return self._get_personal_info_answer(question_lower), cat_confidence
        
        # Handle PREFERENCE
        if category == QuestionCategory.PREFERENCE:
            return self._get_preference_answer(question_lower), cat_confidence
        
        # Default for other categories
        if isinstance(defaults, dict):
            return list(defaults.values())[0], cat_confidence
        return defaults, cat_confidence
    
    def _get_experience_answer(self, question: str, input_type: Optional[InputType]) -> str:
        """Get platform-appropriate experience answer."""
        question_lower = question.lower()
        
        # Detect tech stack experience questions (e.g., "experience with Java", "years into React")
        tech_keywords = [
            'java', 'python', 'javascript', 'react', 'angular', 'vue', 'node', 'nodejs',
            'spring', 'springboot', 'spring boot', 'hibernate', 'docker', 'kubernetes',
            'aws', 'azure', 'gcp', 'sql', 'postgresql', 'mysql', 'mongodb', 'redis',
            'kafka', 'git', 'jenkins', 'terraform', 'microservices', 'rest api', 'graphql',
            'html', 'css', 'typescript', 'angularjs', 'vuejs', 'reactjs', 'github',
            'js', 'ts', 'html5', 'css3', 'postgres', 'mongo', 'web services',
            'soap', 'xml', 'json', 'websockets', 'rabbitmq', 'elasticsearch', 'gitlab',
            'github actions', 'prometheus', 'grafana', 'ansible', 'full stack'
        ]
        
        # Check if question is asking about specific tech stack experience
        has_tech_keyword = any(tech in question_lower for tech in tech_keywords)
        is_tech_exp_question = has_tech_keyword and any(kw in question_lower for kw in [
            'experience', 'years', 'worked with', 'exp in'
        ])
        
        if is_tech_exp_question:
            # Tech stack experience: Platform-specific answers
            if self.platform == 'linkedin':
                return '4'  # LinkedIn: numeric only, no "Years"
            else:
                return '4.5 Years'  # Naukri/Instahyre: with "Years" suffix
        
        # Original logic for generic experience questions
        is_numeric_only = (
            input_type == InputType.NUMBER or
            "number" in question_lower or
            "whole number" in question_lower or
            "enter a number" in question_lower or
            "how many" in question_lower or
            "decimal" in question_lower or
            "larger than 0" in question_lower or
            self.config.numeric_only_experience
        )
        
        # Extract numeric value from experience string (e.g., "4 Years" -> "4")
        base_answer = self.config.experience_years
        numeric_value = base_answer.split()[0] if " " in base_answer else base_answer
        
        if "month" in question_lower:
            return self.config.experience_months
        elif is_numeric_only:
            # Return just the number for numeric fields
            return numeric_value
        else:
            return base_answer
    
    def _get_salary_answer(self, question: str, input_type: Optional[InputType]) -> str:
        """Get appropriate salary answer."""
        is_numeric = (
            input_type == InputType.NUMBER or
            "in lakhs" in question or
            "lpa" in question or
            "number" in question
        )
        
        # For LinkedIn, return plain numbers (23 or 30) without LPA suffix
        if self.platform == "linkedin":
            if "current" in question or "cctc" in question:
                return "2300000"
            elif "expected" in question or "ectc" in question:
                return "3000000"
            else:
                return "3000000"
        else:
            if "current" in question or "cctc" in question:
                return "23" if is_numeric else "23 LPA"
            elif "expected" in question or "ectc" in question:
                return "30" if is_numeric else "30 LPA"
            else:
                return "30" if is_numeric else "30 LPA"
    
    def _get_notice_answer(self, question: str, input_type: Optional[InputType]) -> str:
        """Get notice period answer."""
        if "lwd" in question or "last working" in question:
            if self.platform == "linkedin":
                return "15"
            from datetime import datetime, timedelta
            lwd = datetime.now() + timedelta(days=15)
            return lwd.strftime('%d %B %Y')
        elif "serving" in question:
            return "Yes"
        elif "days" in question or input_type == InputType.NUMBER or self.platform == "linkedin":
            return "15"
        else:
            return "15 days"
    
    def _get_location_answer(self, question: str) -> str:
        """Get location answer."""
        question_lower = (question or '').lower()
        if "preferred" in question_lower:
            return CATEGORY_DEFAULTS[QuestionCategory.LOCATION]["preferred"]
        if "relocat" in question_lower or "willing" in question_lower:
            return "Yes"
        # City-presence confirmations ("Are you currently living in
        # Hyderabad?", "Is your current location Chennai?") answer Yes for any
        # city — the candidate is 100% open to relocation (Nov 28 policy).
        city_words = ("bangalore", "bengaluru", "mumbai", "pune", "hyderabad",
                      "chennai", "delhi", "ncr", "noida", "gurgaon", "gurugram",
                      "kolkata", "ahmedabad")
        is_city_confirm = any(w in question_lower for w in (
            "are you", "is your", "is the", "your current location is",
            "current location is", "do you",
        )) and any(c in question_lower for c in city_words)
        is_where_question = any(w in question_lower for w in (
            "what city", "which city", "where do you", "where are you",
            "current city", "current location", "city you",
        )) and not is_city_confirm
        if is_where_question:
            return CATEGORY_DEFAULTS[QuestionCategory.LOCATION]["current"]
        if is_city_confirm:
            return "Yes"
        return CATEGORY_DEFAULTS[QuestionCategory.LOCATION]["current"]
    
    def _get_skills_answer(self, question: str, input_type: Optional[InputType] = None) -> str:
        """Get skills/proficiency answer."""
        question_lower = question.lower()
        
        # Detect if this is a rating/confidence scale question
        is_rating_question = (
            "proficiency" in question_lower or
            "rate yourself" in question_lower or
            "scale" in question_lower or
            "rate your" in question_lower or
            "confidence" in question_lower or
            "how would you rate" in question_lower or
            "on a scale" in question_lower or
            "1-10" in question_lower or
            "1 to 10" in question_lower
        )
        
        # Detect if field expects numeric input
        is_numeric_only = (
            input_type == InputType.NUMBER or
            "number" in question_lower or
            "decimal" in question_lower or
            "enter a" in question_lower
        )
        
        if is_rating_question:
            # Return numeric rating (9/10 or just 9)
            return "9" if is_numeric_only else "9 out of 10"
        elif "tech stack" in question_lower or "technologies" in question_lower:
            return CATEGORY_DEFAULTS[QuestionCategory.SKILLS]["tech_stack"]
        elif "language" in question_lower:
            return CATEGORY_DEFAULTS[QuestionCategory.SKILLS]["languages"]
        elif "dsa" in question_lower or "data structure" in question_lower or "algorithm" in question_lower:
            return CATEGORY_DEFAULTS[QuestionCategory.SKILLS]["dsa"]
        else:
            return CATEGORY_DEFAULTS[QuestionCategory.SKILLS]["tech_stack"]
    
    def _get_yes_no_answer(self, question: str) -> str:
        """Get yes/no answer with context awareness."""
        import re
        question_lower = question.lower()
        
        # 1. First check if it is an ex-employee / worked with current/past employer (Everbridge / Fiserv)
        if any(kw in question_lower for kw in ['everbridge', 'fiserv']):
            if any(kw in question_lower for kw in ['worked', 'employed', 'employee', 'associated', 'intern']):
                return "Yes"
        
        # 2. Technical keywords with word boundary matching for short tokens
        tech_keywords = {
            'aws', 'python', 'java', 'react', 'angular', 'vue', 'node', 'nodejs', 'typescript', 'javascript', 
            'docker', 'kubernetes', 'gcp', 'azure', 'git', 'jenkins', 'sql', 'nosql', 'kafka', 
            'redis', 'spark', 'hadoop', 'c#', 'c++', 'go', 'golang', 'rust', 'ruby', 'php', 'html', 'css', 
            'devops', 'agile', 'scrum', 'jira', 'sap', 'salesforce', 'lambda', 'ecs', 's3', 'sqs',
            'celery', 'asyncio', 'async', 'asynchronous', 'background', 'rabbitmq', 'logging',
            'claude', 'chatgpt', 'copilot', 'cursor', 'gemini', 'openai', 'anthropic', 'langchain',
            'llamaindex', 'ollama', 'huggingface', 'pytorch', 'tensorflow', 'springboot', 'spring',
            'hibernate', 'fastapi', 'django', 'flask', 'express', 'nextjs', 'vuejs', 'graphql',
            'rest', 'microservices', 'postgresql', 'mysql', 'mongodb', 'elasticsearch', 'api', 'apis',
            'frontend', 'backend', 'fullstack', 'full-stack', 'ci/cd', 'cicd', 'cloud',
            'llm', 'llms', 'rag', 'large language', 'genai', 'gen ai', 'mcp', 'splunk', 'datadog',
            'new relic', 'observability', 'opentelemetry', 'prometheus', 'grafana', 'opensearch',
            'kibana', 'databricks', 'snowflake', 'etl', 'airflow', 'terraform', 'ansible', 'grpc',
            'trpc', 'oauth', 'saml', 'sso', 'rbac', 'keycloak', 'agentic', 'pipeline', 'pipelines'
        }
        has_tech = False
        for tk in tech_keywords:
            if len(tk) <= 3 or '#' in tk or '+' in tk:
                if re.search(r'\b' + re.escape(tk) + r'\b', question_lower):
                    has_tech = True
                    break
            else:
                if tk in question_lower:
                    has_tech = True
                    break
        
        # If asking about tech stack/tools experience in yes/no format -> Yes!
        if has_tech and any(kw in question_lower for kw in ['have you worked', 'have you ever worked', 'worked with', 'worked on', 'hands-on', 'hands on', 'experience in', 'experience with', 'familiar with', 'knowledge of']):
            return "Yes"

        # Questions that should be "No" - compliance, cooling period, backlogs, gaps, non-compete
        negative_indicators = [
            # Visa/Sponsorship
            "sponsorship", "referral", "referred", "registered", 
            "medical condition", "disability", "criminal", "felony",
            # Cooling period and past applications
            "applied to any roles", "applied in the past", "interviewed in the last", "cooling period", "applied in past", "interviewed in past",
            # Non-compete and restrictions
            "non-compete", "non compete", "noncompete", "non-solicitation", "post-employment restriction",
            # Disciplinary / Termination
            "terminated", "asked to resign", "discharged", "disciplinary",
            # Academics backlogs and gaps
            "backlog", "backlogs", "arrears", "educational gap", "education gap", "career gap",
            "career break", "break in career", "gap in employment", "employment gap", "period of unemployment",
            # Competing holding offers
            "offer in hand", "holding offer", "competing offer",
            # Employment history with specific companies (Workday compliance)
            "worked with visa", "worked for visa", "employed by visa",
            "worked with navan", "worked for navan", "employed by navan",
            "worked with reed", "worked for reed", "employed by reed",
            "worked with nielsen", "worked for nielsen", "employed by nielsen",
            "worked at visa", "worked at navan", "worked at reed", "worked at nielsen",
            "currently employed by", "currently an employee of", 
            "ever been employed", "employed by any of the",
            # Conflict of interest
            "conflict of interest", "close relative", "family member",
            "relative working", "family in company", "relatives in",
            # Affiliation
            "affiliated", "associated with", "connected to",
            # Third party / Contractor
            "third party", "temporary employee", "contractor for",
            # Competitor questions
            "competitor", "competing firm",
        ]
        
        if not has_tech:
            negative_indicators.extend([
                "have you worked", "have you ever worked", "previously employed"
            ])

        # Check negative indicators first
        for indicator in negative_indicators:
            if indicator in question_lower:
                return "No"
        
        # Check for employment history compliance questions using regex
        if not has_tech:
            company_compliance_patterns = [
                r"worked\s+(?:with|for|at|in)\s+\w+",
                r"employed\s+(?:by|at|with)\s+\w+",
                r"have\s+you\s+ever\s+worked",
                r"have\s+you\s+worked",
                r"previously\s+employed",
                r"currently\s+employed\s+(?:by|at)",
                r"(?:relative|family)\s+(?:working|employed)",
                r"(?:conflict|competing)"
            ]
            for pattern in company_compliance_patterns:
                if re.search(pattern, question_lower):
                    return "No"
        
        return "Yes"
    
    def _get_personal_info_answer(self, question: str) -> str:
        """Get personal information answer."""
        if "phone" in question or "mobile" in question:
            return CATEGORY_DEFAULTS[QuestionCategory.PERSONAL_INFO]["phone"]
        elif "email" in question:
            return CATEGORY_DEFAULTS[QuestionCategory.PERSONAL_INFO]["email"]
        elif "dob" in question or "date of birth" in question:
            return CATEGORY_DEFAULTS[QuestionCategory.PERSONAL_INFO]["dob"]
        elif "pan" in question:
            return CATEGORY_DEFAULTS[QuestionCategory.PERSONAL_INFO]["pan"]
        elif "name" in question and "pan" not in question:
            return CATEGORY_DEFAULTS[QuestionCategory.PERSONAL_INFO]["name"]
        return ""
    
    def _get_preference_answer(self, question: str) -> str:
        """Get preference/role answer."""
        if "frontend" in question and "backend" in question:
            return "Backend"
        elif "role" in question or "position" in question:
            return CATEGORY_DEFAULTS[QuestionCategory.PREFERENCE]["role"]
        elif "domain" in question:
            return CATEGORY_DEFAULTS[QuestionCategory.PREFERENCE]["domain"]
        return ""
    
    def get_option_aware_answer(
        self,
        question: str,
        options: List[str],
        category: Optional[QuestionCategory] = None
    ) -> Tuple[str, float, str]:
        """
        Get an answer that matches available options.
        
        Args:
            question: The question text
            options: List of available options for select/radio
            category: Optional pre-determined category
            
        Returns:
            Tuple of (matched_option, confidence, match_type)
        """
        from src.patterns.input_aware_resolver import InputAwareResolver, Option, InputType as ResolverInputType
        
        base_answer, base_confidence = self.get_answer(question, category)
        
        if not options:
            return base_answer, base_confidence, 'text'
        
        opt_objects = [Option(value=o, label=o, index=i) for i, o in enumerate(options)]
        
        resolver = InputAwareResolver()
        result = resolver.resolve(
            answer=base_answer,
            input_type=ResolverInputType.SELECT,
            options=opt_objects,
            question=question
        )
        
        if result.matched_option:
            return result.matched_option.label, result.confidence, result.match_type
        
        import re
        answer_nums = re.findall(r'\d+\.?\d*', base_answer)
        if answer_nums:
            val = float(answer_nums[0])
            target_val = 4.5 if (3.5 <= val <= 5.5) else val
            has_covering = False
            for opt in options:
                rm = re.search(r'(\d+(?:\.\d+)?)\s*(?:[-–—]|\bto\b)\s*(\d+(?:\.\d+)?)', opt)
                pm = re.search(r'(\d+(?:\.\d+)?)\s*(?:\+|or\s+more|and\s+above)', opt)
                if rm:
                    low = float(rm.group(1))
                    high = float(rm.group(2))
                    if (low == 4.0 or (target_val >= low and target_val <= high)) and high > 4.0:
                        has_covering = True
                        break
                elif pm and float(pm.group(1)) <= target_val and float(pm.group(1)) >= 4.0:
                    has_covering = True
                    break
            
            best_opt = None
            best_score = -1
            for opt in options:
                rm = re.search(r'(\d+(?:\.\d+)?)\s*(?:[-–—]|\bto\b)\s*(\d+(?:\.\d+)?)', opt)
                pm = re.search(r'(\d+(?:\.\d+)?)\s*(?:\+|or\s+more|and\s+above)', opt)
                if rm:
                    low = float(rm.group(1))
                    high = float(rm.group(2))
                    if target_val >= 4.0 and high <= 4.0 and has_covering:
                        continue
                    if low <= target_val <= high:
                        score = 100
                        if low == 4.0:
                            score += 15
                        if score > best_score:
                            best_score = score
                            best_opt = opt
                elif pm:
                    bound = float(pm.group(1))
                    if target_val >= bound:
                        score = 95
                        if bound == 4.0:
                            score += 15
                        if score > best_score:
                            best_score = score
                            best_opt = opt
            if best_opt:
                return best_opt, 0.9, 'numeric_range'
        
        return base_answer, base_confidence * 0.5, 'fallback'
    
    def detect_input_type(self, element_info: Dict[str, Any]) -> InputType:
        """
        Detect input type from element attributes.
        
        Args:
            element_info: Dictionary with element attributes (type, tag, etc.)
            
        Returns:
            Detected InputType
        """
        input_type = element_info.get("type", "").lower()
        tag = element_info.get("tag", "").lower()
        
        type_mapping = {
            "text": InputType.TEXT,
            "number": InputType.NUMBER,
            "radio": InputType.RADIO,
            "checkbox": InputType.CHECKBOX,
            "email": InputType.EMAIL,
            "tel": InputType.TEL,
            "date": InputType.DATE,
            "textarea": InputType.TEXTAREA,
            "select": InputType.SELECT
        }
        
        return type_mapping.get(input_type, InputType.TEXT)
    
    def should_skip_question(self, question: str) -> bool:
        """
        Determine if a question should be skipped.
        
        Args:
            question: The question text
            
        Returns:
            True if question should be skipped
        """
        skip_patterns = [
            "skip this question",
            "try again",
            "restart conversation",
            "no worries",
            "change your input",
            "optional",
            "not required",
            "thank you for your response",
            "thank you for your responses",
            "your response has been recorded",
            "responses have been recorded"
        ]
        
        question_lower = question.lower()
        return any(pattern in question_lower for pattern in skip_patterns)


# Convenience function for quick classification
def classify_question(question: str, platform: str = "default") -> Tuple[str, float]:
    """
    Quick function to classify a question and get an answer.
    
    Args:
        question: The question text
        platform: Platform name (naukri, linkedin, etc.)
        
    Returns:
        Tuple of (answer, confidence)
    """
    classifier = QuestionClassifier(platform)
    category, confidence = classifier.classify(question)
    
    if category == QuestionCategory.UNKNOWN:
        return "", 0.0
    
    answer, ans_confidence = classifier.get_answer(question, category)
    return answer, min(confidence, ans_confidence)
