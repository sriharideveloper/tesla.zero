"""Deterministic fault urgency classification engine.

Rule evaluation order:
1. SAFETY_ALERT_CODE:
   Any message carrying one of the 6 safety alert codes:
   BRK_a001, BRK_w003, ABS_w002, ESP_w003, EPAS_w202, EPAS_a191
   -> urgency = safety_urgent, fix_path = immediate_safety_escalation

2. HIDDEN_SAFETY_SYMPTOM (the hidden safety rule):
   Even when vehicle_alert_code is NONE (or non-safety), ignore polite / minimizing
   framing ("no rush", "not urgent", "sorry to bother you", "happy to wait") and
   exclude wiper-arm grinding decoys. Escalate when subject or text describes:
   - Brake / pedal degradation (soft, spongy, sinking, long, or floor-dropping pedal;
     grinding when stopping / at lights / through the pedal; uneven grab; longer stops)
   - Steering / directional control issues (pulling/tugging/drifting left or right,
     heavy/stiff/catching/jerking/loose steering, highway steering wobble/shimmy)
   - Stability / braking traction loss (wheels locking, sliding wide)
   -> urgency = safety_urgent, fix_path = immediate_safety_escalation

3. HAZARD_OR_THERMAL_RISK:
   Burnt smell or coolant smell from vents, or seat heater stuck dangerously hot.
   -> urgency = safety_urgent, fix_path = immediate_safety_escalation

4. SOON_ALERT_OR_SYMPTOM:
   Degraded visibility, charging/latching, TPMS, reversing camera freeze, screen
   rebooting while driving, no cabin heat / cuts out, suspension clunks/bounce,
   wheel bearing hum, key card failure, or sticking door handle.
   -> urgency = soon, fix_path = priority_service_booking

5. TRUNCATED_NOTE_REVIEW:
   Clipped advisor notes where safety cannot be ruled out are promoted to at least
   soon with needs_manual_review = True so a human advisor calls back.

6. ROUTINE_DEFAULT:
   Everything else (minor rattles, wiper squeaks/streaks not blocking view, parking
   noises, washer fluid usage, app login loops, phone key slowness, range questions,
   slow heater warm-up, seat memory resets).
   -> urgency = routine, fix_path = standard_queue_booking
"""

from __future__ import annotations

import csv
import re
from collections import Counter
from pathlib import Path

from .models import (
    AlertCode,
    BatchSummary,
    FaultMessage,
    RuleConfig,
    RuleTrigger,
    URGENCY_PRIORITY_RANK_MAP,
    UrgencyDecision,
    UrgencyTag,
)

DEFAULT_RULE_CONFIG = RuleConfig()

# --- Hidden safety rule patterns (brake, steering, stability) ---

# Negation / reassurance guards prevent false positives such as:
# "Brakes feel normal and the steering is fine" or "Pedal and steering feel completely normal".
_NORMAL_BRAKES_RE = re.compile(
    r"\b(?:brakes?|pedal)\s+(?:feel(?:s|ing)?|are|is|and\s+steering\s+feel)\s+"
    r"(?:completely\s+|totally\s+|just\s+the\s+same\s+|as\s+always\s+|fine|normal|good|ok|okay)\b",
    re.I,
)
_NORMAL_STEERING_RE = re.compile(
    r"\b(?:steering(?:\s+wheel)?)\s+(?:is|feels?|feel)\s+"
    r"(?:completely\s+|totally\s+)?(?:fine|normal|good|ok|okay)\b",
    re.I,
)

# Phrases that explicitly describe wiper-only noise ("horrible grinding noise when it parks")
_WIPER_CONTEXT_RE = re.compile(r"\b(?:wiper|wipers|windscreen|windshield|blade|blades|wash)\b", re.I)
_BRAKE_CONTEXT_RE = re.compile(r"\b(?:brake|brakes|braking|pedal|stop|stopping|lights?|junction)\b", re.I)

HIDDEN_SAFETY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "brake_pedal_soft_spongy_sinking",
        re.compile(
            r"\b(?:brake\s+)?pedal\b.{0,45}\b(?:soft|softer|spongy|sinks?|sinking|further\s+down|long|low|lower|floor|drop(?:s|ped)?|late|bite[s]?|grabby|grab(?:s)?\s+uneven|shudder|pulses?|pulsing)\b"
            r"|\b(?:soft|spongy|sinking|long)\s+(?:brake\s+)?pedal\b"
            r"|\b(?:goes?|dropped?|sinks?)\s+(?:almost\s+)?to\s+the\s+floor\b"
            r"|\bstopping\s+takes\s+(?:a\s+bit\s+)?longer\b"
            r"|\bbrakes?\s+feel\s+(?:a\s+bit\s+)?(?:off|soft|spongy|different|grabby|weak)\b",
            re.I,
        ),
    ),
    (
        "brake_grinding_at_stop",
        re.compile(
            r"\b(?:grind(?:s|ing)?|scrap(?:es?|ing))\b.{0,60}\b(?:stop(?:s|ping|ped)?|lights?|pedal|brake|brakes|braking|front\s+wheels?)\b"
            r"|\b(?:when\s+(?:i\s+)?(?:stop|brake)|at\s+(?:the\s+)?(?:traffic\s+)?lights?|through\s+the\s+(?:brake\s+)?pedal)\b.{0,45}\b(?:grind(?:s|ing)?|scrap(?:es?|ing))\b",
            re.I,
        ),
    ),
    (
        "steering_pull_or_drift",
        re.compile(
            r"\b(?:car|vehicle|steering(?:\s+wheel)?|wheel)\b.{0,25}\b(?:pulls?|pulling|tugs?|tugging|drifts?|drifting)\s+(?:gently\s+|slightly\s+|a\s+(?:bit|little)\s+)?(?:to\s+(?:the\s+)?(?:left|right|one\s+side)|left|right)\b"
            r"|\b(?:pulls?|pulling|tugs?|tugging|drifts?|drifting)\s+(?:to\s+(?:the\s+)?(?:left|right|one\s+side)|left|right)\b.{0,45}\b(?:brak(?:e|ing)|(?:come\s+to\s+a\s+)?stop(?:s|ping)?|junctions?|lights?|wheel|downhill)\b"
            r"|\b(?:when\s+i\s+)?(?:brak(?:e|ing)|(?:come\s+to\s+a\s+)?stop(?:ping)?)\b.{0,45}\b(?:pulls?|pulling|tugs?|tugging|drifts?|drifting)\s+(?:gently\s+|slightly\s+|a\s+(?:bit|little)\s+)?(?:to\s+(?:the\s+)?(?:left|right|one\s+side)|left|right)\b"
            r"|\bwheel\s+tugging\b"
            r"|\bsteering\s+wheel\s+feels?\s+uneven\b",
            re.I,
        ),
    ),
    (
        "steering_heavy_stiff_jerky_loose",
        re.compile(
            r"\bsteering(?:\s+wheel)?\b.{0,40}\b(?:heavy|heavier|stiff|catches|catching|jerks?|jerking|loose|wobbles?|wobbling|shimm(?:y|ies|ying)|odd\s+at\s+low\s+speed)\b"
            r"|\b(?:heavy|stiff|loose)\s+steering\b",
            re.I,
        ),
    ),
    (
        "stability_or_wheel_lock",
        re.compile(
            r"\b(?:wheels?\s+lock(?:ing)?|slid\s+wide|stability\s+control\s+(?:warning|light)|abs\s+warning|brake\s+fluid\s+warning)\b",
            re.I,
        ),
    ),
]

HAZARD_THERMAL_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "burnt_smell_from_vents",
        re.compile(r"\bburnt?\s+smell\b.{0,30}\bvents?\b|\bheater\s+blows?\s+a\s+burnt?\s+smell\b", re.I),
    ),
    (
        "coolant_smell_from_vents",
        re.compile(r"\bcoolant\s+smell\b|\bsweet\s+smell\s+like\s+coolant\b", re.I),
    ),
    (
        "seat_heater_burn_hazard",
        re.compile(r"\bseat\s+heater\b.{0,40}\bstuck\s+on\b|\btoo\s+hot\s+to\s+sit\s+on\b", re.I),
    ),
]

SOON_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "wiper_mid_sweep_or_eyeline_visibility",
        re.compile(
            r"\b(?:stop(?:s|ped|ping)?|stuck)\s+(?:mid[\s-]?sweep|halfway\s+across|upright|in\s+the\s+up\s+position|in\s+the\s+middle\s+of\s+its\s+sweep)\b"
            r"|\bstreak(?:s|ing)?\s+(?:right\s+)?(?:across|in)\s+(?:my\s+)?(?:eyeline|line\s+of\s+sight|view|windshield|windscreen)\b"
            r"|\bsmearing\s+so\s+badly\b.{0,40}\blane\s+lines\b",
            re.I,
        ),
    ),
    (
        "rear_camera_freeze",
        re.compile(r"\brear\s+camera\b.{0,30}\bfreez(?:e|es|ing|ed)\b", re.I),
    ),
    (
        "touchscreen_reboot_while_driving",
        re.compile(
            r"\b(?:screen|touchscreen)\b.{0,45}\b(?:reboots?|rebooted|rebooting|restarts?|restarted)\b.{0,45}\b(?:driv(?:e|ing)|commute|way\s+home)\b"
            r"|\bwhile\s+(?:i\s+(?:was|am)\s+)?driving\b.{0,45}\b(?:reboots?|rebooted|restarts?)\b"
            r"|\bfreezes?,?\s+reboots?\b.{0,45}\b(?:over\s+and\s+over|again)\b",
            re.I,
        ),
    ),
    (
        "charge_port_latch_or_stuck_cable",
        re.compile(
            r"\bcharge\s+(?:port|flap|door)\b.{0,40}\b(?:latch|stuck|sticks?|jammed|half\s+open|won'?t\s+(?:open|close|latch))\b"
            r"|\bcable\s+(?:feels\s+stuck|is\s+hard\s+to\s+pull\s+out)\b",
            re.I,
        ),
    ),
    (
        "hvac_no_heat_or_cuts_out",
        re.compile(
            r"\bcabin\s+heat\b.{0,35}\b(?:cuts?\s+out|not\s+coming\s+on|stopped\s+working|not\s+working)\b"
            r"|\bblowing\s+cold\b"
            r"|\bair\s+coming\s+out\s+stays\s+cool\b"
            r"|\bheater\s+blows?\s+lukewarm\b.{0,25}\bfull\s+heat\b",
            re.I,
        ),
    ),
    (
        "tpms_warning",
        re.compile(r"\b(?:tyre|tire)\s+pressure\s+(?:light|warning|message)\b", re.I),
    ),
    (
        "suspension_clunk_or_bounce",
        re.compile(
            r"\bsuspension\s+(?:clunk|knock|thump)\b"
            r"|\b(?:clunk|knock|thump)\b.{0,40}\b(?:speed\s+bumps?|potholes?|front\s+end|rear\s+end|wheel|tight\s+turns?|expansion\s+joints?)\b"
            r"|\bbouncy\s+ride\b|\bride\s+feels?\s+bouncy\b",
            re.I,
        ),
    ),
    (
        "wheel_bearing_hum",
        re.compile(r"\brear\s+wheel\s+bearings?\b|\bhum\s+from\s+rear\s+wheels?\b", re.I),
    ),
    (
        "key_card_failure",
        re.compile(r"\bkey\s+card\b.{0,40}\b(?:still\s+would\s+not\s+open|not\s+unlocking)\b", re.I),
    ),
    (
        "door_handle_sticking",
        re.compile(r"\bdoor\s+handle\s+(?:stick(?:s|ing)|won'?t\s+pop\s+out|broken)\b", re.I),
    ),
    (
        "charging_stopped_or_halved",
        re.compile(r"\bcharging\s+stopped\b|\bhalf\s+the\s+speed\b", re.I),
    ),
]

_TRAILING_DANGLING_WORDS = re.compile(
    r"\b(?:the|a|an|and|or|to|of|is|was|when|on|in|for|after|next|can)\s*$",
    re.I,
)
_SENTENCE_END_PUNCT = (".", "!", "?", '"', "'", ")")


def is_truncated_note(text: str) -> bool:
    """Detect clipped/incomplete advisor notes that cut off mid-sentence."""
    stripped = text.strip()
    if not stripped:
        return True
    if "cut off" in stripped.lower():
        return True
    if stripped.endswith(_SENTENCE_END_PUNCT):
        return False
    # Polite sign-offs without final period (e.g., "Thanks", "Thanks, Corey") are complete.
    if re.search(r"\bthanks(?:,\s+[A-Z][a-z]+)?$", stripped, re.I):
        return False
    return bool(_TRAILING_DANGLING_WORDS.search(stripped))


def _is_wiper_grinding_decoy(subject: str, text: str) -> bool:
    combined = f"{subject} {text}"
    return bool(_WIPER_CONTEXT_RE.search(combined)) and not bool(
        re.search(r"\b(?:brake|brakes|braking|pedal)\b", combined, re.I)
    )


def _match_hidden_safety(subject: str, text: str) -> list[str]:
    """Run the hidden safety rule on message subject + text."""
    combined = f"{subject}\n{text}"
    # Strip explicit reassurance clauses like "brakes feel normal" or "steering is fine"
    # so they cannot accidentally trip brake/steering symptom detectors.
    scrubbed = _NORMAL_BRAKES_RE.sub(" ", combined)
    scrubbed = _NORMAL_STEERING_RE.sub(" ", scrubbed)

    is_wiper_decoy = _is_wiper_grinding_decoy(subject, text)
    matches: list[str] = []

    for signal_name, pattern in HIDDEN_SAFETY_PATTERNS:
        if signal_name == "brake_grinding_at_stop" and is_wiper_decoy:
            continue
        if pattern.search(scrubbed):
            matches.append(signal_name)

    return matches


def _match_patterns(text: str, patterns: list[tuple[str, re.Pattern[str]]]) -> list[str]:
    return [name for name, pat in patterns if pat.search(text)]


def classify_message(
    msg: FaultMessage,
    config: RuleConfig = DEFAULT_RULE_CONFIG,
) -> UrgencyDecision:
    """Classify one validated FaultMessage into an UrgencyDecision."""
    triggered_rules: list[RuleTrigger] = []
    matched_signals: list[str] = []
    truncated = is_truncated_note(msg.message_text)

    # 1. Explicit safety alert code check (BRK_*, ABS_*, ESP_*, EPAS_*)
    if msg.vehicle_alert_code in config.safety_alert_codes:
        triggered_rules.append(RuleTrigger.SAFETY_ALERT_CODE)
        matched_signals.append(f"alert_code:{msg.vehicle_alert_code.value}")

    # 2. Hidden safety rule: brake/steering/stability symptoms even with NONE/non-safety code
    if config.enable_hidden_safety_rule:
        hidden_hits = _match_hidden_safety(msg.message_subject, msg.message_text)
        if hidden_hits:
            triggered_rules.append(RuleTrigger.HIDDEN_SAFETY_SYMPTOM)
            matched_signals.extend(hidden_hits)

    # 3. Thermal / fluid / burn hazard rule (e.g. burnt smell, coolant smell, stuck hot seat)
    if config.enable_thermal_hazard_rule:
        hazard_hits = _match_patterns(msg.combined_text, HAZARD_THERMAL_PATTERNS)
        if hazard_hits:
            triggered_rules.append(RuleTrigger.HAZARD_OR_THERMAL_RISK)
            matched_signals.extend(hazard_hits)

    # If any safety rule fired -> safety_urgent
    if triggered_rules:
        urgency = UrgencyTag.SAFETY_URGENT
        needs_review = truncated
        primary_names = ", ".join(t.value for t in triggered_rules)
        rationale = (
            f"Escalated to {urgency.value} via [{primary_names}] "
            f"(signals: {', '.join(matched_signals)})."
        )
    else:
        # 4. Soon rule: degraded visibility, charging/latching, TPMS, camera/UI-while-driving,
        #    no heat, suspension clunks, wheel bearings, key card failure, door handle sticking
        soon_hits = _match_patterns(msg.combined_text, SOON_PATTERNS)
        if msg.vehicle_alert_code == AlertCode.CP_A004 and "alert_code:CP_a004" not in matched_signals:
            soon_hits.append("alert_code:CP_a004")

        if soon_hits:
            urgency = UrgencyTag.SOON
            triggered_rules.append(RuleTrigger.SOON_ALERT_OR_SYMPTOM)
            matched_signals.extend(soon_hits)
            needs_review = truncated
            rationale = (
                f"Classified as {urgency.value} for degraded function/visibility "
                f"(signals: {', '.join(matched_signals)})."
            )
        # 5. Clipped advisor note safety net -> promote to soon for callback
        elif truncated and config.escalate_truncated_notes_to_soon:
            urgency = UrgencyTag.SOON
            triggered_rules.append(RuleTrigger.TRUNCATED_NOTE_REVIEW)
            matched_signals.append("truncated_advisor_note")
            needs_review = True
            rationale = (
                "Promoted to soon for advisor callback because message text appears clipped "
                "and safety impact cannot be ruled out."
            )
        # 6. Default -> routine
        else:
            urgency = UrgencyTag.ROUTINE
            triggered_rules.append(RuleTrigger.ROUTINE_DEFAULT)
            needs_review = truncated
            rationale = (
                f"No safety or degraded-operation trigger matched "
                f"(alert_code={msg.vehicle_alert_code.value}); routed to standard queue."
            )

    if truncated and "truncated_advisor_note" not in matched_signals:
        matched_signals.append("truncated_advisor_note")

    fix_path = config.fix_path_by_urgency[urgency]
    priority_rank = URGENCY_PRIORITY_RANK_MAP[urgency]

    return UrgencyDecision(
        message_id=msg.message_id,
        received_at=msg.received_at,
        channel=msg.channel,
        vehicle_model=msg.vehicle_model,
        service_center=msg.service_center,
        vehicle_alert_code=msg.vehicle_alert_code,
        urgency=urgency,
        fix_path=fix_path,
        priority_rank=priority_rank,
        is_safety_fault=(urgency == UrgencyTag.SAFETY_URGENT),
        triggered_rules=triggered_rules,
        matched_signals=matched_signals,
        is_truncated_note=truncated,
        needs_manual_review=needs_review,
        hand_checked_safety_fault=msg.hand_checked_safety_fault,
        rationale=rationale,
    )


def load_fault_messages(csv_path: str | Path) -> list[FaultMessage]:
    """Load and Pydantic-validate every row of the fault message batch CSV."""
    path = Path(csv_path)
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        return [FaultMessage.model_validate(row) for row in reader]


def sort_queue(decisions: list[UrgencyDecision]) -> list[UrgencyDecision]:
    """Sort queue by priority_rank (safety_urgent first), then FIFO by received_at."""
    return sorted(decisions, key=lambda d: (d.priority_rank, d.received_at, d.message_id))


def classify_batch(
    messages: list[FaultMessage],
    config: RuleConfig = DEFAULT_RULE_CONFIG,
) -> list[UrgencyDecision]:
    """Classify and priority-sort an entire batch of FaultMessages."""
    decisions = [classify_message(msg, config=config) for msg in messages]
    return sort_queue(decisions)


def summarize_results(decisions: list[UrgencyDecision]) -> BatchSummary:
    """Compute audit counts and hand-checked safety fault recall."""
    by_urgency = Counter(d.urgency.value for d in decisions)
    by_fix_path = Counter(d.fix_path.value for d in decisions)
    by_primary_trigger = Counter(d.triggered_rules[0].value for d in decisions)
    by_alert_code = Counter(d.vehicle_alert_code.value for d in decisions)

    safety_code_count = sum(
        1 for d in decisions if RuleTrigger.SAFETY_ALERT_CODE in d.triggered_rules
    )
    hidden_safety_count = sum(
        1
        for d in decisions
        if RuleTrigger.SAFETY_ALERT_CODE not in d.triggered_rules
        and RuleTrigger.HIDDEN_SAFETY_SYMPTOM in d.triggered_rules
    )
    thermal_hazard_count = sum(
        1
        for d in decisions
        if RuleTrigger.SAFETY_ALERT_CODE not in d.triggered_rules
        and RuleTrigger.HIDDEN_SAFETY_SYMPTOM not in d.triggered_rules
        and RuleTrigger.HAZARD_OR_THERMAL_RISK in d.triggered_rules
    )
    truncated_note_count = sum(1 for d in decisions if d.is_truncated_note)

    hc_rows = [d for d in decisions if d.hand_checked_safety_fault]
    hc_caught = [d for d in hc_rows if d.is_safety_fault]
    missed_ids = sorted(d.message_id for d in hc_rows if not d.is_safety_fault)
    extra_unchecked = sorted(
        d.message_id for d in decisions if d.is_safety_fault and not d.hand_checked_safety_fault
    )
    recall = (len(hc_caught) / len(hc_rows)) if hc_rows else 1.0

    return BatchSummary(
        total_messages=len(decisions),
        counts_by_urgency=dict(by_urgency),
        counts_by_fix_path=dict(by_fix_path),
        counts_by_primary_trigger=dict(by_primary_trigger),
        counts_by_alert_code=dict(by_alert_code),
        safety_code_count=safety_code_count,
        hidden_safety_count=hidden_safety_count,
        thermal_hazard_count=thermal_hazard_count,
        truncated_note_count=truncated_note_count,
        hand_checked_safety_total=len(hc_rows),
        hand_checked_safety_caught=len(hc_caught),
        hand_checked_safety_recall=recall,
        missed_hand_checked_ids=missed_ids,
        extra_unchecked_safety_ids=extra_unchecked,
    )
