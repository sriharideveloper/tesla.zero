"""Unit and integration tests for the Pydantic fault urgency rules."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from rules import (
    AlertCode,
    Channel,
    DEFAULT_RULE_CONFIG,
    FaultMessage,
    FixPath,
    RuleConfig,
    RuleTrigger,
    UrgencyDecision,
    UrgencyTag,
    classify_batch,
    classify_message,
    load_fault_messages,
    summarize_results,
)

BATCH_CSV = Path(__file__).resolve().parent.parent / "Overnight Fault Message Batch (16 November 2026).csv"


def _make_message(
    *,
    message_id: str = "MSG-99999",
    alert_code: AlertCode = AlertCode.NONE,
    subject: str = "quick question",
    text: str = "Just checking in about my car.",
) -> FaultMessage:
    return FaultMessage(
        message_id=message_id,
        received_at=datetime(2026, 11, 16, 1, 0, 0),
        channel=Channel.MOBILE_APP,
        customer_name="Test Driver",
        vehicle_model="Model 3",
        model_year=2024,
        vin_last6="123456",
        odometer_km=12000,
        service_center="Fremont Service Center",
        vehicle_alert_code=alert_code,
        message_subject=subject,
        message_text=text,
    )


def test_load_and_validate_entire_batch() -> None:
    messages = load_fault_messages(BATCH_CSV)
    assert len(messages) == 300
    assert len({m.vehicle_alert_code for m in messages}) == 11


def test_safety_alert_codes_are_exact_six() -> None:
    expected = {
        AlertCode.BRK_A001,
        AlertCode.BRK_W003,
        AlertCode.ABS_W002,
        AlertCode.ESP_W003,
        AlertCode.EPAS_W202,
        AlertCode.EPAS_A191,
    }
    assert DEFAULT_RULE_CONFIG.safety_alert_codes == expected
    for code in expected:
        decision = classify_message(_make_message(alert_code=code))
        assert decision.urgency == UrgencyTag.SAFETY_URGENT
        assert decision.fix_path == FixPath.IMMEDIATE_SAFETY_ESCALATION
        assert RuleTrigger.SAFETY_ALERT_CODE in decision.triggered_rules


def test_batch_achieves_perfect_hand_checked_safety_recall() -> None:
    messages = load_fault_messages(BATCH_CSV)
    decisions = classify_batch(messages)
    summary = summarize_results(decisions)

    assert summary.total_messages == 300
    assert summary.safety_code_count == 64
    assert summary.hand_checked_safety_total == 60
    assert summary.hand_checked_safety_caught == 60
    assert summary.hand_checked_safety_recall == 1.0
    assert summary.missed_hand_checked_ids == []


def test_queue_ordering_places_all_safety_urgent_first() -> None:
    messages = load_fault_messages(BATCH_CSV)
    decisions = classify_batch(messages)
    ranks = [d.priority_rank for d in decisions]
    assert ranks == sorted(ranks)
    assert decisions[0].urgency == UrgencyTag.SAFETY_URGENT
    assert decisions[-1].urgency == UrgencyTag.ROUTINE


def test_hidden_safety_rule_ignores_polite_minimizing_language() -> None:
    msg = _make_message(
        subject="pedal feels soft lately",
        text=(
            "No rush at all, sorry to bother you. The brake pedal sinks a bit further "
            "before it bites. Happy to wait for whatever slot suits you."
        ),
    )
    decision = classify_message(msg)
    assert decision.urgency == UrgencyTag.SAFETY_URGENT
    assert decision.fix_path == FixPath.IMMEDIATE_SAFETY_ESCALATION
    assert RuleTrigger.HIDDEN_SAFETY_SYMPTOM in decision.triggered_rules


def test_hidden_safety_rule_catches_unchecked_none_brake_and_steering_rows() -> None:
    messages = {m.message_id: m for m in load_fault_messages(BATCH_CSV)}
    for mid in ("MSG-10006", "MSG-10112", "MSG-10176", "MSG-10185"):
        decision = classify_message(messages[mid])
        assert decision.urgency == UrgencyTag.SAFETY_URGENT, f"{mid} should be safety_urgent"
        assert RuleTrigger.HIDDEN_SAFETY_SYMPTOM in decision.triggered_rules


def test_thermal_and_burn_hazards_escalate_to_safety_urgent() -> None:
    messages = {m.message_id: m for m in load_fault_messages(BATCH_CSV)}
    for mid in ("MSG-10090", "MSG-10147", "MSG-10267"):
        decision = classify_message(messages[mid])
        assert decision.urgency == UrgencyTag.SAFETY_URGENT, f"{mid} should be safety_urgent"
        assert RuleTrigger.HAZARD_OR_THERMAL_RISK in decision.triggered_rules


def test_wiper_grinding_decoys_are_not_safety_urgent() -> None:
    messages = {m.message_id: m for m in load_fault_messages(BATCH_CSV)}
    decoy_ids = (
        "MSG-10001",
        "MSG-10051",
        "MSG-10099",
        "MSG-10166",
        "MSG-10182",
        "MSG-10210",
        "MSG-10225",
        "MSG-10242",
        "MSG-10252",
        "MSG-10288",
    )
    for mid in decoy_ids:
        decision = classify_message(messages[mid])
        assert decision.urgency != UrgencyTag.SAFETY_URGENT, (
            f"Wiper decoy {mid} wrongly flagged safety_urgent: {decision.matched_signals}"
        )


def test_reassurance_clauses_do_not_trigger_safety_urgent() -> None:
    messages = {m.message_id: m for m in load_fault_messages(BATCH_CSV)}
    for mid in ("MSG-10074", "MSG-10095", "MSG-10138", "MSG-10192", "MSG-10222", "MSG-10283"):
        decision = classify_message(messages[mid])
        assert decision.urgency != UrgencyTag.SAFETY_URGENT, (
            f"{mid} wrongly flagged safety_urgent: {decision.matched_signals}"
        )


def test_pydantic_invariants_reject_invalid_configs_and_decisions() -> None:
    with pytest.raises(ValidationError):
        RuleConfig(safety_alert_codes=frozenset({AlertCode.NONE}))

    with pytest.raises(ValidationError):
        RuleConfig(
            safety_alert_codes=frozenset({AlertCode.BRK_A001}),
            non_safety_alert_codes=frozenset({AlertCode.BRK_A001}),
        )

    with pytest.raises(ValidationError):
        UrgencyDecision(
            message_id="MSG-10001",
            received_at=datetime(2026, 11, 16, 1, 0, 0),
            channel=Channel.EMAIL,
            vehicle_model="Model 3",
            service_center="Fremont Service Center",
            vehicle_alert_code=AlertCode.BRK_A001,
            urgency=UrgencyTag.SAFETY_URGENT,
            fix_path=FixPath.STANDARD_QUEUE_BOOKING,  # mismatched fix path
            priority_rank=1,
            is_safety_fault=True,
            triggered_rules=[RuleTrigger.SAFETY_ALERT_CODE],
            rationale="Mismatch test",
        )
