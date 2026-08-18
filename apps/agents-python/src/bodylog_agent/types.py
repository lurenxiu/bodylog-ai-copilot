"""Business enums used by the BodyLog workflow."""

from enum import StrEnum


class IntentType(StrEnum):
    """Supported user intents for the first BodyLog workflow."""

    CREATE_RECORD = "create_record"
    QUERY_HISTORY = "query_history"
    SUMMARIZE_PATTERNS = "summarize_patterns"
    PRODUCT_KNOWLEDGE = "product_knowledge"
    OUT_OF_SCOPE = "out_of_scope"


class SafetyRoute(StrEnum):
    """Workflow actions for input safety boundaries."""

    CONTINUE = "continue"
    URGENT_SUPPORT = "urgent_support"
    UNSUPPORTED_MEDICAL = "unsupported_medical"
