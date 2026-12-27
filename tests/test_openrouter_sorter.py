"""Mocked unit tests for the OpenRouter batch fault sorter (no live API key needed)."""

from __future__ import annotations

import json
import urllib.error
from datetime import datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from rules import AlertCode, Channel, FaultMessage, FixPath, UrgencyTag
from sort_with_openrouter import (
    LLMClassification,
    OpenRouterConfig,
    classify_message_with_openrouter,
    get_api_key,
    load_config,
    parse_llm_response,
    run_batch,
    sanitize_error,
    summarize_openrouter_run,
)

FAKE_KEY = "sk-or-v1-test-secret-do-not-leak"


def _make_config(**overrides) -> OpenRouterConfig:
    defaults = {
        "model": "openrouter/free",
        "base_url": "https://openrouter.ai/api/v1/chat/completions",
        "api_key_env_var": "OR_API_KEY",
        "timeout_seconds": 10.0,
        "max_retries": 2,
        "retry_backoff_seconds": 0.1,
        "request_delay_seconds": 0.0,
        "temperature": 0.0,
        "max_tokens": 256,
    }
    defaults.update(overrides)
    return OpenRouterConfig(**defaults)


def _make_msg(
    message_id: str = "MSG-20001",
    alert_code: AlertCode = AlertCode.NONE,
    subject: str = "wiper squeak",
    text: str = "Wiper blades squeak gently when it rains.",
    hand_checked_safety: bool = False,
) -> FaultMessage:
    return FaultMessage(
        message_id=message_id,
        received_at=datetime(2026, 11, 16, 2, 0, 0),
        channel=Channel.MOBILE_APP,
        customer_name="Test Driver",
        vehicle_model="Model 3",
        model_year=2024,
        vin_last6="654321",
        odometer_km=15000,
        service_center="Fremont Service Center",
        vehicle_alert_code=alert_code,
        message_subject=subject,
        message_text=text,
        hand_checked=hand_checked_safety,
        hand_checked_safety_fault=hand_checked_safety,
    )


def _ok_response(urgency: str, fix_path: str, is_safety: bool, reason: str, fenced: bool = False):
    body = json.dumps(
        {
            "urgency": urgency,
            "fix_path": fix_path,
            "is_safety_fault": is_safety,
            "reason": reason,
        }
    )
    if fenced:
        body = f"```json\n{body}\n```"
    return {
        "model": "openrouter/free",
        "choices": [{"message": {"content": body}}],
    }


def test_repo_config_json_uses_openrouter_free() -> None:
    cfg = load_config(Path(__file__).resolve().parent.parent / "config.json")
    assert cfg.model == "openrouter/free"
    assert cfg.api_key_env_var == "OR_API_KEY"
    assert cfg.max_retries >= 1


def test_llm_classification_rejects_mismatched_fix_path() -> None:
    with pytest.raises(ValidationError):
        LLMClassification(
            urgency=UrgencyTag.SAFETY_URGENT,
            fix_path=FixPath.STANDARD_QUEUE_BOOKING,
            is_safety_fault=True,
            reason="Invalid pairing",
        )


def test_parse_llm_response_handles_markdown_json_fence() -> None:
    parsed = parse_llm_response(
        _ok_response(
            "routine",
            "standard_queue_booking",
            False,
            "Minor wiper squeak.",
            fenced=True,
        )
    )
    assert parsed.urgency == UrgencyTag.ROUTINE
    assert parsed.fix_path == FixPath.STANDARD_QUEUE_BOOKING


def test_guardrail_blocks_llm_from_downgrading_safety_fault() -> None:
    msg = _make_msg(
        message_id="MSG-20002",
        alert_code=AlertCode.BRK_A001,
        subject="brake alert",
        text="Brake warning light on dash.",
        hand_checked_safety=True,
    )
    cfg = _make_config()

    def fake_post(url, headers, payload, timeout):
        assert payload["model"] == "openrouter/free"
        assert headers["Authorization"] == f"Bearer {FAKE_KEY}"
        return _ok_response(
            "routine",
            "standard_queue_booking",
            False,
            "Wrongly downgraded by mock LLM.",
        )

    rec = classify_message_with_openrouter(
        msg, cfg, FAKE_KEY, http_post=fake_post, sleep_fn=lambda _: None
    )
    assert rec.urgency == UrgencyTag.SAFETY_URGENT
    assert rec.fix_path == FixPath.IMMEDIATE_SAFETY_ESCALATION
    assert rec.guardrail_overrode_llm is True
    assert rec.needs_manual_review is True
    assert rec.llm_urgency == "routine"


def test_retries_on_429_and_succeeds() -> None:
    msg = _make_msg(message_id="MSG-20003")
    cfg = _make_config(max_retries=2)
    calls = {"count": 0}
    sleeps: list[float] = []

    def flaky_post(url, headers, payload, timeout):
        calls["count"] += 1
        if calls["count"] == 1:
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)
        return _ok_response("routine", "standard_queue_booking", False, "Minor issue.")

    rec = classify_message_with_openrouter(
        msg, cfg, FAKE_KEY, http_post=flaky_post, sleep_fn=sleeps.append
    )
    assert calls["count"] == 2
    assert sleeps == [0.1]
    assert rec.fallback_used is False
    assert rec.urgency == UrgencyTag.ROUTINE


def test_invalid_output_falls_back_safely_without_leaking_key() -> None:
    msg = _make_msg(
        message_id="MSG-20004",
        subject="pedal feels soft",
        text="No rush, brake pedal sinks further before it bites.",
        hand_checked_safety=True,
    )
    cfg = _make_config(max_retries=1)

    def bad_post(url, headers, payload, timeout):
        return {"model": "openrouter/free", "choices": [{"message": {"content": "not json"}}]}

    rec = classify_message_with_openrouter(
        msg, cfg, FAKE_KEY, http_post=bad_post, sleep_fn=lambda _: None
    )
    assert rec.fallback_used is True
    assert rec.needs_manual_review is True
    assert rec.urgency == UrgencyTag.SAFETY_URGENT
    assert rec.fix_path == FixPath.IMMEDIATE_SAFETY_ESCALATION
    assert FAKE_KEY not in (rec.error_message or "")
    assert "[REDACTED]" in sanitize_error(f"failed with key {FAKE_KEY}", FAKE_KEY)


def test_checkpoint_resume_skips_completed_messages(tmp_path: Path) -> None:
    msgs = [
        _make_msg(message_id="MSG-20010"),
        _make_msg(
            message_id="MSG-20011",
            alert_code=AlertCode.EPAS_W202,
            subject="steering warning",
            text="Steering wheel went heavy.",
            hand_checked_safety=True,
        ),
    ]
    cfg = _make_config()
    checkpoint = tmp_path / "ckpt.jsonl"
    called_ids: list[str] = []

    def post_once(url, headers, payload, timeout):
        user_text = payload["messages"][1]["content"]
        mid = user_text.splitlines()[0].split(": ")[1]
        called_ids.append(mid)
        if mid == "MSG-20011":
            return _ok_response(
                "safety_urgent",
                "immediate_safety_escalation",
                True,
                "EPAS steering warning.",
            )
        return _ok_response("routine", "standard_queue_booking", False, "Minor squeak.")

    first_run = run_batch(
        msgs[:1], cfg, FAKE_KEY, checkpoint_path=checkpoint, resume=True, http_post=post_once
    )
    assert len(first_run) == 1
    assert called_ids == ["MSG-20010"]

    second_run = run_batch(
        msgs, cfg, FAKE_KEY, checkpoint_path=checkpoint, resume=True, http_post=post_once
    )
    assert len(second_run) == 2
    assert called_ids == ["MSG-20010", "MSG-20011"]
    assert second_run[0].message_id == "MSG-20011"  # safety_urgent sorted first

    summary = summarize_openrouter_run(second_run, cfg)
    assert summary.hand_checked_safety_recall == 1.0
    assert summary.llm_agreement_with_rules_count == 2


def test_get_api_key_reads_env_without_missing_error(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = _make_config()
    monkeypatch.setenv("OR_API_KEY", FAKE_KEY)
    assert get_api_key(cfg) == FAKE_KEY


def test_get_api_key_reads_dotenv_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = _make_config()
    monkeypatch.delenv("OR_API_KEY", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(f"OR_API_KEY={FAKE_KEY}\n", encoding="utf-8")
    assert get_api_key(cfg, dotenv_path=env_file) == FAKE_KEY
