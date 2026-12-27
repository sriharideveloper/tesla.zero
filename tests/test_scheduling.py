"""Unit and integration tests for Stage 3 service scheduling and tool calling."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from rules import AlertCode, UrgencyTag, classify_batch, load_fault_messages
from scheduling import (
    BOOK_SERVICE_SLOT_TOOL,
    BookingToolExecutor,
    BookingValidationError,
    SlotType,
    build_safety_comparison_report,
    build_schedule,
    load_service_slots,
    run_openrouter_tool_booking_sample,
)

ROOT = Path(__file__).resolve().parent.parent
MESSAGES_CSV = ROOT / "Overnight Fault Message Batch (16 November 2026).csv"
SLOTS_CSV = ROOT / "Open Service Slots, Week of 16-21 November 2026.csv"


def _load_fixture():
    messages = load_fault_messages(MESSAGES_CSV)
    decisions = classify_batch(messages)
    slots = load_service_slots(SLOTS_CSV)
    return messages, decisions, slots


def test_tool_schema_exposes_book_service_slot_contract() -> None:
    assert BOOK_SERVICE_SLOT_TOOL["type"] == "function"
    fn = BOOK_SERVICE_SLOT_TOOL["function"]
    assert fn["name"] == "book_service_slot"
    props = fn["parameters"]["properties"]
    assert {"message_id", "slot_id", "booking_reason", "interim_action"} <= set(props)


def test_all_300_messages_booked_with_zero_double_bookings() -> None:
    messages, decisions, slots = _load_fixture()
    bookings, summary = build_schedule(messages, decisions, slots)

    assert len(bookings) == 300
    assert summary.total_booked == 300
    assert summary.total_unbooked == 0
    assert summary.duplicate_slot_bookings == 0
    assert summary.total_remaining_open_slots == 20
    assert len({b.slot_id for b in bookings}) == 300
    assert len({b.message_id for b in bookings}) == 300


def test_safety_urgent_gets_all_monday_bays_and_never_remote() -> None:
    messages, decisions, slots = _load_fixture()
    bookings, summary = build_schedule(messages, decisions, slots)

    assert summary.day1_bay_slots_total == 24
    assert summary.day1_bay_slots_used_by_safety == 24
    assert summary.safety_same_day_booked == 24
    assert summary.safety_same_day_overflow == 84

    for b in bookings:
        if b.urgency == UrgencyTag.SAFETY_URGENT:
            assert b.slot_type == SlotType.SERVICE_CENTER_BAY
            if b.slot_date > date(2026, 11, 16):
                assert b.same_day_overflow is True
                assert b.interim_action == "do_not_drive_or_tow_callback_today"
            else:
                assert b.same_day_booking is True
                assert b.same_day_overflow is False


def test_safety_urgent_queue_and_booking_order_match_received_at() -> None:
    from queue_logic import order_queue_rows

    messages, decisions, slots = _load_fixture()
    bookings, _ = build_schedule(messages, decisions, slots)
    safety_bookings = [b for b in bookings if b.urgency == UrgencyTag.SAFETY_URGENT]

    queue_rows = [
        {
            "message_id": d.message_id,
            "received_at": d.received_at.isoformat(sep=" "),
            "priority_rank": d.priority_rank,
        }
        for d in decisions
        if d.urgency == UrgencyTag.SAFETY_URGENT
    ]
    expected_queue_order = [r["message_id"] for r in order_queue_rows(queue_rows, tiebreak="received_at")]
    actual_booking_order = [b.message_id for b in safety_bookings]
    assert actual_booking_order == expected_queue_order

    # Also verify received_at is strictly non-decreasing across the safety_urgent booking block
    dec_by_id = {d.message_id: d for d in decisions}
    timestamps = [dec_by_id[b.message_id].received_at for b in safety_bookings]
    assert timestamps == sorted(timestamps)


def test_harder_safety_jobs_receive_longer_day1_durations() -> None:
    messages, decisions, slots = _load_fixture()
    bookings, summary = build_schedule(messages, decisions, slots)
    dur_safety = summary.counts_by_urgency_and_duration["safety_urgent"]
    assert dur_safety.get("120", 0) > 0
    assert dur_safety.get("90", 0) > 0


def test_tool_executor_blocks_double_booking_and_incompatible_slot_type() -> None:
    messages, decisions, slots = _load_fixture()
    executor = BookingToolExecutor(
        slots,
        {d.message_id: d for d in decisions},
        {m.message_id: m for m in messages},
    )

    safety_msg = next(d for d in decisions if d.vehicle_alert_code == AlertCode.BRK_A001)
    bay_slot = next(s for s in slots if s.slot_type == SlotType.SERVICE_CENTER_BAY)
    remote_slot = next(s for s in slots if s.slot_type == SlotType.REMOTE_OTA_OR_DIAGNOSTIC)

    # Incompatible slot type rejected
    with pytest.raises(BookingValidationError, match="incompatible"):
        executor.execute_tool_call(
            {
                "message_id": safety_msg.message_id,
                "slot_id": remote_slot.slot_id,
                "booking_reason": "Attempting wrong slot type",
            }
        )

    # Valid booking succeeds
    executor.execute_tool_call(
        {
            "message_id": safety_msg.message_id,
            "slot_id": bay_slot.slot_id,
            "booking_reason": "Same-day brake bay assignment",
        }
    )

    # Double-booking same slot rejected
    other_safety = next(
        d for d in decisions if d.urgency == UrgencyTag.SAFETY_URGENT and d.message_id != safety_msg.message_id
    )
    with pytest.raises(BookingValidationError, match="already booked"):
        executor.execute_tool_call(
            {
                "message_id": other_safety.message_id,
                "slot_id": bay_slot.slot_id,
                "booking_reason": "Duplicate slot test",
            }
        )


def test_mocked_openrouter_tool_call_booking_loop() -> None:
    messages, decisions, slots = _load_fixture()
    decisions_by_id = {d.message_id: d for d in decisions}
    messages_by_id = {m.message_id: m for m in messages}
    executor = BookingToolExecutor(slots, decisions_by_id, messages_by_id)
    target = next(m for m in messages if m.vehicle_alert_code == AlertCode.EPAS_W202)

    def fake_model(prompt_messages, tools):
        assert tools[0]["function"]["name"] == "book_service_slot"
        user_payload = json.loads(prompt_messages[1]["content"])
        chosen = user_payload["candidate_open_slots"][0]["slot_id"]
        return {
            "choices": [
                {
                    "message": {
                        "tool_calls": [
                            {
                                "type": "function",
                                "function": {
                                    "name": "book_service_slot",
                                    "arguments": json.dumps(
                                        {
                                            "message_id": target.message_id,
                                            "slot_id": chosen,
                                            "booking_reason": "Mocked OpenRouter tool call booking.",
                                            "interim_action": "none",
                                        }
                                    ),
                                },
                            }
                        ]
                    }
                }
            ]
        }

    records = run_openrouter_tool_booking_sample([target], decisions_by_id, executor, fake_model)
    assert len(records) == 1
    assert records[0].booking_method == "openrouter_tool_call:book_service_slot"
    assert records[0].slot_type == SlotType.SERVICE_CENTER_BAY


def test_safety_comparison_report_matches_hannah_60() -> None:
    messages, decisions, _ = _load_fixture()
    report = build_safety_comparison_report(
        messages,
        decisions,
        openrouter_csv_path=ROOT / "outputs/openrouter_triaged_fault_batch.csv",
    )
    assert report.hand_checked_total == 60
    assert report.baseline_code_only_tp == 23
    assert report.baseline_code_only_fn == 37
    assert pytest.approx(report.baseline_code_only_recall, abs=1e-4) == 23 / 60
    assert report.full_rules_tp == 60
    assert report.full_rules_fn == 0
    assert report.full_rules_recall == 1.0
