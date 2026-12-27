"""Stage 3 service scheduling and OpenRouter booking tool module."""

from .models import (
    BookingRecord,
    BookServiceSlotArgs,
    ComplexityTier,
    SAME_DAY_DATE,
    SafetyComparisonReport,
    ScheduleSummary,
    ServiceSlot,
    SlotStatus,
    SlotType,
)
from .scheduler import (
    BOOK_SERVICE_SLOT_TOOL,
    BookingToolExecutor,
    BookingValidationError,
    build_safety_comparison_report,
    build_schedule,
    job_complexity_tier,
    load_service_slots,
    preferred_slot_types,
    run_openrouter_tool_booking_sample,
)

__all__ = [
    "BOOK_SERVICE_SLOT_TOOL",
    "BookingRecord",
    "BookServiceSlotArgs",
    "BookingToolExecutor",
    "BookingValidationError",
    "ComplexityTier",
    "SAME_DAY_DATE",
    "SafetyComparisonReport",
    "ScheduleSummary",
    "ServiceSlot",
    "SlotStatus",
    "SlotType",
    "build_safety_comparison_report",
    "build_schedule",
    "job_complexity_tier",
    "load_service_slots",
    "preferred_slot_types",
    "run_openrouter_tool_booking_sample",
]
