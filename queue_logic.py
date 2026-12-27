"""Reusable queue ordering and live-message triage helpers for the Streamlit app."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any

from rules import (
    AlertCode,
    Channel,
    FaultMessage,
    UrgencyDecision,
    classify_batch,
    classify_message,
    load_fault_messages,
)
from rules.models import FIX_PATH_SLA_HOURS
from scheduling import (
    BookingToolExecutor,
    SAME_DAY_DATE,
    build_safety_comparison_report,
    build_schedule,
    job_complexity_tier,
    load_service_slots,
    preferred_slot_types,
)

ROOT = Path(__file__).resolve().parent
MESSAGES_CSV = ROOT / "Overnight Fault Message Batch (16 November 2026).csv"
SLOTS_CSV = ROOT / "Open Service Slots, Week of 16-21 November 2026.csv"
ACCEPTANCE_CSV = ROOT / "Acceptance Test Messages for the Morning Queue Page.csv"
OPENROUTER_CSV = ROOT / "outputs" / "openrouter_triaged_fault_batch.csv"


def msg_number(message_id: str) -> int:
    try:
        return int(message_id.split("-", 1)[1])
    except (IndexError, ValueError):
        return 999_999


CALLBACK_STATUS_OPTIONS: tuple[str, ...] = ("uncalled", "called", "towed", "voicemail")


def compute_callback_counts(
    status_map: dict[str, str],
    overflow_ids: list[str],
) -> dict[str, int]:
    """Count advisor callback statuses across the same-day safety overflow worklist."""
    counts = {opt: 0 for opt in CALLBACK_STATUS_OPTIONS}
    for mid in overflow_ids:
        status = status_map.get(mid, "uncalled")
        if status not in counts:
            status = "uncalled"
        counts[status] += 1
    return counts


def order_queue_rows(rows: list[dict[str, Any]], tiebreak: str = "received_at") -> list[dict[str, Any]]:
    """Order rows with safety_urgent first, then chosen same-urgency tiebreak.

    - `received_at` (recommended default): oldest waiting driver comes first (FIFO),
      so MSG-10302 (2026-12-09 07:41) appears above MSG-10316 (2026-12-10 17:52).
    - `message_id`: numerical message_id ascending.
    """
    if tiebreak == "message_id":
        return sorted(
            rows,
            key=lambda r: (r["priority_rank"], msg_number(r["message_id"]), r["received_at"]),
        )
    return sorted(
        rows,
        key=lambda r: (r["priority_rank"], r["received_at"], msg_number(r["message_id"])),
    )


def load_queue_bundle() -> dict[str, Any]:
    """Load and compute all 300 overnight messages, schedule, report, and acceptance set."""
    messages = load_fault_messages(MESSAGES_CSV)
    decisions = classify_batch(messages)
    slots = load_service_slots(SLOTS_CSV)
    bookings, schedule_summary = build_schedule(messages, decisions, slots)
    safety_report = build_safety_comparison_report(
        messages,
        decisions,
        openrouter_csv_path=OPENROUTER_CSV,
    )

    msg_by_id = {m.message_id: m for m in messages}
    dec_by_id = {d.message_id: d for d in decisions}
    booking_by_id = {b.message_id: b for b in bookings}
    booked_slot_ids = {b.slot_id for b in bookings}
    remaining_slots = [s for s in slots if s.slot_id not in booked_slot_ids]

    queue_rows: list[dict[str, Any]] = []
    for mid, msg in msg_by_id.items():
        d = dec_by_id[mid]
        b = booking_by_id[mid]
        queue_rows.append(
            {
                "message_id": mid,
                "received_at": msg.received_at.isoformat(sep=" "),
                "urgency": d.urgency.value,
                "priority_rank": d.priority_rank,
                "fix_path": d.fix_path.value,
                "vehicle_alert_code": msg.vehicle_alert_code.value,
                "channel": msg.channel.value,
                "service_center": msg.service_center,
                "vehicle_model": f"{msg.vehicle_model} ({msg.model_year})",
                "complexity_tier": b.complexity_tier.value,
                "slot_id": b.slot_id,
                "slot_date": b.slot_date.isoformat(),
                "slot_start_time": b.slot_start_time,
                "duration_minutes": b.duration_minutes,
                "slot_type": b.slot_type.value,
                "bay_id": b.bay_id,
                "technician_id": b.technician_id,
                "same_day_overflow": b.same_day_overflow,
                "interim_action": b.interim_action,
                "primary_trigger": d.triggered_rules[0].value,
                "matched_signals": ", ".join(d.matched_signals),
                "is_truncated_note": d.is_truncated_note,
                "needs_manual_review": d.needs_manual_review,
                "hand_checked_safety_fault": msg.hand_checked_safety_fault,
                "message_subject": msg.message_subject,
                "message_text": msg.message_text,
            }
        )

    acceptance_msgs = load_fault_messages(ACCEPTANCE_CSV)
    acceptance_rows: list[dict[str, Any]] = []
    for m in acceptance_msgs:
        d = classify_message(m)
        acceptance_rows.append(
            {
                "message_id": m.message_id,
                "received_at": m.received_at.isoformat(sep=" "),
                "vehicle_alert_code": m.vehicle_alert_code.value,
                "urgency": d.urgency.value,
                "priority_rank": d.priority_rank,
                "fix_path": d.fix_path.value,
                "primary_trigger": d.triggered_rules[0].value,
                "matched_signals": ", ".join(d.matched_signals),
                "hand_checked_safety_fault": m.hand_checked_safety_fault,
                "matches_hand_check": d.is_safety_fault == m.hand_checked_safety_fault,
                "channel": m.channel.value,
                "message_subject": m.message_subject,
                "message_text": m.message_text,
            }
        )

    return {
        "messages": messages,
        "decisions": decisions,
        "slots": slots,
        "remaining_slots": remaining_slots,
        "bookings": bookings,
        "queue_rows": queue_rows,
        "schedule_summary": schedule_summary,
        "safety_report": safety_report,
        "acceptance_rows": acceptance_rows,
    }


def evaluate_pasted_message(
    *,
    message_id: str,
    received_at: datetime,
    channel: Channel,
    vehicle_model: str,
    model_year: int,
    service_center: str,
    vehicle_alert_code: AlertCode,
    subject: str,
    text: str,
    bundle: dict[str, Any],
    tiebreak: str = "received_at",
) -> dict[str, Any]:
    """Classify a pasted message, compute its queue position, and recommend a slot."""
    msg = FaultMessage(
        message_id=message_id,
        received_at=received_at,
        channel=channel,
        customer_name="Live Paste Check",
        vehicle_model=vehicle_model,
        model_year=model_year,
        vin_last6="000000",
        odometer_km=25000,
        service_center=service_center,
        vehicle_alert_code=vehicle_alert_code,
        message_subject=subject.strip() or "(no subject)",
        message_text=text.strip(),
    )
    decision: UrgencyDecision = classify_message(msg)
    complexity = job_complexity_tier(msg, decision)
    allowed_types = preferred_slot_types(msg, decision)

    # Recommend from remaining open slots; if none match (e.g. bay needed for overflow safety),
    # explicitly report the earliest compatible slot & same-day overflow escalation.
    temp_executor = BookingToolExecutor(
        bundle["remaining_slots"],
        {msg.message_id: decision},
        {msg.message_id: msg},
    )
    recommended_slot = None
    slot_note = ""
    try:
        recommended_slot = temp_executor.select_best_slot(msg, decision)
    except Exception:
        all_compat = sorted(
            (s for s in bundle["slots"] if s.slot_type in allowed_types),
            key=lambda s: (s.slot_date, s.slot_start_time, s.slot_number),
        )
        if all_compat:
            slot_note = (
                "No remaining unbooked bay slot left in this week's pool; "
                "escalate for immediate same-day senior tech / emergency bay."
            )
        else:
            slot_note = "No compatible slot available; escalate to service advisor."

    # Queue position if inserted into the 300-message queue under selected tiebreak
    candidate_entry = {
        "message_id": msg.message_id,
        "received_at": msg.received_at.isoformat(sep=" "),
        "priority_rank": decision.priority_rank,
    }
    ordered_with_new = order_queue_rows(bundle["queue_rows"] + [candidate_entry], tiebreak=tiebreak)
    queue_position = next(
        idx for idx, row in enumerate(ordered_with_new, start=1) if row["message_id"] == msg.message_id
    )

    overflow = (
        decision.urgency.value == "safety_urgent"
        and (recommended_slot is None or recommended_slot.slot_date > SAME_DAY_DATE)
    )
    interim_action = "do_not_drive_or_tow_callback_today" if overflow else "none"

    return {
        "message": msg,
        "decision": decision,
        "sla": FIX_PATH_SLA_HOURS[decision.fix_path],
        "complexity_tier": complexity.value,
        "allowed_slot_types": [t.value for t in allowed_types],
        "recommended_slot": recommended_slot,
        "slot_note": slot_note,
        "same_day_overflow": overflow,
        "interim_action": interim_action,
        "queue_position": queue_position,
        "queue_total": len(ordered_with_new),
    }
