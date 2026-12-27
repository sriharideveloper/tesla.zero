"""Service slot booking engine, OpenRouter tool schema, and safety comparison."""

from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Callable

from pydantic import ValidationError

from rules import (
    AlertCode,
    DEFAULT_RULE_CONFIG,
    FaultMessage,
    RuleTrigger,
    UrgencyDecision,
    UrgencyTag,
)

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

# OpenRouter / OpenAI-compatible function-calling tool definition
BOOK_SERVICE_SLOT_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "book_service_slot",
        "description": (
            "Reserve one open service slot for a triaged fault message. "
            "Enforces no double-booking, slot-type compatibility (safety_urgent faults "
            "must use service_center_bay), and same-day overflow interim safety guidance."
        ),
        "parameters": BookServiceSlotArgs.model_json_schema(),
    },
}

_DURATION_PREFERENCE: dict[ComplexityTier, dict[int, int]] = {
    ComplexityTier.HIGH: {120: 0, 90: 1, 60: 2},
    ComplexityTier.MEDIUM: {90: 0, 120: 1, 60: 2},
    ComplexityTier.STANDARD: {60: 0, 90: 1, 120: 2},
}

_HIGH_COMPLEXITY_CODES = frozenset(
    {
        AlertCode.BRK_A001,
        AlertCode.BRK_W003,
        AlertCode.ABS_W002,
        AlertCode.EPAS_W202,
        AlertCode.EPAS_A191,
    }
)

_REMOTE_OR_CALLBACK_RE = re.compile(
    r"\b(?:app\s+login|login\s+loop|logs?\s+me\s+out|password|sign[\s-]in|offline\s+in\s+app|"
    r"stale\s+location|mileage\s+check|delivery\s+screen|seat\s+memory|screen\s+brightness|"
    r"range\s+(?:drop|dropped|dropping|worry|estimate|lower)|climate\s+app\s+screen)\b",
    re.I,
)
_MOBILE_FRIENDLY_RE = re.compile(
    r"\b(?:wiper|wipers|washer|charge\s+(?:port|flap)|charging\s+door|door\s+handle|"
    r"door\s+chime|phone\s+key|key\s+card|rain\s+sensor)\b",
    re.I,
)
_BAY_MECHANICAL_RE = re.compile(
    r"\b(?:suspension|clunk|knock|thump|bouncy|tyre\s+pressure|tire\s+pressure|"
    r"wheel\s+bearing|hum\s+from\s+rear|rear\s+camera|cabin\s+heat|heater\s+fan|hvac)\b",
    re.I,
)


class BookingValidationError(ValueError):
    """Raised when a tool call violates slot availability or booking rules."""


def _msg_number(message_id: str) -> int:
    return int(message_id.split("-", 1)[1])


def load_service_slots(csv_path: str | Path) -> list[ServiceSlot]:
    """Load and Pydantic-validate every row of the open service slots CSV."""
    path = Path(csv_path)
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return [ServiceSlot.model_validate(row) for row in csv.DictReader(handle)]


def job_complexity_tier(msg: FaultMessage, decision: UrgencyDecision) -> ComplexityTier:
    """Assign complexity tier so harder jobs receive longer duration slots."""
    if decision.urgency == UrgencyTag.SAFETY_URGENT:
        if (
            msg.vehicle_alert_code in _HIGH_COMPLEXITY_CODES
            or RuleTrigger.HAZARD_OR_THERMAL_RISK in decision.triggered_rules
            or any(
                sig in decision.matched_signals
                for sig in (
                    "brake_pedal_soft_spongy_sinking",
                    "brake_grinding_at_stop",
                    "steering_pull_or_drift",
                    "steering_heavy_stiff_jerky_loose",
                )
            )
        ):
            return ComplexityTier.HIGH
        return ComplexityTier.MEDIUM

    if decision.urgency == UrgencyTag.SOON:
        text = msg.combined_text
        if _BAY_MECHANICAL_RE.search(text) or "wiper_mid_sweep_or_eyeline_visibility" in decision.matched_signals:
            return ComplexityTier.MEDIUM
        return ComplexityTier.STANDARD

    return ComplexityTier.STANDARD


def preferred_slot_types(msg: FaultMessage, decision: UrgencyDecision) -> list[SlotType]:
    """Ordered slot-type compatibility list for a given fault message."""
    if decision.urgency == UrgencyTag.SAFETY_URGENT:
        # Safety faults (brakes, ABS, ESP, steering, thermal hazard) strictly require a bay.
        return [SlotType.SERVICE_CENTER_BAY]

    text = msg.combined_text
    if RuleTrigger.TRUNCATED_NOTE_REVIEW in decision.triggered_rules:
        return [
            SlotType.SUPPORT_CALLBACK,
            SlotType.SERVICE_CENTER_BAY,
            SlotType.MOBILE_SERVICE_VISIT,
        ]

    if "rear_camera_freeze" in decision.matched_signals:
        return [
            SlotType.SERVICE_CENTER_BAY,
            SlotType.MOBILE_SERVICE_VISIT,
            SlotType.REMOTE_OTA_OR_DIAGNOSTIC,
        ]

    if (
        msg.vehicle_alert_code == AlertCode.UI_A004
        or _REMOTE_OR_CALLBACK_RE.search(text)
    ):
        return [
            SlotType.REMOTE_OTA_OR_DIAGNOSTIC,
            SlotType.SUPPORT_CALLBACK,
            SlotType.MOBILE_SERVICE_VISIT,
            SlotType.SERVICE_CENTER_BAY,
        ]

    if (
        msg.vehicle_alert_code in {AlertCode.WIP_W001, AlertCode.CP_A004}
        or _MOBILE_FRIENDLY_RE.search(text)
    ):
        return [
            SlotType.MOBILE_SERVICE_VISIT,
            SlotType.SERVICE_CENTER_BAY,
            SlotType.SUPPORT_CALLBACK,
            SlotType.REMOTE_OTA_OR_DIAGNOSTIC,
        ]

    if msg.vehicle_alert_code == AlertCode.HVAC_W003 or _BAY_MECHANICAL_RE.search(text):
        return [
            SlotType.SERVICE_CENTER_BAY,
            SlotType.MOBILE_SERVICE_VISIT,
            SlotType.SUPPORT_CALLBACK,
            SlotType.REMOTE_OTA_OR_DIAGNOSTIC,
        ]

    return [
        SlotType.SUPPORT_CALLBACK,
        SlotType.REMOTE_OTA_OR_DIAGNOSTIC,
        SlotType.MOBILE_SERVICE_VISIT,
        SlotType.SERVICE_CENTER_BAY,
    ]


class BookingToolExecutor:
    """Stateful executor implementing the `book_service_slot` tool with strict checks."""

    def __init__(
        self,
        slots: list[ServiceSlot],
        decisions_by_id: dict[str, UrgencyDecision],
        messages_by_id: dict[str, FaultMessage],
    ) -> None:
        self._slots: dict[str, ServiceSlot] = {s.slot_id: s for s in slots}
        self._decisions = decisions_by_id
        self._messages = messages_by_id
        self._booked_slots: set[str] = {
            s.slot_id for s in slots if s.status == SlotStatus.BOOKED
        }
        self._booked_messages: set[str] = set()
        self.bookings: list[BookingRecord] = []

    @property
    def remaining_open_slots(self) -> list[ServiceSlot]:
        return [
            s for s in self._slots.values() if s.slot_id not in self._booked_slots
        ]

    def execute_tool_call(
        self,
        raw_args: dict[str, Any] | str,
        *,
        booking_method: str = "tool_call:book_service_slot",
    ) -> BookingRecord:
        """Validate and commit one `book_service_slot` tool call."""
        try:
            args_dict = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            args = BookServiceSlotArgs.model_validate(args_dict)
        except (ValidationError, json.JSONDecodeError, TypeError) as exc:
            raise BookingValidationError(f"Invalid book_service_slot args: {exc}") from exc

        if args.message_id not in self._decisions:
            raise BookingValidationError(f"Unknown message_id: {args.message_id}")
        if args.message_id in self._booked_messages:
            raise BookingValidationError(f"Message {args.message_id} is already booked.")
        if args.slot_id not in self._slots:
            raise BookingValidationError(f"Unknown slot_id: {args.slot_id}")
        if args.slot_id in self._booked_slots:
            raise BookingValidationError(f"Slot {args.slot_id} is already booked.")

        msg = self._messages[args.message_id]
        decision = self._decisions[args.message_id]
        slot = self._slots[args.slot_id]

        allowed_types = preferred_slot_types(msg, decision)
        if slot.slot_type not in allowed_types:
            raise BookingValidationError(
                f"Slot {slot.slot_id} ({slot.slot_type.value}) is incompatible with "
                f"{msg.message_id} ({decision.urgency.value}); allowed={[t.value for t in allowed_types]}."
            )

        is_same_day = slot.slot_date == SAME_DAY_DATE
        is_overflow = (
            decision.urgency == UrgencyTag.SAFETY_URGENT and slot.slot_date > SAME_DAY_DATE
        )
        interim_action = args.interim_action
        if is_overflow and interim_action == "none":
            raise BookingValidationError(
                f"Overflowed safety_urgent booking {msg.message_id} requires interim_action."
            )

        complexity = job_complexity_tier(msg, decision)
        record = BookingRecord(
            booking_order=len(self.bookings) + 1,
            message_id=msg.message_id,
            vehicle_alert_code=msg.vehicle_alert_code,
            urgency=decision.urgency,
            fix_path=decision.fix_path,
            priority_rank=decision.priority_rank,
            complexity_tier=complexity,
            slot_id=slot.slot_id,
            slot_date=slot.slot_date,
            slot_start_time=slot.slot_start_time,
            duration_minutes=slot.duration_minutes,
            slot_type=slot.slot_type,
            bay_id=slot.bay_id,
            technician_id=slot.technician_id,
            same_day_booking=is_same_day,
            same_day_overflow=is_overflow,
            interim_action=interim_action,
            booking_method=booking_method,
            booking_reason=args.booking_reason,
            hand_checked_safety_fault=msg.hand_checked_safety_fault,
            is_truncated_note=decision.is_truncated_note,
            needs_manual_review=decision.needs_manual_review,
        )

        self._booked_slots.add(slot.slot_id)
        self._booked_messages.add(msg.message_id)
        self.bookings.append(record)
        return record

    def select_best_slot(self, msg: FaultMessage, decision: UrgencyDecision) -> ServiceSlot:
        """Select optimal open slot per user rules:
        closest date -> compatible slot type -> longest duration for harder jobs ->
        earliest start time -> numerical slot_id tie-break.
        """
        type_prefs = preferred_slot_types(msg, decision)
        type_rank = {t: idx for idx, t in enumerate(type_prefs)}
        complexity = job_complexity_tier(msg, decision)
        dur_rank = _DURATION_PREFERENCE[complexity]

        candidates = [
            s for s in self.remaining_open_slots if s.slot_type in type_rank
        ]
        if not candidates:
            raise BookingValidationError(
                f"No compatible open slot remaining for {msg.message_id} "
                f"(urgency={decision.urgency.value}, allowed={[t.value for t in type_prefs]})."
            )

        candidates.sort(
            key=lambda s: (
                s.slot_date,
                type_rank[s.slot_type],
                dur_rank.get(s.duration_minutes, 99),
                s.slot_start_time,
                s.slot_number,
            )
        )
        return candidates[0]


def build_schedule(
    messages: list[FaultMessage],
    decisions: list[UrgencyDecision],
    slots: list[ServiceSlot],
) -> tuple[list[BookingRecord], ScheduleSummary]:
    """Book all messages in (priority_rank, received_at, numerical message_id) order via `book_service_slot`."""
    messages_by_id = {m.message_id: m for m in messages}
    decisions_by_id = {d.message_id: d for d in decisions}
    executor = BookingToolExecutor(slots, decisions_by_id, messages_by_id)

    ordered_decisions = sorted(
        decisions,
        key=lambda d: (d.priority_rank, d.received_at, _msg_number(d.message_id)),
    )

    for decision in ordered_decisions:
        msg = messages_by_id[decision.message_id]
        chosen_slot = executor.select_best_slot(msg, decision)
        complexity = job_complexity_tier(msg, decision)
        is_overflow = (
            decision.urgency == UrgencyTag.SAFETY_URGENT
            and chosen_slot.slot_date > SAME_DAY_DATE
        )
        interim_action = (
            "do_not_drive_or_tow_callback_today" if is_overflow else "none"
        )
        reason = (
            f"Booked {decision.urgency.value} ({complexity.value} complexity) into earliest "
            f"compatible {chosen_slot.slot_type.value} {chosen_slot.slot_id} "
            f"({chosen_slot.slot_date} {chosen_slot.slot_start_time}, {chosen_slot.duration_minutes}m)."
        )
        if is_overflow:
            reason += " Same-day bay capacity (24) full; escalated for immediate callback today."

        executor.execute_tool_call(
            {
                "message_id": msg.message_id,
                "slot_id": chosen_slot.slot_id,
                "booking_reason": reason,
                "interim_action": interim_action,
            },
            booking_method="tool_call:book_service_slot",
        )

    bookings = executor.bookings
    booked_slot_ids = [b.slot_id for b in bookings]
    dup_slots = len(booked_slot_ids) - len(set(booked_slot_ids))

    by_urgency = Counter(b.urgency.value for b in bookings)
    by_date = Counter(b.slot_date.isoformat() for b in bookings)
    by_type = Counter(b.slot_type.value for b in bookings)

    urg_date: dict[str, dict[str, int]] = defaultdict(dict)
    urg_type: dict[str, dict[str, int]] = defaultdict(dict)
    urg_dur: dict[str, dict[str, int]] = defaultdict(dict)
    for urg in (UrgencyTag.SAFETY_URGENT, UrgencyTag.SOON, UrgencyTag.ROUTINE):
        sub = [b for b in bookings if b.urgency == urg]
        urg_date[urg.value] = dict(sorted(Counter(b.slot_date.isoformat() for b in sub).items()))
        urg_type[urg.value] = dict(Counter(b.slot_type.value for b in sub))
        urg_dur[urg.value] = dict(sorted(Counter(str(b.duration_minutes) for b in sub).items()))

    day1_bays = [
        s for s in slots if s.slot_date == SAME_DAY_DATE and s.slot_type == SlotType.SERVICE_CENTER_BAY
    ]
    day1_bays_safety = sum(
        1
        for b in bookings
        if b.slot_date == SAME_DAY_DATE
        and b.slot_type == SlotType.SERVICE_CENTER_BAY
        and b.urgency == UrgencyTag.SAFETY_URGENT
    )
    hc_dates = dict(
        sorted(Counter(b.slot_date.isoformat() for b in bookings if b.hand_checked_safety_fault).items())
    )

    summary = ScheduleSummary(
        total_messages=len(messages),
        total_open_slots_initial=len(slots),
        total_booked=len(bookings),
        total_unbooked=len(messages) - len(bookings),
        total_remaining_open_slots=len(executor.remaining_open_slots),
        duplicate_slot_bookings=dup_slots,
        counts_by_urgency=dict(by_urgency),
        counts_by_slot_date=dict(sorted(by_date.items())),
        counts_by_urgency_and_date=dict(urg_date),
        counts_by_slot_type=dict(by_type),
        counts_by_urgency_and_slot_type=dict(urg_type),
        counts_by_urgency_and_duration=dict(urg_dur),
        safety_same_day_booked=sum(
            1 for b in bookings if b.urgency == UrgencyTag.SAFETY_URGENT and b.same_day_booking
        ),
        safety_same_day_overflow=sum(
            1 for b in bookings if b.urgency == UrgencyTag.SAFETY_URGENT and b.same_day_overflow
        ),
        day1_bay_slots_total=len(day1_bays),
        day1_bay_slots_used_by_safety=day1_bays_safety,
        hand_checked_safety_dates=hc_dates,
    )
    return bookings, summary


def run_openrouter_tool_booking_sample(
    messages: list[FaultMessage],
    decisions_by_id: dict[str, UrgencyDecision],
    executor: BookingToolExecutor,
    call_model_fn: Callable[[list[dict[str, Any]], list[dict[str, Any]]], dict[str, Any]],
) -> list[BookingRecord]:
    """Execute OpenRouter tool-calling loop where the model calls `book_service_slot`.

    `call_model_fn(messages_payload, tools)` returns a raw OpenRouter response JSON
    containing `choices[0].message.tool_calls`.
    """
    booked: list[BookingRecord] = []
    for msg in messages:
        decision = decisions_by_id[msg.message_id]
        allowed_types = preferred_slot_types(msg, decision)
        candidate_slots = [
            s.model_dump(mode="json")
            for s in sorted(
                (x for x in executor.remaining_open_slots if x.slot_type in allowed_types),
                key=lambda x: (x.slot_date, x.slot_start_time, x.slot_number),
            )[:8]
        ]
        prompt = [
            {
                "role": "system",
                "content": (
                    "Call the book_service_slot tool to reserve one compatible open slot. "
                    "Safety_urgent faults require service_center_bay on the earliest date "
                    "(set interim_action='do_not_drive_or_tow_callback_today' if slot_date > 2026-11-16)."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "message_id": msg.message_id,
                        "urgency": decision.urgency.value,
                        "alert_code": msg.vehicle_alert_code.value,
                        "complexity": job_complexity_tier(msg, decision).value,
                        "candidate_open_slots": candidate_slots,
                    }
                ),
            },
        ]
        response = call_model_fn(prompt, [BOOK_SERVICE_SLOT_TOOL])
        tool_calls = (
            (response.get("choices") or [{}])[0].get("message", {}).get("tool_calls") or []
        )
        if not tool_calls:
            raise BookingValidationError(f"Model did not emit book_service_slot for {msg.message_id}.")
        fn_call = tool_calls[0].get("function", {})
        if fn_call.get("name") != "book_service_slot":
            raise BookingValidationError(f"Unexpected tool call: {fn_call.get('name')!r}")
        booked.append(
            executor.execute_tool_call(
                fn_call.get("arguments", "{}"),
                booking_method="openrouter_tool_call:book_service_slot",
            )
        )
    return booked


def build_safety_comparison_report(
    messages: list[FaultMessage],
    decisions: list[UrgencyDecision],
    *,
    openrouter_csv_path: str | Path | None = None,
) -> SafetyComparisonReport:
    """Compare code-only baseline, full Pydantic rules, and live OpenRouter subset
    against Hannah Lindqvist's 60 hand-checked safety fault messages.
    """
    safety_codes = DEFAULT_RULE_CONFIG.safety_alert_codes
    hc_ids = {m.message_id for m in messages if m.hand_checked_safety_fault}
    decisions_by_id = {d.message_id: d for d in decisions}

    baseline_pos = {m.message_id for m in messages if m.vehicle_alert_code in safety_codes}
    baseline_tp = sorted(hc_ids & baseline_pos)
    baseline_fn = sorted(hc_ids - baseline_pos)
    baseline_extra = sorted(baseline_pos - hc_ids)

    full_pos = {d.message_id for d in decisions if d.is_safety_fault}
    full_tp = sorted(hc_ids & full_pos)
    full_fn = sorted(hc_ids - full_pos)
    full_extra = sorted(full_pos - hc_ids)

    extra_by_reason: dict[str, list[str]] = defaultdict(list)
    for mid in full_extra:
        d = decisions_by_id[mid]
        trigger = d.triggered_rules[0].value
        extra_by_reason[trigger].append(mid)

    live_total = 0
    live_hc_total = 0
    live_hc_caught = 0
    live_overrides = 0
    if openrouter_csv_path and Path(openrouter_csv_path).exists():
        with Path(openrouter_csv_path).open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                if row.get("fallback_used", "").upper() == "FALSE":
                    live_total += 1
                    if row.get("guardrail_overrode_llm", "").upper() == "TRUE":
                        live_overrides += 1
                    if row.get("hand_checked_safety_fault", "").upper() == "TRUE":
                        live_hc_total += 1
                        if row.get("is_safety_fault", "").upper() == "TRUE":
                            live_hc_caught += 1

    return SafetyComparisonReport(
        total_messages=len(messages),
        hand_checked_total=len(hc_ids),
        baseline_code_only_tp=len(baseline_tp),
        baseline_code_only_fn=len(baseline_fn),
        baseline_code_only_extra_unchecked=len(baseline_extra),
        baseline_code_only_recall=(len(baseline_tp) / len(hc_ids)) if hc_ids else 1.0,
        baseline_missed_ids=baseline_fn,
        full_rules_tp=len(full_tp),
        full_rules_fn=len(full_fn),
        full_rules_extra_unchecked=len(full_extra),
        full_rules_recall=(len(full_tp) / len(hc_ids)) if hc_ids else 1.0,
        full_rules_missed_ids=full_fn,
        full_rules_extra_breakdown={k: len(v) for k, v in sorted(extra_by_reason.items())},
        full_rules_extra_ids_by_reason={k: sorted(v) for k, v in sorted(extra_by_reason.items())},
        openrouter_live_total=live_total,
        openrouter_live_hc_total=live_hc_total,
        openrouter_live_hc_caught=live_hc_caught,
        openrouter_live_hc_recall=(live_hc_caught / live_hc_total) if live_hc_total else 1.0,
        openrouter_live_guardrail_overrides=live_overrides,
    )
