"""Pydantic v2 models for Stage 3 service slot booking and safety comparison."""

from __future__ import annotations

from datetime import date
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from rules import AlertCode, FixPath, UrgencyTag

SAME_DAY_DATE = date(2026, 11, 16)
WEEK_START_DATE = date(2026, 11, 16)
WEEK_END_DATE = date(2026, 11, 21)


class SlotType(str, Enum):
    """Service slot delivery channel."""

    SERVICE_CENTER_BAY = "service_center_bay"
    MOBILE_SERVICE_VISIT = "mobile_service_visit"
    REMOTE_OTA_OR_DIAGNOSTIC = "remote_ota_or_diagnostic"
    SUPPORT_CALLBACK = "support_callback"


class SlotStatus(str, Enum):
    """Availability status of a service slot."""

    OPEN = "open"
    BOOKED = "booked"


class ComplexityTier(str, Enum):
    """Job complexity driving preferred slot duration (120m / 90m / 60m)."""

    HIGH = "high"          # Prefers 120 -> 90 -> 60 min
    MEDIUM = "medium"      # Prefers 90 -> 120 -> 60 min
    STANDARD = "standard"  # Prefers 60 -> 90 -> 120 min


class ServiceSlot(BaseModel):
    """Validated row from Open Service Slots, Week of 16-21 November 2026.csv."""

    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    slot_id: str = Field(pattern=r"^SLOT-\d{4}$")
    slot_date: date
    slot_start_time: str = Field(pattern=r"^\d{2}:\d{2}$")
    duration_minutes: int = Field(ge=30, le=240)
    slot_type: SlotType
    bay_id: str = Field(min_length=1)
    technician_id: str = Field(min_length=1)
    status: SlotStatus = SlotStatus.OPEN

    @property
    def slot_number(self) -> int:
        return int(self.slot_id.split("-", 1)[1])


class BookServiceSlotArgs(BaseModel):
    """Tool-call arguments schema exposed to OpenRouter models as `book_service_slot`."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    message_id: str = Field(
        pattern=r"^MSG-\d{5}$",
        description="Fault message identifier being booked (e.g., MSG-10003).",
    )
    slot_id: str = Field(
        pattern=r"^SLOT-\d{4}$",
        description="Open service slot identifier to reserve (e.g., SLOT-0005).",
    )
    booking_reason: str = Field(
        min_length=5,
        description="Short justification covering urgency, slot type, and duration choice.",
    )
    interim_action: str = Field(
        default="none",
        description=(
            "Required same-day safety guidance when a safety_urgent fault overflows "
            "2026-11-16 capacity (e.g., 'do_not_drive_or_tow_callback_today')."
        ),
    )


class BookingRecord(BaseModel):
    """Validated final booking linking one triaged message to one unique service slot."""

    model_config = ConfigDict(frozen=True)

    booking_order: int = Field(ge=1)
    message_id: str = Field(pattern=r"^MSG-\d{5}$")
    vehicle_alert_code: AlertCode
    urgency: UrgencyTag
    fix_path: FixPath
    priority_rank: int = Field(ge=1, le=3)
    complexity_tier: ComplexityTier
    slot_id: str = Field(pattern=r"^SLOT-\d{4}$")
    slot_date: date
    slot_start_time: str = Field(pattern=r"^\d{2}:\d{2}$")
    duration_minutes: int = Field(ge=30, le=240)
    slot_type: SlotType
    bay_id: str = Field(min_length=1)
    technician_id: str = Field(min_length=1)
    same_day_booking: bool
    same_day_overflow: bool
    interim_action: str
    booking_method: str = Field(default="tool_call:book_service_slot")
    booking_reason: str = Field(min_length=5)
    hand_checked_safety_fault: bool = False
    is_truncated_note: bool = False
    needs_manual_review: bool = False

    @model_validator(mode="after")
    def validate_booking_invariants(self) -> "BookingRecord":
        if not (WEEK_START_DATE <= self.slot_date <= WEEK_END_DATE):
            raise ValueError(
                f"slot_date {self.slot_date} is outside week {WEEK_START_DATE}..{WEEK_END_DATE}."
            )
        if self.urgency == UrgencyTag.SAFETY_URGENT:
            if self.slot_type != SlotType.SERVICE_CENTER_BAY:
                raise ValueError(
                    f"safety_urgent message {self.message_id} must use service_center_bay, "
                    f"got {self.slot_type.value}."
                )
            expected_overflow = self.slot_date > SAME_DAY_DATE
            if self.same_day_overflow != expected_overflow:
                raise ValueError(
                    f"same_day_overflow must be {expected_overflow} for {self.message_id} "
                    f"on {self.slot_date}."
                )
            if self.same_day_overflow and self.interim_action == "none":
                raise ValueError(
                    f"Overflowed safety_urgent booking {self.message_id} must include interim_action."
                )
        elif self.same_day_overflow:
            raise ValueError("Only safety_urgent bookings can set same_day_overflow=True.")
        return self


class ScheduleSummary(BaseModel):
    """Aggregate audit summary for the completed weekly service schedule."""

    total_messages: int = Field(ge=0)
    total_open_slots_initial: int = Field(ge=0)
    total_booked: int = Field(ge=0)
    total_unbooked: int = Field(ge=0)
    total_remaining_open_slots: int = Field(ge=0)
    duplicate_slot_bookings: int = Field(ge=0)
    counts_by_urgency: dict[str, int]
    counts_by_slot_date: dict[str, int]
    counts_by_urgency_and_date: dict[str, dict[str, int]]
    counts_by_slot_type: dict[str, int]
    counts_by_urgency_and_slot_type: dict[str, dict[str, int]]
    counts_by_urgency_and_duration: dict[str, dict[str, int]]
    safety_same_day_booked: int = Field(ge=0)
    safety_same_day_overflow: int = Field(ge=0)
    day1_bay_slots_total: int = Field(ge=0)
    day1_bay_slots_used_by_safety: int = Field(ge=0)
    hand_checked_safety_dates: dict[str, int]


class SafetyComparisonReport(BaseModel):
    """Quantitative comparison vs. Hannah Lindqvist's 60 hand-checked safety messages."""

    total_messages: int = Field(ge=0)
    hand_checked_total: int = Field(ge=0)
    # Alert-code-only baseline (6 safety codes)
    baseline_code_only_tp: int = Field(ge=0)
    baseline_code_only_fn: int = Field(ge=0)
    baseline_code_only_extra_unchecked: int = Field(ge=0)
    baseline_code_only_recall: float = Field(ge=0.0, le=1.0)
    baseline_missed_ids: list[str]
    # Full Pydantic rules (6 safety codes + hidden safety rule + thermal/hazard rule)
    full_rules_tp: int = Field(ge=0)
    full_rules_fn: int = Field(ge=0)
    full_rules_extra_unchecked: int = Field(ge=0)
    full_rules_recall: float = Field(ge=0.0, le=1.0)
    full_rules_missed_ids: list[str]
    full_rules_extra_breakdown: dict[str, int]
    full_rules_extra_ids_by_reason: dict[str, list[str]]
    # Live OpenRouter sample (subset where fallback_used=False)
    openrouter_live_total: int = Field(ge=0)
    openrouter_live_hc_total: int = Field(ge=0)
    openrouter_live_hc_caught: int = Field(ge=0)
    openrouter_live_hc_recall: float = Field(ge=0.0, le=1.0)
    openrouter_live_guardrail_overrides: int = Field(ge=0)
