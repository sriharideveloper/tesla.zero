"""Fault message urgency triage rules built with Pydantic v2."""

from .models import (
    AlertCode,
    BatchSummary,
    Channel,
    FaultMessage,
    FixPath,
    RuleConfig,
    RuleTrigger,
    URGENCY_FIX_PATH_MAP,
    URGENCY_PRIORITY_RANK_MAP,
    UrgencyDecision,
    UrgencyTag,
)
from .urgency import (
    DEFAULT_RULE_CONFIG,
    classify_batch,
    classify_message,
    is_truncated_note,
    load_fault_messages,
    sort_queue,
    summarize_results,
)

__all__ = [
    "AlertCode",
    "BatchSummary",
    "Channel",
    "DEFAULT_RULE_CONFIG",
    "FaultMessage",
    "FixPath",
    "RuleConfig",
    "RuleTrigger",
    "URGENCY_FIX_PATH_MAP",
    "URGENCY_PRIORITY_RANK_MAP",
    "UrgencyDecision",
    "UrgencyTag",
    "classify_batch",
    "classify_message",
    "is_truncated_note",
    "load_fault_messages",
    "sort_queue",
    "summarize_results",
]
