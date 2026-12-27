"""Stage 4 acceptance tests for the Morning Fault Queue page and MSG-10309."""

from __future__ import annotations

from datetime import datetime

from queue_logic import evaluate_pasted_message, load_queue_bundle, order_queue_rows
from rules import AlertCode, Channel


def test_acceptance_batch_achieves_100_percent_safety_recall() -> None:
    bundle = load_queue_bundle()
    acc = bundle["acceptance_rows"]
    assert len(acc) == 18
    hc = [r for r in acc if r["hand_checked_safety_fault"]]
    assert len(hc) == 7
    assert all(r["matches_hand_check"] for r in acc)


def test_msg_10309_hidden_tahoe_brake_fault_lands_in_safety_urgent() -> None:
    bundle = load_queue_bundle()
    res = evaluate_pasted_message(
        message_id="MSG-10309",
        received_at=datetime(2026, 12, 9, 20, 3),
        channel=Channel.MOBILE_APP,
        vehicle_model="Model Y",
        model_year=2024,
        service_center="Fremont Service Center",
        vehicle_alert_code=AlertCode.NONE,
        subject="Lovely Tahoe trip thank you",
        text=(
            "One small thing I noticed coming back down 50 is that the pedal goes further down "
            "than it used to before the car really slows, and there's a faint grinding when I come "
            "to a full stop. No rush at all, happy to come in whenever suits you."
        ),
        bundle=bundle,
        tiebreak="received_at",
    )
    dec = res["decision"]
    assert dec.urgency.value == "safety_urgent"
    assert dec.fix_path.value == "immediate_safety_escalation"
    assert "brake_pedal_soft_spongy_sinking" in dec.matched_signals
    assert "brake_grinding_at_stop" in dec.matched_signals
    assert res["same_day_overflow"] is True
    assert res["interim_action"] == "do_not_drive_or_tow_callback_today"
    # Placed inside the safety_urgent block at the top of the queue
    assert res["queue_position"] <= bundle["schedule_summary"].counts_by_urgency["safety_urgent"] + 1


def test_angry_non_safety_messages_do_not_escalate_to_safety_urgent() -> None:
    bundle = load_queue_bundle()
    by_id = {r["message_id"]: r for r in bundle["acceptance_rows"]}
    for mid in ("MSG-10301", "MSG-10305", "MSG-10312"):
        assert by_id[mid]["urgency"] == "soon", f"{mid} should be soon, not safety_urgent"
    for mid in ("MSG-10303", "MSG-10310"):
        assert by_id[mid]["urgency"] == "soon", f"{mid} should be soon"


def test_two_brake_warnings_tiebreak_puts_older_received_at_first() -> None:
    bundle = load_queue_bundle()
    ordered = order_queue_rows(bundle["acceptance_rows"], tiebreak="received_at")
    ids = [r["message_id"] for r in ordered]
    assert ordered[0]["message_id"] == "MSG-10302"  # 2026-12-09 07:41
    assert ids.index("MSG-10302") < ids.index("MSG-10316")  # 2026-12-10 17:52
    assert ids.index("MSG-10309") < ids.index("MSG-10316")  # 2026-12-09 20:03 < 12-10 17:52


def test_overflow_callback_counts_track_uncalled_called_towed() -> None:
    from queue_logic import compute_callback_counts

    overflow_ids = ["MSG-10100", "MSG-10101", "MSG-10102", "MSG-10103"]
    status_map = {
        "MSG-10100": "called",
        "MSG-10101": "towed",
        "MSG-10102": "voicemail",
        "MSG-10103": "uncalled",
    }
    counts = compute_callback_counts(status_map, overflow_ids)
    assert counts == {"uncalled": 1, "called": 1, "towed": 1, "voicemail": 1}

    # Missing IDs default to uncalled
    counts_default = compute_callback_counts({}, overflow_ids)
    assert counts_default["uncalled"] == 4
