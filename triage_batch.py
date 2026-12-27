"""CLI entry point to triage the overnight fault message batch and export results."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from rules import classify_batch, load_fault_messages, summarize_results

DEFAULT_INPUT = Path("Overnight Fault Message Batch (16 November 2026).csv")
DEFAULT_OUTPUT_CSV = Path("outputs/triaged_fault_batch.csv")
DEFAULT_OUTPUT_SUMMARY = Path("outputs/summary.json")


def export_triaged_csv(decisions, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "queue_position",
        "message_id",
        "received_at",
        "channel",
        "vehicle_model",
        "service_center",
        "vehicle_alert_code",
        "urgency",
        "fix_path",
        "priority_rank",
        "is_safety_fault",
        "primary_trigger",
        "triggered_rules",
        "matched_signals",
        "is_truncated_note",
        "needs_manual_review",
        "hand_checked_safety_fault",
        "rationale",
    ]
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for pos, decision in enumerate(decisions, start=1):
            writer.writerow(
                {
                    "queue_position": pos,
                    "message_id": decision.message_id,
                    "received_at": decision.received_at.isoformat(),
                    "channel": decision.channel.value,
                    "vehicle_model": decision.vehicle_model,
                    "service_center": decision.service_center,
                    "vehicle_alert_code": decision.vehicle_alert_code.value,
                    "urgency": decision.urgency.value,
                    "fix_path": decision.fix_path.value,
                    "priority_rank": decision.priority_rank,
                    "is_safety_fault": str(decision.is_safety_fault).upper(),
                    "primary_trigger": decision.triggered_rules[0].value,
                    "triggered_rules": ";".join(r.value for r in decision.triggered_rules),
                    "matched_signals": ";".join(decision.matched_signals),
                    "is_truncated_note": str(decision.is_truncated_note).upper(),
                    "needs_manual_review": str(decision.needs_manual_review).upper(),
                    "hand_checked_safety_fault": str(decision.hand_checked_safety_fault).upper(),
                    "rationale": decision.rationale,
                }
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Triage overnight fault messages with Pydantic rules.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Path to input CSV batch")
    parser.add_argument(
        "--output-csv",
        type=Path,
        default=DEFAULT_OUTPUT_CSV,
        help="Path to write triaged queue CSV",
    )
    parser.add_argument(
        "--output-summary",
        type=Path,
        default=DEFAULT_OUTPUT_SUMMARY,
        help="Path to write summary JSON",
    )
    args = parser.parse_args()

    messages = load_fault_messages(args.input)
    decisions = classify_batch(messages)
    summary = summarize_results(decisions)

    export_triaged_csv(decisions, args.output_csv)
    args.output_summary.parent.mkdir(parents=True, exist_ok=True)
    args.output_summary.write_text(summary.model_dump_json(indent=2) + "\n", encoding="utf-8")

    print(f"Triaged {summary.total_messages} messages -> {args.output_csv}")
    print(f"Urgency counts: {summary.counts_by_urgency}")
    print(f"Fix path counts: {summary.counts_by_fix_path}")
    print(
        f"Safety breakdown: codes={summary.safety_code_count}, "
        f"hidden_text={summary.hidden_safety_count}, "
        f"thermal_hazard={summary.thermal_hazard_count}"
    )
    print(
        f"Hand-checked safety recall: {summary.hand_checked_safety_caught}/"
        f"{summary.hand_checked_safety_total} ({summary.hand_checked_safety_recall:.1%})"
    )
    if summary.missed_hand_checked_ids:
        print(f"MISSED hand-checked safety IDs: {summary.missed_hand_checked_ids}")
    print(f"Truncated advisor notes detected: {summary.truncated_note_count}")
    print(f"Summary JSON -> {args.output_summary}")


if __name__ == "__main__":
    main()
