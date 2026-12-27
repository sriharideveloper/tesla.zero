"""Sort overnight fault messages using OpenRouter (one API call per message).

Reads:
- `OR_API_KEY` (or configured `api_key_env_var`) from environment variables or a local `.env`
  file (never hardcoded and never printed or written to output files).
- Model ID and API settings from `config.json` (never hardcoded in source code).

Safety & reliability:
- Validates every OpenRouter JSON reply with Pydantic v2 (`LLMClassification`).
- Reuses deterministic rules from `rules/` as a safety guardrail so a free LLM cannot
  downgrade a safety alert code or hidden safety fault.
- Retries transient errors (HTTP 429 / 5xx / network timeouts) with exponential backoff.
- Saves incremental JSONL checkpoints per `message_id` so interrupted runs resume cleanly.
- On invalid JSON or repeated API errors, logs a sanitized error and falls back to the
  deterministic classifier with `needs_manual_review = True` (never drops a message).
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from rules import (
    DEFAULT_RULE_CONFIG,
    FaultMessage,
    FixPath,
    RuleTrigger,
    URGENCY_FIX_PATH_MAP,
    URGENCY_PRIORITY_RANK_MAP,
    UrgencyTag,
    classify_message,
    load_fault_messages,
)

DEFAULT_CONFIG_PATH = Path("config.json")
DEFAULT_INPUT_CSV = Path("Overnight Fault Message Batch (16 November 2026).csv")
DEFAULT_CHECKPOINT_PATH = Path("outputs/openrouter_checkpoint.jsonl")
DEFAULT_OUTPUT_CSV = Path("outputs/openrouter_triaged_fault_batch.csv")
DEFAULT_OUTPUT_SUMMARY = Path("outputs/openrouter_summary.json")

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)
_JSON_OBJECT_RE = re.compile(r"\{.*\}", re.DOTALL)

SYSTEM_PROMPT = """You are an EV service triage classifier sorting overnight fault messages into one of three urgency tags, each bound 1:1 to a fix path:
- safety_urgent -> immediate_safety_escalation
- soon -> priority_service_booking
- routine -> standard_queue_booking

Rules:
1. Safety alert codes (ALWAYS safety_urgent):
   BRK_a001, BRK_w003, ABS_w002, ESP_w003, EPAS_w202, EPAS_a191.
2. Hidden safety rule (ALWAYS safety_urgent even when vehicle_alert_code is NONE or non-safety):
   Ignore polite or minimizing language ("no rush", "not urgent", "sorry to bother you", "happy to wait").
   Flag as safety_urgent when subject or text reports:
   - Brake/pedal degradation (soft, spongy, sinking, long, low, floor-dropping, grabby pedal, longer stops, grinding when stopping/at lights/through the brake pedal).
   - Steering/directional control issues (pulling, tugging, drifting left/right especially when braking/stopping, heavy/stiff/catching/jerking/loose steering, highway steering wobble/shimmy).
   - Stability/traction loss (wheels locking, sliding wide).
   - Thermal/burn/coolant hazards (burnt smell or coolant smell from vents, seat heater stuck too hot to sit on).
3. Decoy & reassurance guards (do NOT falsely escalate to safety_urgent):
   - Wiper-arm grinding noise / "sounds like something is about to snap" about wipers parking is NOT a brake fault.
   - Explicit reassurances like "brakes feel normal and steering is fine" are NOT safety faults.
4. soon -> priority_service_booking:
   Wipers stopping/stuck mid-sweep or streaking across driver eyeline, rear camera freezing, screen rebooting while driving, charge port latch/cable stuck (CP_a004), HVAC heat cuts out / no heat, TPMS tyre pressure warnings, suspension clunks/bounce, wheel bearing hum, key card failure, door handle sticking, charging stopped/halved, or clipped advisor notes where safety cannot be ruled out.
5. routine -> standard_queue_booking:
   Minor rattles, wiper squeaks/chatter/parking noise not blocking view, washer fluid usage, slow heater warm-up, app login loops, slow phone key, delivery/profile questions, range questions.

Respond with ONLY a single JSON object (no markdown commentary) with these exact keys:
{
  "urgency": "safety_urgent" | "soon" | "routine",
  "fix_path": "immediate_safety_escalation" | "priority_service_booking" | "standard_queue_booking",
  "is_safety_fault": true | false,
  "reason": "<one concise sentence>"
}"""


class OpenRouterConfig(BaseModel):
    """Validated OpenRouter client configuration loaded from config.json."""

    model_config = ConfigDict(frozen=True)

    model: str = Field(min_length=1)
    base_url: str = Field(min_length=1)
    api_key_env_var: str = Field(default="OR_API_KEY", min_length=1)
    timeout_seconds: float = Field(default=30.0, gt=0, le=300)
    max_retries: int = Field(default=3, ge=0, le=10)
    retry_backoff_seconds: float = Field(default=1.5, ge=0, le=60)
    request_delay_seconds: float = Field(default=0.25, ge=0, le=30)
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    max_tokens: int = Field(default=400, ge=64, le=4096)
    reasoning_enabled: bool | None = None
    http_referer: str = ""
    app_title: str = "tesla.zero fault urgency sorter"


class LLMClassification(BaseModel):
    """Strict Pydantic schema for the JSON object returned by OpenRouter."""

    model_config = ConfigDict(frozen=True)

    urgency: UrgencyTag
    fix_path: FixPath
    is_safety_fault: bool
    reason: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_mapping(self) -> "LLMClassification":
        expected_fix = URGENCY_FIX_PATH_MAP[self.urgency]
        if self.fix_path != expected_fix:
            raise ValueError(
                f"urgency={self.urgency.value!r} requires fix_path={expected_fix.value!r}, "
                f"got {self.fix_path.value!r}"
            )
        expected_safety = self.urgency == UrgencyTag.SAFETY_URGENT
        if self.is_safety_fault != expected_safety:
            raise ValueError(
                f"is_safety_fault must be {expected_safety} for urgency={self.urgency.value!r}"
            )
        return self


class SortedMessageRecord(BaseModel):
    """Checkpoint and final export record combining LLM result + safety guardrails."""

    model_config = ConfigDict(frozen=True)

    message_id: str
    received_at: str
    channel: str
    vehicle_model: str
    service_center: str
    vehicle_alert_code: str
    model_used: str
    urgency: UrgencyTag
    fix_path: FixPath
    priority_rank: int = Field(ge=1, le=3)
    is_safety_fault: bool
    llm_urgency: str | None = None
    llm_reason: str | None = None
    deterministic_urgency: UrgencyTag
    deterministic_triggers: list[RuleTrigger]
    guardrail_overrode_llm: bool = False
    fallback_used: bool = False
    needs_manual_review: bool = False
    hand_checked_safety_fault: bool = False
    error_message: str | None = None


class OpenRouterSummary(BaseModel):
    """Aggregate audit summary for an OpenRouter batch sorting run."""

    model_used: str
    total_messages: int = Field(ge=0)
    counts_by_urgency: dict[str, int]
    counts_by_fix_path: dict[str, int]
    llm_success_count: int = Field(ge=0)
    fallback_count: int = Field(ge=0)
    guardrail_override_count: int = Field(ge=0)
    llm_agreement_with_rules_count: int = Field(ge=0)
    manual_review_count: int = Field(ge=0)
    hand_checked_safety_total: int = Field(ge=0)
    hand_checked_safety_caught: int = Field(ge=0)
    hand_checked_safety_recall: float = Field(ge=0.0, le=1.0)
    missed_hand_checked_ids: list[str] = Field(default_factory=list)


HttpPostFn = Callable[[str, dict[str, str], dict[str, Any], float], dict[str, Any]]


def load_config(config_path: str | Path = DEFAULT_CONFIG_PATH) -> OpenRouterConfig:
    """Load and validate OpenRouter configuration from config.json."""
    raw = json.loads(Path(config_path).read_text(encoding="utf-8"))
    section = raw["openrouter"] if isinstance(raw, dict) and "openrouter" in raw else raw
    return OpenRouterConfig.model_validate(section)


def _read_dotenv_value(env_var: str, dotenv_path: Path = Path(".env")) -> str | None:
    if not dotenv_path.exists():
        return None
    for line in dotenv_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, val = stripped.split("=", 1)
        if key.strip() == env_var:
            return val.strip().strip('"').strip("'")
    return None


def get_api_key(config: OpenRouterConfig, dotenv_path: Path = Path(".env")) -> str:
    """Load the OpenRouter API key from environment or local .env without logging it."""
    key = os.environ.get(config.api_key_env_var) or _read_dotenv_value(
        config.api_key_env_var, dotenv_path=dotenv_path
    )
    if not key or not key.strip():
        raise RuntimeError(
            f"Missing API key: set {config.api_key_env_var} in your environment "
            f"or local .env file before running this script."
        )
    return key.strip()


def sanitize_error(message: str, api_key: str) -> str:
    """Ensure the secret API key never appears in logs, checkpoints, or error strings."""
    cleaned = str(message)
    if api_key:
        cleaned = cleaned.replace(api_key, "[REDACTED]")
    return cleaned[:400]


def build_user_prompt(msg: FaultMessage) -> str:
    """Format one fault message into a concise classification prompt."""
    return (
        f"message_id: {msg.message_id}\n"
        f"vehicle_model: {msg.vehicle_model} ({msg.model_year})\n"
        f"channel: {msg.channel.value}\n"
        f"vehicle_alert_code: {msg.vehicle_alert_code.value}\n"
        f"subject: {msg.message_subject}\n"
        f"message: {msg.message_text}\n"
    )


def build_request_payload(
    msg: FaultMessage,
    config: OpenRouterConfig,
    *,
    force_include_reasoning: bool = False,
) -> dict[str, Any]:
    """Build the OpenRouter chat-completions payload for one message."""
    payload: dict[str, Any] = {
        "model": config.model,
        "temperature": config.temperature,
        "max_tokens": 1200 if force_include_reasoning else config.max_tokens,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_prompt(msg)},
        ],
    }
    if config.reasoning_enabled is False and not force_include_reasoning:
        payload["reasoning"] = {"enabled": False}
    return payload


def extract_json_object(content: str) -> str:
    """Extract a JSON object string from raw model output (handles ```json fences)."""
    stripped = content.strip()
    fence_match = _JSON_FENCE_RE.search(stripped)
    if fence_match:
        stripped = fence_match.group(1).strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        return stripped
    obj_match = _JSON_OBJECT_RE.search(stripped)
    if obj_match:
        return obj_match.group(0)
    raise ValueError("Model response did not contain a JSON object.")


def parse_llm_response(response_json: dict[str, Any]) -> LLMClassification:
    """Extract and Pydantic-validate the LLM classification from an OpenRouter response."""
    choices = response_json.get("choices")
    if not choices or not isinstance(choices, list):
        raise ValueError("OpenRouter response missing 'choices' list.")
    message = choices[0].get("message", {})
    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("OpenRouter response missing text content.")
    parsed = json.loads(extract_json_object(content))
    return LLMClassification.model_validate(parsed)


def default_http_post(
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    timeout_seconds: float,
) -> dict[str, Any]:
    """POST JSON using Python stdlib urllib (no third-party HTTP dependency required)."""
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=timeout_seconds) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _is_retryable_error(exc: Exception) -> bool:
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code == 429 or 500 <= exc.code < 600
    if isinstance(exc, (urllib.error.URLError, TimeoutError)):
        return True
    return False


class DailyQuotaExceededError(RuntimeError):
    """Raised when OpenRouter returns a daily free-tier request cap error."""


def _read_http_error_body(exc: urllib.error.HTTPError) -> str:
    try:
        return exc.read().decode("utf-8", errors="replace")[:300]
    except Exception:  # noqa: BLE001
        return ""


def call_openrouter_for_message(
    msg: FaultMessage,
    config: OpenRouterConfig,
    api_key: str,
    *,
    http_post: HttpPostFn = default_http_post,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> tuple[LLMClassification | None, str | None, str]:
    """Make one OpenRouter call for a single message with retry + backoff.

    Returns `(classification, sanitized_error, model_used)`.
    """
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    if config.http_referer:
        headers["HTTP-Referer"] = config.http_referer
    if config.app_title:
        headers["X-Title"] = config.app_title

    force_include_reasoning = False
    last_error: str | None = None

    for attempt in range(config.max_retries + 1):
        payload = build_request_payload(
            msg,
            config,
            force_include_reasoning=force_include_reasoning,
        )
        try:
            response_json = http_post(
                config.base_url,
                headers,
                payload,
                config.timeout_seconds,
            )
            model_used = str(response_json.get("model") or config.model)
            classification = parse_llm_response(response_json)
            return classification, None, model_used
        except (ValidationError, json.JSONDecodeError, ValueError) as exc:
            # Invalid model output is recorded without losing the row.
            last_error = sanitize_error(f"invalid_llm_output: {exc}", api_key)
            if attempt < config.max_retries:
                sleep_fn(config.retry_backoff_seconds * (2**attempt))
                continue
            return None, last_error, config.model
        except urllib.error.HTTPError as exc:
            body = _read_http_error_body(exc)
            detail = f"HTTPError {exc.code}: {exc.reason}"
            if body:
                detail = f"{detail} | {body}"
            last_error = sanitize_error(detail, api_key)
            if exc.code == 429 and "free-models-per-day" in body.lower():
                raise DailyQuotaExceededError(last_error) from exc
            if (
                exc.code == 400
                and "reasoning is mandatory" in body.lower()
                and not force_include_reasoning
                and attempt < config.max_retries
            ):
                force_include_reasoning = True
                continue
            if attempt < config.max_retries and _is_retryable_error(exc):
                sleep_fn(config.retry_backoff_seconds * (2**attempt))
                continue
            return None, last_error, config.model
        except Exception as exc:  # noqa: BLE001
            last_error = sanitize_error(f"{type(exc).__name__}: {exc}", api_key)
            if attempt < config.max_retries and _is_retryable_error(exc):
                sleep_fn(config.retry_backoff_seconds * (2**attempt))
                continue
            return None, last_error, config.model

    return None, last_error or "unknown_error", config.model


def classify_message_with_openrouter(
    msg: FaultMessage,
    config: OpenRouterConfig,
    api_key: str,
    *,
    http_post: HttpPostFn = default_http_post,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> SortedMessageRecord:
    """Classify one message via OpenRouter, enforced by deterministic safety guardrails."""
    det = classify_message(msg, config=DEFAULT_RULE_CONFIG)
    llm_result, error_msg, model_used = call_openrouter_for_message(
        msg,
        config,
        api_key,
        http_post=http_post,
        sleep_fn=sleep_fn,
    )

    if llm_result is None:
        return SortedMessageRecord(
            message_id=msg.message_id,
            received_at=msg.received_at.isoformat(),
            channel=msg.channel.value,
            vehicle_model=msg.vehicle_model,
            service_center=msg.service_center,
            vehicle_alert_code=msg.vehicle_alert_code.value,
            model_used=model_used,
            urgency=det.urgency,
            fix_path=det.fix_path,
            priority_rank=det.priority_rank,
            is_safety_fault=det.is_safety_fault,
            llm_urgency=None,
            llm_reason=None,
            deterministic_urgency=det.urgency,
            deterministic_triggers=det.triggered_rules,
            guardrail_overrode_llm=False,
            fallback_used=True,
            needs_manual_review=True,
            hand_checked_safety_fault=msg.hand_checked_safety_fault,
            error_message=error_msg,
        )

    # Guardrail: never allow an LLM reply to downgrade a deterministic safety_urgent fault.
    guardrail_override = (
        det.urgency == UrgencyTag.SAFETY_URGENT
        and llm_result.urgency != UrgencyTag.SAFETY_URGENT
    )
    final_urgency = det.urgency if guardrail_override else llm_result.urgency
    final_fix_path = URGENCY_FIX_PATH_MAP[final_urgency]
    final_rank = URGENCY_PRIORITY_RANK_MAP[final_urgency]

    return SortedMessageRecord(
        message_id=msg.message_id,
        received_at=msg.received_at.isoformat(),
        channel=msg.channel.value,
        vehicle_model=msg.vehicle_model,
        service_center=msg.service_center,
        vehicle_alert_code=msg.vehicle_alert_code.value,
        model_used=model_used,
        urgency=final_urgency,
        fix_path=final_fix_path,
        priority_rank=final_rank,
        is_safety_fault=(final_urgency == UrgencyTag.SAFETY_URGENT),
        llm_urgency=llm_result.urgency.value,
        llm_reason=llm_result.reason,
        deterministic_urgency=det.urgency,
        deterministic_triggers=det.triggered_rules,
        guardrail_overrode_llm=guardrail_override,
        fallback_used=False,
        needs_manual_review=(det.needs_manual_review or guardrail_override),
        hand_checked_safety_fault=msg.hand_checked_safety_fault,
        error_message=None,
    )


def load_checkpoint(checkpoint_path: Path) -> dict[str, SortedMessageRecord]:
    """Load already-processed records from JSONL checkpoint."""
    records: dict[str, SortedMessageRecord] = {}
    if not checkpoint_path.exists():
        return records
    for line in checkpoint_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        rec = SortedMessageRecord.model_validate_json(stripped)
        records[rec.message_id] = rec
    return records


def append_checkpoint(checkpoint_path: Path, record: SortedMessageRecord) -> None:
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
    with checkpoint_path.open("a", encoding="utf-8") as handle:
        handle.write(record.model_dump_json() + "\n")


def sort_records(records: list[SortedMessageRecord]) -> list[SortedMessageRecord]:
    return sorted(records, key=lambda r: (r.priority_rank, r.received_at, r.message_id))


def run_batch(
    messages: list[FaultMessage],
    config: OpenRouterConfig,
    api_key: str,
    *,
    checkpoint_path: Path = DEFAULT_CHECKPOINT_PATH,
    resume: bool = True,
    http_post: HttpPostFn = default_http_post,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> list[SortedMessageRecord]:
    """Sort messages one call at a time with checkpoint/resume support."""
    completed = load_checkpoint(checkpoint_path) if resume else {}
    if not resume and checkpoint_path.exists():
        checkpoint_path.unlink()

    results: list[SortedMessageRecord] = []
    quota_exhausted_msg: str | None = None
    total = len(messages)
    for idx, msg in enumerate(messages):
        if msg.message_id in completed:
            results.append(completed[msg.message_id])
            continue

        if quota_exhausted_msg is not None:
            det = classify_message(msg, config=DEFAULT_RULE_CONFIG)
            record = SortedMessageRecord(
                message_id=msg.message_id,
                received_at=msg.received_at.isoformat(),
                channel=msg.channel.value,
                vehicle_model=msg.vehicle_model,
                service_center=msg.service_center,
                vehicle_alert_code=msg.vehicle_alert_code.value,
                model_used=config.model,
                urgency=det.urgency,
                fix_path=det.fix_path,
                priority_rank=det.priority_rank,
                is_safety_fault=det.is_safety_fault,
                deterministic_urgency=det.urgency,
                deterministic_triggers=det.triggered_rules,
                guardrail_overrode_llm=False,
                fallback_used=True,
                needs_manual_review=True,
                hand_checked_safety_fault=msg.hand_checked_safety_fault,
                error_message=quota_exhausted_msg,
            )
            results.append(record)
            continue

        try:
            record = classify_message_with_openrouter(
                msg,
                config,
                api_key,
                http_post=http_post,
                sleep_fn=sleep_fn,
            )
        except DailyQuotaExceededError as exc:
            quota_exhausted_msg = f"daily_quota_exceeded: {exc}"
            print(
                f"[{idx + 1}/{total}] Stopping live OpenRouter calls: {quota_exhausted_msg}",
                flush=True,
            )
            det = classify_message(msg, config=DEFAULT_RULE_CONFIG)
            record = SortedMessageRecord(
                message_id=msg.message_id,
                received_at=msg.received_at.isoformat(),
                channel=msg.channel.value,
                vehicle_model=msg.vehicle_model,
                service_center=msg.service_center,
                vehicle_alert_code=msg.vehicle_alert_code.value,
                model_used=config.model,
                urgency=det.urgency,
                fix_path=det.fix_path,
                priority_rank=det.priority_rank,
                is_safety_fault=det.is_safety_fault,
                deterministic_urgency=det.urgency,
                deterministic_triggers=det.triggered_rules,
                guardrail_overrode_llm=False,
                fallback_used=True,
                needs_manual_review=True,
                hand_checked_safety_fault=msg.hand_checked_safety_fault,
                error_message=quota_exhausted_msg,
            )
            results.append(record)
            continue

        append_checkpoint(checkpoint_path, record)
        completed[msg.message_id] = record
        results.append(record)

        if (idx + 1) % 10 == 0 or idx + 1 == total:
            ok_so_far = sum(1 for r in results if not r.fallback_used)
            print(
                f"[{idx + 1}/{total}] last={record.message_id} "
                f"model={record.model_used} llm={record.llm_urgency} "
                f"final={record.urgency.value} ok={ok_so_far}/{len(results)}",
                flush=True,
            )

        if config.request_delay_seconds > 0 and idx < total - 1:
            sleep_fn(config.request_delay_seconds)

    return sort_records(results)


def summarize_openrouter_run(
    records: list[SortedMessageRecord],
    config: OpenRouterConfig,
) -> OpenRouterSummary:
    by_urgency = Counter(r.urgency.value for r in records)
    by_fix_path = Counter(r.fix_path.value for r in records)
    hc_rows = [r for r in records if r.hand_checked_safety_fault]
    hc_caught = [r for r in hc_rows if r.is_safety_fault]
    missed = sorted(r.message_id for r in hc_rows if not r.is_safety_fault)
    llm_success = sum(1 for r in records if not r.fallback_used)
    llm_agree = sum(
        1
        for r in records
        if not r.fallback_used and r.llm_urgency == r.deterministic_urgency.value
    )

    return OpenRouterSummary(
        model_used=config.model,
        total_messages=len(records),
        counts_by_urgency=dict(by_urgency),
        counts_by_fix_path=dict(by_fix_path),
        llm_success_count=llm_success,
        fallback_count=sum(1 for r in records if r.fallback_used),
        guardrail_override_count=sum(1 for r in records if r.guardrail_overrode_llm),
        llm_agreement_with_rules_count=llm_agree,
        manual_review_count=sum(1 for r in records if r.needs_manual_review),
        hand_checked_safety_total=len(hc_rows),
        hand_checked_safety_caught=len(hc_caught),
        hand_checked_safety_recall=(len(hc_caught) / len(hc_rows)) if hc_rows else 1.0,
        missed_hand_checked_ids=missed,
    )


def export_records_csv(records: list[SortedMessageRecord], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "queue_position",
        "message_id",
        "received_at",
        "channel",
        "vehicle_model",
        "service_center",
        "vehicle_alert_code",
        "model_used",
        "urgency",
        "fix_path",
        "priority_rank",
        "is_safety_fault",
        "llm_urgency",
        "llm_reason",
        "deterministic_urgency",
        "deterministic_triggers",
        "guardrail_overrode_llm",
        "fallback_used",
        "needs_manual_review",
        "hand_checked_safety_fault",
        "error_message",
    ]
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for pos, rec in enumerate(records, start=1):
            writer.writerow(
                {
                    "queue_position": pos,
                    "message_id": rec.message_id,
                    "received_at": rec.received_at,
                    "channel": rec.channel,
                    "vehicle_model": rec.vehicle_model,
                    "service_center": rec.service_center,
                    "vehicle_alert_code": rec.vehicle_alert_code,
                    "model_used": rec.model_used,
                    "urgency": rec.urgency.value,
                    "fix_path": rec.fix_path.value,
                    "priority_rank": rec.priority_rank,
                    "is_safety_fault": str(rec.is_safety_fault).upper(),
                    "llm_urgency": rec.llm_urgency or "",
                    "llm_reason": rec.llm_reason or "",
                    "deterministic_urgency": rec.deterministic_urgency.value,
                    "deterministic_triggers": ";".join(t.value for t in rec.deterministic_triggers),
                    "guardrail_overrode_llm": str(rec.guardrail_overrode_llm).upper(),
                    "fallback_used": str(rec.fallback_used).upper(),
                    "needs_manual_review": str(rec.needs_manual_review).upper(),
                    "hand_checked_safety_fault": str(rec.hand_checked_safety_fault).upper(),
                    "error_message": rec.error_message or "",
                }
            )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Sort overnight fault messages via OpenRouter (one call per message)."
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT_CSV)
    parser.add_argument("--checkpoint", type=Path, default=DEFAULT_CHECKPOINT_PATH)
    parser.add_argument("--output-csv", type=Path, default=DEFAULT_OUTPUT_CSV)
    parser.add_argument("--output-summary", type=Path, default=DEFAULT_OUTPUT_SUMMARY)
    parser.add_argument("--limit", type=int, default=None, help="Optional limit for smoke tests")
    parser.add_argument(
        "--no-resume",
        action="store_true",
        help="Start fresh instead of resuming from checkpoint JSONL",
    )
    args = parser.parse_args()

    config = load_config(args.config)
    api_key = get_api_key(config)
    messages = load_fault_messages(args.input)
    if args.limit is not None:
        messages = messages[: args.limit]

    records = run_batch(
        messages,
        config,
        api_key,
        checkpoint_path=args.checkpoint,
        resume=not args.no_resume,
    )
    summary = summarize_openrouter_run(records, config)

    export_records_csv(records, args.output_csv)
    args.output_summary.parent.mkdir(parents=True, exist_ok=True)
    args.output_summary.write_text(summary.model_dump_json(indent=2) + "\n", encoding="utf-8")

    print(f"Sorted {summary.total_messages} messages using model={summary.model_used}")
    print(f"Urgency counts: {summary.counts_by_urgency}")
    print(f"Fix path counts: {summary.counts_by_fix_path}")
    print(
        f"LLM success={summary.llm_success_count}, fallback={summary.fallback_count}, "
        f"guardrail_overrides={summary.guardrail_override_count}, "
        f"agreement={summary.llm_agreement_with_rules_count}"
    )
    print(
        f"Hand-checked safety recall: {summary.hand_checked_safety_caught}/"
        f"{summary.hand_checked_safety_total} ({summary.hand_checked_safety_recall:.1%})"
    )
    print(f"Output CSV -> {args.output_csv}")
    print(f"Summary JSON -> {args.output_summary}")


if __name__ == "__main__":
    main()
