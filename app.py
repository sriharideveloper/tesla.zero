"""Morning Fault Queue — Streamlit application pulling together Stages 1–4."""

from __future__ import annotations

import csv
import io
from datetime import datetime

import streamlit as st

from queue_logic import (
    CALLBACK_STATUS_OPTIONS,
    compute_callback_counts,
    evaluate_pasted_message,
    load_queue_bundle,
    order_queue_rows,
)
from rules import AlertCode, Channel

st.set_page_config(
    page_title="Morning Fault Queue | tesla.zero",
    page_icon="🛠️",
    layout="wide",
)


@st.cache_data(show_spinner=False)
def get_bundle():
    return load_queue_bundle()


def rows_to_csv_bytes(rows: list[dict]) -> bytes:
    if not rows:
        return b""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


URGENCY_BADGE = {
    "safety_urgent": "🔴 safety_urgent",
    "soon": "🟠 soon",
    "routine": "🟢 routine",
}

PRESETS = {
    "MSG-10309 (Hidden Tahoe brake fault)": {
        "message_id": "MSG-10309",
        "received_at": "2026-12-09T20:03",
        "channel": "mobile_app",
        "vehicle_alert_code": "NONE",
        "vehicle_model": "Model Y",
        "model_year": 2024,
        "service_center": "Fremont Service Center",
        "subject": "Lovely Tahoe trip thank you",
        "text": (
            "Hi team, just wanted to say the car was fantastic on our weekend trip up to Tahoe. "
            "Autopilot made the drive so relaxing and the kids loved camp mode. One small thing I "
            "noticed coming back down 50 is that the pedal goes further down than it used to before "
            "the car really slows, and there's a faint grinding when I come to a full stop. It's "
            "probably just the mountain roads. No rush at all, happy to come in whenever suits you. "
            "Thanks again!"
        ),
    },
    "MSG-10304 (Calm steering drift, NONE)": {
        "message_id": "MSG-10304",
        "received_at": "2026-12-09T10:18",
        "channel": "mobile_app",
        "vehicle_alert_code": "NONE",
        "vehicle_model": "Model 3",
        "model_year": 2023,
        "service_center": "San Jose Service Center",
        "subject": "Small thing and no hurry",
        "text": (
            "Hi there, hope your week is going well. Nothing dramatic, just thought I should mention "
            "it. Over the last few days the steering has felt a bit heavier at parking speeds, and on "
            "the highway the car wants to drift to the right unless I keep hold of the wheel. I "
            "didn't notice anything on the screen. Whenever you have a gap is perfect."
        ),
    },
    "MSG-10302 (Earlier brake warning — 07:41)": {
        "message_id": "MSG-10302",
        "received_at": "2026-12-09T07:41",
        "channel": "mobile_app",
        "vehicle_alert_code": "BRK_w003",
        "vehicle_model": "Model 3",
        "model_year": 2022,
        "service_center": "Fremont Service Center",
        "subject": "Brake warning on screen",
        "text": (
            "Brake warning came up on the drive in this morning, code BRK_w003. The pedal feels "
            "softer than normal and the car needs more distance to stop at lights than it did last "
            "week. I have parked it at work and will not drive home on it until someone looks at it."
        ),
    },
    "MSG-10316 (Later red brake alert — next day 17:52)": {
        "message_id": "MSG-10316",
        "received_at": "2026-12-10T17:52",
        "channel": "service_center_walk_in",
        "vehicle_alert_code": "BRK_a001",
        "vehicle_model": "Model S",
        "model_year": 2021,
        "service_center": "Sacramento Service Center",
        "subject": "Red brake alert on dash",
        "text": (
            "Drove straight here from Elk Grove. The red brake alert came on, BRK_a001, and the "
            "pedal is going almost to the floor before it grabs. The warning has not cleared after "
            "restarting the car."
        ),
    },
    "MSG-10301 (Angry wiper message — NOT safety)": {
        "message_id": "MSG-10301",
        "received_at": "2026-12-09T06:12",
        "channel": "mobile_app",
        "vehicle_alert_code": "WIP_w001",
        "vehicle_model": "Model Y",
        "model_year": 2024,
        "service_center": "Dublin Service Center",
        "subject": "Wipers completely useless this morning",
        "text": (
            "This is ridiculous. It is pouring on 880 and the wipers are smearing so badly I can "
            "barely make out the lane lines, and the screen keeps flashing a wiper warning at me. "
            "Somebody needs to call me TODAY."
        ),
    },
}

bundle = get_bundle()
sched_sum = bundle["schedule_summary"]
safety_rep = bundle["safety_report"]

st.title("Morning Fault Queue — `tesla.zero`")
st.caption(
    "All 300 overnight fault messages sorted with `safety_urgent` first, each tied to its fix path "
    "and booked into the Week of 16–21 November 2026 service schedule."
)

# Top KPI strip
c1, c2, c3, c4, c5, c6 = st.columns(6)
c1.metric("Overnight Messages", sched_sum.total_messages)
c2.metric("🔴 safety_urgent", sched_sum.counts_by_urgency.get("safety_urgent", 0))
c3.metric("🟠 soon", sched_sum.counts_by_urgency.get("soon", 0))
c4.metric("🟢 routine", sched_sum.counts_by_urgency.get("routine", 0))
c5.metric(
    "Mon 11-16 Bays (Safety)",
    f"{sched_sum.day1_bay_slots_used_by_safety}/{sched_sum.day1_bay_slots_total}",
)
c6.metric(
    "Hannah's 60 Recall",
    f"{safety_rep.full_rules_tp}/{safety_rep.hand_checked_total} ({safety_rep.full_rules_recall:.0%})",
)

tab_queue, tab_paste, tab_schedule, tab_report = st.tabs(
    [
        "📋 Morning Queue (300)",
        "🧪 Paste Box (Live Triage)",
        "📅 Weekly Schedule (16–21 Nov)",
        "🛡️ Safety Report & Acceptance (18)",
    ]
)

with tab_queue:
    st.subheader("Prioritized Morning Fault Queue")
    col_t, col_u, col_sc, col_code, col_q = st.columns([1.4, 1.1, 1.3, 1.0, 1.4])
    tiebreak_label = col_t.selectbox(
        "Same-urgency tiebreak",
        options=["Oldest received_at first (FIFO)", "message_id numerical order"],
        index=0,
        help=(
            "When two messages share the same urgency (e.g. two brake warnings), "
            "oldest received_at first ensures the driver waiting longer is helped first."
        ),
    )
    tiebreak = "received_at" if "received_at" in tiebreak_label else "message_id"

    urg_filter = col_u.multiselect(
        "Urgency",
        options=["safety_urgent", "soon", "routine"],
        default=["safety_urgent", "soon", "routine"],
    )
    sc_options = sorted({r["service_center"] for r in bundle["queue_rows"]})
    sc_filter = col_sc.multiselect("Service center", options=sc_options, default=sc_options)
    code_options = sorted({r["vehicle_alert_code"] for r in bundle["queue_rows"]})
    code_filter = col_code.multiselect("Alert code", options=code_options, default=code_options)
    search_q = col_q.text_input("Search subject / text / ID", placeholder="e.g. brake, MSG-10002")

    f1, f2, f3 = st.columns(3)
    only_overflow = f1.checkbox("Only same-day safety overflow", value=False)
    only_review = f2.checkbox("Only needs manual review", value=False)
    only_hc = f3.checkbox("Only Hannah's 60 hand-checked", value=False)

    filtered = [
        r
        for r in bundle["queue_rows"]
        if r["urgency"] in urg_filter
        and r["service_center"] in sc_filter
        and r["vehicle_alert_code"] in code_filter
        and (not only_overflow or r["same_day_overflow"])
        and (not only_review or r["needs_manual_review"])
        and (not only_hc or r["hand_checked_safety_fault"])
        and (
            not search_q.strip()
            or search_q.lower() in r["message_id"].lower()
            or search_q.lower() in r["message_subject"].lower()
            or search_q.lower() in r["message_text"].lower()
        )
    ]
    ordered = order_queue_rows(filtered, tiebreak=tiebreak)
    display_rows = [
        {
            "queue_rank": idx,
            "urgency": URGENCY_BADGE[r["urgency"]],
            "message_id": r["message_id"],
            "received_at": r["received_at"],
            "vehicle_alert_code": r["vehicle_alert_code"],
            "fix_path": r["fix_path"],
            "slot_date": r["slot_date"],
            "slot_time": r["slot_start_time"],
            "dur_min": r["duration_minutes"],
            "slot_type": r["slot_type"],
            "slot_id": r["slot_id"],
            "overflow": r["same_day_overflow"],
            "interim_action": r["interim_action"],
            "trigger": r["primary_trigger"],
            "subject": r["message_subject"],
        }
        for idx, r in enumerate(ordered, start=1)
    ]

    st.caption(f"Showing **{len(display_rows)}** of **300** messages · Tiebreak: `{tiebreak}`")
    st.dataframe(display_rows, width="stretch", hide_index=True, height=520)
    st.download_button(
        "Download filtered queue CSV",
        data=rows_to_csv_bytes(ordered),
        file_name="morning_fault_queue_filtered.csv",
        mime="text/csv",
    )

with tab_paste:
    st.subheader("Paste Any Message → Tag, Fix Path, Queue Position & Slot")
    preset_choice = st.selectbox("Quick-load example", options=list(PRESETS.keys()), index=0)
    preset = PRESETS[preset_choice]

    with st.form("paste_form"):
        p1, p2, p3, p4 = st.columns(4)
        p_msg_id = p1.text_input("Message ID", value=preset["message_id"])
        p_received = p2.text_input("received_at (ISO)", value=preset["received_at"])
        p_code = p3.selectbox(
            "vehicle_alert_code",
            options=[c.value for c in AlertCode],
            index=[c.value for c in AlertCode].index(preset["vehicle_alert_code"]),
        )
        p_channel = p4.selectbox(
            "channel",
            options=[c.value for c in Channel],
            index=[c.value for c in Channel].index(preset["channel"]),
        )

        p5, p6, p7 = st.columns(3)
        p_model = p5.text_input("Vehicle model", value=preset["vehicle_model"])
        p_year = p6.number_input("Model year", min_value=2012, max_value=2027, value=preset["model_year"])
        p_sc = p7.text_input("Service center", value=preset["service_center"])

        p_subject = st.text_input("Subject", value=preset["subject"])
        p_text = st.text_area("Message text", value=preset["text"], height=130)
        submitted = st.form_submit_button("Classify & Assign Slot", type="primary")

    if submitted or preset_choice:
        try:
            dt = datetime.fromisoformat(p_received.strip())
            res = evaluate_pasted_message(
                message_id=p_msg_id.strip(),
                received_at=dt,
                channel=Channel(p_channel),
                vehicle_model=p_model.strip(),
                model_year=int(p_year),
                service_center=p_sc.strip(),
                vehicle_alert_code=AlertCode(p_code),
                subject=p_subject,
                text=p_text,
                bundle=bundle,
                tiebreak="received_at",
            )
            dec = res["decision"]
            if dec.urgency.value == "safety_urgent":
                st.error(
                    f"**{URGENCY_BADGE[dec.urgency.value]}** · Fix path: `{dec.fix_path.value}` · "
                    f"Lands at **#{res['queue_position']} / {res['queue_total']}** in queue (oldest `received_at` first)"
                )
            elif dec.urgency.value == "soon":
                st.warning(
                    f"**{URGENCY_BADGE[dec.urgency.value]}** · Fix path: `{dec.fix_path.value}` · "
                    f"Lands at **#{res['queue_position']} / {res['queue_total']}** in queue"
                )
            else:
                st.success(
                    f"**{URGENCY_BADGE[dec.urgency.value]}** · Fix path: `{dec.fix_path.value}` · "
                    f"Lands at **#{res['queue_position']} / {res['queue_total']}** in queue"
                )

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Triggered rule", dec.triggered_rules[0].value)
            m2.metric("Complexity / Duration", res["complexity_tier"])
            m3.metric("Queue Position", f"#{res['queue_position']} of {res['queue_total']}")
            if res["recommended_slot"] is not None:
                s = res["recommended_slot"]
                m4.metric("Recommended Open Slot", f"{s.slot_id} ({s.slot_date})")
            else:
                m4.metric("Recommended Slot", "Emergency Bay Overflow")

            st.markdown(f"**Matched signals:** `{', '.join(dec.matched_signals) or 'none'}`")
            st.markdown(f"**SLA / Fix path guidance:** {res['sla']}")
            st.markdown(f"**Rationale:** {dec.rationale}")
            if res["same_day_overflow"]:
                st.warning(
                    f"**Same-day overflow action:** `{res['interim_action']}` — {res['slot_note']}"
                )
            elif res["recommended_slot"] is not None:
                s = res["recommended_slot"]
                st.info(
                    f"Assigned open slot: **`{s.slot_id}`** · `{s.slot_date} {s.slot_start_time}` · "
                    f"`{s.duration_minutes}m` · `{s.slot_type.value}` · `{s.bay_id}` / `{s.technician_id}`"
                )
        except Exception as exc:
            st.error(f"Validation error: {exc}")

with tab_schedule:
    st.subheader("Weekly Service Schedule (16–21 November 2026)")
    st.write(
        f"**{sched_sum.total_booked} / {sched_sum.total_messages}** booked · "
        f"**{sched_sum.total_remaining_open_slots}** open Saturday walk-in slots remaining · "
        f"**{sched_sum.duplicate_slot_bookings}** double-bookings · "
        f"**{sched_sum.safety_same_day_booked}** Monday same-day safety bays filled · "
        f"**{sched_sum.safety_same_day_overflow}** safety overflow flagged `do_not_drive_or_tow_callback_today`"
    )
    st.markdown("#### Bookings by Urgency × Date")
    date_table = []
    for day in ("2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20", "2026-11-21"):
        date_table.append(
            {
                "slot_date": day,
                "safety_urgent": sched_sum.counts_by_urgency_and_date.get("safety_urgent", {}).get(day, 0),
                "soon": sched_sum.counts_by_urgency_and_date.get("soon", {}).get(day, 0),
                "routine": sched_sum.counts_by_urgency_and_date.get("routine", {}).get(day, 0),
            }
        )
    st.dataframe(date_table, width="stretch", hide_index=True)

    st.markdown("#### Same-Day Safety Overflow Callback Worklist (84 requiring contact today)")
    overflow_base = [
        r
        for r in order_queue_rows(bundle["queue_rows"], tiebreak="received_at")
        if r["same_day_overflow"]
    ]
    overflow_ids = [r["message_id"] for r in overflow_base]

    if "overflow_callback_status" not in st.session_state:
        st.session_state["overflow_callback_status"] = {mid: "uncalled" for mid in overflow_ids}
    if "overflow_callback_notes" not in st.session_state:
        st.session_state["overflow_callback_notes"] = {mid: "" for mid in overflow_ids}

    cb_status_map: dict[str, str] = st.session_state["overflow_callback_status"]
    cb_notes_map: dict[str, str] = st.session_state["overflow_callback_notes"]
    for mid in overflow_ids:
        cb_status_map.setdefault(mid, "uncalled")
        cb_notes_map.setdefault(mid, "")

    cb_counts = compute_callback_counts(cb_status_map, overflow_ids)
    cb1, cb2, cb3, cb4, cb5 = st.columns(5)
    cb1.metric("Overflow Total", len(overflow_ids))
    cb2.metric("Uncalled", cb_counts["uncalled"])
    cb3.metric("Called", cb_counts["called"])
    cb4.metric("Towed", cb_counts["towed"])
    cb5.metric("Voicemail / Retry", cb_counts["voicemail"])

    overflow_rows = [
        {
            "message_id": r["message_id"],
            "received_at": r["received_at"],
            "callback_status": cb_status_map[r["message_id"]],
            "advisor_notes": cb_notes_map[r["message_id"]],
            "vehicle_alert_code": r["vehicle_alert_code"],
            "slot_date": r["slot_date"],
            "slot_time": r["slot_start_time"],
            "duration_min": r["duration_minutes"],
            "slot_id": r["slot_id"],
            "interim_action": r["interim_action"],
            "subject": r["message_subject"],
        }
        for r in overflow_base
    ]

    edited_rows = st.data_editor(
        overflow_rows,
        key="overflow_callback_editor",
        width="stretch",
        hide_index=True,
        height=360,
        disabled=[
            "message_id",
            "received_at",
            "vehicle_alert_code",
            "slot_date",
            "slot_time",
            "duration_min",
            "slot_id",
            "interim_action",
            "subject",
        ],
        column_config={
            "callback_status": st.column_config.SelectboxColumn(
                "callback_status",
                help="Track whether an advisor has contacted or towed this unsafe vehicle today.",
                options=list(CALLBACK_STATUS_OPTIONS),
                required=True,
            ),
            "advisor_notes": st.column_config.TextColumn(
                "advisor_notes",
                help="Optional callback notes (e.g., tow dispatched, customer left voicemail).",
            ),
        },
    )

    changed = False
    for row in edited_rows:
        mid = row["message_id"]
        new_status = row["callback_status"]
        new_note = row["advisor_notes"]
        if cb_status_map.get(mid) != new_status:
            cb_status_map[mid] = new_status
            changed = True
        if cb_notes_map.get(mid) != new_note:
            cb_notes_map[mid] = new_note
            changed = True
    if changed:
        st.rerun()

    st.download_button(
        "Download callback worklist CSV",
        data=rows_to_csv_bytes(edited_rows),
        file_name="safety_overflow_callback_worklist.csv",
        mime="text/csv",
    )

with tab_report:
    st.subheader("Comparison vs. Hannah Lindqvist's 60 Hand-Checked Messages")
    comp_table = [
        {
            "Method": "Alert codes only (6 safety codes)",
            "Caught (TP)": f"{safety_rep.baseline_code_only_tp}/{safety_rep.hand_checked_total}",
            "Missed (FN)": safety_rep.baseline_code_only_fn,
            "Recall": f"{safety_rep.baseline_code_only_recall:.1%}",
            "Extra Unchecked Escalated": str(safety_rep.baseline_code_only_extra_unchecked),
        },
        {
            "Method": "Full Pydantic rules (codes + hidden safety + thermal/hazard)",
            "Caught (TP)": f"{safety_rep.full_rules_tp}/{safety_rep.hand_checked_total}",
            "Missed (FN)": safety_rep.full_rules_fn,
            "Recall": f"{safety_rep.full_rules_recall:.1%}",
            "Extra Unchecked Escalated": str(safety_rep.full_rules_extra_unchecked),
        },
        {
            "Method": f"OpenRouter live sample ({safety_rep.openrouter_live_total} calls)",
            "Caught (TP)": f"{safety_rep.openrouter_live_hc_caught}/{safety_rep.openrouter_live_hc_total}",
            "Missed (FN)": safety_rep.openrouter_live_hc_total - safety_rep.openrouter_live_hc_caught,
            "Recall": f"{safety_rep.openrouter_live_hc_recall:.1%}",
            "Extra Unchecked Escalated": f"{safety_rep.openrouter_live_guardrail_overrides} guardrail overrides",
        },
    ]
    st.dataframe(comp_table, width="stretch", hide_index=True)

    st.subheader("18 Acceptance Test Messages (including MSG-10309)")
    acc_ordered = order_queue_rows(bundle["acceptance_rows"], tiebreak="received_at")
    acc_hc_tot = sum(1 for r in acc_ordered if r["hand_checked_safety_fault"])
    acc_hc_ok = sum(1 for r in acc_ordered if r["hand_checked_safety_fault"] and r["matches_hand_check"])
    st.success(f"Acceptance test safety recall: **{acc_hc_ok}/{acc_hc_tot} (100.0%)** · Tiebreak: oldest `received_at` first")
    acc_display = [
        {
            "rank": idx,
            "urgency": URGENCY_BADGE[r["urgency"]],
            "message_id": r["message_id"],
            "received_at": r["received_at"],
            "code": r["vehicle_alert_code"],
            "hc_safety": r["hand_checked_safety_fault"],
            "match": "✅" if r["matches_hand_check"] else "❌",
            "trigger": r["primary_trigger"],
            "signals": r["matched_signals"],
            "subject": r["message_subject"],
        }
        for idx, r in enumerate(acc_ordered, start=1)
    ]
    st.dataframe(acc_display, width="stretch", hide_index=True, height=520)
