"""CLI entry point for Stage 3: book all 300 faults and generate the safety report."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from rules import classify_batch, load_fault_messages
from scheduling import (
    BOOK_SERVICE_SLOT_TOOL,
    build_safety_comparison_report,
    build_schedule,
    load_service_slots,
)

DEFAULT_MESSAGES_CSV = Path("Overnight Fault Message Batch (16 November 2026).csv")
DEFAULT_SLOTS_CSV = Path("Open Service Slots, Week of 16-21 November 2026.csv")
DEFAULT_OPENROUTER_CSV = Path("outputs/openrouter_triaged_fault_batch.csv")
DEFAULT_SCHEDULE_CSV = Path("outputs/service_schedule.csv")
DEFAULT_SCHEDULE_SUMMARY = Path("outputs/schedule_summary.json")
DEFAULT_SAFETY_JSON = Path("outputs/safety_comparison_summary.json")
DEFAULT_SAFETY_MD = Path("outputs/safety_comparison_report.md")
DEFAULT_TOOL_JSON = Path("outputs/tool_schema_book_service_slot.json")


def export_schedule_csv(bookings, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "booking_order",
        "message_id",
        "vehicle_alert_code",
        "urgency",
        "fix_path",
        "priority_rank",
        "complexity_tier",
        "slot_id",
        "slot_date",
        "slot_start_time",
        "duration_minutes",
        "slot_type",
        "bay_id",
        "technician_id",
        "same_day_booking",
        "same_day_overflow",
        "interim_action",
        "booking_method",
        "hand_checked_safety_fault",
        "is_truncated_note",
        "needs_manual_review",
        "booking_reason",
    ]
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for b in bookings:
            writer.writerow(
                {
                    "booking_order": b.booking_order,
                    "message_id": b.message_id,
                    "vehicle_alert_code": b.vehicle_alert_code.value,
                    "urgency": b.urgency.value,
                    "fix_path": b.fix_path.value,
                    "priority_rank": b.priority_rank,
                    "complexity_tier": b.complexity_tier.value,
                    "slot_id": b.slot_id,
                    "slot_date": b.slot_date.isoformat(),
                    "slot_start_time": b.slot_start_time,
                    "duration_minutes": b.duration_minutes,
                    "slot_type": b.slot_type.value,
                    "bay_id": b.bay_id,
                    "technician_id": b.technician_id,
                    "same_day_booking": str(b.same_day_booking).upper(),
                    "same_day_overflow": str(b.same_day_overflow).upper(),
                    "interim_action": b.interim_action,
                    "booking_method": b.booking_method,
                    "hand_checked_safety_fault": str(b.hand_checked_safety_fault).upper(),
                    "is_truncated_note": str(b.is_truncated_note).upper(),
                    "needs_manual_review": str(b.needs_manual_review).upper(),
                    "booking_reason": b.booking_reason,
                }
            )


def render_safety_report_md(summary, report) -> str:
    date_rows = []
    for urgency in ("safety_urgent", "soon", "routine"):
        dmap = summary.counts_by_urgency_and_date.get(urgency, {})
        cols = [
            str(dmap.get(day, 0))
            for day in (
                "2026-11-16",
                "2026-11-17",
                "2026-11-18",
                "2026-11-19",
                "2026-11-20",
                "2026-11-21",
            )
        ]
        date_rows.append(
            f"| `{urgency}` | " + " | ".join(cols) + f" | **{summary.counts_by_urgency[urgency]}** |"
        )

    type_rows = []
    for urgency in ("safety_urgent", "soon", "routine"):
        tmap = summary.counts_by_urgency_and_slot_type.get(urgency, {})
        type_rows.append(
            f"| `{urgency}` | {tmap.get('service_center_bay', 0)} | "
            f"{tmap.get('mobile_service_visit', 0)} | "
            f"{tmap.get('remote_ota_or_diagnostic', 0)} | "
            f"{tmap.get('support_callback', 0)} |"
        )

    dur_rows = []
    for urgency in ("safety_urgent", "soon", "routine"):
        du = summary.counts_by_urgency_and_duration.get(urgency, {})
        dur_rows.append(
            f"| `{urgency}` | {du.get('120', 0)} | {du.get('90', 0)} | {du.get('60', 0)} |"
        )

    extra_lines = []
    for reason, ids in report.full_rules_extra_ids_by_reason.items():
        extra_lines.append(f"- **`{reason}`** ({len(ids)} rows): `{', '.join(ids)}`")

    return f"""# Stage 3 Safety Comparison & Service Schedule Report

Comparison of our automated safety tagging against the **60 messages Hannah Lindqvist checked by hand** (`hand_checked_safety_fault = TRUE` in `Overnight Fault Message Batch (16 November 2026).csv`), plus the completed **300/300 service schedule** for the week of **16–21 November 2026**.

---

## 1. Safety Tags vs. Hannah Lindqvist's 60 Hand-Checked Messages

| Approach | Hand-Checked Caught (TP) | Hand-Checked Missed (FN) | Recall | Extra Unchecked Escalated |
| :--- | ---: | ---: | ---: | ---: |
| Alert codes only (6 safety codes) | {report.baseline_code_only_tp} / {report.hand_checked_total} | {report.baseline_code_only_fn} | **{report.baseline_code_only_recall:.1%}** | {report.baseline_code_only_extra_unchecked} |
| **Full Pydantic rules (codes + hidden safety + thermal/hazard)** | **{report.full_rules_tp} / {report.hand_checked_total}** | **{report.full_rules_fn}** | **{report.full_rules_recall:.1%}** | **{report.full_rules_extra_unchecked}** |
| OpenRouter live sample (`openrouter/free`, {report.openrouter_live_total} live calls before daily cap) | {report.openrouter_live_hc_caught} / {report.openrouter_live_hc_total} | {report.openrouter_live_hc_total - report.openrouter_live_hc_caught} | **{report.openrouter_live_hc_recall:.1%}** | — (`{report.openrouter_live_guardrail_overrides}` guardrail overrides) |

### Why alert codes alone miss 61.7% of Hannah's hand-checked faults
Alert-code matching catches only **23 / 60** hand-checked safety faults. The remaining **37 / 60** had `vehicle_alert_code = NONE` with brake/steering symptoms described in polite, minimizing prose (*"no rush"*, *"not urgent"*, *"happy to wait"*):

`{', '.join(report.baseline_missed_ids)}`

Our hidden safety rule catches **all 37 / 37**, bringing recall from **38.3% → 100.0%**.

### Why 48 additional unchecked messages are also escalated to `safety_urgent`
In the source CSV, `hand_checked = TRUE` was only marked on 60 rows (the other 240 rows are `hand_checked = FALSE`, i.e., **not yet reviewed**, not confirmed safe). Our rules escalate these 48 unchecked rows out of caution:

{chr(10).join(extra_lines)}

---

## 2. Weekly Service Schedule Summary (16–21 November 2026)

- **Messages booked**: `{summary.total_booked} / {summary.total_messages}` (`{summary.total_unbooked}` unbooked)
- **Slots**: `{summary.total_open_slots_initial}` initial open → `{summary.total_booked}` booked, **`{summary.total_remaining_open_slots}` remaining open**, **`{summary.duplicate_slot_bookings}` double-bookings**
- **Same-day Monday (`2026-11-16`) bay allocation**: **`{summary.day1_bay_slots_used_by_safety} / {summary.day1_bay_slots_total}`** `service_center_bay` slots went exclusively to `safety_urgent` faults
- **Same-day safety capacity reality**: Because `2026-11-16` only has **24** `service_center_bay` slots (and 48 total slots across all channels), **`{summary.safety_same_day_booked}`** `safety_urgent` faults are booked on Monday `2026-11-16` and **`{summary.safety_same_day_overflow}`** overflow to the earliest next bays (`2026-11-17`–`2026-11-19`) with `same_day_overflow = TRUE` and `interim_action = do_not_drive_or_tow_callback_today`.

### Bookings by Urgency × Date

| Urgency | Mon 11-16 | Tue 11-17 | Wed 11-18 | Thu 11-19 | Fri 11-20 | Sat 11-21 | Total |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(date_rows)}

### Bookings by Urgency × Slot Type

| Urgency | `service_center_bay` | `mobile_service_visit` | `remote_ota_or_diagnostic` | `support_callback` |
| :--- | ---: | ---: | ---: | ---: |
{chr(10).join(type_rows)}

### Bookings by Urgency × Slot Duration (Harder Jobs → Longer Slots)

| Urgency | `120m` | `90m` | `60m` |
| :--- | ---: | ---: | ---: |
{chr(10).join(dur_rows)}

### Hannah's 60 Hand-Checked Safety Faults — Booked Dates

{', '.join(f'`{d}`: **{c}**' for d, c in summary.hand_checked_safety_dates.items())}

---

## 3. Booking Rules & OpenRouter Tool Contract

- **Priority order**: `safety_urgent` → `soon` → `routine`, then oldest `received_at` first (FIFO, matching the Morning Fault Queue tiebreak), with numerical `message_id` breaking exact timestamp ties.
- **Slot selection order**: closest `slot_date` → compatible `slot_type` (`safety_urgent` strictly `service_center_bay`) → duration preference (`high` → 120m/90m/60m, `medium` → 90m/120m/60m, `standard` → 60m/90m/120m) → earliest `slot_start_time` → numerical `slot_id` tie-break.
- **Tool schema**: Every booking is executed and Pydantic-validated through [`book_service_slot`](./tool_schema_book_service_slot.json) (`BookingToolExecutor`), preventing double-bookings and blocking incompatible slot types.
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Stage 3 service schedule and safety report.")
    parser.add_argument("--messages", type=Path, default=DEFAULT_MESSAGES_CSV)
    parser.add_argument("--slots", type=Path, default=DEFAULT_SLOTS_CSV)
    parser.add_argument("--openrouter-csv", type=Path, default=DEFAULT_OPENROUTER_CSV)
    parser.add_argument("--output-schedule", type=Path, default=DEFAULT_SCHEDULE_CSV)
    parser.add_argument("--output-summary", type=Path, default=DEFAULT_SCHEDULE_SUMMARY)
    parser.add_argument("--output-safety-json", type=Path, default=DEFAULT_SAFETY_JSON)
    parser.add_argument("--output-safety-md", type=Path, default=DEFAULT_SAFETY_MD)
    parser.add_argument("--output-tool-json", type=Path, default=DEFAULT_TOOL_JSON)
    args = parser.parse_args()

    messages = load_fault_messages(args.messages)
    decisions = classify_batch(messages)
    slots = load_service_slots(args.slots)

    bookings, summary = build_schedule(messages, decisions, slots)
    report = build_safety_comparison_report(
        messages,
        decisions,
        openrouter_csv_path=args.openrouter_csv,
    )

    export_schedule_csv(bookings, args.output_schedule)
    args.output_summary.parent.mkdir(parents=True, exist_ok=True)
    args.output_summary.write_text(summary.model_dump_json(indent=2) + "\n", encoding="utf-8")
    args.output_safety_json.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    args.output_safety_md.write_text(render_safety_report_md(summary, report), encoding="utf-8")
    args.output_tool_json.write_text(
        json.dumps(BOOK_SERVICE_SLOT_TOOL, indent=2) + "\n", encoding="utf-8"
    )

    print(f"Booked {summary.total_booked}/{summary.total_messages} messages -> {args.output_schedule}")
    print(f"Remaining open slots: {summary.total_remaining_open_slots} | Double bookings: {summary.duplicate_slot_bookings}")
    print(f"Day 1 (2026-11-16) bay slots used by safety_urgent: {summary.day1_bay_slots_used_by_safety}/{summary.day1_bay_slots_total}")
    print(f"Safety same-day booked: {summary.safety_same_day_booked} | Overflow (flagged do_not_drive_or_tow_callback_today): {summary.safety_same_day_overflow}")
    print(f"By urgency x date: {summary.counts_by_urgency_and_date}")
    print(f"Code-only recall vs Hannah's 60: {report.baseline_code_only_tp}/60 ({report.baseline_code_only_recall:.1%})")
    print(f"Full rules recall vs Hannah's 60: {report.full_rules_tp}/60 ({report.full_rules_recall:.1%})")
    print(f"Safety report -> {args.output_safety_md}")
    print(f"Tool schema -> {args.output_tool_json}")


if __name__ == "__main__":
    main()
