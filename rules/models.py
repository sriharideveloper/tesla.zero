"""Pydantic v2 schemas and validation invariants for fault message urgency triage."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class AlertCode(str, Enum):
    """All vehicle_alert_code values observed in the overnight fault batch."""

    NONE = "NONE"
    # Safety alert codes (6)
    BRK_A001 = "BRK_a001"
    BRK_W003 = "BRK_w003"
    ABS_W002 = "ABS_w002"
    ESP_W003 = "ESP_w003"
    EPAS_W202 = "EPAS_w202"
    EPAS_A191 = "EPAS_a191"
    # Non-safety alert codes (4)
    HVAC_W003 = "HVAC_w003"
    UI_A004 = "UI_a004"
    WIP_W001 = "WIP_w001"
    CP_A004 = "CP_a004"


class Channel(str, Enum):
    """Inbound customer/advisor message channels."""

    MOBILE_APP = "mobile_app"
    EMAIL = "email"
    PHONE = "phone"
    SERVICE_CENTER_WALK_IN = "service_center_walk_in"


class UrgencyTag(str, Enum):
    """Queue urgency buckets (ordered most urgent -> least urgent)."""

    SAFETY_URGENT = "safety_urgent"
    SOON = "soon"
    ROUTINE = "routine"


class FixPath(str, Enum):
    """Operational handling path bound 1:1 to each UrgencyTag."""

    IMMEDIATE_SAFETY_ESCALATION = "immediate_safety_escalation"
    PRIORITY_SERVICE_BOOKING = "priority_service_booking"
    STANDARD_QUEUE_BOOKING = "standard_queue_booking"


class RuleTrigger(str, Enum):
    """Auditable reason explaining why a message received its urgency tag."""

    SAFETY_ALERT_CODE = "safety_alert_code"
    HIDDEN_SAFETY_SYMPTOM = "hidden_safety_symptom"
    HAZARD_OR_THERMAL_RISK = "hazard_or_thermal_risk"
    SOON_ALERT_OR_SYMPTOM = "soon_alert_or_symptom"
    TRUNCATED_NOTE_REVIEW = "truncated_note_review"
    ROUTINE_DEFAULT = "routine_default"


URGENCY_FIX_PATH_MAP: dict[UrgencyTag, FixPath] = {
    UrgencyTag.SAFETY_URGENT: FixPath.IMMEDIATE_SAFETY_ESCALATION,
    UrgencyTag.SOON: FixPath.PRIORITY_SERVICE_BOOKING,
    UrgencyTag.ROUTINE: FixPath.STANDARD_QUEUE_BOOKING,
}

URGENCY_PRIORITY_RANK_MAP: dict[UrgencyTag, int] = {
    UrgencyTag.SAFETY_URGENT: 1,
    UrgencyTag.SOON: 2,
    UrgencyTag.ROUTINE: 3,
}

FIX_PATH_SLA_HOURS: dict[FixPath, str] = {
    FixPath.IMMEDIATE_SAFETY_ESCALATION: (
        "Immediate / same-day senior tech + safety callback; evaluate do-not-drive/tow"
    ),
    FixPath.PRIORITY_SERVICE_BOOKING: (
        "Priority booking within 48-72 hours; advisor callback to confirm drivability & parts"
    ),
    FixPath.STANDARD_QUEUE_BOOKING: (
        "Standard next-available service slot or remote software / async response"
    ),
}


def _parse_csv_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "1", "yes"}:
            return True
        if normalized in {"false", "0", "no", ""}:
            return False
    raise ValueError(f"Cannot parse boolean value: {value!r}")


class RuleConfig(BaseModel):
    """Declarative configuration for the fault urgency rule set."""

    model_config = ConfigDict(frozen=True)

    safety_alert_codes: frozenset[AlertCode] = Field(
        default_factory=lambda: frozenset(
            {
                AlertCode.BRK_A001,
                AlertCode.BRK_W003,
                AlertCode.ABS_W002,
                AlertCode.ESP_W003,
                AlertCode.EPAS_W202,
                AlertCode.EPAS_A191,
            }
        )
    )
    non_safety_alert_codes: frozenset[AlertCode] = Field(
        default_factory=lambda: frozenset(
            {
                AlertCode.HVAC_W003,
                AlertCode.UI_A004,
                AlertCode.WIP_W001,
                AlertCode.CP_A004,
            }
        )
    )
    fix_path_by_urgency: dict[UrgencyTag, FixPath] = Field(
        default_factory=lambda: dict(URGENCY_FIX_PATH_MAP)
    )
    enable_hidden_safety_rule: bool = True
    enable_thermal_hazard_rule: bool = True
    escalate_truncated_notes_to_soon: bool = True

    @model_validator(mode="after")
    def validate_disjoint_code_sets(self) -> "RuleConfig":
        overlap = self.safety_alert_codes & self.non_safety_alert_codes
        if overlap:
            raise ValueError(f"Alert codes cannot be both safety and non-safety: {overlap}")
        if AlertCode.NONE in self.safety_alert_codes:
            raise ValueError("AlertCode.NONE cannot be classified as a safety alert code.")
        expected_tags = set(UrgencyTag)
        if set(self.fix_path_by_urgency.keys()) != expected_tags:
            raise ValueError("fix_path_by_urgency must define a FixPath for every UrgencyTag.")
        return self


class FaultMessage(BaseModel):
    """Validated inbound fault message row from the overnight CSV batch."""

    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    message_id: str = Field(pattern=r"^MSG-\d{5}$")
    received_at: datetime
    channel: Channel
    customer_name: str = Field(min_length=1)
    vehicle_model: str = Field(min_length=1)
    model_year: int = Field(ge=2012, le=2027)
    vin_last6: str = Field(min_length=6, max_length=6)
    odometer_km: int = Field(ge=0, le=2_000_000)
    service_center: str = Field(min_length=1)
    vehicle_alert_code: AlertCode
    message_subject: str = Field(min_length=1)
    message_text: str = Field(min_length=1)
    hand_checked: bool = False
    hand_checked_safety_fault: bool = False

    @field_validator("hand_checked", "hand_checked_safety_fault", mode="before")
    @classmethod
    def coerce_bool(cls, value: Any) -> bool:
        return _parse_csv_bool(value)

    @field_validator("odometer_km", "model_year", mode="before")
    @classmethod
    def coerce_int(cls, value: Any) -> int:
        if isinstance(value, str):
            return int(value.strip())
        return int(value)

    @property
    def combined_text(self) -> str:
        return f"{self.message_subject}\n{self.message_text}"


class UrgencyDecision(BaseModel):
    """Validated triage decision for a single FaultMessage."""

    model_config = ConfigDict(frozen=True)

    message_id: str = Field(pattern=r"^MSG-\d{5}$")
    received_at: datetime
    channel: Channel
    vehicle_model: str
    service_center: str
    vehicle_alert_code: AlertCode
    urgency: UrgencyTag
    fix_path: FixPath
    priority_rank: int = Field(ge=1, le=3)
    is_safety_fault: bool
    triggered_rules: list[RuleTrigger] = Field(min_length=1)
    matched_signals: list[str] = Field(default_factory=list)
    is_truncated_note: bool = False
    needs_manual_review: bool = False
    hand_checked_safety_fault: bool = False
    rationale: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_invariants(self) -> "UrgencyDecision":
        expected_fix_path = URGENCY_FIX_PATH_MAP[self.urgency]
        if self.fix_path != expected_fix_path:
            raise ValueError(
                f"Urgency {self.urgency.value!r} requires fix_path "
                f"{expected_fix_path.value!r}, got {self.fix_path.value!r}."
            )
        expected_rank = URGENCY_PRIORITY_RANK_MAP[self.urgency]
        if self.priority_rank != expected_rank:
            raise ValueError(
                f"Urgency {self.urgency.value!r} requires priority_rank "
                f"{expected_rank}, got {self.priority_rank}."
            )
        expected_safety = self.urgency == UrgencyTag.SAFETY_URGENT
        if self.is_safety_fault != expected_safety:
            raise ValueError(
                f"is_safety_fault must be {expected_safety} for urgency {self.urgency.value!r}."
            )
        return self


class BatchSummary(BaseModel):
    """Aggregate audit metrics for a triaged overnight batch."""

    total_messages: int = Field(ge=0)
    counts_by_urgency: dict[str, int]
    counts_by_fix_path: dict[str, int]
    counts_by_primary_trigger: dict[str, int]
    counts_by_alert_code: dict[str, int]
    safety_code_count: int = Field(ge=0)
    hidden_safety_count: int = Field(ge=0)
    thermal_hazard_count: int = Field(ge=0)
    truncated_note_count: int = Field(ge=0)
    hand_checked_safety_total: int = Field(ge=0)
    hand_checked_safety_caught: int = Field(ge=0)
    hand_checked_safety_recall: float = Field(ge=0.0, le=1.0)
    missed_hand_checked_ids: list[str] = Field(default_factory=list)
    extra_unchecked_safety_ids: list[str] = Field(default_factory=list)
