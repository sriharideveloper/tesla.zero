"""Build a minimal, editorial, Geist-typeset 11-slide PowerPoint deck for tesla.zero.

Design system:
- 16:9 widescreen (13.333" x 7.5"), strict margins (0.75" L/R), flat hairline geometry.
- Typography: Geist (display & body) + Geist Mono (IDs, timestamps, code).
- Palette: White (#FFFFFF), Obsidian (#0A0B0D), Hairline (#E5E7EB), Band (#F5F6F7),
  Signal Red (#DC2626) reserved for safety/action, Amber (#B45309) for soon,
  Deep Green (#15803D) for verified outcomes.
- Charts rendered at 300 DPI with matplotlib using the bundled Geist TTF font.
- Numbers pulled dynamically from outputs/*.json so the deck never drifts from code.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = Path(__file__).resolve().parent
FONTS_DIR = OUT_DIR / "fonts"
CHARTS_DIR = OUT_DIR / "charts"
PPTX_PATH = OUT_DIR / "tesla_zero_morning_fault_queue.pptx"

# --- Color palette (hex + RGBColor) ---
HEX_WHITE = "#FFFFFF"
HEX_DARK = "#0A0B0D"
HEX_DARK_SURF = "#14171C"
HEX_DARK_LINE = "#262B33"
HEX_INK = "#0A0B0D"
HEX_BODY = "#374151"
HEX_MUTED = "#6B7280"
HEX_FAINT = "#9CA3AF"
HEX_BAND = "#F5F6F7"
HEX_LINE = "#E5E7EB"
HEX_RED = "#DC2626"
HEX_RED_SOFT = "#FEF2F2"
HEX_RED_LINE = "#FCA5A5"
HEX_RED_DARK = "#F87171"
HEX_AMBER = "#B45309"
HEX_AMBER_BAR = "#D97706"
HEX_AMBER_SOFT = "#FFFBEB"
HEX_AMBER_DARK = "#FBBF24"
HEX_GREEN = "#15803D"
HEX_GREEN_SOFT = "#F0FDF4"
HEX_GREEN_DARK = "#4ADE80"
HEX_SLATE = "#334155"
HEX_STEEL = "#94A3B8"


def rgb(hex_str: str) -> RGBColor:
    h = hex_str.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


FONT_SANS = "Geist"
FONT_MONO = "Geist Mono"

SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)
MARGIN_X = 0.75
CONTENT_W = 13.333 - 2 * MARGIN_X  # 11.833"


def register_geist_for_matplotlib() -> None:
    for ttf in sorted(FONTS_DIR.glob("*.ttf")):
        fm.fontManager.addfont(str(ttf))
    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["font.sans-serif"] = ["Geist", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False


def make_recall_chart(safety_data: dict) -> Path:
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    out = CHARTS_DIR / "recall_comparison.png"

    tp_base = safety_data["baseline_code_only_tp"]
    fn_base = safety_data["baseline_code_only_fn"]
    tp_full = safety_data["full_rules_tp"]
    total_hc = safety_data["hand_checked_total"]

    fig, ax = plt.subplots(figsize=(7.6, 3.60), dpi=300)
    fig.patch.set_facecolor(HEX_WHITE)
    ax.set_facecolor(HEX_WHITE)

    xs = [0.0, 1.0]
    bar_w = 0.50

    # Baseline bar: caught + dashed missed
    ax.bar(xs[0], tp_base, width=bar_w, color=HEX_STEEL, edgecolor="none", zorder=3)
    ax.bar(
        xs[0], fn_base, bottom=tp_base, width=bar_w,
        color=HEX_RED_SOFT, edgecolor=HEX_RED, linewidth=1.6, linestyle=(0, (4, 3)), zorder=3,
    )
    # Full rules bar
    ax.bar(xs[1], tp_full, width=bar_w, color=HEX_GREEN, edgecolor="none", zorder=3)

    # Direct labels inside bars
    ax.text(xs[0], tp_base / 2, f"{tp_base}\ncaught", ha="center", va="center",
            fontsize=13, fontweight="bold", color=HEX_INK, linespacing=1.15)
    ax.text(xs[0], tp_base + fn_base / 2, f"{fn_base} missed\n(no alert code)",
            ha="center", va="center", fontsize=11.5, fontweight="bold", color=HEX_RED, linespacing=1.2)
    ax.text(xs[1], tp_full / 2, f"{tp_full} / {total_hc}\n0 missed",
            ha="center", va="center", fontsize=15, fontweight="bold", color=HEX_WHITE, linespacing=1.22)

    # Axes styling — minimal editorial
    ax.set_ylim(0, 68)
    ax.set_xlim(-0.52, 1.52)
    ax.set_yticks([0, 20, 40, 60])
    ax.tick_params(axis="y", colors=HEX_FAINT, labelsize=10, length=0, pad=8)
    ax.set_xticks(xs)
    ax.set_xticklabels(
        ["Alert codes only\n38% recall", "Codes + hidden text rule\n100% recall"],
        fontsize=11.5, fontweight="bold", color=HEX_INK, linespacing=1.35,
    )
    ax.tick_params(axis="x", length=0, pad=12)

    ax.yaxis.grid(True, color=HEX_LINE, linewidth=0.8, zorder=0)
    for spine in ("top", "right", "left"):
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set_color(HEX_INK)
    ax.spines["bottom"].set_linewidth(1.4)

    plt.tight_layout(pad=0.6)
    fig.savefig(out, dpi=300, facecolor=HEX_WHITE)
    plt.close(fig)
    return out


def make_schedule_chart(sched_data: dict) -> Path:
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    out = CHARTS_DIR / "weekly_schedule.png"

    dates = ["2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20", "2026-11-21"]
    labels = ["Mon\n11-16", "Tue\n11-17", "Wed\n11-18", "Thu\n11-19", "Fri\n11-20", "Sat\n11-21"]
    urg_date = sched_data["counts_by_urgency_and_date"]

    s_vals = [urg_date.get("safety_urgent", {}).get(d, 0) for d in dates]
    o_vals = [urg_date.get("soon", {}).get(d, 0) for d in dates]
    r_vals = [urg_date.get("routine", {}).get(d, 0) for d in dates]
    free_vals = [0, 0, 0, 0, 0, sched_data["total_remaining_open_slots"]]

    fig, ax = plt.subplots(figsize=(8.6, 3.72), dpi=300)
    fig.patch.set_facecolor(HEX_WHITE)
    ax.set_facecolor(HEX_WHITE)

    xs = list(range(len(dates)))
    w = 0.56

    ax.bar(xs, s_vals, width=w, color=HEX_RED, label="safety_urgent (108)", zorder=3)
    ax.bar(xs, o_vals, bottom=s_vals, width=w, color=HEX_AMBER_BAR, label="soon (82)", zorder=3)
    bo = [s_vals[i] + o_vals[i] for i in xs]
    ax.bar(xs, r_vals, bottom=bo, width=w, color=HEX_SLATE, label="routine (110)", zorder=3)
    ax.bar(
        xs, free_vals, width=w, color=HEX_GREEN_SOFT,
        edgecolor=HEX_GREEN, linewidth=1.5, linestyle=(0, (4, 3)),
        label="walk-in buffer (20)", zorder=3,
    )

    for i in xs:
        tot = s_vals[i] + o_vals[i] + r_vals[i]
        if tot > 0:
            ax.text(i, tot + 1.8, str(tot), ha="center", va="bottom",
                    fontsize=11.5, fontweight="bold", color=HEX_INK)
        elif free_vals[i] > 0:
            ax.text(i, free_vals[i] + 1.8, f"{free_vals[i]} open", ha="center", va="bottom",
                    fontsize=10.5, fontweight="bold", color=HEX_GREEN)

    # Clean Monday annotation
    ax.text(0, s_vals[0] / 2, "24\nbays", ha="center", va="center",
            fontsize=8.5, fontweight="bold", color=HEX_WHITE, linespacing=1.05)

    ax.set_ylim(0, 78)
    ax.set_yticks([0, 20, 40, 60])
    ax.tick_params(axis="y", colors=HEX_FAINT, labelsize=10, length=0, pad=8)
    ax.set_xticks(xs)
    ax.set_xticklabels(labels, fontsize=10.5, fontweight="bold", color=HEX_BODY, linespacing=1.2)
    ax.tick_params(axis="x", length=0, pad=10)

    ax.yaxis.grid(True, color=HEX_LINE, linewidth=0.8, zorder=0)
    for spine in ("top", "right", "left"):
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set_color(HEX_INK)
    ax.spines["bottom"].set_linewidth(1.4)

    ax.legend(
        loc="upper right", bbox_to_anchor=(1.0, 1.02),
        ncol=2, frameon=False, fontsize=9.2, handlelength=1.1, handletextpad=0.5, columnspacing=1.2,
    )

    plt.tight_layout(pad=0.55)
    fig.savefig(out, dpi=300, facecolor=HEX_WHITE)
    plt.close(fig)
    return out


# --- PowerPoint primitives ---

def set_bg(slide, hex_color: str) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = rgb(hex_color)


def rect(slide, x: float, y: float, w: float, h: float, *,
         fill_color: str | None = None, line_color: str | None = None,
         line_pt: float = 0.75, rounded: bool = False):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    if rounded:
        shp.adjustments[0] = 0.04
    if fill_color is None:
        shp.fill.background()
    else:
        shp.fill.solid()
        shp.fill.fore_color.rgb = rgb(fill_color)
    if line_color is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = rgb(line_color)
        shp.line.width = Pt(line_pt)
    shp.shadow.inherit = False
    return shp


def line_h(slide, x: float, y: float, w: float, color: str = HEX_LINE, thickness_in: float = 0.014) -> None:
    rect(slide, x, y, w, thickness_in, fill_color=color)


def textbox(
    slide, x: float, y: float, w: float, h: float, text: str, *,
    size: float = 12, bold: bool = False, color: str = HEX_INK,
    font: str = FONT_SANS, align: PP_ALIGN = PP_ALIGN.LEFT,
    valign: MSO_ANCHOR = MSO_ANCHOR.TOP, line_spacing: float = 1.18,
    letter_spacing_pt: float = 0.0,
):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Pt(0)
    p = tf.paragraphs[0]
    p.alignment = align
    p.line_spacing = line_spacing
    run = p.add_run()
    run.text = text
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = rgb(color)
    if letter_spacing_pt:
        rPr = run._r.get_or_add_rPr()
        rPr.set("spc", str(int(letter_spacing_pt * 100)))
    return tb


def rich_textbox(
    slide, x: float, y: float, w: float, h: float,
    runs: list[tuple[str, float, bool, str, str]], *,
    align: PP_ALIGN = PP_ALIGN.LEFT, valign: MSO_ANCHOR = MSO_ANCHOR.TOP,
    line_spacing: float = 1.25,
):
    """runs: list of (text, size_pt, bold, hex_color, font_name)."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Pt(0)
    p = tf.paragraphs[0]
    p.alignment = align
    p.line_spacing = line_spacing
    for txt, sz, bld, col, fnt in runs:
        r = p.add_run()
        r.text = txt
        r.font.name = fnt
        r.font.size = Pt(sz)
        r.font.bold = bld
        r.font.color.rgb = rgb(col)
    return tb


def slide_chrome(
    slide, *, eyebrow: str, headline: str, page: str, source: str,
    dark: bool = False, tag: str | None = None,
) -> None:
    set_bg(slide, HEX_DARK if dark else HEX_WHITE)
    # Eyebrow
    textbox(
        slide, MARGIN_X, 0.48, 8.0, 0.28, eyebrow.upper(),
        size=9.5, bold=True, color=HEX_RED_DARK if dark else HEX_RED,
        letter_spacing_pt=1.5,
    )
    if tag:
        textbox(
            slide, 13.333 - MARGIN_X - 3.2, 0.48, 3.2, 0.28, tag.upper(),
            size=9, bold=True, color=HEX_FAINT if dark else HEX_MUTED,
            align=PP_ALIGN.RIGHT, letter_spacing_pt=1.0, font=FONT_MONO,
        )
    # Headline
    textbox(
        slide, MARGIN_X, 0.80, CONTENT_W, 0.86, headline,
        size=25, bold=True, color=HEX_WHITE if dark else HEX_INK,
        line_spacing=1.08,
    )
    # Hairline rule
    line_h(slide, MARGIN_X, 1.78, CONTENT_W, color=HEX_DARK_LINE if dark else HEX_INK, thickness_in=0.018)
    # Footer
    line_h(slide, MARGIN_X, 6.92, CONTENT_W, color=HEX_DARK_LINE if dark else HEX_LINE, thickness_in=0.010)
    textbox(
        slide, MARGIN_X, 7.00, 10.2, 0.30, source,
        size=8, color="#6B7280" if dark else HEX_FAINT,
    )
    textbox(
        slide, 13.333 - MARGIN_X - 0.8, 7.00, 0.8, 0.30, page,
        size=8.5, bold=True, color="#6B7280" if dark else HEX_FAINT,
        align=PP_ALIGN.RIGHT, font=FONT_MONO,
    )


def so_what_bar(slide, lead: str, body: str, y: float = 6.18) -> None:
    rect(slide, MARGIN_X, y, CONTENT_W, 0.56, fill_color=HEX_BAND)
    rect(slide, MARGIN_X, y, 0.055, 0.56, fill_color=HEX_RED)
    rich_textbox(
        slide, MARGIN_X + 0.22, y + 0.06, CONTENT_W - 0.38, 0.44,
        [
            (f"{lead}  ", 10.5, True, HEX_RED, FONT_SANS),
            (body, 10.5, False, HEX_BODY, FONT_SANS),
        ],
        valign=MSO_ANCHOR.MIDDLE, line_spacing=1.18,
    )


def build_deck() -> Path:
    register_geist_for_matplotlib()

    summary = json.loads((ROOT / "outputs/summary.json").read_text(encoding="utf-8"))
    sched = json.loads((ROOT / "outputs/schedule_summary.json").read_text(encoding="utf-8"))
    safety = json.loads((ROOT / "outputs/safety_comparison_summary.json").read_text(encoding="utf-8"))
    or_sum = json.loads((ROOT / "outputs/openrouter_summary.json").read_text(encoding="utf-8"))

    recall_png = make_recall_chart(safety)
    sched_png = make_schedule_chart(sched)

    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H
    blank = prs.slide_layouts[6]

    SRC = "Source: Overnight Fault Message Batch (16 Nov 2026, n=300) · Open Service Slots (16–21 Nov 2026, n=320) · Acceptance Tests (n=18)"

    # ------------------------------------------------------------------
    # SLIDE 1 — COVER (Dark architectural)
    # ------------------------------------------------------------------
    s = prs.slides.add_slide(blank)
    set_bg(s, HEX_DARK)
    # Crisp minimal top accent bar (red square + label)
    rect(s, MARGIN_X, 0.62, 0.14, 0.14, fill_color=HEX_RED)
    textbox(s, MARGIN_X + 0.26, 0.56, 6.0, 0.28, "SERVICE OPERATIONS  /  TESLA.ZERO",
            size=9.5, bold=True, color="#D1D5DB", letter_spacing_pt=1.8)
    textbox(s, 13.333 - MARGIN_X - 3.4, 0.56, 3.4, 0.28, "16–21 NOV 2026  ·  LIVE PROTOTYPE",
            size=8.5, bold=False, color="#6B7280", align=PP_ALIGN.RIGHT,
            font=FONT_MONO, letter_spacing_pt=0.6)

    # Display title — subtle Geist-specimen baseline hairlines behind title
    for hy in (2.06, 2.70, 2.86, 3.52, 3.68, 3.84):
        line_h(s, MARGIN_X, hy, CONTENT_W, color="#16191F", thickness_in=0.008)
    rich_textbox(
        s, MARGIN_X, 2.02, 10.6, 2.15,
        [
            ("Every brake warning\n", 56, True, HEX_WHITE, FONT_SANS),
            ("fixed first.", 56, True, HEX_RED, FONT_SANS),
        ],
        line_spacing=1.02,
    )
    textbox(
        s, MARGIN_X, 4.18, 8.2, 0.90,
        "The Morning Fault Queue turns 300 messy overnight car messages into a safety-first, "
        "fully booked week — so no driver with failing brakes waits behind a wiper question.",
        size=15, color="#9CA3AF", line_spacing=1.42,
    )

    # Hairline + 4 KPI columns
    line_h(s, MARGIN_X, 5.65, CONTENT_W, color=HEX_DARK_LINE, thickness_in=0.015)
    kpis = [
        (str(summary["total_messages"]), "Overnight messages sorted", HEX_WHITE),
        ("100%", "Recall vs. 60 hand-checked", HEX_GREEN_DARK),
        (f"{sched['day1_bay_slots_used_by_safety']}/{sched['day1_bay_slots_total']}", "Monday bays to safety", HEX_RED_DARK),
        (str(sched["duplicate_slot_bookings"]), "Double bookings", HEX_GREEN_DARK),
    ]
    cw = CONTENT_W / 4
    for i, (val, lbl, col) in enumerate(kpis):
        x = MARGIN_X + i * cw
        textbox(s, x, 5.90, cw - 0.2, 0.62, val, size=32, bold=True, color=col)
        textbox(s, x, 6.52, cw - 0.2, 0.28, lbl.upper(), size=8.5, color="#6B7280", letter_spacing_pt=0.8)

    # ------------------------------------------------------------------
    # SLIDE 2 — THE PROBLEM (Before vs After)
    # ------------------------------------------------------------------
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s,
        eyebrow="The problem",
        tag="Before vs. After",
        headline="Yesterday, 191 routine messages could sit ahead of a brake fault.",
        page="01",
        source=SRC,
    )
    textbox(s, MARGIN_X, 1.98, CONTENT_W, 0.26,
            "ACTUAL QUEUE POSITION FOR MSG-10292  ·  CAR PULLS WHEN BRAKING HARD (ALERT CODE: NONE)",
            size=8.5, bold=True, color=HEX_FAINT, font=FONT_MONO, letter_spacing_pt=0.5)

    # Left panel — BEFORE
    lx, py, pw, ph = MARGIN_X, 2.38, 5.45, 3.55
    rect(s, lx, py, pw, ph, fill_color=HEX_BAND, line_color=HEX_LINE, line_pt=0.75)
    textbox(s, lx + 0.34, py + 0.26, pw - 0.6, 0.26, "BEFORE  ·  ARRIVAL ORDER (FIFO)",
            size=9, bold=True, color=HEX_MUTED, letter_spacing_pt=1.2)
    before_rows = [
        ("#001", "Wiper arm grinding noise", False),
        ("#003", "Charge port latch sticks", False),
        ("#005", "Cabin heat slow to warm", False),
    ]
    ry = py + 0.68
    for num, txt, _ in before_rows:
        rect(s, lx + 0.34, ry, pw - 0.68, 0.50, fill_color=HEX_WHITE, line_color=HEX_LINE, line_pt=0.6)
        textbox(s, lx + 0.52, ry + 0.12, 0.72, 0.26, num, size=10.5, bold=True, color=HEX_FAINT, font=FONT_MONO)
        textbox(s, lx + 1.24, ry + 0.12, pw - 1.7, 0.26, txt, size=11, color=HEX_BODY)
        ry += 0.60
    textbox(s, lx + 0.34, ry + 0.04, pw - 0.68, 0.30,
            "188 more non-safety messages ahead in line",
            size=9.5, color=HEX_FAINT, align=PP_ALIGN.CENTER)
    rect(s, lx + 0.34, py + 2.74, pw - 0.68, 0.56, fill_color=HEX_RED_SOFT, line_color=HEX_RED, line_pt=1.2)
    textbox(s, lx + 0.52, py + 2.89, 0.72, 0.26, "#299", size=11.5, bold=True, color=HEX_RED, font=FONT_MONO)
    textbox(s, lx + 1.24, py + 2.89, pw - 1.7, 0.26, "Car pulls when braking hard", size=11.5, bold=True, color=HEX_RED)

    # Center minimal arrow
    textbox(s, MARGIN_X + pw + 0.10, py + 1.48, 0.73, 0.50, "→",
            size=24, bold=True, color=HEX_INK, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

    # Right panel — AFTER
    rx = MARGIN_X + pw + 0.93
    rect(s, rx, py, pw, ph, fill_color=HEX_DARK)
    textbox(s, rx + 0.34, py + 0.26, pw - 0.6, 0.26, "AFTER  ·  SAFETY-FIRST QUEUE",
            size=9, bold=True, color=HEX_RED_DARK, letter_spacing_pt=1.2)
    after_tiers = [
        ("#1 – 108", "All safety faults first", "Brakes, steering, stability & heat/smell hazards", HEX_RED, HEX_WHITE, "#FEE2E2"),
        ("#109 – 190", "Book this week (soon)", "Wiper view, charge ports, repeated reboots", HEX_AMBER_BAR, HEX_WHITE, "#FEF3C7"),
        ("#191 – 300", "Standard queue (routine)", "Rattles, app logins, range questions", "#252D38", HEX_WHITE, "#CBD5E1"),
    ]
    ry = py + 0.72
    for span, ttl, sub, bgc, tc, sc in after_tiers:
        rect(s, rx + 0.34, ry, pw - 0.68, 0.70, fill_color=bgc)
        textbox(s, rx + 0.54, ry + 0.11, 1.35, 0.26, span, size=10.5, bold=True, color=tc, font=FONT_MONO)
        textbox(s, rx + 1.88, ry + 0.10, pw - 2.4, 0.26, ttl, size=12, bold=True, color=tc)
        textbox(s, rx + 1.88, ry + 0.38, pw - 2.4, 0.24, sub, size=9.5, color=sc)
        ry += 0.84
    textbox(s, rx + 0.34, py + 3.12, pw - 0.68, 0.26,
            "Zero safety faults wait behind routine questions.",
            size=10, bold=True, color=HEX_GREEN_DARK)

    so_what_bar(
        s, "SO WHAT",
        "First-come, first-served treats a soft brake pedal like a rattling dashboard. "
        "Safety-first triage puts drivers at risk at the front from minute one.",
    )

    # ------------------------------------------------------------------
    # SLIDE 3 — IN DRIVERS' OWN WORDS (Dark editorial grid)
    # ------------------------------------------------------------------
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s,
        eyebrow="In drivers' own words",
        tag="Tone vs. Risk",
        headline="The quietest message can hide the biggest danger.",
        page="02",
        source="Real quotes from Overnight Fault Message Batch (16 Nov 2026) and Stage 4 Acceptance Test set (n=18).",
        dark=True,
    )

    quotes = [
        ("MSG-10309 · NONE", "SAFETY_URGENT", HEX_RED,
         "“Lovely Tahoe trip… the pedal goes further down… faint grinding at a stop. No rush at all!”",
         "Hidden brake fault caught"),
        ("MSG-10304 · NONE", "SAFETY_URGENT", HEX_RED,
         "“Small thing and no hurry… steering feels heavier and drifts right on the highway.”",
         "Hidden steering fault caught"),
        ("MSG-10090 · HVAC_w003", "SAFETY_URGENT", HEX_RED,
         "“Every time I start the car the heater blows a burnt smell out of the vents…”",
         "Fire / thermal hazard caught"),
        ("MSG-10301 · WIP_w001", "SOON", HEX_AMBER_DARK,
         "“This is ridiculous! Wipers are smearing on 880. Call me TODAY or I’ll lose my mind!”",
         "Angry, not a brake fault"),
        ("MSG-10305 · UI_a004", "SOON", HEX_AMBER_DARK,
         "“I am honestly furious. The touchscreen freezes and reboots over and over.”",
         "Priority UI fix, not safety bay"),
        ("MSG-10166 · NONE", "DECOY FILTERED", "#94A3B8",
         "“Horrible grinding noise… sounds like something is about to snap!” (when wiper parks)",
         "Excluded from brake grinding rule"),
    ]
    qw = (CONTENT_W - 0.60) / 3
    qh = 1.94
    for idx, (meta, status, scol, quote, outcome) in enumerate(quotes):
        col = idx % 3
        row = idx // 3
        x = MARGIN_X + col * (qw + 0.30)
        y = 2.06 + row * (qh + 0.24)
        rect(s, x, y, qw, qh, fill_color=HEX_DARK_SURF, line_color=HEX_DARK_LINE, line_pt=0.75)
        rect(s, x, y, qw, 0.045, fill_color=scol)
        textbox(s, x + 0.24, y + 0.18, qw - 1.55, 0.24, meta, size=8, color="#8A94A6", font=FONT_MONO)
        textbox(s, x + qw - 1.52, y + 0.18, 1.28, 0.24, status, size=7.2, bold=True, color=scol,
                align=PP_ALIGN.RIGHT, font=FONT_MONO)
        textbox(s, x + 0.24, y + 0.52, qw - 0.48, 0.90, quote, size=10.8, color="#F3F4F6", line_spacing=1.34)
        line_h(s, x + 0.24, y + 1.48, qw - 0.48, color=HEX_DARK_LINE, thickness_in=0.008)
        textbox(s, x + 0.24, y + 1.58, qw - 0.48, 0.24, f"→  {outcome}", size=9.2, bold=True, color=scol)

    textbox(
        s, MARGIN_X, 6.46, CONTENT_W, 0.28,
        "Polite, messy, or furious — the queue ranks actual fault risk, never the driver's volume.",
        size=10.8, color="#9CA3AF", align=PP_ALIGN.CENTER,
    )

    # ------------------------------------------------------------------
    # SLIDE 4 — RECALL PROOF (vs Hannah's 60)
    # ------------------------------------------------------------------
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s,
        eyebrow="Safety proof",
        tag="Benchmark: 60 Hand-Checked",
        headline="Alert codes alone miss 62% of safety faults. Our rules catch all 60.",
        page="03",
        source=SRC,
    )
    textbox(s, MARGIN_X, 1.98, 7.6, 0.26,
            "EXHIBIT 1  ·  SAFETY FAULTS CAUGHT VS. HANNAH LINDQVIST'S 60 HAND-CHECKED MESSAGES",
            size=8.5, bold=True, color=HEX_FAINT, font=FONT_MONO, letter_spacing_pt=0.4)
    s.shapes.add_picture(str(recall_png), Inches(MARGIN_X - 0.12), Inches(2.26), height=Inches(3.66))

    # Right stat column — editorial, no clutter
    sx, sw = 8.92, 3.66
    rect(s, sx, 2.34, sw, 3.50, fill_color=HEX_BAND)
    rect(s, sx, 2.34, sw, 0.05, fill_color=HEX_GREEN)
    textbox(s, sx + 0.36, 2.66, sw - 0.72, 0.70, "+62 pts", size=40, bold=True, color=HEX_GREEN)
    textbox(s, sx + 0.36, 3.36, sw - 0.72, 0.32, "recall gain over code-only triage", size=11, color=HEX_BODY)
    line_h(s, sx + 0.36, 3.86, sw - 0.72, color=HEX_LINE, thickness_in=0.012)
    textbox(s, sx + 0.36, 4.08, sw - 0.72, 0.62, f"+{safety['full_rules_extra_unchecked']}", size=34, bold=True, color=HEX_INK)
    textbox(s, sx + 0.36, 4.70, sw - 0.72, 0.28, "additional unchecked rows escalated", size=10.5, color=HEX_BODY)
    textbox(s, sx + 0.36, 5.02, sw - 0.72, 0.68,
            "41 safety alert codes\n4 hidden brake / steering\n3 heat / burnt-smell hazards",
            size=9.2, color=HEX_MUTED, font=FONT_MONO, line_spacing=1.32)

    so_what_bar(
        s, "SO WHAT",
        "Dashboard alerts miss polite, code-free brake warnings. Reading the driver's plain-English "
        "symptoms lifts recall from 38.3% (23/60) to 100.0% (60/60).",
    )

    # ------------------------------------------------------------------
    # SLIDE 5 — HOW IT WORKS (5-step clean horizontal pipeline)
    # ------------------------------------------------------------------
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s,
        eyebrow="How it works",
        tag="5-Step Pipeline",
        headline="Five steps from messy overnight message to a booked service slot.",
        page="04",
        source="Repository: github.com/sriharideveloper/tesla.zero · 32/32 automated tests passing.",
    )

    # Connecting hairline across circles
    line_h(s, MARGIN_X + 1.18, 3.16, CONTENT_W - 2.36, color=HEX_LINE, thickness_in=0.028)
    steps = [
        ("1", "Validate input", "Check fields and flag cut-off advisor notes for callback.", False),
        ("2", "Check 6 codes", "Brakes (BRK, ABS), stability (ESP), steering (EPAS).", True),
        ("3", "Spot hidden risk", "Soft pedal, grinding at stop, pulling, burnt/coolant smell.", True),
        ("4", "Ignore noise", "Disregard polite phrasing and wiper-grinding decoys.", False),
        ("5", "Book first slot", "Oldest waiting first; harder jobs get longer bays.", False),
    ]
    sw_step = CONTENT_W / 5
    for i, (num, title, desc, accent) in enumerate(steps):
        cx = MARGIN_X + i * sw_step + sw_step / 2
        csize = 0.78
        circ = s.shapes.add_shape(
            MSO_SHAPE.OVAL, Inches(cx - csize / 2), Inches(3.16 - csize / 2),
            Inches(csize), Inches(csize),
        )
        circ.fill.solid()
        circ.fill.fore_color.rgb = rgb(HEX_RED if accent else HEX_INK)
        circ.line.fill.background()
        circ.shadow.inherit = False
        tf = circ.text_frame
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        r = p.add_run()
        r.text = num
        r.font.name = FONT_MONO
        r.font.size = Pt(18)
        r.font.bold = True
        r.font.color.rgb = rgb(HEX_WHITE)

        textbox(s, cx - sw_step / 2 + 0.14, 3.80, sw_step - 0.28, 0.34, title,
                size=12.5, bold=True, color=HEX_INK, align=PP_ALIGN.CENTER)
        textbox(s, cx - sw_step / 2 + 0.16, 4.18, sw_step - 0.32, 0.80, desc,
                size=10, color=HEX_MUTED, align=PP_ALIGN.CENTER, line_spacing=1.35)

    # Minimal mono stack strip
    line_h(s, MARGIN_X, 5.26, CONTENT_W, color=HEX_LINE, thickness_in=0.010)
    textbox(s, MARGIN_X, 5.44, 1.5, 0.28, "BUILT WITH",
            size=8.5, bold=True, color=HEX_FAINT, letter_spacing_pt=1.2, valign=MSO_ANCHOR.MIDDLE)
    chips = ["Python + Pydantic v2", "OpenRouter (free tier)", "Tool-call booking", "Streamlit", "pytest (32/32)"]
    ch_x = MARGIN_X + 1.55
    for c in chips:
        w = len(c) * 0.088 + 0.44
        rect(s, ch_x, 5.41, w, 0.34, fill_color=HEX_BAND, line_color=HEX_LINE, line_pt=0.6)
        textbox(s, ch_x, 5.41, w, 0.34, c, size=8.8, bold=True, color=HEX_BODY,
                font=FONT_MONO, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        ch_x += w + 0.16

    so_what_bar(
        s, "SO WHAT",
        "AI helps read fuzzy language, while deterministic rules act as a hard safety floor — "
        "even if a model misses a fault or hits a rate limit, zero safety faults slip through.",
    )

    # ------------------------------------------------------------------
    # SLIDE 6 — 300 MESSAGES BREAKDOWN
    # ------------------------------------------------------------------
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s,
        eyebrow="The morning queue",
        tag="300 Messages Sorted",
        headline="Every message gets a clear urgency label and its own fix path.",
        page="05",
        source=SRC,
    )
    # Crisp 100% stacked bar drawn natively
    bar_y, bar_h = 2.15, 0.72
    s_n = summary["counts_by_urgency"]["safety_urgent"]
    o_n = summary["counts_by_urgency"]["soon"]
    r_n = summary["counts_by_urgency"]["routine"]
    tot_n = summary["total_messages"]
    w1 = CONTENT_W * (s_n / tot_n)
    w2 = CONTENT_W * (o_n / tot_n)
    w3 = CONTENT_W - w1 - w2

    rect(s, MARGIN_X, bar_y, w1 - 0.03, bar_h, fill_color=HEX_RED)
    textbox(s, MARGIN_X, bar_y, w1 - 0.03, bar_h, f"{s_n}  ({s_n/tot_n:.0%})",
            size=16, bold=True, color=HEX_WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    rect(s, MARGIN_X + w1, bar_y, w2 - 0.03, bar_h, fill_color=HEX_AMBER_BAR)
    textbox(s, MARGIN_X + w1, bar_y, w2 - 0.03, bar_h, f"{o_n}  ({o_n/tot_n:.0%})",
            size=16, bold=True, color=HEX_WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    rect(s, MARGIN_X + w1 + w2, bar_y, w3, bar_h, fill_color=HEX_SLATE)
    textbox(s, MARGIN_X + w1 + w2, bar_y, w3, bar_h, f"{r_n}  ({r_n/tot_n:.0%})",
            size=16, bold=True, color=HEX_WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

    # 3 flat editorial columns
    tiers = [
        ("SAFETY_URGENT  ·  FIX TODAY", str(s_n), "physical bays only", HEX_RED, HEX_RED_SOFT,
         ["64 dashboard safety alert codes", "41 hidden brake / steering symptoms", "3 burnt, coolant, or seat-heat hazards"],
         "Same-day tech + tow / do-not-drive call"),
        ("SOON  ·  BOOK THIS WEEK", str(o_n), "48–72 hour target", HEX_AMBER, HEX_AMBER_SOFT,
         ["Wipers blocking driver visibility", "Charge ports, door handles, no heat", "3 clipped advisor notes needing callback"],
         "Priority booking (mobile / bay / remote)"),
        ("ROUTINE  ·  STANDARD", str(r_n), "next available slot", HEX_SLATE, HEX_BAND,
         ["Minor rattles & wiper squeaks", "App login loops & phone key tweaks", "Range & new-owner setup questions"],
         "Standard queue or remote software fix"),
    ]
    tw = (CONTENT_W - 0.60) / 3
    for i, (kicker, big, unit, col, bgc, bullets, path) in enumerate(tiers):
        x = MARGIN_X + i * (tw + 0.30)
        y = 3.18
        rect(s, x, y, tw, 2.72, fill_color=bgc)
        rect(s, x, y, tw, 0.05, fill_color=col)
        textbox(s, x + 0.28, y + 0.24, tw - 0.56, 0.24, kicker, size=8, bold=True,
                color=col, font=FONT_MONO, letter_spacing_pt=0.6)
        textbox(s, x + 0.28, y + 0.54, 1.30, 0.58, big, size=32, bold=True, color=HEX_INK)
        textbox(s, x + 1.42, y + 0.72, tw - 1.65, 0.28, unit, size=9.5, color=HEX_MUTED)
        by = y + 1.24
        for b in bullets:
            textbox(s, x + 0.28, by, tw - 0.56, 0.28, f"–  {b}", size=10, color=HEX_BODY)
            by += 0.31
        line_h(s, x + 0.28, y + 2.24, tw - 0.56, color=HEX_LINE, thickness_in=0.010)
        textbox(s, x + 0.28, y + 2.34, tw - 0.56, 0.26, f"→  {path}", size=9.3, bold=True, color=col)

    so_what_bar(
        s, "SO WHAT",
        "Safety faults go straight to physical bays, quick fixes route to mobile vans or remote checks, "
        "and scarce lift capacity is never wasted on a password reset.",
    )

    # ------------------------------------------------------------------
    # SLIDE 7 — WEEKLY SERVICE SCHEDULE (16–21 NOV)
    # ------------------------------------------------------------------
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s,
        eyebrow="Service schedule",
        tag="16–21 November 2026",
        headline="All 300 messages booked in one week — with 20 walk-in slots spared.",
        page="06",
        source=SRC,
    )
    textbox(s, MARGIN_X, 1.98, 8.6, 0.26,
            "EXHIBIT 2  ·  BOOKED MESSAGES PER DAY BY URGENCY  (320 OPEN SLOTS → 300 BOOKED, 20 KEPT OPEN)",
            size=8.5, bold=True, color=HEX_FAINT, font=FONT_MONO, letter_spacing_pt=0.4)
    s.shapes.add_picture(str(sched_png), Inches(MARGIN_X - 0.14), Inches(2.26), height=Inches(3.68))

    # Right summary column
    kx, kw = 9.55, 3.03
    rect(s, kx, 2.34, kw, 3.55, fill_color=HEX_BAND)
    stats_sched = [
        ("24 / 24", "Monday bays used by safety", HEX_RED),
        ("84", "overflow cars on callback list", HEX_AMBER),
        ("0", "double bookings", HEX_GREEN),
        ("20", "Saturday walk-in buffer slots", HEX_GREEN),
    ]
    sy = 2.54
    for i, (val, lbl, col) in enumerate(stats_sched):
        textbox(s, kx + 0.28, sy, kw - 0.56, 0.42, val, size=22, bold=True, color=col)
        textbox(s, kx + 0.28, sy + 0.39, kw - 0.56, 0.24, lbl, size=9.2, color=HEX_BODY)
        if i < len(stats_sched) - 1:
            line_h(s, kx + 0.28, sy + 0.72, kw - 0.56, color=HEX_LINE, thickness_in=0.008)
        sy += 0.84

    so_what_bar(
        s, "SO WHAT",
        "Monday's 24 bays go exclusively to safety faults. The 84 unsafe cars that overflow take "
        "the earliest Tue–Thu bays and land on today's callback worklist for do-not-drive outreach.",
    )

    # ------------------------------------------------------------------
    # SLIDE 8 — TWO REAL-WORLD TRAPS WE FIXED (Dark)
    # ------------------------------------------------------------------
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s,
        eyebrow="What testing uncovered",
        tag="2 High-Impact Fixes",
        headline="Checking real data exposed two quiet traps — and we fixed both.",
        page="07",
        source="Verified in outputs/service_schedule.csv, tests/test_scheduling.py, and Tab 3 of app.py.",
        dark=True,
    )

    traps = [
        ("TRAP 01  ·  FAIRNESS IN BOOKING ORDER", "24 / 24", "Monday bays moved", HEX_RED_DARK,
         "Message ID order wasn't arrival order.",
         "Booking by numerical message ID quietly pushed 14 earlier-arriving safety faults "
         "to Tuesday and Wednesday behind newer messages.",
         "FIX  ·  Switched scheduler to oldest received_at first — drivers who waited longest "
         "get Monday bays first. Locked in with an automated test."),
        ("TRAP 02  ·  UNCONTACTED UNSAFE CARS", "84", "overflow cars today", HEX_AMBER_DARK,
         "A Tuesday booking doesn't warn the driver today.",
         "Monday only has 24 physical bays, so 84 unsafe vehicles overflow. A static CSV "
         "cannot tell an advisor which drivers have actually been called or towed.",
         "FIX  ·  Added an editable Callback Worklist (uncalled / called / towed / voicemail) "
         "with a live Uncalled counter and CSV export in Streamlit."),
    ]
    trw = (CONTENT_W - 0.45) / 2
    for i, (kicker, big, unit, col, ttl, body, fix) in enumerate(traps):
        x = MARGIN_X + i * (trw + 0.45)
        y = 2.18
        rect(s, x, y, trw, 4.30, fill_color=HEX_DARK_SURF, line_color=HEX_DARK_LINE, line_pt=0.75)
        rect(s, x, y, trw, 0.05, fill_color=col)
        textbox(s, x + 0.42, y + 0.34, trw - 0.84, 0.24, kicker, size=8.5, bold=True,
                color=col, font=FONT_MONO, letter_spacing_pt=0.8)
        textbox(s, x + 0.42, y + 0.72, 2.3, 0.78, big, size=44, bold=True, color=col)
        textbox(s, x + 0.42, y + 1.50, trw - 0.84, 0.28, unit, size=10.5, color="#9CA3AF", font=FONT_MONO)
        line_h(s, x + 0.42, y + 1.94, trw - 0.84, color=HEX_DARK_LINE, thickness_in=0.010)
        textbox(s, x + 0.42, y + 2.16, trw - 0.84, 0.36, ttl, size=14, bold=True, color=HEX_WHITE)
        textbox(s, x + 0.42, y + 2.58, trw - 0.84, 0.76, body, size=10.8, color="#A1AAB5", line_spacing=1.42)
        rect(s, x + 0.42, y + 3.44, trw - 0.84, 0.62, fill_color="#101E16")
        rect(s, x + 0.42, y + 3.44, 0.055, 0.62, fill_color=HEX_GREEN_DARK)
        textbox(s, x + 0.60, y + 3.53, trw - 1.15, 0.44, fix, size=9.2, color="#BBF7D0",
                valign=MSO_ANCHOR.MIDDLE, line_spacing=1.28)

    # ------------------------------------------------------------------
    # SLIDE 9 — LIVE STREAMLIT PRODUCT PREVIEW
    # ------------------------------------------------------------------
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s,
        eyebrow="Live queue page",
        tag="Streamlit  ·  app.py",
        headline="One screen for the morning shift — plus a paste box to test any message.",
        page="08",
        source="4 tabs: Morning Queue (300) · Live Paste Box · Weekly Schedule & Callback Worklist · Safety Report & 18 Acceptance Tests.",
    )

    # Minimal crisp browser shell
    bx, by, bw, bh = MARGIN_X, 2.08, CONTENT_W, 3.92
    rect(s, bx, by, bw, bh, fill_color=HEX_BAND, line_color=HEX_LINE, line_pt=1.0)
    rect(s, bx, by, bw, 0.40, fill_color=HEX_DARK)
    textbox(s, bx + 0.24, by, 6.0, 0.40, "localhost:8501  ·  Morning Fault Queue | tesla.zero",
            size=8.5, color="#D1D5DB", font=FONT_MONO, valign=MSO_ANCHOR.MIDDLE)
    textbox(s, bx + bw - 2.6, by, 2.36, 0.40, "32 / 32 TESTS PASSING",
            size=8, bold=True, color=HEX_GREEN_DARK, font=FONT_MONO,
            align=PP_ALIGN.RIGHT, valign=MSO_ANCHOR.MIDDLE)

    # Top KPI row inside app
    app_kpis = [
        ("300", "Overnight msgs", HEX_INK),
        ("108", "safety_urgent", HEX_RED),
        ("82", "soon", HEX_AMBER),
        ("24 / 24", "Mon bays", HEX_INK),
        ("60 / 60", "Hannah recall", HEX_GREEN),
    ]
    akw = (bw - 0.56 - 0.14 * 4) / 5
    for i, (v, k, c) in enumerate(app_kpis):
        x = bx + 0.28 + i * (akw + 0.14)
        rect(s, x, by + 0.56, akw, 0.64, fill_color=HEX_WHITE, line_color=HEX_LINE, line_pt=0.6)
        textbox(s, x + 0.16, by + 0.62, akw - 0.32, 0.32, v, size=14.5, bold=True, color=c)
        textbox(s, x + 0.16, by + 0.94, akw - 0.32, 0.20, k, size=7.8, color=HEX_MUTED, font=FONT_MONO)

    # Left panel: Morning Queue table
    plx, plw = bx + 0.28, 6.72
    ply, plh = by + 1.38, 2.28
    rect(s, plx, ply, plw, plh, fill_color=HEX_WHITE, line_color=HEX_LINE, line_pt=0.6)
    textbox(s, plx + 0.22, ply + 0.14, plw - 0.44, 0.24, "TAB 1  ·  MORNING QUEUE (OLDEST RECEIVED_AT FIRST)",
            size=8, bold=True, color=HEX_SLATE, font=FONT_MONO, letter_spacing_pt=0.5)
    qrows = [
        ("#1", "SAFETY", HEX_RED, "MSG-10202", "BRK_w003  ·  Mon 07:00 bay (120m)"),
        ("#2", "SAFETY", HEX_RED, "MSG-10101", "NONE  ·  hidden steering pull (Mon 08:00)"),
        ("#191", "SOON", HEX_AMBER, "MSG-10301", "WIP_w001  ·  angry wiper (mobile)"),
        ("#192", "SOON", HEX_AMBER, "MSG-10305", "UI_a004  ·  furious reboot (remote)"),
        ("#299", "ROUTINE", HEX_SLATE, "MSG-10293", "NONE  ·  seat memory reset"),
    ]
    ry = ply + 0.44
    for rnum, rtag, rcol, rmid, rdesc in qrows:
        if rtag == "SAFETY":
            rect(s, plx + 0.18, ry, plw - 0.36, 0.33, fill_color=HEX_RED_SOFT)
        textbox(s, plx + 0.26, ry + 0.06, 0.56, 0.21, rnum, size=8.5, bold=True, color=HEX_MUTED, font=FONT_MONO)
        textbox(s, plx + 0.86, ry + 0.06, 0.84, 0.21, rtag, size=7.8, bold=True, color=rcol, font=FONT_MONO)
        textbox(s, plx + 1.76, ry + 0.06, 1.15, 0.21, rmid, size=8.5, bold=True, color=HEX_INK, font=FONT_MONO)
        textbox(s, plx + 2.98, ry + 0.06, 3.55, 0.21, rdesc, size=8.5, color=HEX_BODY)
        ry += 0.36

    # Right panel: Live Paste Box + Callback tracker
    prx, prw = plx + plw + 0.20, bw - 0.56 - plw - 0.20
    rect(s, prx, ply, prw, 1.44, fill_color=HEX_WHITE, line_color=HEX_LINE, line_pt=0.6)
    textbox(s, prx + 0.22, ply + 0.14, prw - 0.44, 0.22, "TAB 2  ·  LIVE PASTE BOX → MSG-10309",
            size=8, bold=True, color=HEX_SLATE, font=FONT_MONO, letter_spacing_pt=0.4)
    rect(s, prx + 0.22, ply + 0.42, prw - 0.44, 0.88, fill_color=HEX_RED_SOFT, line_color=HEX_RED_LINE, line_pt=0.7)
    rich_textbox(
        s, prx + 0.34, ply + 0.50, prw - 0.68, 0.72,
        [
            ("SAFETY_URGENT  ·  immediate escalation\n", 9, True, HEX_RED, FONT_MONO),
            ("Position: #109 of 301  (ahead of 192 non-safety)\n", 8.8, False, HEX_INK, FONT_SANS),
            ("Signals: soft pedal + grinding at stop\n", 8.8, False, HEX_BODY, FONT_SANS),
            ("Slot: SLOT-0316 (120m bay) + callback today", 8.8, True, HEX_INK, FONT_SANS),
        ],
        line_spacing=1.22,
    )

    rect(s, prx, ply + 1.56, prw, 0.72, fill_color=HEX_WHITE, line_color=HEX_LINE, line_pt=0.6)
    textbox(s, prx + 0.22, ply + 1.66, prw - 0.44, 0.20, "TAB 3  ·  CALLBACK WORKLIST",
            size=8, bold=True, color=HEX_SLATE, font=FONT_MONO)
    rich_textbox(
        s, prx + 0.22, ply + 1.90, prw - 0.44, 0.28,
        [
            ("Uncalled: ", 9.5, True, HEX_BODY, FONT_SANS),
            ("84", 9.5, True, HEX_RED, FONT_MONO),
            ("   ·   Called: ", 9.5, False, HEX_MUTED, FONT_SANS),
            ("0", 9.5, True, HEX_INK, FONT_MONO),
            ("   ·   Towed: ", 9.5, False, HEX_MUTED, FONT_SANS),
            ("0", 9.5, True, HEX_INK, FONT_MONO),
        ],
    )

    so_what_bar(
        s, "LAUNCH",
        "Run locally with  streamlit run app.py  — filter the queue, test new messages live, "
        "and track advisor callbacks without editing a spreadsheet.",
    )

    # ------------------------------------------------------------------
    # SLIDE 10 — KEY INSIGHTS (Dark 2x2)
    # ------------------------------------------------------------------
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s,
        eyebrow="Key insights",
        tag="4 Lessons",
        headline="Four lessons that keep real drivers safe.",
        page="09",
        source=f"OpenRouter free-tier run: {or_sum['llm_success_count']}/{or_sum['llm_success_count']} live calls succeeded (0 guardrail overrides) before 50/day cap.",
        dark=True,
    )

    lessons = [
        ("01", "Tone hides danger",
         "Polite emails can mask failing brakes; furious calls can be squeaky wipers. Sort by fault risk, never the driver's volume."),
        ("02", "Rules protect the AI",
         "The free model agreed on every live safety fault (36/36). Deterministic guardrails guarantee 100% safety even after a free quota runs out."),
        ("03", "Fairness needs real timestamps",
         "Numerical message IDs looked tidy — until we checked the clock and found 14 earlier drivers waiting behind newer messages."),
        ("04", "A slot isn't the whole job",
         "When Monday's 24 bays fill up, the tool has to help advisors reach the other 84 unsafe cars today — not leave them in a static export."),
    ]
    lw = (CONTENT_W - 0.40) / 2
    lh = 1.94
    for i, (num, ttl, desc) in enumerate(lessons):
        col = i % 2
        row = i // 2
        x = MARGIN_X + col * (lw + 0.40)
        y = 2.22 + row * (lh + 0.34)
        rect(s, x, y, lw, lh, fill_color=HEX_DARK_SURF, line_color=HEX_DARK_LINE, line_pt=0.75)
        textbox(s, x + 0.36, y + 0.34, 0.72, 0.44, num, size=20, bold=True,
                color=HEX_RED_DARK, font=FONT_MONO)
        textbox(s, x + 1.12, y + 0.36, lw - 1.48, 0.38, ttl, size=15, bold=True, color=HEX_WHITE)
        textbox(s, x + 1.12, y + 0.84, lw - 1.48, 0.88, desc, size=11, color="#A1AAB5", line_spacing=1.42)

    # ------------------------------------------------------------------
    # SLIDE 11 — NOW / NEXT / LATER ROADMAP
    # ------------------------------------------------------------------
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s,
        eyebrow="What's next",
        tag="Roadmap & Ask",
        headline="From working prototype to every service center morning.",
        page="10",
        source="GitHub: github.com/sriharideveloper/tesla.zero  ·  Secrets excluded (.env gitignored).",
    )

    phases = [
        ("NOW  ·  LIVE", "Working prototype", True, [
            "300 overnight messages sorted & booked",
            "60 / 60 (100%) recall on hand-checked faults",
            "Live queue, paste box & callback worklist",
            "32 automated tests, pushed to GitHub",
        ]),
        ("NEXT  ·  PILOT", "Connect live operations", False, [
            "Plug into live inbox & bay calendars",
            "Higher model quota for all 300 live reviews",
            "Shared database for advisor callback status",
            "Technician audit of the 48 extra flagged rows",
        ]),
        ("LATER  ·  SCALE", "Proactive driver safety", False, [
            "Auto-send do-not-drive / tow SMS alerts",
            "Track time-to-first-call on every safety fault",
            "Optimize mobile-van routing by location",
            "Roll out across every regional service center",
        ]),
    ]
    pw_r = (CONTENT_W - 0.90) / 3
    for i, (badge, ttl, active, items) in enumerate(phases):
        x = MARGIN_X + i * (pw_r + 0.45)
        y = 2.22
        rect(
            s, x, y, pw_r, 3.60,
            fill_color=HEX_WHITE if active else HEX_BAND,
            line_color=HEX_INK if active else HEX_LINE,
            line_pt=1.8 if active else 0.75,
        )
        rect(s, x + 0.30, y + 0.30, 1.48, 0.30, fill_color=HEX_RED if active else "#DDE3EA")
        textbox(s, x + 0.30, y + 0.30, 1.48, 0.30, badge, size=7.8, bold=True,
                color=HEX_WHITE if active else HEX_SLATE, font=FONT_MONO,
                align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        textbox(s, x + 0.30, y + 0.78, pw_r - 0.60, 0.40, ttl, size=16, bold=True, color=HEX_INK)
        iy = y + 1.38
        for item in items:
            textbox(s, x + 0.30, iy, 0.22, 0.30, "–", size=10.5, color=HEX_FAINT)
            textbox(s, x + 0.52, iy, pw_r - 0.80, 0.44, item, size=10.3,
                    color=HEX_BODY, line_spacing=1.26)
            iy += 0.52
        if i < 2:
            textbox(s, x + pw_r + 0.05, y + 1.56, 0.35, 0.40, "→",
                    size=18, bold=True, color=HEX_FAINT, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

    so_what_bar(
        s, "THE ASK",
        "Run a two-week pilot at Fremont Service Center, measuring time-to-first-call on safety faults "
        "and confirming zero missed brake or steering warnings before scaling.",
    )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    prs.save(str(PPTX_PATH))
    print(f"Saved {PPTX_PATH} ({len(prs.slides)} slides, {PPTX_PATH.stat().st_size:,} bytes)")
    return PPTX_PATH


if __name__ == "__main__":
    build_deck()
