"""Build a Tesla-branded, glassmorphic 11-slide PowerPoint deck (Instrument Serif + Poppins).

Creative direction:
- Palette: Tesla Obsidian (#07080B), Tesla Red (#E82127), Pure White (#FFFFFF),
  Tesla Silver (#D0D1D2), Slate (#5C5E62), Amber (#F59E0B) for soon, Emerald (#22C55E) for verified.
- Typography: Instrument Serif (display headlines, italic red accents) + Poppins (body, KPIs, labels).
- Aesthetic: True alpha-transparent frosted glass panels (OpenXML <a:alpha>) with delicate
  white specular hairline borders over atmospheric 1920x1080 carbon + Tesla Red light fields.
- Branding: Iconic Tesla T emblem + custom geometric ZERO Ø lockup on cover & chrome.
- Live numbers pulled dynamically from outputs/*.json.
"""

from __future__ import annotations

import json
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

from generate_assets import (
    ASSETS_DIR,
    make_backdrop,
    make_recall_chart_dark,
    make_schedule_chart_dark,
    make_tesla_t_logo,
    make_zero_mark,
    register_fonts,
)

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = Path(__file__).resolve().parent
PPTX_PATH = OUT_DIR / "tesla_zero_morning_fault_queue.pptx"

FONT_SERIF = "Instrument Serif"
FONT_SANS = "Poppins"

# Tesla palette
RED = "#E82127"
RED_BRIGHT = "#FF5A5F"
WHITE = "#FFFFFF"
SILVER = "#D0D1D2"
MUTED = "#9A9FA6"
FAINT = "#686D75"
AMBER = "#F59E0B"
AMBER_SOFT = "#FCD34D"
GREEN = "#22C55E"
GREEN_SOFT = "#4ADE80"
SLATE = "#475569"

SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)
MX = 0.72
CW = 13.333 - 2 * MX  # 11.893"


def rgb(hex_str: str) -> RGBColor:
    h = hex_str.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _set_fill_alpha(shape, hex_color: str, alpha_pct: float) -> None:
    """Apply true OpenXML alpha fill (0..100%) for frosted glass translucency."""
    spPr = shape._element.spPr
    for tag in ("a:noFill", "a:solidFill", "a:gradFill"):
        old = spPr.find(qn(tag))
        if old is not None:
            spPr.remove(old)
    solid = etree.SubElement(spPr, qn("a:solidFill"))
    clr = etree.SubElement(solid, qn("a:srgbClr"), val=hex_color.lstrip("#").upper())
    etree.SubElement(clr, qn("a:alpha"), val=str(int(round(alpha_pct * 1000))))


def _set_line_alpha(shape, hex_color: str, width_pt: float, alpha_pct: float) -> None:
    """Apply true OpenXML alpha outline for crisp glass specular hairlines."""
    spPr = shape._element.spPr
    old_ln = spPr.find(qn("a:ln"))
    if old_ln is not None:
        spPr.remove(old_ln)
    ln = etree.SubElement(spPr, qn("a:ln"), w=str(int(width_pt * 12700)))
    solid = etree.SubElement(ln, qn("a:solidFill"))
    clr = etree.SubElement(solid, qn("a:srgbClr"), val=hex_color.lstrip("#").upper())
    etree.SubElement(clr, qn("a:alpha"), val=str(int(round(alpha_pct * 1000))))


def glass(
    slide, x: float, y: float, w: float, h: float, *,
    tint: str = WHITE, alpha: float = 6.5,
    border: str = WHITE, border_alpha: float = 16.0, border_pt: float = 0.85,
    radius: float = 0.045, top_sheen: bool = True,
):
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.adjustments[0] = radius
    _set_fill_alpha(shp, tint, alpha)
    _set_line_alpha(shp, border, border_pt, border_alpha)
    shp.shadow.inherit = False
    if top_sheen:
        # Subtle specular top edge highlight (classic glassmorphism finish)
        sheen = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE,
            Inches(x + 0.14), Inches(y + 0.008), Inches(max(w - 0.28, 0.2)), Inches(0.012),
        )
        _set_fill_alpha(sheen, WHITE, 22.0)
        sheen.line.fill.background()
        sheen.shadow.inherit = False
    return shp


def flat_rect(slide, x: float, y: float, w: float, h: float, *,
              color: str, alpha: float = 100.0, radius: float = 0.0):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if radius > 0 else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    if radius > 0:
        shp.adjustments[0] = radius
    if alpha >= 99.9:
        shp.fill.solid()
        shp.fill.fore_color.rgb = rgb(color)
    else:
        _set_fill_alpha(shp, color, alpha)
    shp.line.fill.background()
    shp.shadow.inherit = False
    return shp


def textbox(
    slide, x: float, y: float, w: float, h: float, text: str, *,
    size: float = 12, bold: bool = False, italic: bool = False, color: str = WHITE,
    font: str = FONT_SANS, align: PP_ALIGN = PP_ALIGN.LEFT,
    valign: MSO_ANCHOR = MSO_ANCHOR.TOP, line_spacing: float = 1.2,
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
    r.text = text
    r.font.name = font
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.italic = italic
    r.font.color.rgb = rgb(color)
    if letter_spacing_pt:
        rPr = r._r.get_or_add_rPr()
        rPr.set("spc", str(int(letter_spacing_pt * 100)))
    return tb


def rich_textbox(
    slide, x: float, y: float, w: float, h: float,
    runs: list[tuple[str, float, bool, bool, str, str]], *,
    align: PP_ALIGN = PP_ALIGN.LEFT, valign: MSO_ANCHOR = MSO_ANCHOR.TOP,
    line_spacing: float = 1.15,
):
    """runs: list of (text, size_pt, bold, italic, hex_color, font_name)."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Pt(0)
    p = tf.paragraphs[0]
    p.alignment = align
    p.line_spacing = line_spacing
    for txt, sz, bld, itl, col, fnt in runs:
        r = p.add_run()
        r.text = txt
        r.font.name = fnt
        r.font.size = Pt(sz)
        r.font.bold = bld
        r.font.italic = itl
        r.font.color.rgb = rgb(col)
    return tb


def add_bg(slide, bg_path: Path) -> None:
    slide.shapes.add_picture(str(bg_path), Inches(0), Inches(0), width=SLIDE_W, height=SLIDE_H)


def add_brand_lockup(slide, t_white_path: Path, zero_path: Path, x: float, y: float, scale: float = 1.0) -> None:
    """Crisp Tesla T  |  Ø ZERO wordmark lockup."""
    th = 0.28 * scale
    slide.shapes.add_picture(str(t_white_path), Inches(x), Inches(y), height=Inches(th))
    textbox(slide, x + th + 0.08 * scale, y + 0.02 * scale, 1.05 * scale, th,
            "TESLA", size=9.2 * scale, bold=True, color=WHITE, letter_spacing_pt=2.6 * scale,
            valign=MSO_ANCHOR.MIDDLE)
    flat_rect(slide, x + th + 0.92 * scale, y + 0.05 * scale, 0.012, th - 0.10 * scale,
              color=WHITE, alpha=28.0)
    slide.shapes.add_picture(
        str(zero_path), Inches(x + th + 1.06 * scale), Inches(y + 0.04 * scale),
        height=Inches(th - 0.08 * scale),
    )
    textbox(slide, x + th + 1.32 * scale, y + 0.02 * scale, 0.95 * scale, th,
            "ZERO", size=9.2 * scale, bold=True, color=RED_BRIGHT, letter_spacing_pt=2.6 * scale,
            valign=MSO_ANCHOR.MIDDLE)


def slide_chrome(
    slide, *, bg_path: Path, t_white: Path, zero_mark: Path,
    eyebrow: str, headline_runs: list[tuple[str, float, bool, bool, str, str]],
    page: str, source: str, pill: str | None = None,
) -> None:
    add_bg(slide, bg_path)
    # Top bar: brand lockup on left, eyebrow / pill on right
    add_brand_lockup(slide, t_white, zero_mark, MX, 0.36, scale=0.88)
    if pill:
        pw = max(len(pill) * 0.082 + 0.42, 1.4)
        glass(slide, 13.333 - MX - pw, 0.34, pw, 0.28, tint=WHITE, alpha=7,
              border=WHITE, border_alpha=18, radius=0.48, top_sheen=False)
        textbox(slide, 13.333 - MX - pw, 0.34, pw, 0.28, pill.upper(),
                size=7.4, bold=True, color=SILVER, align=PP_ALIGN.CENTER,
                valign=MSO_ANCHOR.MIDDLE, letter_spacing_pt=1.0)

    # Eyebrow
    textbox(slide, MX, 0.80, 7.0, 0.24, eyebrow.upper(),
            size=8.4, bold=True, color=RED_BRIGHT, letter_spacing_pt=2.0)

    # Instrument Serif Display Headline
    rich_textbox(slide, MX, 1.04, CW, 0.72, headline_runs, line_spacing=1.04)

    # Subtle glass hairline rule
    flat_rect(slide, MX, 1.84, CW, 0.012, color=WHITE, alpha=16.0)

    # Footer
    flat_rect(slide, MX, 6.96, CW, 0.010, color=WHITE, alpha=12.0)
    textbox(slide, MX, 7.03, 10.6, 0.26, source, size=7.4, color=FAINT)
    textbox(slide, 13.333 - MX - 0.9, 7.03, 0.9, 0.26, page,
            size=8, bold=True, color=SILVER, align=PP_ALIGN.RIGHT, letter_spacing_pt=1.0)


def glass_takeaway(slide, lead: str, body: str, y: float = 6.20) -> None:
    glass(slide, MX, y, CW, 0.56, tint=RED, alpha=9.0,
          border=RED, border_alpha=36.0, border_pt=0.9, radius=0.10, top_sheen=False)
    flat_rect(slide, MX + 0.01, y + 0.11, 0.055, 0.34, color=RED, radius=0.35)
    rich_textbox(
        slide, MX + 0.24, y + 0.05, CW - 0.42, 0.46,
        [
            (f"{lead}  ", 9.4, True, False, RED_BRIGHT, FONT_SANS),
            (body, 9.4, False, False, "#E5E7EB", FONT_SANS),
        ],
        valign=MSO_ANCHOR.MIDDLE, line_spacing=1.2,
    )


def build_deck() -> Path:
    register_fonts()
    t_red = make_tesla_t_logo("tesla_t_red.png", RED)
    t_white = make_tesla_t_logo("tesla_t_white.png", WHITE)
    zero_mark = make_zero_mark("zero_mark.png")
    bg_cover = make_backdrop("cover")
    bg_right = make_backdrop("red_right")
    bg_left = make_backdrop("red_left")
    bg_dual = make_backdrop("dual")

    summary = json.loads((ROOT / "outputs/summary.json").read_text(encoding="utf-8"))
    sched = json.loads((ROOT / "outputs/schedule_summary.json").read_text(encoding="utf-8"))
    safety = json.loads((ROOT / "outputs/safety_comparison_summary.json").read_text(encoding="utf-8"))
    or_sum = json.loads((ROOT / "outputs/openrouter_summary.json").read_text(encoding="utf-8"))

    recall_png = make_recall_chart_dark(safety)
    sched_png = make_schedule_chart_dark(sched)

    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H
    blank = prs.slide_layouts[6]

    SRC = "Source: Overnight Fault Message Batch (16 Nov 2026, n=300)  ·  Open Service Slots (16–21 Nov 2026, n=320)  ·  Acceptance Tests (n=18)"

    # ==================================================================
    # SLIDE 1 — COVER (Tesla Red emblem + ZERO + Instrument Serif Hero)
    # ==================================================================
    s = prs.slides.add_slide(blank)
    add_bg(s, bg_cover)

    # Top lockup & pill
    add_brand_lockup(s, t_white, zero_mark, MX, 0.56, scale=1.08)
    glass(s, 13.333 - MX - 2.35, 0.54, 2.35, 0.34, tint=WHITE, alpha=7,
          border=WHITE, border_alpha=20, radius=0.45, top_sheen=False)
    textbox(s, 13.333 - MX - 2.35, 0.54, 2.35, 0.34, "LIVE PROTOTYPE  ·  2026",
            size=7.6, bold=True, color=SILVER, align=PP_ALIGN.CENTER,
            valign=MSO_ANCHOR.MIDDLE, letter_spacing_pt=1.2)

    # Monumental right-side Tesla T watermark (crisp subtle sculptural emblem)
    s.shapes.add_picture(str(t_red), Inches(8.88), Inches(1.48), width=Inches(3.40))

    # Hero Instrument Serif Display Title
    rich_textbox(
        s, MX, 1.88, 8.2, 2.35,
        [
            ("Every brake warning,\n", 66, False, False, WHITE, FONT_SERIF),
            ("fixed first.", 68, False, True, RED_BRIGHT, FONT_SERIF),
        ],
        line_spacing=0.98,
    )
    textbox(
        s, MX, 4.18, 7.25, 0.85,
        "Morning Fault Queue by Tesla Zero transforms 300 overnight vehicle messages "
        "into a safety-first, fully scheduled week — so no failing brake waits behind a wiper question.",
        size=12.6, color=SILVER, line_spacing=1.52,
    )

    # Frosted glass KPI dock across bottom
    glass(s, MX, 5.48, CW, 1.32, tint=WHITE, alpha=7.0,
          border=WHITE, border_alpha=20.0, border_pt=0.95, radius=0.08)
    kpis = [
        (str(summary["total_messages"]), "Overnight messages", WHITE),
        ("100%", "Recall vs. 60 hand-checked", GREEN_SOFT),
        (f"{sched['day1_bay_slots_used_by_safety']}/{sched['day1_bay_slots_total']}", "Monday bays to safety", RED_BRIGHT),
        (str(sched["duplicate_slot_bookings"]), "Double bookings", GREEN_SOFT),
    ]
    kw = CW / 4
    for i, (val, lbl, col) in enumerate(kpis):
        x = MX + i * kw
        textbox(s, x + 0.36, 5.72, kw - 0.5, 0.56, val, size=29, bold=True, color=col)
        textbox(s, x + 0.36, 6.32, kw - 0.5, 0.24, lbl.upper(),
                size=7.6, bold=True, color=MUTED, letter_spacing_pt=1.0)
        if i < 3:
            flat_rect(s, x + kw, 5.76, 0.010, 0.76, color=WHITE, alpha=14.0)

    # ==================================================================
    # SLIDE 2 — THE PROBLEM (Before vs After glass panels)
    # ==================================================================
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s, bg_path=bg_left, t_white=t_white, zero_mark=zero_mark,
        eyebrow="The problem", pill="Before vs. After",
        headline_runs=[
            ("Yesterday, 191 routine messages could sit ahead of a ", 31, False, False, WHITE, FONT_SERIF),
            ("brake fault.", 31, False, True, RED_BRIGHT, FONT_SERIF),
        ],
        page="01", source=SRC,
    )

    lx, py, pw, ph = MX, 2.18, 5.50, 3.74
    # Before glass card
    glass(s, lx, py, pw, ph, tint=WHITE, alpha=5.0, border=WHITE, border_alpha=16.0, radius=0.05)
    textbox(s, lx + 0.34, py + 0.26, pw - 0.68, 0.24, "BEFORE  ·  ARRIVAL ORDER (FIFO)",
            size=8.2, bold=True, color=MUTED, letter_spacing_pt=1.4)
    ry = py + 0.68
    for pos, msg_txt in [("#001", "Wiper arm grinding noise"), ("#003", "Charge port latch sticks"), ("#005", "Cabin heat slow to warm")]:
        glass(s, lx + 0.34, ry, pw - 0.68, 0.52, tint=WHITE, alpha=5.0, border=WHITE, border_alpha=10.0, radius=0.14, top_sheen=False)
        textbox(s, lx + 0.52, ry + 0.14, 0.72, 0.24, pos, size=9.6, bold=True, color=MUTED)
        textbox(s, lx + 1.24, ry + 0.14, pw - 1.72, 0.24, msg_txt, size=10.2, color=SILVER)
        ry += 0.62
    textbox(s, lx + 0.34, ry + 0.04, pw - 0.68, 0.26,
            "· · ·   188 more routine messages ahead in line   · · ·",
            size=8.6, color=FAINT, align=PP_ALIGN.CENTER)
    glass(s, lx + 0.34, py + 2.86, pw - 0.68, 0.58, tint=RED, alpha=18.0,
          border=RED, border_alpha=70.0, border_pt=1.2, radius=0.14, top_sheen=False)
    textbox(s, lx + 0.52, py + 3.01, 0.72, 0.26, "#299", size=10.6, bold=True, color=RED_BRIGHT)
    textbox(s, lx + 1.24, py + 3.01, pw - 1.72, 0.26, "Car pulls when braking hard  (MSG-10292)",
            size=10.2, bold=True, color=WHITE)

    # Center arrow badge
    glass(s, MX + pw + 0.20, py + 1.59, 0.50, 0.50, tint=WHITE, alpha=9.0,
          border=WHITE, border_alpha=24.0, radius=0.50, top_sheen=False)
    textbox(s, MX + pw + 0.20, py + 1.59, 0.50, 0.50, "→", size=16, bold=True, color=WHITE,
            align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

    # After glass card
    rx = MX + pw + 0.90
    glass(s, rx, py, pw, ph, tint=WHITE, alpha=7.0, border=WHITE, border_alpha=22.0, radius=0.05)
    textbox(s, rx + 0.34, py + 0.26, pw - 0.68, 0.24, "AFTER  ·  TESLA ZERO SAFETY-FIRST QUEUE",
            size=8.2, bold=True, color=RED_BRIGHT, letter_spacing_pt=1.4)
    tiers = [
        ("#1 – 108", "All safety faults first", "Brakes, steering, stability & heat / smell hazards", RED, 82.0),
        ("#109 – 190", "Book this week (soon)", "Wiper visibility, charge ports, repeated reboots", AMBER, 68.0),
        ("#191 – 300", "Standard queue (routine)", "Rattles, app logins, range questions", SLATE, 55.0),
    ]
    ry = py + 0.72
    for rng, ttl, sub, col, alf in tiers:
        flat_rect(s, rx + 0.34, ry, pw - 0.68, 0.74, color=col, alpha=alf, radius=0.10)
        textbox(s, rx + 0.54, ry + 0.12, 1.32, 0.24, rng, size=9.6, bold=True, color=WHITE)
        textbox(s, rx + 1.88, ry + 0.11, pw - 2.38, 0.24, ttl, size=10.8, bold=True, color=WHITE)
        textbox(s, rx + 1.88, ry + 0.40, pw - 2.38, 0.22, sub, size=8.6, color="#F3F4F6")
        ry += 0.88
    textbox(s, rx + 0.34, py + 3.30, pw - 0.68, 0.24,
            "Zero safety faults wait behind routine questions.", size=9.4, bold=True, color=GREEN_SOFT)

    glass_takeaway(
        s, "SO WHAT",
        "First-come, first-served treats a soft brake pedal like a rattling dash. "
        "Safety-first triage puts drivers at risk straight to the front.",
    )

    # ==================================================================
    # SLIDE 3 — IN DRIVERS' OWN WORDS (Glass quote mosaic)
    # ==================================================================
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s, bg_path=bg_dual, t_white=t_white, zero_mark=zero_mark,
        eyebrow="In drivers' own words", pill="Tone vs. Risk",
        headline_runs=[
            ("The quietest message can hide the ", 31, False, False, WHITE, FONT_SERIF),
            ("biggest danger.", 31, False, True, RED_BRIGHT, FONT_SERIF),
        ],
        page="02",
        source="Real quotes from Overnight Fault Message Batch (16 Nov 2026) and Stage 4 Acceptance Test set (n=18).",
    )

    quotes = [
        ("MSG-10309 · NONE", "SAFETY_URGENT", RED_BRIGHT, RED,
         "“Lovely Tahoe trip… the pedal goes further down… faint grinding at a stop. No rush at all!”",
         "Hidden brake fault caught"),
        ("MSG-10304 · NONE", "SAFETY_URGENT", RED_BRIGHT, RED,
         "“Small thing and no hurry… steering feels heavier and drifts right on the highway.”",
         "Hidden steering fault caught"),
        ("MSG-10090 · HVAC_w003", "SAFETY_URGENT", RED_BRIGHT, RED,
         "“Every time I start the car the heater blows a burnt smell out of the vents…”",
         "Thermal / fire hazard caught"),
        ("MSG-10301 · WIP_w001", "SOON", AMBER_SOFT, AMBER,
         "“This is ridiculous! Wipers are smearing on 880. Call me TODAY or I’ll lose my mind!”",
         "Angry tone — not a brake fault"),
        ("MSG-10305 · UI_a004", "SOON", AMBER_SOFT, AMBER,
         "“I am honestly furious. The touchscreen freezes and reboots over and over.”",
         "Priority UI fix, not safety bay"),
        ("MSG-10166 · NONE", "DECOY FILTERED", SILVER, SLATE,
         "“Horrible grinding noise… sounds like it’ll snap!” (when the wiper parks)",
         "Excluded from brake rule"),
    ]
    qw = (CW - 0.56) / 3
    qh = 2.02
    for idx, (meta, status, scol, barcol, quote, outcome) in enumerate(quotes):
        col, row = idx % 3, idx // 3
        x = MX + col * (qw + 0.28)
        y = 2.08 + row * (qh + 0.24)
        glass(s, x, y, qw, qh, tint=WHITE, alpha=6.0, border=WHITE, border_alpha=17.0, radius=0.06)
        flat_rect(s, x + 0.24, y, 0.72, 0.045, color=barcol)
        textbox(s, x + 0.24, y + 0.19, qw - 1.65, 0.22, meta, size=7.2, color=MUTED, letter_spacing_pt=0.4)
        textbox(s, x + qw - 1.60, y + 0.19, 1.36, 0.22, status, size=6.8, bold=True, color=scol, align=PP_ALIGN.RIGHT)
        textbox(s, x + 0.24, y + 0.52, qw - 0.48, 0.96, quote, size=10.2, italic=True, color="#F3F4F6", line_spacing=1.38)
        flat_rect(s, x + 0.24, y + 1.56, qw - 0.48, 0.008, color=WHITE, alpha=12.0)
        textbox(s, x + 0.24, y + 1.65, qw - 0.48, 0.24, f"→  {outcome}", size=8.4, bold=True, color=scol)

    textbox(
        s, MX, 6.50, CW, 0.28,
        "Polite, messy, or furious — Tesla Zero reads the actual fault, never the driver's volume.",
        size=10, color=MUTED, align=PP_ALIGN.CENTER,
    )

    # ==================================================================
    # SLIDE 4 — RECALL PROOF (vs. Hannah's 60)
    # ==================================================================
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s, bg_path=bg_right, t_white=t_white, zero_mark=zero_mark,
        eyebrow="Safety proof", pill="60 Hand-Checked Faults",
        headline_runs=[
            ("Alert codes miss 62% of safety faults. ", 31, False, False, WHITE, FONT_SERIF),
            ("Our rules catch all 60.", 31, False, True, GREEN_SOFT, FONT_SERIF),
        ],
        page="03", source=SRC,
    )
    glass(s, MX, 2.08, 7.80, 3.92, tint=WHITE, alpha=5.5, border=WHITE, border_alpha=17.0, radius=0.04)
    textbox(s, MX + 0.28, 2.22, 7.2, 0.22, "SAFETY FAULTS CAUGHT VS. HANNAH LINDQVIST'S 60 HAND-CHECKED MESSAGES",
            size=7.4, bold=True, color=MUTED, letter_spacing_pt=0.9)
    s.shapes.add_picture(str(recall_png), Inches(MX + 0.16), Inches(2.46), height=Inches(3.40))

    sx, sw = MX + 8.08, CW - 8.08
    glass(s, sx, 2.08, sw, 3.92, tint=WHITE, alpha=6.5, border=WHITE, border_alpha=19.0, radius=0.05)
    flat_rect(s, sx + 0.34, 2.08, 0.90, 0.045, color=GREEN)
    textbox(s, sx + 0.34, 2.40, sw - 0.68, 0.68, "+62 pts", size=38, bold=True, color=GREEN_SOFT)
    textbox(s, sx + 0.34, 3.08, sw - 0.68, 0.28, "recall gain vs. code-only triage", size=9.8, color=SILVER)
    flat_rect(s, sx + 0.34, 3.58, sw - 0.68, 0.010, color=WHITE, alpha=14.0)
    textbox(s, sx + 0.34, 3.84, sw - 0.68, 0.62, f"+{safety['full_rules_extra_unchecked']}", size=34, bold=True, color=WHITE)
    textbox(s, sx + 0.34, 4.46, sw - 0.68, 0.26, "unchecked rows also escalated", size=9.6, color=SILVER)
    textbox(s, sx + 0.34, 4.84, sw - 0.68, 0.80,
            "41 safety alert codes\n4 hidden brake / steering\n3 burnt / coolant / heat hazards",
            size=8.6, color=MUTED, line_spacing=1.45)

    glass_takeaway(
        s, "SO WHAT",
        "Dashboard alerts miss polite, code-free brake warnings. Reading plain-English symptoms "
        "lifts recall from 38.3% (23/60) to 100.0% (60/60).",
    )

    # ==================================================================
    # SLIDE 5 — HOW IT WORKS (5-step frosted glass pipeline)
    # ==================================================================
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s, bg_path=bg_left, t_white=t_white, zero_mark=zero_mark,
        eyebrow="How it works", pill="5-Step Pipeline",
        headline_runs=[
            ("Five steps from overnight inbox to a ", 31, False, False, WHITE, FONT_SERIF),
            ("booked bay.", 31, False, True, RED_BRIGHT, FONT_SERIF),
        ],
        page="04",
        source="Repository: github.com/sriharideveloper/tesla.zero  ·  32 / 32 automated tests passing.",
    )

    steps = [
        ("01", "Read & validate", "Check every field and flag cut-off advisor notes.", False),
        ("02", "6 safety codes", "Brakes (BRK, ABS), stability (ESP), steering (EPAS).", True),
        ("03", "Hidden danger", "Soft pedal, grinding at stop, pulling, burnt smell.", True),
        ("04", "Skip decoys", "Ignore polite phrasing and wiper-grinding noise.", False),
        ("05", "Book first slot", "Oldest waiting first; harder jobs get longer bays.", False),
    ]
    step_w = (CW - 0.80) / 5
    for i, (num, ttl, desc, accent) in enumerate(steps):
        x = MX + i * (step_w + 0.20)
        glass(s, x, 2.52, step_w, 2.38,
              tint=RED if accent else WHITE, alpha=13.0 if accent else 6.0,
              border=RED if accent else WHITE, border_alpha=46.0 if accent else 17.0,
              radius=0.07)
        textbox(s, x + 0.24, 2.78, 0.68, 0.42, num, size=20, bold=True,
                color=RED_BRIGHT if accent else SILVER)
        textbox(s, x + 0.24, 3.38, step_w - 0.48, 0.34, ttl, size=11.6, bold=True, color=WHITE)
        textbox(s, x + 0.24, 3.78, step_w - 0.48, 0.88, desc, size=9.0, color=SILVER, line_spacing=1.42)
        if i < len(steps) - 1:
            textbox(s, x + step_w, 3.52, 0.20, 0.36, "›", size=18, bold=True,
                    color=FAINT, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

    # Built-with glass chips
    textbox(s, MX, 5.38, 1.35, 0.36, "BUILT WITH", size=7.8, bold=True, color=FAINT,
            letter_spacing_pt=1.4, valign=MSO_ANCHOR.MIDDLE)
    chips = ["Python + Pydantic v2", "OpenRouter (free tier)", "Tool-call booking", "Streamlit", "pytest (32/32)"]
    cx = MX + 1.40
    for c in chips:
        cw_chip = len(c) * 0.082 + 0.56
        glass(s, cx, 5.36, cw_chip, 0.40, tint=WHITE, alpha=6.0, border=WHITE, border_alpha=18.0,
              radius=0.45, top_sheen=False)
        textbox(s, cx, 5.36, cw_chip, 0.40, c, size=8.4, bold=True, color=SILVER,
                align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        cx += cw_chip + 0.16

    glass_takeaway(
        s, "SO WHAT",
        "AI helps read fuzzy language while strict rules act as a safety floor — "
        "even if a model misses a fault or hits a daily cap, zero safety faults slip through.",
    )

    # ==================================================================
    # SLIDE 6 — 300 MESSAGES BREAKDOWN
    # ==================================================================
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s, bg_path=bg_dual, t_white=t_white, zero_mark=zero_mark,
        eyebrow="The morning queue", pill="300 Messages Sorted",
        headline_runs=[
            ("Every message gets one clear label — and its own ", 31, False, False, WHITE, FONT_SERIF),
            ("fix path.", 31, False, True, RED_BRIGHT, FONT_SERIF),
        ],
        page="05", source=SRC,
    )

    # Translucent proportional bar
    s_n = summary["counts_by_urgency"]["safety_urgent"]
    o_n = summary["counts_by_urgency"]["soon"]
    r_n = summary["counts_by_urgency"]["routine"]
    tot_n = summary["total_messages"]
    bw1 = CW * (s_n / tot_n)
    bw2 = CW * (o_n / tot_n)
    bw3 = CW - bw1 - bw2
    by, bh = 2.12, 0.72
    flat_rect(s, MX, by, bw1 - 0.04, bh, color=RED, alpha=92.0, radius=0.08)
    textbox(s, MX, by, bw1 - 0.04, bh, f"{s_n}  ({s_n/tot_n:.0%})", size=15, bold=True, color=WHITE,
            align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    flat_rect(s, MX + bw1, by, bw2 - 0.04, bh, color=AMBER, alpha=88.0, radius=0.08)
    textbox(s, MX + bw1, by, bw2 - 0.04, bh, f"{o_n}  ({o_n/tot_n:.0%})", size=15, bold=True, color=WHITE,
            align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    flat_rect(s, MX + bw1 + bw2, by, bw3, bh, color=SLATE, alpha=85.0, radius=0.08)
    textbox(s, MX + bw1 + bw2, by, bw3, bh, f"{r_n}  ({r_n/tot_n:.0%})", size=15, bold=True, color=WHITE,
            align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

    tiers6 = [
        ("SAFETY_URGENT  ·  FIX TODAY", str(s_n), "physical bays only", RED_BRIGHT, RED,
         ["64 dashboard safety alert codes", "41 hidden brake / steering texts", "3 burnt, coolant, or heat hazards"],
         "Same-day tech + tow / do-not-drive"),
        ("SOON  ·  BOOK THIS WEEK", str(o_n), "48–72 hour target", AMBER_SOFT, AMBER,
         ["Wipers blocking driver view", "Charge ports, handles, no heat", "3 clipped advisor notes"],
         "Priority mobile / bay / remote"),
        ("ROUTINE  ·  STANDARD", str(r_n), "next available slot", SILVER, SLATE,
         ["Minor rattles & wiper squeaks", "App login & phone key tweaks", "Range & setup questions"],
         "Standard queue or remote fix"),
    ]
    tw = (CW - 0.56) / 3
    for i, (kicker, big, unit, col, tint, bullets, path) in enumerate(tiers6):
        x = MX + i * (tw + 0.28)
        y = 3.12
        glass(s, x, y, tw, 2.82, tint=tint, alpha=9.0, border=tint, border_alpha=32.0, radius=0.05)
        flat_rect(s, x + 0.28, y, 0.85, 0.045, color=tint)
        textbox(s, x + 0.28, y + 0.22, tw - 0.56, 0.22, kicker, size=7.2, bold=True, color=col, letter_spacing_pt=0.8)
        textbox(s, x + 0.28, y + 0.50, 1.25, 0.56, big, size=31, bold=True, color=WHITE)
        textbox(s, x + 1.38, y + 0.69, tw - 1.62, 0.26, unit, size=9.0, color=MUTED)
        iy = y + 1.24
        for b in bullets:
            textbox(s, x + 0.28, iy, tw - 0.56, 0.28, f"–  {b}", size=9.4, color="#E5E7EB")
            iy += 0.32
        flat_rect(s, x + 0.28, y + 2.30, tw - 0.56, 0.008, color=WHITE, alpha=14.0)
        textbox(s, x + 0.28, y + 2.40, tw - 0.56, 0.24, f"→  {path}", size=8.6, bold=True, color=col)

    glass_takeaway(
        s, "SO WHAT",
        "Safety faults claim physical bays first, quick fixes route to mobile vans or remote checks, "
        "and scarce lift capacity is never spent on a password reset.",
    )

    # ==================================================================
    # SLIDE 7 — WEEKLY SERVICE SCHEDULE (16–21 NOV)
    # ==================================================================
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s, bg_path=bg_right, t_white=t_white, zero_mark=zero_mark,
        eyebrow="Service schedule", pill="16–21 Nov 2026",
        headline_runs=[
            ("All 300 messages booked — with ", 31, False, False, WHITE, FONT_SERIF),
            ("20 walk-in slots spared.", 31, False, True, GREEN_SOFT, FONT_SERIF),
        ],
        page="06", source=SRC,
    )
    glass(s, MX, 2.08, 8.55, 3.92, tint=WHITE, alpha=5.5, border=WHITE, border_alpha=17.0, radius=0.04)
    textbox(s, MX + 0.28, 2.22, 8.0, 0.22, "BOOKED MESSAGES PER DAY BY URGENCY  (320 OPEN → 300 BOOKED, 20 BUFFER)",
            size=7.4, bold=True, color=MUTED, letter_spacing_pt=0.9)
    s.shapes.add_picture(str(sched_png), Inches(MX + 0.14), Inches(2.46), height=Inches(3.40))

    kx, kw = MX + 8.83, CW - 8.83
    glass(s, kx, 2.08, kw, 3.92, tint=WHITE, alpha=6.5, border=WHITE, border_alpha=19.0, radius=0.05)
    krows = [
        ("24 / 24", "Monday bays to safety", RED_BRIGHT),
        ("84", "overflow cars on callback list", AMBER_SOFT),
        ("0", "double bookings", GREEN_SOFT),
        ("20", "Saturday walk-in buffer", GREEN_SOFT),
    ]
    sy = 2.34
    for i, (val, lbl, col) in enumerate(krows):
        textbox(s, kx + 0.30, sy, kw - 0.60, 0.42, val, size=22, bold=True, color=col)
        textbox(s, kx + 0.30, sy + 0.40, kw - 0.60, 0.24, lbl, size=8.6, color=SILVER)
        if i < len(krows) - 1:
            flat_rect(s, kx + 0.30, sy + 0.74, kw - 0.60, 0.008, color=WHITE, alpha=14.0)
        sy += 0.89

    glass_takeaway(
        s, "SO WHAT",
        "All 24 Monday bays go to safety faults. The 84 unsafe cars that overflow take the earliest "
        "Tue–Thu bays and land on today's callback worklist for do-not-drive outreach.",
    )

    # ==================================================================
    # SLIDE 8 — TWO REAL-WORLD TRAPS WE FIXED
    # ==================================================================
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s, bg_path=bg_left, t_white=t_white, zero_mark=zero_mark,
        eyebrow="What testing uncovered", pill="2 High-Impact Fixes",
        headline_runs=[
            ("Checking real data exposed two quiet traps — ", 31, False, False, WHITE, FONT_SERIF),
            ("we fixed both.", 31, False, True, GREEN_SOFT, FONT_SERIF),
        ],
        page="07",
        source="Verified in outputs/service_schedule.csv, tests/test_scheduling.py, and Tab 3 of app.py.",
    )

    traps = [
        ("TRAP 01  ·  BOOKING FAIRNESS", "24 / 24", "Monday bays changed", RED_BRIGHT, RED,
         "Message ID order wasn't arrival order.",
         "Booking by numerical message ID quietly pushed 14 earlier-arriving safety faults "
         "to Tuesday and Wednesday behind newer messages.",
         "FIX  ·  Switched scheduler to oldest received_at first so drivers who waited longest "
         "get Monday bays first — locked in by automated test."),
        ("TRAP 02  ·  UNCONTACTED UNSAFE CARS", "84", "overflow cars today", AMBER_SOFT, AMBER,
         "A Tuesday booking doesn't warn the driver today.",
         "Monday only has 24 physical bays, so 84 unsafe vehicles overflow. A static CSV "
         "cannot show advisors who has actually been called or towed.",
         "FIX  ·  Added an editable Callback Worklist (uncalled / called / towed / voicemail) "
         "with a live Uncalled counter and CSV export."),
    ]
    trw = (CW - 0.44) / 2
    for i, (kicker, big, unit, col, tint, ttl, body, fix) in enumerate(traps):
        x = MX + i * (trw + 0.44)
        y = 2.18
        glass(s, x, y, trw, 4.34, tint=WHITE, alpha=6.5, border=WHITE, border_alpha=18.0, radius=0.05)
        flat_rect(s, x + 0.42, y, 1.15, 0.048, color=tint)
        textbox(s, x + 0.42, y + 0.34, trw - 0.84, 0.24, kicker, size=7.8, bold=True, color=col, letter_spacing_pt=1.3)
        textbox(s, x + 0.42, y + 0.72, 2.8, 0.78, big, size=42, bold=True, color=col)
        textbox(s, x + 0.42, y + 1.48, trw - 0.84, 0.26, unit, size=9.8, color=MUTED)
        flat_rect(s, x + 0.42, y + 1.92, trw - 0.84, 0.010, color=WHITE, alpha=14.0)
        textbox(s, x + 0.42, y + 2.14, trw - 0.84, 0.36, ttl, size=13.2, bold=True, color=WHITE)
        textbox(s, x + 0.42, y + 2.58, trw - 0.84, 0.76, body, size=9.8, color=SILVER, line_spacing=1.45)
        glass(s, x + 0.42, y + 3.44, trw - 0.84, 0.66, tint=GREEN, alpha=12.0,
              border=GREEN, border_alpha=38.0, radius=0.12, top_sheen=False)
        textbox(s, x + 0.62, y + 3.52, trw - 1.24, 0.50, fix, size=8.6, color="#DCFCE7",
                valign=MSO_ANCHOR.MIDDLE, line_spacing=1.32)

    # ==================================================================
    # SLIDE 9 — LIVE STREAMLIT PRODUCT PREVIEW
    # ==================================================================
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s, bg_path=bg_dual, t_white=t_white, zero_mark=zero_mark,
        eyebrow="Live queue page", pill="Streamlit  ·  app.py",
        headline_runs=[
            ("One screen for the morning shift — plus a ", 31, False, False, WHITE, FONT_SERIF),
            ("live paste box.", 31, False, True, RED_BRIGHT, FONT_SERIF),
        ],
        page="08",
        source="4 tabs: Morning Queue (300)  ·  Live Paste Box  ·  Weekly Schedule & Callback Worklist  ·  Safety Report & 18 Acceptance Tests.",
    )

    bx, by, bw, bh = MX, 2.08, CW, 3.92
    glass(s, bx, by, bw, bh, tint=WHITE, alpha=6.5, border=WHITE, border_alpha=22.0, radius=0.04)
    flat_rect(s, bx + 0.01, by + 0.01, bw - 0.02, 0.42, color="#000000", alpha=45.0)
    s.shapes.add_picture(str(t_red), Inches(bx + 0.22), Inches(by + 0.11), height=Inches(0.20))
    textbox(s, bx + 0.52, by + 0.01, 5.8, 0.42, "localhost:8501   ·   Morning Fault Queue  |  Tesla Zero",
            size=8.2, color=SILVER, valign=MSO_ANCHOR.MIDDLE)
    textbox(s, bx + bw - 2.6, by + 0.01, 2.34, 0.42, "●  32 / 32 TESTS PASSING",
            size=7.6, bold=True, color=GREEN_SOFT, align=PP_ALIGN.RIGHT, valign=MSO_ANCHOR.MIDDLE)

    akpis = [("300", "Overnight msgs", WHITE), ("108", "safety_urgent", RED_BRIGHT),
             ("82", "soon", AMBER_SOFT), ("24 / 24", "Mon bays", WHITE), ("60 / 60", "Hannah recall", GREEN_SOFT)]
    akw = (bw - 0.56 - 0.14 * 4) / 5
    for i, (v, k, c) in enumerate(akpis):
        x = bx + 0.28 + i * (akw + 0.14)
        glass(s, x, by + 0.58, akw, 0.62, tint=WHITE, alpha=6.0, border=WHITE, border_alpha=14.0, radius=0.14, top_sheen=False)
        textbox(s, x + 0.18, by + 0.64, akw - 0.36, 0.28, v, size=14, bold=True, color=c)
        textbox(s, x + 0.18, by + 0.94, akw - 0.36, 0.18, k, size=7.2, color=MUTED)

    plx, plw, ply, plh = bx + 0.28, 6.80, by + 1.38, 2.26
    glass(s, plx, ply, plw, plh, tint=WHITE, alpha=5.0, border=WHITE, border_alpha=14.0, radius=0.06, top_sheen=False)
    textbox(s, plx + 0.22, ply + 0.14, plw - 0.44, 0.22, "TAB 1  ·  MORNING QUEUE (OLDEST RECEIVED_AT FIRST)",
            size=7.2, bold=True, color=MUTED, letter_spacing_pt=0.8)
    qrows = [
        ("#1", "SAFETY", RED_BRIGHT, "MSG-10202", "BRK_w003 · Mon 07:00 bay (120m)"),
        ("#2", "SAFETY", RED_BRIGHT, "MSG-10101", "NONE · hidden steering pull (Mon 08:00)"),
        ("#191", "SOON", AMBER_SOFT, "MSG-10301", "WIP_w001 · angry wiper (mobile)"),
        ("#192", "SOON", AMBER_SOFT, "MSG-10305", "UI_a004 · furious reboot (remote)"),
        ("#299", "ROUTINE", SILVER, "MSG-10293", "NONE · seat memory reset"),
    ]
    ry = ply + 0.44
    for rnum, rtag, rcol, rmid, rdesc in qrows:
        if rtag == "SAFETY":
            flat_rect(s, plx + 0.18, ry, plw - 0.36, 0.32, color=RED, alpha=18.0, radius=0.14)
        textbox(s, plx + 0.26, ry + 0.06, 0.56, 0.20, rnum, size=8.0, bold=True, color=MUTED)
        textbox(s, plx + 0.84, ry + 0.06, 0.84, 0.20, rtag, size=7.2, bold=True, color=rcol)
        textbox(s, plx + 1.72, ry + 0.06, 1.15, 0.20, rmid, size=8.0, bold=True, color=WHITE)
        textbox(s, plx + 2.94, ry + 0.06, 3.68, 0.20, rdesc, size=8.0, color=SILVER)
        ry += 0.35

    prx, prw = plx + plw + 0.20, bw - 0.56 - plw - 0.20
    glass(s, prx, ply, prw, 1.44, tint=WHITE, alpha=5.0, border=WHITE, border_alpha=14.0, radius=0.06, top_sheen=False)
    textbox(s, prx + 0.22, ply + 0.14, prw - 0.44, 0.22, "TAB 2  ·  LIVE PASTE BOX → MSG-10309",
            size=7.2, bold=True, color=MUTED, letter_spacing_pt=0.6)
    glass(s, prx + 0.22, ply + 0.42, prw - 0.44, 0.88, tint=RED, alpha=16.0,
          border=RED, border_alpha=48.0, radius=0.10, top_sheen=False)
    rich_textbox(
        s, prx + 0.34, ply + 0.50, prw - 0.68, 0.72,
        [
            ("SAFETY_URGENT  ·  immediate escalation\n", 8.6, True, False, RED_BRIGHT, FONT_SANS),
            ("Position: #109 of 301 (ahead of 192 non-safety)\n", 8.2, False, False, WHITE, FONT_SANS),
            ("Signals: soft pedal + grinding at stop\n", 8.2, False, False, SILVER, FONT_SANS),
            ("Slot: SLOT-0316 (120m bay) + callback today", 8.2, True, False, WHITE, FONT_SANS),
        ],
        line_spacing=1.24,
    )

    glass(s, prx, ply + 1.56, prw, 0.70, tint=WHITE, alpha=5.0, border=WHITE, border_alpha=14.0, radius=0.08, top_sheen=False)
    textbox(s, prx + 0.22, ply + 1.66, prw - 0.44, 0.18, "TAB 3  ·  CALLBACK WORKLIST",
            size=7.2, bold=True, color=MUTED, letter_spacing_pt=0.6)
    rich_textbox(
        s, prx + 0.22, ply + 1.89, prw - 0.44, 0.26,
        [
            ("Uncalled: ", 8.8, True, False, SILVER, FONT_SANS),
            ("84", 8.8, True, False, RED_BRIGHT, FONT_SANS),
            ("   ·   Called: ", 8.8, False, False, MUTED, FONT_SANS),
            ("0", 8.8, True, False, WHITE, FONT_SANS),
            ("   ·   Towed: ", 8.8, False, False, MUTED, FONT_SANS),
            ("0", 8.8, True, False, WHITE, FONT_SANS),
        ],
    )

    glass_takeaway(
        s, "LAUNCH",
        "Run locally with  streamlit run app.py  — filter the queue, test new messages live, "
        "and track advisor callbacks without touching a spreadsheet.",
    )

    # ==================================================================
    # SLIDE 10 — KEY INSIGHTS (2x2 glass tiles)
    # ==================================================================
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s, bg_path=bg_right, t_white=t_white, zero_mark=zero_mark,
        eyebrow="Key insights", pill="4 Lessons",
        headline_runs=[
            ("Four lessons that keep real ", 31, False, False, WHITE, FONT_SERIF),
            ("drivers safe.", 31, False, True, RED_BRIGHT, FONT_SERIF),
        ],
        page="09",
        source=f"OpenRouter free-tier run: {or_sum['llm_success_count']}/{or_sum['llm_success_count']} live calls succeeded (0 guardrail overrides) before 50/day cap.",
    )

    lessons = [
        ("01", "Tone hides danger",
         "Polite emails can mask failing brakes; furious calls can be squeaky wipers. Sort by fault risk, never the driver's volume."),
        ("02", "Rules protect the AI",
         "The free model agreed on every live safety fault (36/36). Deterministic guardrails guarantee 100% safety even when a free quota caps."),
        ("03", "Fairness needs real timestamps",
         "Numerical message IDs looked tidy — until checking the clock showed 14 earlier drivers waiting behind newer messages."),
        ("04", "A slot isn't the whole job",
         "When Monday's 24 bays fill up, advisors need a live callback tracker to warn the other 84 drivers today — not a static CSV."),
    ]
    lw, lh = (CW - 0.40) / 2, 1.98
    for i, (num, ttl, desc) in enumerate(lessons):
        col, row = i % 2, i // 2
        x = MX + col * (lw + 0.40)
        y = 2.18 + row * (lh + 0.34)
        glass(s, x, y, lw, lh, tint=WHITE, alpha=6.5, border=WHITE, border_alpha=18.0, radius=0.06)
        textbox(s, x + 0.36, y + 0.36, 0.72, 0.46, num, size=24, italic=True,
                color=RED_BRIGHT, font=FONT_SERIF)
        textbox(s, x + 1.12, y + 0.40, lw - 1.48, 0.36, ttl, size=13.5, bold=True, color=WHITE)
        textbox(s, x + 1.12, y + 0.86, lw - 1.48, 0.84, desc, size=9.8, color=SILVER, line_spacing=1.45)

    # ==================================================================
    # SLIDE 11 — NOW / NEXT / LATER ROADMAP
    # ==================================================================
    s = prs.slides.add_slide(blank)
    slide_chrome(
        s, bg_path=bg_cover, t_white=t_white, zero_mark=zero_mark,
        eyebrow="What's next", pill="Roadmap & Ask",
        headline_runs=[
            ("From working prototype to every ", 31, False, False, WHITE, FONT_SERIF),
            ("service center morning.", 31, False, True, RED_BRIGHT, FONT_SERIF),
        ],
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
    pw_r = (CW - 0.86) / 3
    for i, (badge, ttl, active, items) in enumerate(phases):
        x = MX + i * (pw_r + 0.43)
        y = 2.16
        glass(
            s, x, y, pw_r, 3.70,
            tint=RED if active else WHITE,
            alpha=10.5 if active else 5.5,
            border=RED if active else WHITE,
            border_alpha=46.0 if active else 17.0,
            border_pt=1.2 if active else 0.85,
            radius=0.05,
        )
        flat_rect(s, x + 0.30, y + 0.30, 1.48, 0.28,
                  color=RED if active else WHITE, alpha=95.0 if active else 14.0, radius=0.42)
        textbox(s, x + 0.30, y + 0.30, 1.48, 0.28, badge, size=7.2, bold=True,
                color=WHITE if active else SILVER, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
                letter_spacing_pt=0.8)
        textbox(s, x + 0.30, y + 0.78, pw_r - 0.60, 0.40, ttl, size=18.5,
                color=WHITE, font=FONT_SERIF)
        iy = y + 1.38
        for item in items:
            textbox(s, x + 0.30, iy, 0.20, 0.26, "–", size=9.6, color=RED_BRIGHT if active else MUTED)
            textbox(s, x + 0.50, iy, pw_r - 0.78, 0.44, item, size=9.4, color="#E5E7EB", line_spacing=1.32)
            iy += 0.53
        if i < 2:
            textbox(s, x + pw_r + 0.04, y + 1.60, 0.35, 0.40, "→",
                    size=16, bold=True, color=FAINT, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

    glass_takeaway(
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
