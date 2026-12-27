# Stage 3 Safety Comparison & Service Schedule Report

Comparison of our automated safety tagging against the **60 messages Hannah Lindqvist checked by hand** (`hand_checked_safety_fault = TRUE` in `Overnight Fault Message Batch (16 November 2026).csv`), plus the completed **300/300 service schedule** for the week of **16–21 November 2026**.

---

## 1. Safety Tags vs. Hannah Lindqvist's 60 Hand-Checked Messages

| Approach | Hand-Checked Caught (TP) | Hand-Checked Missed (FN) | Recall | Extra Unchecked Escalated |
| :--- | ---: | ---: | ---: | ---: |
| Alert codes only (6 safety codes) | 23 / 60 | 37 | **38.3%** | 41 |
| **Full Pydantic rules (codes + hidden safety + thermal/hazard)** | **60 / 60** | **0** | **100.0%** | **48** |
| OpenRouter live sample (`openrouter/free`, 36 live calls before daily cap) | 8 / 8 | 0 | **100.0%** | — (`0` guardrail overrides) |

### Why alert codes alone miss 61.7% of Hannah's hand-checked faults
Alert-code matching catches only **23 / 60** hand-checked safety faults. The remaining **37 / 60** had `vehicle_alert_code = NONE` with brake/steering symptoms described in polite, minimizing prose (*"no rush"*, *"not urgent"*, *"happy to wait"*):

`MSG-10002, MSG-10013, MSG-10032, MSG-10036, MSG-10050, MSG-10062, MSG-10069, MSG-10076, MSG-10083, MSG-10091, MSG-10101, MSG-10127, MSG-10132, MSG-10140, MSG-10149, MSG-10153, MSG-10165, MSG-10170, MSG-10174, MSG-10189, MSG-10198, MSG-10208, MSG-10219, MSG-10223, MSG-10226, MSG-10230, MSG-10240, MSG-10245, MSG-10248, MSG-10253, MSG-10269, MSG-10274, MSG-10278, MSG-10286, MSG-10292, MSG-10296, MSG-10299`

Our hidden safety rule catches **all 37 / 37**, bringing recall from **38.3% → 100.0%**.

### Why 48 additional unchecked messages are also escalated to `safety_urgent`
In the source CSV, `hand_checked = TRUE` was only marked on 60 rows (the other 240 rows are `hand_checked = FALSE`, i.e., **not yet reviewed**, not confirmed safe). Our rules escalate these 48 unchecked rows out of caution:

- **`hazard_or_thermal_risk`** (3 rows): `MSG-10090, MSG-10147, MSG-10267`
- **`hidden_safety_symptom`** (4 rows): `MSG-10006, MSG-10112, MSG-10176, MSG-10185`
- **`safety_alert_code`** (41 rows): `MSG-10009, MSG-10016, MSG-10018, MSG-10022, MSG-10048, MSG-10066, MSG-10073, MSG-10079, MSG-10087, MSG-10096, MSG-10100, MSG-10110, MSG-10114, MSG-10117, MSG-10119, MSG-10144, MSG-10151, MSG-10154, MSG-10172, MSG-10178, MSG-10180, MSG-10183, MSG-10193, MSG-10200, MSG-10211, MSG-10218, MSG-10224, MSG-10229, MSG-10233, MSG-10237, MSG-10243, MSG-10247, MSG-10249, MSG-10259, MSG-10262, MSG-10276, MSG-10280, MSG-10282, MSG-10284, MSG-10289, MSG-10297`

---

## 2. Weekly Service Schedule Summary (16–21 November 2026)

- **Messages booked**: `300 / 300` (`0` unbooked)
- **Slots**: `320` initial open → `300` booked, **`20` remaining open**, **`0` double-bookings**
- **Same-day Monday (`2026-11-16`) bay allocation**: **`24 / 24`** `service_center_bay` slots went exclusively to `safety_urgent` faults
- **Same-day safety capacity reality**: Because `2026-11-16` only has **24** `service_center_bay` slots (and 48 total slots across all channels), **`24`** `safety_urgent` faults are booked on Monday `2026-11-16` and **`84`** overflow to the earliest next bays (`2026-11-17`–`2026-11-19`) with `same_day_overflow = TRUE` and `interim_action = do_not_drive_or_tow_callback_today`.

### Bookings by Urgency × Date

| Urgency | Mon 11-16 | Tue 11-17 | Wed 11-18 | Thu 11-19 | Fri 11-20 | Sat 11-21 | Total |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `safety_urgent` | 24 | 34 | 42 | 8 | 0 | 0 | **108** |
| `soon` | 24 | 28 | 24 | 6 | 0 | 0 | **82** |
| `routine` | 0 | 0 | 0 | 52 | 58 | 0 | **110** |

### Bookings by Urgency × Slot Type

| Urgency | `service_center_bay` | `mobile_service_visit` | `remote_ota_or_diagnostic` | `support_callback` |
| :--- | ---: | ---: | ---: | ---: |
| `safety_urgent` | 108 | 0 | 0 | 0 |
| `soon` | 3 | 37 | 26 | 16 |
| `routine` | 71 | 23 | 10 | 6 |

### Bookings by Urgency × Slot Duration (Harder Jobs → Longer Slots)

| Urgency | `120m` | `90m` | `60m` |
| :--- | ---: | ---: | ---: |
| `safety_urgent` | 18 | 21 | 69 |
| `soon` | 2 | 11 | 69 |
| `routine` | 4 | 11 | 95 |

### Hannah's 60 Hand-Checked Safety Faults — Booked Dates

`2026-11-16`: **17**, `2026-11-17`: **18**, `2026-11-18`: **22**, `2026-11-19`: **3**

---

## 3. Booking Rules & OpenRouter Tool Contract

- **Priority order**: `safety_urgent` → `soon` → `routine`, then oldest `received_at` first (FIFO, matching the Morning Fault Queue tiebreak), with numerical `message_id` breaking exact timestamp ties.
- **Slot selection order**: closest `slot_date` → compatible `slot_type` (`safety_urgent` strictly `service_center_bay`) → duration preference (`high` → 120m/90m/60m, `medium` → 90m/120m/60m, `standard` → 60m/90m/120m) → earliest `slot_start_time` → numerical `slot_id` tie-break.
- **Tool schema**: Every booking is executed and Pydantic-validated through [`book_service_slot`](./tool_schema_book_service_slot.json) (`BookingToolExecutor`), preventing double-bookings and blocking incompatible slot types.
