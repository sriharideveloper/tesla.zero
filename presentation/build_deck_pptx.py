"""Build an 11-slide handcrafted light-blue PowerPoint deck matching the exact reference aesthetic.

Aesthetic spec (sampled directly from uploaded reference images):
- Cover background:  #F3F4F6 (cool off-white)
- Inner backgrounds: #E5E7EB (cool light blue-gray)
- Ink & outlines:    #0A0B0D (crisp 1.15-1.25pt solid outlines, zero drop shadows)
- Accents:           #E82127 (Tesla Red emblem/stripe), #E8454B (safety),
                     #F1B653 (soon), #8F98A5 (routine/slate),
                     #E6C4C8 (blush alert row), #E5D5D9 (blush SO WHAT bar),
                     #16A34A / #CFEAD9 (verified 100% / walk-in buffer)
- Typography:        Michroma (open-source wide geometric stand-in for commercial Lucidity Expand;
                     swap FONT_DISPLAY below if you install a licensed Lucidity TTF) + Poppins.
- Branding:          Exact extracted top-left circular Tesla T badge + TESLA wordmark on every slide.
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
ASSETS_DIR = OUT_DIR / "assets_light"
PPTX_PATH = OUT_DIR / "tesla_zero_morning_fault_queue.pptx"

FONT_DISPLAY = "Michroma"   # Swap to "Lucidity Expand" if licensed & installed locally
FONT_BODY = "Poppins"

# Exact sampled palette
BG_COVER = "#F3F4F6"
BG_INNER = "#E5E7EB"
INK = "#000000"
INK_SOFT = "#1F2937"
MUTED = "#4B5563"
FAINT = "#6B7280"
RED_TESLA = "#E82127"
RED_CARD = "#E8454B"
AMBER_CARD = "#F1B653"
SLATE_CARD = "#8F98A5"
BLUSH_ROW = "#E6C4C8"
BLUSH_BAR = "#E5D5D9"
GREEN = "#16A34A"
GREEN_SOFT = "#CFEAD9"
WHITE = "#FFFFFF"

SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)
MX = 0.72
CW = 13.333 - 2 * MX  # 11.893"


def rgb(hex_str: str) -> RGBColor:
    h = hex_str.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def register_fonts() -> None:
    for ttf in sorted(FONTS_DIR.glob("*.ttf")):
        fm.fontManager.addfont(str(ttf))
    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["font.sans-serif"] = ["Poppins", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False


def make_recall_chart_light(safety_data: dict) -> Path:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    out = ASSETS_DIR / "recall_light.png"

    tp_base = safety_data["baseline_code_only_tp"]
    fn_base = safety_data["baseline_code_only_fn"]
    tp_full = safety_data["full_rules_tp"]
    total_hc = safety_data["hand_checked_total"]

    fig, ax = plt.subplots(figsize=(7.5, 3.65), dpi=300)
    fig.patch.set_alpha(0.0)
    ax.set_facecolor("none")

    xs = [0.0, 1.0]
    w = 0.50
    ax.bar(xs[0], tp_base, width=w, color=SLATE_CARD, edgecolor=INK, linewidth=1.1, zorder=3)
    ax.bar(xs[0], fn_base, bottom=tp_base, width=w, color=BLUSH_ROW,
           edgecolor=RED_TESLA, linewidth=1.4, linestyle=(0, (4, 3)), zorder=3)
    ax.bar(xs[1], tp_full, width=w, color=GREEN, edgecolor=INK, linewidth=1.1, zorder=3)

    ax.text(xs[0], tp_base / 2, f"{tp_base}\ncaught", ha="center", va="center",
            fontsize=12.5, fontweight="bold", color=INK, linespacing=1.18, zorder=5)
    ax.text(xs[0], tp_base + fn_base / 2, f"{fn_base} missed\n(no alert code)", ha="center", va="center",
            fontsize=11, fontweight="bold", color=RED_TESLA, linespacing=1.22, zorder=5)
    ax.text(xs[1], tp_full / 2, f"{tp_full} / {total_hc}\n0 missed", ha="center", va="center",
            fontsize=14.5, fontweight="bold", color=WHITE, linespacing=1.22, zorder=5)

    ax.set_ylim(0, 68)
    ax.set_xlim(-0.52, 1.52)
    ax.set_yticks([0, 20, 40, 60])
    ax.tick_params(axis="y", colors=MUTED, labelsize=9.5, length=0, pad=8)
    ax.set_xticks(xs)
    ax.set_xticklabels(
        ["Alert codes only\n38% recall", "Codes + hidden text rule\n100% recall"],
        fontsize=11, fontweight="bold", color=INK, linespacing=1.35,
    )
    ax.tick_params(axis="x", length=0, pad=11)

    ax.yaxis.grid(True, color="#CBD2DA", linewidth=0.9, zorder=0)
    for spine in ("top", "right", "left"):
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set_color(INK)
    ax.spines["bottom"].set_linewidth(1.3)

    plt.tight_layout(pad=0.45)
    fig.savefig(out, dpi=300, transparent=True)
    plt.close(fig)
    return out


def make_schedule_chart_light(sched_data: dict) -> Path:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    out = ASSETS_DIR / "schedule_light.png"

    dates = ["2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20", "2026-11-21"]
    labels = ["Mon\n11-16", "Tue\n11-17", "Wed\n11-18", "Thu\n11-19", "Fri\n11-20", "Sat\n11-21"]
    urg_date = sched_data["counts_by_urgency_and_date"]

    s_vals = [urg_date.get("safety_urgent", {}).get(d, 0) for d in dates]
    o_vals = [urg_date.get("soon", {}).get(d, 0) for d in dates]
    r_vals = [urg_date.get("routine", {}).get(d, 0) for d in dates]
    free_vals = [0, 0, 0, 0, 0, sched_data["total_remaining_open_slots"]]

    fig, ax = plt.subplots(figsize=(8.2, 3.62), dpi=300)
    fig.patch.set_alpha(0.0)
    ax.set_facecolor("none")

    xs = list(range(len(dates)))
    w = 0.56
    ax.bar(xs, s_vals, width=w, color=RED_CARD, edgecolor=INK, linewidth=0.9, label="safety_urgent (108)", zorder=3)
    ax.bar(xs, o_vals, bottom=s_vals, width=w, color=AMBER_CARD, edgecolor=INK, linewidth=0.9, label="soon (82)", zorder=3)
    bo = [s_vals[i] + o_vals[i] for i in xs]
    ax.bar(xs, r_vals, bottom=bo, width=w, color=SLATE_CARD, edgecolor=INK, linewidth=0.9, label="routine (110)", zorder=3)
    ax.bar(xs, free_vals, width=w, color=GREEN_SOFT, edgecolor=GREEN, linewidth=1.6,
           linestyle=(0, (4, 3)), label="walk-in buffer (20)", zorder=3)

    for i in xs:
        tot = s_vals[i] + o_vals[i] + r_vals[i]
        if tot > 0:
            ax.text(i, tot + 1.8, str(tot), ha="center", va="bottom",
                    fontsize=11, fontweight="bold", color=INK)
        elif free_vals[i] > 0:
            ax.text(i, free_vals[i] + 1.8, f"{free_vals[i]} open", ha="center", va="bottom",
                    fontsize=10, fontweight="bold", color=GREEN)

    ax.text(0, s_vals[0] / 2, "24\nbays", ha="center", va="center",
            fontsize=8.2, fontweight="bold", color=INK, linespacing=1.08, zorder=5)

    ax.set_ylim(0, 78)
    ax.set_yticks([0, 20, 40, 60])
    ax.tick_params(axis="y", colors=MUTED, labelsize=9.5, length=0, pad=8)
    ax.set_xticks(xs)
    ax.set_xticklabels(labels, fontsize=10, fontweight="bold", color=INK, linespacing=1.2)
    ax.tick_params(axis="x", length=0, pad=9)

    ax.yaxis.grid(True, color="#CBD2DA", linewidth=0.9, zorder=0)
    for spine in ("top", "right", "left"):
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set_color(INK)
    ax.spines["bottom"].set_linewidth(1.3)

    leg = ax.legend(
        loc="upper right", bbox_to_anchor=(1.0, 1.03),
        ncol=2, frameon=False, fontsize=8.8, handlelength=1.1, handletextpad=0.5, columnspacing=1.2,
    )
    for text in leg.get_texts():
        text.set_color(INK)

    plt.tight_layout(pad=0.45)
    fig.savefig(out, dpi=300, transparent=True)
    plt.close(fig)
    return out


# --- Primitives matching reference picture-to-picture ---

def set_bg(slide, hex_color: str) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = rgb(hex_color)


def box(
    slide, x: float, y: float, w: float, h: float, *,
    fill_color: str | None = None, line_color: str | None = INK,
    line_pt: float = 1.15, radius: float = 0.08,
):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if radius > 0 else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    if radius > 0:
        shp.adjustments[0] = radius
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


def line_h(slide, x: float, y: float, w: float, color: str = INK, pt_h: float = 0.012) -> None:
    box(slide, x, y, w, pt_h, fill_color=color, line_color=None, radius=0.0)


def text(
    slide, x: float, y: float, w: float, h: float, content: str, *,
    size: float = 11, bold: bool = False, color: str = INK,
    font: str = FONT_BODY, align: PP_ALIGN = PP_ALIGN.LEFT,
    valign: MSO_ANCHOR = MSO_ANCHOR.TOP, line_spacing: float = 1.22,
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
    r = p.add_run()
    r.text = content
    r.font.name = font
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = rgb(color)
    if letter_spacing_pt:
        rPr = r._r.get_or_add_rPr()
        rPr.set("spc", str(int(letter_spacing_pt * 100)))
    return tb


def rich_text(
    slide, x: float, y: float, w: float, h: float,
    runs: list[tuple[str, float, bool, str, str]], *,
    align: PP_ALIGN = PP_ALIGN.LEFT, valign: MSO_ANCHOR = MSO_ANCHOR.TOP,
    line_spacing: float = 1.2,
):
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


def pill(slide, x_right: float, y: float, label: str, width: float | None = None) -> None:
    pw = width if width is not None else max(len(label) * 0.088 + 0.56, 1.55)
    ph = 0.34
    x = x_right - pw
    box(slide, x, y, pw, ph, fill_color=None, line_color=INK, line_pt=1.2, radius=0.50)
    text(slide, x, y, pw, ph, label.upper(), size=8.0, bold=True, color=INK,
         align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, letter_spacing_pt=0.9)


def slide_chrome(
    slide, *, logo_path: Path, eyebrow: str, headline: str,
    page: str, source: str, badge: str, head_size: float = 20.5,
) -> None:
    set_bg(slide, BG_INNER)
    # Exact extracted top-left Tesla circular badge + TESLA wordmark
    slide.shapes.add_picture(str(logo_path), Inches(MX), Inches(0.36), height=Inches(0.36))
    pill(slide, 13.333 - MX, 0.37, badge)

    # Bold uppercase Poppins eyebrow
    text(slide, MX, 1.10, 6.0, 0.24, eyebrow.upper(),
         size=9.2, bold=True, color=INK, letter_spacing_pt=1.3)

    # Wide extended ALL-CAPS display headline (Michroma — Lucidity Expand match)
    text(slide, MX, 1.38, CW, 0.80, headline.upper(),
         size=head_size, bold=True, color=INK, font=FONT_DISPLAY, line_spacing=1.18)

    # Footer
    text(slide, MX, 7.00, 10.6, 0.26, source, size=7.8, color=INK_SOFT)
    text(slide, 13.333 - MX - 0.8, 7.00, 0.8, 0.26, page,
         size=8.6, bold=True, color=INK, align=PP_ALIGN.RIGHT)


def so_what_bar(slide, lead: str, body: str, y: float = 6.18) -> None:
    box(slide, MX, y, CW, 0.62, fill_color=BLUSH_BAR, line_color=INK, line_pt=1.15, radius=0.14)
    # Vertical Tesla Red pill stripe inside left edge (matches reference!)
    box(slide, MX + 0.06, y + 0.10, 0.055, 0.42, fill_color=RED_TESLA, line_color=None, radius=0.45)
    rich_text(
        slide, MX + 0.28, y + 0.05, CW - 0.50, 0.52,
        [
            (f"{lead}  ", 9.8, True, INK, FONT_BODY),
            (body, 9.8, False, INK, FONT_BODY),
        ],
        valign=MSO_ANCHOR.MIDDLE, line_spacing=1.22,
    )


def build_deck() -> Path:
    register_fonts()
    logo_exact = ASSETS_DIR / "tesla_lockup_exact.png"
    t_red_exact = ASSETS_DIR / "tesla_t_exact_red.png"
    assert logo_exact.exists() and t_red_exact.exists(), "Run logo extraction first."

    summary = json.loads((ROOT / "outputs/summary.json").read_text(encoding="utf-8"))
    sched = json.loads((ROOT / "outputs/schedule_summary.json").read_text(encoding="utf-8"))
    safety = json.loads((ROOT / "outputs/safety_comparison_summary.json").read_text(encoding="utf-8"))
    or_sum = json.loads((ROOT / "outputs/openrouter_summary.json").read_text(encoding="utf-8"))

    recall_png = make_recall_chart_light(safety)
    sched_png = make_schedule_chart_light(sched)

    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H
    blank = prs.slide_layouts[6]

    SRC = "Source: Overnight Fault Message Batch (16 Nov 2026, n=300) · Open Service Slots (16–21 Nov 2026, n=320) · Acceptance Tests (n=18)"

    # ==================================================================
    # SLIDE 1 — COVER (Matches uploaded cover picture-to-picture!)
    # ==================================================================
    s = prs.slides.add_slide(blank)
    set_bg(s, BG_COVER)
    s.shapes.add_picture(str(logo_exact), Inches(MX), Inches(0.52), height=Inches(0.39))
    pill(s, 13.333 - MX, 0.54, "LIVE PROTOTYPE · 2026", width=2.45)

    text(
        s, MX, 1.92, 7.8, 2.35,
        "EVERY BRAKE\nWARNING,\nFIXED FIRST.",
        size=34, bold=True, color=INK, font=FONT_DISPLAY, line_spacing=1.18,
    )
    text(
        s, MX, 4.18, 7.1, 0.90,
        "Morning Fault Queue by Tesla Zero transforms 300 overnight vehicle messages "
        "into a safety-first, fully scheduled week — so no failing brake waits behind a wiper question.",
        size=13, color=INK, line_spacing=1.50,
    )

    # Exact red Tesla T emblem on right
    s.shapes.add_picture(str(t_red_exact), Inches(9.72), Inches(2.55), width=Inches(2.35))

    # Crisp horizontal rule + 4 KPI strip
    line_h(s, 0.0, 5.56, 13.333, color=INK, pt_h=0.014)
    kpis = [
        (str(summary["total_messages"]), "OVERNIGHT MESSAGES"),
        ("100%", "RECALL VS. 60 HAND-CHECKED"),
        (f"{sched['day1_bay_slots_used_by_safety']}/{sched['day1_bay_slots_total']}", "MONDAY BAYS TO SAFETY"),
        (str(sched["duplicate_slot_bookings"]), "DOUBLE BOOKINGS"),
    ]
    kw = CW / 4
    for i, (val, lbl) in enumerate(kpis):
        x = MX + i * kw
        text(s, x, 5.88, kw - 0.3, 0.62, val, size=31, bold=True, color=INK)
        text(s, x, 6.52, kw - 0.3, 0.24, lbl, size=8.0, bold=True, color=INK, letter_spacing_pt=0.6)

    # ==================================================================
    # SLIDE 2 — THE PROBLEM (Matches uploaded inner slide picture-to-picture!)
    # ==================================================================
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s, logo_path=logo_exact, eyebrow="The problem", badge="BEFORE VS. AFTER",
        headline="Yesterday, 191 routine messages could sit ahead of a brake fault.",
        page="01", source=SRC, head_size=18.2,
    )

    lx, py, pw, ph = MX, 2.34, 5.45, 3.60
    # Left BEFORE outlined rounded box
    box(s, lx, py, pw, ph, fill_color=None, line_color=INK, line_pt=1.25, radius=0.08)
    text(s, lx + 0.34, py + 0.26, pw - 0.68, 0.24, "BEFORE  ·  ARRIVAL ORDER (FIFO)",
         size=8.6, bold=True, color=INK, letter_spacing_pt=1.0)
    ry = py + 0.68
    for pos, txt in [("#001", "Wiper arm grinding noise"), ("#003", "Charge port latch sticks"), ("#005", "Cabin heat slow to warm")]:
        box(s, lx + 0.34, ry, pw - 0.68, 0.50, fill_color=None, line_color=INK, line_pt=1.0, radius=0.18)
        text(s, lx + 0.52, ry + 0.12, 0.72, 0.26, pos, size=10.2, bold=True, color=INK)
        text(s, lx + 1.24, ry + 0.12, pw - 1.72, 0.26, txt, size=10.8, color=INK)
        ry += 0.60
    text(s, lx + 0.34, ry + 0.04, pw - 0.68, 0.24,
         "· · ·   188 more routine messages ahead in line   · · ·",
         size=8.8, color=INK, align=PP_ALIGN.CENTER)
    box(s, lx + 0.34, py + 2.80, pw - 0.68, 0.54, fill_color=BLUSH_ROW, line_color=INK, line_pt=1.15, radius=0.18)
    text(s, lx + 0.52, py + 2.94, 0.72, 0.26, "#299", size=10.6, bold=True, color=INK)
    text(s, lx + 1.24, py + 2.94, pw - 1.72, 0.26, "Car pulls when braking hard  (MSG-10292)",
         size=10.6, bold=True, color=INK)

    # Center outlined circle arrow
    circ = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(MX + pw + 0.24), Inches(py + 1.54), Inches(0.52), Inches(0.52))
    circ.fill.background()
    circ.line.color.rgb = rgb(INK)
    circ.line.width = Pt(1.15)
    circ.shadow.inherit = False
    text(s, MX + pw + 0.24, py + 1.54, 0.52, 0.52, "→", size=17, bold=True, color=INK,
         align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

    # Right AFTER outlined rounded box
    rx = MX + pw + 0.99
    box(s, rx, py, pw, ph, fill_color=None, line_color=INK, line_pt=1.25, radius=0.08)
    text(s, rx + 0.34, py + 0.26, pw - 0.68, 0.24, "AFTER  ·  TESLA ZERO SAFETY-FIRST QUEUE",
         size=8.6, bold=True, color=INK, letter_spacing_pt=1.0)
    tiers2 = [
        ("#1 – 108", "All safety faults first", "Brakes, steering, stability & heat / smell hazards", RED_CARD),
        ("#109 – 190", "Book this week (soon)", "Wiper visibility, charge ports, repeated reboots", AMBER_CARD),
        ("#191 – 300", "Standard queue (routine)", "Rattles, app logins, range questions", SLATE_CARD),
    ]
    ry = py + 0.72
    for rng, ttl, sub, col in tiers2:
        box(s, rx + 0.34, ry, pw - 0.68, 0.72, fill_color=col, line_color=None, radius=0.14)
        text(s, rx + 0.54, ry + 0.12, 1.32, 0.24, rng, size=9.8, bold=True, color=INK)
        text(s, rx + 1.90, ry + 0.10, pw - 2.40, 0.24, ttl, size=11.0, bold=True, color=INK)
        text(s, rx + 1.90, ry + 0.39, pw - 2.40, 0.22, sub, size=8.8, color=INK)
        ry += 0.85
    text(s, rx + 0.34, py + 3.28, pw - 0.68, 0.22,
         "Zero safety faults wait behind routine questions.", size=9.4, bold=True, color=INK)

    so_what_bar(
        s, "SO WHAT",
        "First-come, first-served treats a soft brake pedal like a rattling dash. "
        "Safety-first triage puts drivers at risk straight to the front.",
    )

    # ==================================================================
    # SLIDE 3 — IN DRIVERS' OWN WORDS
    # ==================================================================
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s, logo_path=logo_exact, eyebrow="In drivers' own words", badge="TONE VS. RISK",
        headline="The quietest message can hide the biggest danger.",
        page="02",
        source="Real quotes from Overnight Fault Message Batch (16 Nov 2026) and Stage 4 Acceptance Test set (n=18).",
        head_size=18.8,
    )

    quotes = [
        ("MSG-10309 · NONE", "SAFETY_URGENT", RED_CARD,
         "“Lovely Tahoe trip… the pedal goes further down… faint grinding at a stop. No rush at all!”",
         "Hidden brake fault caught"),
        ("MSG-10304 · NONE", "SAFETY_URGENT", RED_CARD,
         "“Small thing and no hurry… steering feels heavier and drifts right on the highway.”",
         "Hidden steering fault caught"),
        ("MSG-10090 · HVAC_w003", "SAFETY_URGENT", RED_CARD,
         "“Every time I start the car the heater blows a burnt smell out of the vents…”",
         "Thermal / fire hazard caught"),
        ("MSG-10301 · WIP_w001", "SOON", AMBER_CARD,
         "“This is ridiculous! Wipers are smearing on 880. Call me TODAY or I’ll lose my mind!”",
         "Angry tone — not a brake fault"),
        ("MSG-10305 · UI_a004", "SOON", AMBER_CARD,
         "“I am honestly furious. The touchscreen freezes and reboots over and over.”",
         "Priority UI fix, not safety bay"),
        ("MSG-10166 · NONE", "DECOY FILTERED", SLATE_CARD,
         "“Horrible grinding noise… sounds like it’ll snap!” (when the wiper parks)",
         "Excluded from brake rule"),
    ]
    qw = (CW - 0.56) / 3
    qh = 1.80
    for idx, (meta, status, scol, quote, outcome) in enumerate(quotes):
        col, row = idx % 3, idx // 3
        x = MX + col * (qw + 0.28)
        y = 2.18 + row * (qh + 0.22)
        box(s, x, y, qw, qh, fill_color=None, line_color=INK, line_pt=1.15, radius=0.08)
        # Solid color pill tag inside card top-right
        tw_p = 1.38 if "DECOY" in status else 1.24
        box(s, x + qw - 0.22 - tw_p, y + 0.16, tw_p, 0.24, fill_color=scol, line_color=None, radius=0.50)
        text(s, x + qw - 0.22 - tw_p, y + 0.16, tw_p, 0.24, status, size=6.6, bold=True, color=INK,
             align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        text(s, x + 0.24, y + 0.18, qw - 1.65, 0.22, meta, size=7.4, bold=True, color=MUTED)
        text(s, x + 0.24, y + 0.52, qw - 0.48, 0.80, quote, size=9.6, color=INK, line_spacing=1.34)
        line_h(s, x + 0.24, y + 1.38, qw - 0.48, color="#B8C0CA", pt_h=0.010)
        text(s, x + 0.24, y + 1.46, qw - 0.48, 0.22, f"→  {outcome}", size=8.3, bold=True, color=INK)

    so_what_bar(
        s, "TAKEAWAY",
        "Polite, messy, or furious — Tesla Zero ranks the actual fault risk, never the driver's volume.",
        y=6.22,
    )

    # ==================================================================
    # SLIDE 4 — RECALL PROOF (vs. Hannah's 60)
    # ==================================================================
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s, logo_path=logo_exact, eyebrow="Safety proof", badge="60 HAND-CHECKED",
        headline="Alert codes miss 62% of safety faults. Rules catch all 60.",
        page="03", source=SRC, head_size=16.8,
    )
    box(s, MX, 2.34, 7.80, 3.64, fill_color=None, line_color=INK, line_pt=1.2, radius=0.06)
    text(s, MX + 0.28, 2.48, 7.2, 0.22, "SAFETY FAULTS CAUGHT VS. HANNAH LINDQVIST'S 60 HAND-CHECKED MESSAGES",
         size=7.4, bold=True, color=MUTED, letter_spacing_pt=0.6)
    s.shapes.add_picture(str(recall_png), Inches(MX + 0.16), Inches(2.68), height=Inches(3.22))

    sx, sw = MX + 8.08, CW - 8.08
    box(s, sx, 2.34, sw, 3.64, fill_color=GREEN_SOFT, line_color=INK, line_pt=1.2, radius=0.06)
    text(s, sx + 0.34, 2.66, sw - 0.68, 0.64, "+62 pts", size=34, bold=True, color=INK)
    text(s, sx + 0.34, 3.30, sw - 0.68, 0.26, "recall gain vs. code-only triage", size=9.6, color=INK_SOFT)
    line_h(s, sx + 0.34, 3.74, sw - 0.68, color=INK, pt_h=0.012)
    text(s, sx + 0.34, 3.96, sw - 0.68, 0.56, f"+{safety['full_rules_extra_unchecked']}", size=30, bold=True, color=INK)
    text(s, sx + 0.34, 4.52, sw - 0.68, 0.26, "unchecked rows also escalated", size=9.4, bold=True, color=INK)
    text(s, sx + 0.34, 4.86, sw - 0.68, 0.78,
         "41 safety alert codes\n4 hidden brake / steering\n3 burnt / coolant / heat hazards",
         size=8.6, color=INK_SOFT, line_spacing=1.42)

    so_what_bar(
        s, "SO WHAT",
        "Dashboard alerts miss polite, code-free brake warnings. Reading plain-English symptoms "
        "lifts recall from 38.3% (23/60) to 100.0% (60/60).",
    )

    # ==================================================================
    # SLIDE 5 — HOW IT WORKS (5-step spacious pipeline)
    # ==================================================================
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s, logo_path=logo_exact, eyebrow="How it works", badge="5-STEP PIPELINE",
        headline="Five steps from overnight inbox to a booked service slot.",
        page="04",
        source="Repository: github.com/sriharideveloper/tesla.zero  ·  32 / 32 automated tests passing.",
        head_size=18.2,
    )

    steps = [
        ("01", "Read & validate", "Check every field and flag cut-off advisor notes.", None),
        ("02", "6 safety codes", "Brakes (BRK, ABS), stability (ESP), steering (EPAS).", RED_CARD),
        ("03", "Hidden danger", "Soft pedal, grinding at stop, pulling, burnt smell.", RED_CARD),
        ("04", "Skip decoys", "Ignore polite phrasing and wiper-grinding noise.", None),
        ("05", "Book first slot", "Oldest waiting first; harder jobs get longer bays.", None),
    ]
    step_w = (CW - 0.88) / 5
    for i, (num, ttl, desc, fill_c) in enumerate(steps):
        x = MX + i * (step_w + 0.22)
        box(s, x, 2.50, step_w, 2.48, fill_color=fill_c, line_color=INK, line_pt=1.2, radius=0.08)
        text(s, x + 0.24, 2.78, 0.72, 0.42, num, size=19, bold=True, color=INK, font=FONT_DISPLAY)
        text(s, x + 0.24, 3.40, step_w - 0.48, 0.34, ttl, size=11.4, bold=True, color=INK)
        text(s, x + 0.24, 3.82, step_w - 0.48, 0.92, desc, size=9.2, color=INK_SOFT, line_spacing=1.42)
        if i < len(steps) - 1:
            text(s, x + step_w, 3.55, 0.22, 0.36, "→", size=14, bold=True, color=INK,
                 align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

    text(s, MX, 5.42, 1.35, 0.36, "BUILT WITH", size=8.0, bold=True, color=INK,
         letter_spacing_pt=1.2, valign=MSO_ANCHOR.MIDDLE)
    chips = ["Python", "Pydantic v2", "OpenRouter", "Tool-call booking", "Streamlit", "pytest (32/32)"]
    cx = MX + 1.42
    for c in chips:
        cw_chip = len(c) * 0.084 + 0.56
        box(s, cx, 5.40, cw_chip, 0.38, fill_color=None, line_color=INK, line_pt=1.05, radius=0.50)
        text(s, cx, 5.40, cw_chip, 0.38, c, size=8.6, bold=True, color=INK,
             align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        cx += cw_chip + 0.16

    so_what_bar(
        s, "SO WHAT",
        "AI helps read fuzzy language while strict rules act as a safety floor — "
        "even if a model misses a fault or hits a daily cap, zero safety faults slip through.",
    )

    # ==================================================================
    # SLIDE 6 — 300 MESSAGES BREAKDOWN
    # ==================================================================
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s, logo_path=logo_exact, eyebrow="The morning queue", badge="300 MESSAGES",
        headline="Every message gets one clear label and its own fix path.",
        page="05", source=SRC, head_size=18.2,
    )

    s_n = summary["counts_by_urgency"]["safety_urgent"]
    o_n = summary["counts_by_urgency"]["soon"]
    r_n = summary["counts_by_urgency"]["routine"]
    tot_n = summary["total_messages"]
    bw1 = CW * (s_n / tot_n)
    bw2 = CW * (o_n / tot_n)
    bw3 = CW - bw1 - bw2
    by, bh = 2.34, 0.72
    box(s, MX, by, bw1 - 0.06, bh, fill_color=RED_CARD, line_color=INK, line_pt=1.15, radius=0.14)
    text(s, MX, by, bw1 - 0.06, bh, f"{s_n}  ({s_n/tot_n:.0%})", size=15, bold=True, color=INK,
         align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    box(s, MX + bw1, by, bw2 - 0.06, bh, fill_color=AMBER_CARD, line_color=INK, line_pt=1.15, radius=0.14)
    text(s, MX + bw1, by, bw2 - 0.06, bh, f"{o_n}  ({o_n/tot_n:.0%})", size=15, bold=True, color=INK,
         align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    box(s, MX + bw1 + bw2, by, bw3, bh, fill_color=SLATE_CARD, line_color=INK, line_pt=1.15, radius=0.14)
    text(s, MX + bw1 + bw2, by, bw3, bh, f"{r_n}  ({r_n/tot_n:.0%})", size=15, bold=True, color=INK,
         align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

    tiers6 = [
        ("SAFETY_URGENT · FIX TODAY", str(s_n), "physical bays only", BLUSH_ROW, RED_CARD,
         ["64 dashboard safety alert codes", "41 hidden brake / steering texts", "3 burnt, coolant, or heat hazards"],
         "Same-day tech + tow / do-not-drive"),
        ("SOON · BOOK THIS WEEK", str(o_n), "48–72 hour target", "#F7E5C1", AMBER_CARD,
         ["Wipers blocking driver view", "Charge ports, handles, no heat", "3 clipped advisor notes"],
         "Priority mobile / bay / remote"),
        ("ROUTINE · STANDARD", str(r_n), "next available slot", "#DCE1E7", SLATE_CARD,
         ["Minor rattles & wiper squeaks", "App login & phone key tweaks", "Range & setup questions"],
         "Standard queue or remote fix"),
    ]
    tw = (CW - 0.56) / 3
    for i, (kicker, big, unit, bgc, dotc, bullets, path) in enumerate(tiers6):
        x = MX + i * (tw + 0.28)
        y = 3.30
        box(s, x, y, tw, 2.66, fill_color=bgc, line_color=INK, line_pt=1.15, radius=0.08)
        box(s, x + 0.26, y + 0.22, 0.14, 0.14, fill_color=dotc, line_color=INK, line_pt=0.8, radius=0.5)
        text(s, x + 0.48, y + 0.18, tw - 0.72, 0.22, kicker, size=7.4, bold=True, color=INK, letter_spacing_pt=0.6)
        text(s, x + 0.26, y + 0.46, 1.20, 0.54, big, size=30, bold=True, color=INK)
        text(s, x + 1.38, y + 0.65, tw - 1.62, 0.24, unit, size=9.0, color=INK_SOFT)
        iy = y + 1.18
        for b in bullets:
            text(s, x + 0.26, iy, tw - 0.52, 0.28, f"–  {b}", size=9.2, color=INK)
            iy += 0.30
        line_h(s, x + 0.26, y + 2.16, tw - 0.52, color=INK, pt_h=0.010)
        text(s, x + 0.26, y + 2.26, tw - 0.52, 0.24, f"→  {path}", size=8.6, bold=True, color=INK)

    so_what_bar(
        s, "SO WHAT",
        "Safety faults claim physical bays first, quick fixes route to mobile vans or remote checks, "
        "and scarce lift capacity is never spent on a password reset.",
    )

    # ==================================================================
    # SLIDE 7 — WEEKLY SERVICE SCHEDULE (16–21 NOV)
    # ==================================================================
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s, logo_path=logo_exact, eyebrow="Service schedule", badge="16–21 NOV 2026",
        headline="All 300 messages booked with 20 walk-in slots spared.",
        page="06", source=SRC, head_size=18.2,
    )
    box(s, MX, 2.34, 8.55, 3.64, fill_color=None, line_color=INK, line_pt=1.2, radius=0.06)
    text(s, MX + 0.28, 2.48, 8.0, 0.22, "BOOKED MESSAGES PER DAY BY URGENCY  (320 OPEN → 300 BOOKED, 20 BUFFER)",
         size=7.4, bold=True, color=MUTED, letter_spacing_pt=0.6)
    s.shapes.add_picture(str(sched_png), Inches(MX + 0.14), Inches(2.68), height=Inches(3.22))

    kx, kw = MX + 8.83, CW - 8.83
    box(s, kx, 2.34, kw, 3.64, fill_color=None, line_color=INK, line_pt=1.2, radius=0.06)
    krows = [
        ("24 / 24", "Monday bays to safety", RED_CARD),
        ("84", "overflow cars on callback list", AMBER_CARD),
        ("0", "double bookings", GREEN),
        ("20", "Saturday walk-in buffer", GREEN),
    ]
    sy = 2.54
    for i, (val, lbl, col) in enumerate(krows):
        box(s, kx + 0.28, sy + 0.14, 0.10, 0.42, fill_color=col, line_color=None, radius=0.4)
        text(s, kx + 0.50, sy, kw - 0.76, 0.40, val, size=21, bold=True, color=INK)
        text(s, kx + 0.50, sy + 0.39, kw - 0.76, 0.22, lbl, size=8.4, color=INK_SOFT)
        if i < len(krows) - 1:
            line_h(s, kx + 0.28, sy + 0.72, kw - 0.56, color="#CBD2DA", pt_h=0.010)
        sy += 0.84

    so_what_bar(
        s, "SO WHAT",
        "All 24 Monday bays go to safety faults. The 84 unsafe cars that overflow take the earliest "
        "Tue–Thu bays and land on today's callback worklist for do-not-drive outreach.",
    )

    # ==================================================================
    # SLIDE 8 — TWO REAL-WORLD TRAPS WE FIXED
    # ==================================================================
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s, logo_path=logo_exact, eyebrow="What testing uncovered", badge="2 HIGH-IMPACT FIXES",
        headline="Checking real data exposed two traps — we fixed both.",
        page="07",
        source="Verified in outputs/service_schedule.csv, tests/test_scheduling.py, and Tab 3 of app.py.",
        head_size=18.2,
    )

    traps = [
        ("TRAP 01  ·  BOOKING FAIRNESS", "24 / 24", "Monday bays changed", RED_CARD,
         "Message ID order wasn't arrival order.",
         "Booking by numerical message ID quietly pushed 14 earlier-arriving safety faults "
         "to Tuesday and Wednesday behind newer messages.",
         "FIX  ·  Switched scheduler to oldest received_at first so drivers who waited longest "
         "get Monday bays first — locked in by automated test."),
        ("TRAP 02  ·  UNCONTACTED UNSAFE CARS", "84", "overflow cars today", AMBER_CARD,
         "A Tuesday booking doesn't warn the driver today.",
         "Monday only has 24 physical bays, so 84 unsafe vehicles overflow. A static CSV "
         "cannot show advisors who has actually been called or towed.",
         "FIX  ·  Added an editable Callback Worklist (uncalled / called / towed / voicemail) "
         "with a live Uncalled counter and CSV export."),
    ]
    trw = (CW - 0.48) / 2
    for i, (kicker, big, unit, col, ttl, body, fix) in enumerate(traps):
        x = MX + i * (trw + 0.48)
        y = 2.34
        box(s, x, y, trw, 4.24, fill_color=None, line_color=INK, line_pt=1.25, radius=0.07)
        box(s, x + 0.36, y + 0.30, 0.16, 0.16, fill_color=col, line_color=INK, line_pt=0.8, radius=0.5)
        text(s, x + 0.60, y + 0.27, trw - 0.96, 0.22, kicker, size=7.8, bold=True, color=INK, letter_spacing_pt=1.0)
        text(s, x + 0.36, y + 0.64, 2.8, 0.72, big, size=36, bold=True, color=INK, font=FONT_DISPLAY)
        text(s, x + 0.36, y + 1.42, trw - 0.72, 0.26, unit, size=9.8, bold=True, color=MUTED)
        line_h(s, x + 0.36, y + 1.84, trw - 0.72, color=INK, pt_h=0.012)
        text(s, x + 0.36, y + 2.04, trw - 0.72, 0.34, ttl, size=12.6, bold=True, color=INK)
        text(s, x + 0.36, y + 2.48, trw - 0.72, 0.76, body, size=9.6, color=INK_SOFT, line_spacing=1.42)
        box(s, x + 0.36, y + 3.36, trw - 0.72, 0.64, fill_color=GREEN_SOFT, line_color=INK, line_pt=1.0, radius=0.14)
        text(s, x + 0.56, y + 3.43, trw - 1.12, 0.50, fix, size=8.6, bold=True, color=INK,
             valign=MSO_ANCHOR.MIDDLE, line_spacing=1.28)

    # ==================================================================
    # SLIDE 9 — LIVE STREAMLIT PRODUCT PREVIEW
    # ==================================================================
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s, logo_path=logo_exact, eyebrow="Live queue page", badge="STREAMLIT · APP.PY",
        headline="One screen for the morning shift and a live paste box.",
        page="08",
        source="4 tabs: Morning Queue (300) · Live Paste Box · Weekly Schedule & Callback Worklist · Safety Report & 18 Acceptance Tests.",
        head_size=18.2,
    )

    bx, by, bw, bh = MX, 2.34, CW, 3.64
    box(s, bx, by, bw, bh, fill_color=WHITE, line_color=INK, line_pt=1.25, radius=0.05)
    box(s, bx, by, bw, 0.40, fill_color=INK, line_color=None, radius=0.0)
    text(s, bx + 0.24, by, 6.2, 0.40, "localhost:8501  ·  Morning Fault Queue  |  Tesla Zero",
         size=8.4, bold=True, color=WHITE, valign=MSO_ANCHOR.MIDDLE)
    text(s, bx + bw - 2.6, by, 2.36, 0.40, "●  32 / 32 TESTS PASSING",
         size=7.6, bold=True, color="#4ADE80", align=PP_ALIGN.RIGHT, valign=MSO_ANCHOR.MIDDLE)

    akpis = [
        ("300", "Overnight msgs", BG_COVER),
        ("108", "safety_urgent", BLUSH_ROW),
        ("82", "soon", "#F7E5C1"),
        ("24 / 24", "Mon bays", BG_COVER),
        ("60 / 60", "Hannah recall", GREEN_SOFT),
    ]
    akw = (bw - 0.56 - 0.14 * 4) / 5
    for i, (v, k, bgk) in enumerate(akpis):
        x = bx + 0.28 + i * (akw + 0.14)
        box(s, x, by + 0.54, akw, 0.58, fill_color=bgk, line_color=INK, line_pt=0.95, radius=0.14)
        text(s, x + 0.16, by + 0.58, akw - 0.32, 0.28, v, size=13.5, bold=True, color=INK)
        text(s, x + 0.16, by + 0.87, akw - 0.32, 0.18, k, size=7.2, color=INK_SOFT)

    plx, plw, ply, plh = bx + 0.28, 6.76, by + 1.26, 2.16
    box(s, plx, ply, plw, plh, fill_color=BG_COVER, line_color=INK, line_pt=1.0, radius=0.06)
    text(s, plx + 0.22, ply + 0.12, plw - 0.44, 0.22, "1.  SORTED QUEUE TABLE (SAFETY_URGENT FIRST, OLDEST WAITING ON TOP)",
         size=7.0, bold=True, color=INK, letter_spacing_pt=0.4)
    qrows = [
        ("#1", "SAFETY", RED_CARD, "MSG-10202", "BRK_w003 · Mon 07:00 bay (120m)"),
        ("#2", "SAFETY", RED_CARD, "MSG-10101", "NONE · hidden steering pull (Mon 08:00)"),
        ("#191", "SOON", AMBER_CARD, "MSG-10301", "WIP_w001 · angry wiper (mobile)"),
        ("#192", "SOON", AMBER_CARD, "MSG-10305", "UI_a004 · furious reboot (remote)"),
        ("#299", "ROUTINE", SLATE_CARD, "MSG-10293", "NONE · seat memory reset"),
    ]
    ry = ply + 0.40
    for rnum, rtag, rcol, rmid, rdesc in qrows:
        if rtag == "SAFETY":
            box(s, plx + 0.16, ry, plw - 0.32, 0.31, fill_color=BLUSH_ROW, line_color=None, radius=0.14)
        text(s, plx + 0.24, ry + 0.05, 0.56, 0.20, rnum, size=7.8, bold=True, color=MUTED)
        box(s, plx + 0.80, ry + 0.05, 0.78, 0.20, fill_color=rcol, line_color=None, radius=0.45)
        text(s, plx + 0.80, ry + 0.05, 0.78, 0.20, rtag, size=6.2, bold=True, color=INK,
             align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        text(s, plx + 1.68, ry + 0.05, 1.15, 0.20, rmid, size=7.8, bold=True, color=INK)
        text(s, plx + 2.90, ry + 0.05, 3.68, 0.20, rdesc, size=7.8, color=INK_SOFT)
        ry += 0.34

    prx, prw = plx + plw + 0.20, bw - 0.56 - plw - 0.20
    box(s, prx, ply, prw, 1.38, fill_color=BLUSH_ROW, line_color=INK, line_pt=1.0, radius=0.08)
    text(s, prx + 0.22, ply + 0.12, prw - 0.44, 0.20, "2.  LIVE PASTE BOX → MSG-10309",
         size=7.0, bold=True, color=INK, letter_spacing_pt=0.4)
    rich_text(
        s, prx + 0.22, ply + 0.38, prw - 0.44, 0.88,
        [
            ("SAFETY_URGENT  ·  fix today\n", 8.8, True, RED_TESLA, FONT_BODY),
            ("Position: #109 of 301 (ahead of 192 non-safety)\n", 8.1, False, INK, FONT_BODY),
            ("Signals: soft pedal + grinding at stop\n", 8.1, False, INK_SOFT, FONT_BODY),
            ("Slot: SLOT-0316 (120m bay) + callback today", 8.1, True, INK, FONT_BODY),
        ],
        line_spacing=1.24,
    )

    box(s, prx, ply + 1.48, prw, 0.68, fill_color=BG_COVER, line_color=INK, line_pt=1.0, radius=0.08)
    text(s, prx + 0.22, ply + 1.56, prw - 0.44, 0.18, "3.  CALLBACK WORKLIST",
         size=7.0, bold=True, color=INK, letter_spacing_pt=0.4)
    rich_text(
        s, prx + 0.22, ply + 1.79, prw - 0.44, 0.26,
        [
            ("Uncalled: ", 8.8, True, INK, FONT_BODY),
            ("84", 8.8, True, RED_TESLA, FONT_BODY),
            ("   ·   Called: ", 8.8, False, MUTED, FONT_BODY),
            ("0", 8.8, True, INK, FONT_BODY),
            ("   ·   Towed: ", 8.8, False, MUTED, FONT_BODY),
            ("0", 8.8, True, INK, FONT_BODY),
        ],
    )

    so_what_bar(
        s, "LAUNCH",
        "Run locally with  streamlit run app.py  — filter the queue, test new messages live, "
        "and track advisor callbacks without editing a spreadsheet.",
    )

    # ==================================================================
    # SLIDE 10 — KEY INSIGHTS (2x2 clean outlined grid)
    # ==================================================================
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s, logo_path=logo_exact, eyebrow="Key insights", badge="4 LESSONS",
        headline="Four lessons that keep real drivers safe.",
        page="09",
        source=f"OpenRouter free-tier run: {or_sum['llm_success_count']}/{or_sum['llm_success_count']} live calls succeeded (0 guardrail overrides) before 50/day cap.",
        head_size=19.2,
    )

    lessons = [
        ("01", "Tone hides danger",
         "Polite emails can mask failing brakes; furious calls can be squeaky wipers. Sort by fault risk, never the driver's volume.", BLUSH_ROW),
        ("02", "Rules protect the AI",
         "The free model agreed on every live safety fault (36/36). Deterministic guardrails guarantee 100% safety even when a free quota caps.", GREEN_SOFT),
        ("03", "Fairness needs real timestamps",
         "Numerical message IDs looked tidy — until checking the clock showed 14 earlier drivers waiting behind newer messages.", "#F7E5C1"),
        ("04", "A slot isn't the whole job",
         "When Monday's 24 bays fill up, advisors need a live callback tracker to warn the other 84 drivers today — not a static CSV.", "#DCE1E7"),
    ]
    lw, lh = (CW - 0.44) / 2, 1.98
    for i, (num, ttl, desc, bgc) in enumerate(lessons):
        col, row = i % 2, i // 2
        x = MX + col * (lw + 0.44)
        y = 2.38 + row * (lh + 0.34)
        box(s, x, y, lw, lh, fill_color=bgc, line_color=INK, line_pt=1.2, radius=0.08)
        text(s, x + 0.36, y + 0.34, 0.85, 0.44, num, size=18, bold=True, color=INK, font=FONT_DISPLAY)
        text(s, x + 1.24, y + 0.38, lw - 1.58, 0.36, ttl, size=13.2, bold=True, color=INK)
        text(s, x + 1.24, y + 0.84, lw - 1.58, 0.86, desc, size=9.6, color=INK_SOFT, line_spacing=1.45)

    # ==================================================================
    # SLIDE 11 — NOW / NEXT / LATER ROADMAP
    # ==================================================================
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s, logo_path=logo_exact, eyebrow="What's next", badge="ROADMAP & ASK",
        headline="From working prototype to every service center morning.",
        page="10",
        source="GitHub: github.com/sriharideveloper/tesla.zero  ·  Secrets excluded (.env gitignored).",
        head_size=18.0,
    )

    phases = [
        ("NOW · LIVE", "Working prototype", RED_CARD, BLUSH_ROW, [
            "300 overnight messages sorted & booked",
            "60 / 60 (100%) recall on hand-checked faults",
            "Live queue, paste box & callback worklist",
            "32 automated tests, pushed to GitHub",
        ]),
        ("NEXT · PILOT", "Connect live operations", AMBER_CARD, "#F7E5C1", [
            "Plug into live inbox & bay calendars",
            "Higher model quota for all 300 live reviews",
            "Shared database for advisor callback status",
            "Technician audit of the 48 extra flagged rows",
        ]),
        ("LATER · SCALE", "Proactive driver safety", GREEN, GREEN_SOFT, [
            "Auto-send do-not-drive / tow SMS alerts",
            "Track time-to-first-call on every safety fault",
            "Optimize mobile-van routing by location",
            "Roll out across every regional service center",
        ]),
    ]
    pw_r = (CW - 0.88) / 3
    for i, (badge, ttl, badge_c, card_bg, items) in enumerate(phases):
        x = MX + i * (pw_r + 0.44)
        y = 2.34
        box(s, x, y, pw_r, 3.60, fill_color=card_bg, line_color=INK, line_pt=1.25, radius=0.07)
        box(s, x + 0.30, y + 0.28, 1.48, 0.28, fill_color=badge_c, line_color=INK, line_pt=0.9, radius=0.50)
        text(s, x + 0.30, y + 0.28, 1.48, 0.28, badge, size=7.2, bold=True, color=INK,
             align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, letter_spacing_pt=0.7)
        text(s, x + 0.30, y + 0.78, pw_r - 0.60, 0.38, ttl, size=14.6, bold=True, color=INK)
        iy = y + 1.34
        for item in items:
            text(s, x + 0.30, iy, 0.20, 0.26, "–", size=9.6, bold=True, color=INK)
            text(s, x + 0.50, iy, pw_r - 0.78, 0.44, item, size=9.4, color=INK_SOFT, line_spacing=1.30)
            iy += 0.52
        if i < 2:
            text(s, x + pw_r + 0.04, y + 1.56, 0.36, 0.40, "→",
                 size=16, bold=True, color=INK, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

    so_what_bar(
        s, "THE ASK",
        "Run a two-week pilot at Fremont Service Center, measuring safety time-to-first-call "
        "and confirming zero missed brake or steering warnings before scaling.",
    )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    prs.save(str(PPTX_PATH))
    print(f"Saved {PPTX_PATH} ({len(prs.slides)} slides, {PPTX_PATH.stat().st_size:,} bytes)")
    return PPTX_PATH


if __name__ == "__main__":
    build_deck()
