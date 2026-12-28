# Morning Fault Queue — Urgency Rules (`tesla.zero`)

Pydantic v2 validation models and deterministic triage rules that sort overnight EV fault messages from [`Overnight Fault Message Batch (16 November 2026).csv`](./Overnight%20Fault%20Message%20Batch%20(16%20November%202026).csv) into three urgency tags (`safety_urgent`, `soon`, `routine`), each bound 1:1 to a fix path.

## Why this matters

Previously, messages were answered FIFO — so a brake or steering warning could sit behind a wiper question or a polite email saying *"no rush"*. This ruleset puts every safety fault at the front of the morning queue and catches safety symptoms even when no dashboard alert code fired.

---

## 1. Alert Code Classification (11 unique values, 300 rows)

### Safety alert codes (6 codes — 64 rows → `safety_urgent`)

| System | `vehicle_alert_code` | Rows | Summary |
| :--- | :--- | ---: | :--- |
| Brakes | `BRK_a001` | 7 | Brake alert / brake fluid warning / pedal dropping or long |
| Brakes | `BRK_w003` | 14 | Brake warning light / soft, low, or sinking pedal |
| Brakes (ABS) | `ABS_w002` | 18 | ABS warning light / wheel lock / braking pull |
| Stability Control | `ESP_w003` | 14 | Stability/traction control warning / unsettled handling |
| Steering (EPAS) | `EPAS_w202` | 6 | Steering assist warning / heavy steering or pulling |
| Steering (EPAS) | `EPAS_a191` | 5 | Power steering / steering assist alert / heavy or jerky steering |

### Non-safety alert codes (5 values — 236 rows)

| `vehicle_alert_code` | Rows | Summary |
| :--- | ---: | :--- |
| `NONE` | 140 | No alert code triggered (**37** marked `hand_checked_safety_fault = TRUE` in the batch; **4** additional unchecked brake/steering rows + **2** thermal/fluid hazard rows caught by text rules) |
| `HVAC_w003` | 28 | Cabin heating / fan (**1** row, `MSG-10090`, escalated for burnt smell from vents) |
| `UI_a004` | 25 | Touchscreen reboots, camera freeze, app login/offline |
| `WIP_w001` | 25 | Wipers / washer nozzle |
| `CP_a004` | 18 | Charge port latch / flap / cable release |

---

## 2. Urgency Tags & Fix Paths

Every `UrgencyTag` is bound 1:1 to a `FixPath` and validated by a Pydantic v2 `@model_validator`:

| Urgency Tag | Priority Rank | Fix Path | Operational Handling | Batch Count |
| :--- | :---: | :--- | :--- | ---: |
| `safety_urgent` | `1` | `immediate_safety_escalation` | Immediate / same-day senior tech + safety callback; evaluate do-not-drive / tow | **108** |
| `soon` | `2` | `priority_service_booking` | Priority booking within 48–72 hours; advisor callback to confirm drivability & parts | **80** |
| `routine` | `3` | `standard_queue_booking` | Standard next-available service slot or remote software / async response | **112** |

Queue sorting order: `(priority_rank, received_at, message_id)` — all `safety_urgent` messages first, then FIFO within each urgency tier.

---

## 3. The Hidden Safety Rule (plus Decoy & Data-Quality Guards)

Alert-code matching alone misses **all 37** `hand_checked_safety_fault = TRUE` rows where `vehicle_alert_code = NONE` (plus 4 more unchecked `NONE` brake/steering reports). The **hidden safety rule** runs on `message_subject` + `message_text` regardless of alert code:

1. **Brake / pedal degradation**: soft, spongy, sinking, long, low, or floor-dropping pedal; grabby/uneven bite; longer stopping distance; grinding/scraping when stopping or at lights.
2. **Steering / directional control**: pulling, tugging, or drifting left/right (especially when braking/stopping); heavy, stiff, catching, jerky, or loose steering; steering wheel wobble/shimmy at highway speed.
3. **Stability / traction loss**: wheel lockup, sliding wide, or brake/ABS/ESP warnings described in text without a code.
4. **Ignores polite / minimizing framing**: *"no rush"*, *"not urgent"*, *"sorry to bother you"*, *"happy to wait"*, *"probably nothing"* never downgrade a safety fault.
5. **Thermal / burn / coolant hazard rule** (3 additional escalations):
   - `MSG-10090` (`HVAC_w003`) — burnt smell from vents
   - `MSG-10147` (`NONE`) — seat heater stuck on, too hot to sit on
   - `MSG-10267` (`NONE`) — sweet coolant smell from vents
6. **False-positive guards**:
   - **Wiper grinding decoys**: messages like *"horrible grinding noise when the wiper parks"* or *"sounds like something is about to snap"* are explicitly excluded from brake grinding escalation.
   - **Reassurance clauses**: phrases like *"brakes feel normal"* or *"steering is fine"* are scrubbed before symptom matching.
7. **Clipped advisor note net**: truncated phone/walk-in notes (`is_truncated_note = True`, 11 total in the batch) are flagged `needs_manual_review = True` and promoted to at least `soon` when safety cannot be ruled out (`MSG-10021`, `MSG-10049`, `MSG-10250`).

---

## 4. Batch Results (`outputs/summary.json`)

- **Total messages validated & triaged**: `300`
- **Urgency distribution**: `safety_urgent = 108` · `soon = 80` · `routine = 112`
- **Safety breakdown**:
  - `64` via the 6 safety alert codes
  - `41` via the hidden safety symptom rule (all `37` hand-checked `NONE` safety rows + `4` unchecked `NONE` brake/steering rows: `MSG-10006`, `MSG-10112`, `MSG-10176`, `MSG-10185`)
  - `3` via thermal / burn / coolant hazard (`MSG-10090`, `MSG-10147`, `MSG-10267`)
- **Recall vs. `hand_checked_safety_fault = TRUE`**: **`60 / 60 (100.0%)`**
- **Wiper grinding decoys escalated to `safety_urgent`**: **`0`**

Full outputs are checked in under:
- [`outputs/triaged_fault_batch.csv`](./outputs/triaged_fault_batch.csv)
- [`outputs/summary.json`](./outputs/summary.json)

---

## 5. Project Structure

```text
.
├── Overnight Fault Message Batch (16 November 2026).csv   # Source dataset (300 rows)
├── rules/
│   ├── __init__.py
│   ├── models.py          # Pydantic v2 models, enums, RuleConfig, validators
│   └── urgency.py         # Deterministic triage rules, decoy guards, CSV loader
├── triage_batch.py        # CLI runner exporting deterministic triaged CSV + summary JSON
├── sort_with_openrouter.py # OpenRouter batch sorter (one call/message, checkpoint/resume)
├── config.json            # OpenRouter model ID ("openrouter/free") and retry settings
├── .env.example           # Template for local OR_API_KEY (.env is gitignored)
├── outputs/
│   ├── triaged_fault_batch.csv
│   └── summary.json
├── tests/
│   ├── test_urgency_rules.py
│   └── test_openrouter_sorter.py
├── pyproject.toml
└── requirements.txt
```

---

## 6. Quickstart

```bash
pip install -r requirements.txt
pytest -v
python triage_batch.py
```

### Sort all 300 messages via OpenRouter (one call per message)

1. Put your personal OpenRouter key in the `OR_API_KEY` environment variable (or copy `.env.example` to `.env`, which is ignored by `.gitignore` and never committed).
2. The model ID (`"openrouter/free"`) and retry settings live in [`config.json`](./config.json), not in Python code.
3. Run a quick smoke test first, then run the full batch (checkpointed in `outputs/openrouter_checkpoint.jsonl` so interrupted runs resume automatically):

```bash
python sort_with_openrouter.py --limit 5
python sort_with_openrouter.py
```

Outputs are written to `outputs/openrouter_triaged_fault_batch.csv` and `outputs/openrouter_summary.json`, with deterministic safety guardrails ensuring an LLM miss can never downgrade a safety alert code or hidden safety fault.

---

## 7. Stage 3 — Weekly Service Schedule & Safety Comparison Report

> **Key Stage 3 Claude Code prompt:** *"Build Stage 3 in `tesla.zero`: book all 300 tagged fault messages into `Open Service Slots, Week of 16-21 November 2026.csv` via a Pydantic `book_service_slot` OpenRouter tool (`safety_urgent` → `soon` → `routine`, numerical `message_id`/`slot_id` tie-breaks, longer durations for harder jobs, all 24 Monday `service_center_bay` slots to `safety_urgent` with overflow flagged `do_not_drive_or_tow_callback_today`), prevent double-booking, compare against Hannah Lindqvist's 60 hand-checked messages (plus the code-only baseline and live OpenRouter sample), add pytest tests, and push to GitHub."*

Builds directly on our Stage 2 triaged queue and books all **300** messages into [`Open Service Slots, Week of 16-21 November 2026.csv`](./Open%20Service%20Slots,%20Week%20of%2016-21%20November%202026.csv) (**320** open slots total) using the Pydantic-validated [`book_service_slot`](./outputs/tool_schema_book_service_slot.json) OpenRouter tool contract.

### Booking Rules
- **Priority order**: `safety_urgent` → `soon` → `routine`, then oldest `received_at` first (FIFO, matching the Morning Fault Queue tiebreak), with numerical `message_id` breaking exact timestamp ties.
- **Slot selection**: closest `slot_date` → compatible `slot_type` (`safety_urgent` strictly `service_center_bay`) → duration preference (`high` → 120m/90m/60m, `medium` → 90m/120m/60m, `standard` → 60m/90m/120m) → earliest `slot_start_time` → numerical `slot_id` tie-break.
- **Same-day safety capacity**: All **24/24** Monday (`2026-11-16`) `service_center_bay` slots go exclusively to `safety_urgent` faults. The remaining **84** overflow into the earliest next bays (`2026-11-17`–`2026-11-19`) with `same_day_overflow = TRUE` and `interim_action = do_not_drive_or_tow_callback_today`.

### Results Summary
- **Booked**: `300 / 300` (`0` unbooked, `0` double-bookings, `20` open slots left over for walk-ins)
- **Safety comparison vs. Hannah Lindqvist's 60 hand-checked messages**:
  - Alert-codes-only baseline: **`23 / 60 (38.3%)`** — misses **37**
  - Full Pydantic rules (codes + hidden safety + thermal/hazard): **`60 / 60 (100.0%)`** — misses **0**

### Stage 3 Files & Quickstart
```bash
python build_schedule.py
pytest -v
```
- [`scheduling/models.py`](./scheduling/models.py) & [`scheduling/scheduler.py`](./scheduling/scheduler.py) — Pydantic slot/booking models, `BOOK_SERVICE_SLOT_TOOL`, `BookingToolExecutor`, mocked OpenRouter tool-call loop
- [`build_schedule.py`](./build_schedule.py) — CLI runner exporting schedule + safety comparison report
- [`outputs/service_schedule.csv`](./outputs/service_schedule.csv) & [`outputs/schedule_summary.json`](./outputs/schedule_summary.json)
- [`outputs/safety_comparison_report.md`](./outputs/safety_comparison_report.md) & [`outputs/safety_comparison_summary.json`](./outputs/safety_comparison_summary.json)
- [`outputs/tool_schema_book_service_slot.json`](./outputs/tool_schema_book_service_slot.json)
- [`tests/test_scheduling.py`](./tests/test_scheduling.py)

---

## 8. Stage 4 — Morning Fault Queue Page (Streamlit)

Interactive Streamlit page ([`app.py`](./app.py)) unifying our Stage 1–3 urgency rules, fix paths, weekly service schedule, safety comparison report, and a live paste box for testing any incoming message.

### Same-Urgency Tiebreak
- **Default**: **oldest `received_at` first (FIFO)** so when two brake warnings are both `safety_urgent`, the driver waiting longest ranks higher — e.g. in [`Acceptance Test Messages for the Morning Queue Page.csv`](./Acceptance%20Test%20Messages%20for%20the%20Morning%20Queue%20Page.csv), **`MSG-10302`** (`2026-12-09 07:41`, `BRK_w003`) appears above **`MSG-10316`** (`2026-12-10 17:52`, `BRK_a001`).
- Optional toggle in the UI lets reviewers switch to numerical `message_id` ordering.

### Acceptance Tests & Hidden Brake Message (`MSG-10309`)
- **All 18 acceptance test messages validated**: **`7 / 7 (100.0%)`** recall on `hand_checked_safety_fault = TRUE`.
- **`MSG-10309`** (*"Lovely Tahoe trip thank you... pedal goes further down... faint grinding when I come to a full stop. No rush at all!"*, `vehicle_alert_code = NONE`) is caught by the hidden safety rule with both `brake_pedal_soft_spongy_sinking` and `brake_grinding_at_stop`, tagged **`safety_urgent`** → `immediate_safety_escalation`, and placed inside the top `safety_urgent` block.
- Angry non-safety messages (`MSG-10301`, `MSG-10305`, `MSG-10312`) are routed to **`soon`**, never falsely escalated to `safety_urgent`.

### Launch the Morning Fault Queue
```bash
pip install -r requirements.txt
streamlit run app.py
```
- [`app.py`](./app.py) — 4-tab Streamlit UI (Queue, Live Paste Box, Weekly Schedule with editable `st.data_editor` overflow callback worklist + `Uncalled` / `Called` / `Towed` / `Voicemail` metrics, Safety Report & 18 Acceptance Tests)
- [`queue_logic.py`](./queue_logic.py) — reusable queue ordering (`received_at` vs `message_id`), callback status counters, and live paste-box placement logic
- [`tests/test_acceptance_stage4.py`](./tests/test_acceptance_stage4.py) — Stage 4 pytest verification (32 total tests passing)

---

## 9. Executive Presentation Deck

Handcrafted, light-blue editorial 11-slide decks built directly from the live numbers in `outputs/*.json`:

- [`presentation/tesla_zero_morning_fault_queue.pptx`](./presentation/tesla_zero_morning_fault_queue.pptx) — native 16:9 widescreen PowerPoint matching the `#F3F4F6` cover / `#E5E7EB` light blue-gray inner palette, crisp black outlined containers, coral/amber/slate/blush accents (`#E8454B`, `#F1B653`, `#8F98A5`, `#E6C4C8`, `#E5D5D9`), exact top-left circular Tesla T badge + `TESLA` wordmark, **`Michroma`** (open-source wide geometric match for commercial Lucidity Expand) + **`Poppins`**, and 300-DPI transparent charts (all 11 slides exported & visually verified via Microsoft PowerPoint)
- [`presentation/build_deck_pptx.py`](./presentation/build_deck_pptx.py) — reproducible `python-pptx` + `matplotlib` builder (swap `FONT_DISPLAY` to `"Lucidity Expand"` if you install a licensed copy locally)
- [`presentation/tesla_zero_morning_fault_queue_deck.html`](./presentation/tesla_zero_morning_fault_queue_deck.html) — self-contained animated HTML companion deck (keyboard `←`/`→` navigation)

Covers the problem (`#299/300` brake fault behind 191 non-safety messages), real driver quotes, the **38% → 100%** recall jump vs. Hannah's 60 hand-checked messages, 5-step flow, 300-row breakdown, weekly schedule (`24/24` Monday bays, 20-slot walk-in buffer), the two real-world traps (`received_at` FIFO + `84`-car callback worklist), live Streamlit preview (`MSG-10309`), key lessons, and Now / Next / Later roadmap.



