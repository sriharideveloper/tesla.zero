"""Generate crisp Tesla T emblem, ZERO mark, glassmorphic backdrops, and transparent charts."""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.path import Path as MplPath
from matplotlib.patches import PathPatch
from PIL import Image, ImageDraw, ImageFilter

OUT_DIR = Path(__file__).resolve().parent
FONTS_DIR = OUT_DIR / "fonts"
ASSETS_DIR = OUT_DIR / "assets"

TESLA_RED = "#E82127"
TESLA_WHITE = "#FFFFFF"
TESLA_SILVER = "#D0D1D2"
TESLA_MUTED = "#8E9299"
AMBER = "#F59E0B"
GREEN = "#22C55E"
SLATE_BAR = "#475569"


def register_fonts() -> None:
    for ttf in sorted(FONTS_DIR.glob("*.ttf")):
        fm.fontManager.addfont(str(ttf))
    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["font.sans-serif"] = ["Poppins", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False


def make_tesla_t_logo(filename: str, color_hex: str = TESLA_RED) -> Path:
    """Render an iconic, razor-sharp Tesla-inspired T emblem on transparent canvas."""
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    out = ASSETS_DIR / filename

    fig, ax = plt.subplots(figsize=(3.2, 3.2), dpi=200)
    fig.patch.set_alpha(0.0)
    ax.set_facecolor("none")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.set_aspect("equal")
    ax.axis("off")

    # Top curved arch strip (classic hood-emblem arc)
    arch_verts = [
        (8, 82), (32, 92), (68, 92), (92, 82),   # outer upper curve
        (88, 76),                                 # right tip
        (66, 85), (34, 85), (12, 76),            # inner lower curve
        (8, 82),                                  # close
    ]
    arch_codes = [
        MplPath.MOVETO, MplPath.CURVE4, MplPath.CURVE4, MplPath.CURVE4,
        MplPath.LINETO,
        MplPath.CURVE4, MplPath.CURVE4, MplPath.CURVE4,
        MplPath.CLOSEPOLY,
    ]
    ax.add_patch(PathPatch(MplPath(arch_verts, arch_codes), facecolor=color_hex, edgecolor="none"))

    # Main T crossbar + central V-notch + tapered stem
    stem_verts = [
        (13, 71), (28, 78), (39, 80), (44, 78),   # left wing rising toward center
        (50, 68),                                  # center V-notch bottom
        (56, 78), (61, 80), (72, 78), (87, 71),   # right wing
        (81, 61),                                  # right outer corner cut
        (72, 65), (60, 66), (56.5, 62),           # right underside wing curve
        (50, 12),                                  # stem tip
        (43.5, 62),                                # left stem shoulder
        (40, 66), (28, 65), (19, 61),             # left underside wing curve
        (13, 71),                                  # close
    ]
    stem_codes = [
        MplPath.MOVETO, MplPath.CURVE4, MplPath.CURVE4, MplPath.CURVE4,
        MplPath.LINETO,
        MplPath.LINETO, MplPath.CURVE4, MplPath.CURVE4, MplPath.CURVE4,
        MplPath.LINETO,
        MplPath.CURVE4, MplPath.CURVE4, MplPath.CURVE4,
        MplPath.LINETO,
        MplPath.LINETO,
        MplPath.CURVE4, MplPath.CURVE4, MplPath.CURVE4,
        MplPath.CLOSEPOLY,
    ]
    ax.add_patch(PathPatch(MplPath(stem_verts, stem_codes), facecolor=color_hex, edgecolor="none"))

    plt.subplots_adjust(left=0, right=1, top=1, bottom=0)
    fig.savefig(out, transparent=True, dpi=200)
    plt.close(fig)
    return out


def make_zero_mark(filename: str = "zero_mark.png") -> Path:
    """Render a minimal geometric ZERO Ø emblem (split ring + slash in Tesla Red)."""
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    out = ASSETS_DIR / filename

    size = 400
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    pad = 48
    # Crisp white outer ring
    draw.ellipse((pad, pad, size - pad, size - pad), outline=(255, 255, 255, 245), width=26)
    # Subtle inner gap mask + Tesla Red precision diagonal
    draw.line((size - 62, 62, 62, size - 62), fill=(232, 33, 39, 255), width=24)
    img = img.resize((200, 200), Image.Resampling.LANCZOS)
    img.save(out)
    return out


def _radial_glow(h: int, w: int, cx: float, cy: float, rx: float, ry: float, color: tuple[int, int, int], strength: float) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dx = (xx - cx * w) / (rx * w)
    dy = (yy - cy * h) / (ry * h)
    d2 = dx * dx + dy * dy
    mask = np.exp(-d2 * 1.45) * strength
    layer = np.zeros((h, w, 3), dtype=np.float32)
    layer[..., 0] = color[0] * mask
    layer[..., 1] = color[1] * mask
    layer[..., 2] = color[2] * mask
    return layer


def make_backdrop(variant: str = "cover") -> Path:
    """Create a 1920x1080 dark carbon Tesla glassmorphic backdrop with fine grain."""
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    out = ASSETS_DIR / f"backdrop_{variant}.png"
    w, h = 1920, 1080

    # Deep carbon base gradient (top-left -> bottom-right)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    t = 0.55 * (yy / h) + 0.45 * (xx / w)
    base = np.zeros((h, w, 3), dtype=np.float32)
    base[..., 0] = 7 + 8 * (1 - t)
    base[..., 1] = 8 + 9 * (1 - t)
    base[..., 2] = 11 + 13 * (1 - t)

    if variant == "cover":
        base += _radial_glow(h, w, 0.80, 0.28, 0.38, 0.48, (232, 33, 39), 0.34)
        base += _radial_glow(h, w, 0.16, 0.86, 0.36, 0.40, (148, 163, 184), 0.13)
        base += _radial_glow(h, w, 0.54, 0.58, 0.28, 0.32, (232, 33, 39), 0.08)
    elif variant == "red_right":
        base += _radial_glow(h, w, 0.86, 0.22, 0.34, 0.42, (232, 33, 39), 0.24)
        base += _radial_glow(h, w, 0.12, 0.80, 0.36, 0.42, (100, 116, 139), 0.14)
    elif variant == "red_left":
        base += _radial_glow(h, w, 0.14, 0.26, 0.34, 0.44, (232, 33, 39), 0.22)
        base += _radial_glow(h, w, 0.86, 0.78, 0.36, 0.44, (148, 163, 184), 0.14)
    else:  # dual / calm
        base += _radial_glow(h, w, 0.76, 0.76, 0.36, 0.44, (232, 33, 39), 0.18)
        base += _radial_glow(h, w, 0.20, 0.24, 0.36, 0.42, (148, 163, 184), 0.15)
        base += _radial_glow(h, w, 0.52, 0.20, 0.22, 0.28, (34, 197, 94), 0.07)

    # Subtle film grain to prevent gradient banding
    rng = np.random.default_rng(42 + len(variant))
    noise = rng.normal(0, 1.4, (h, w, 1)).astype(np.float32)
    base = np.clip(base + noise, 0, 255).astype(np.uint8)
    img = Image.fromarray(base, mode="RGB").convert("RGBA")

    # Whisper-subtle geometric horizon arc (evokes Tesla roofline / speedometer arc)
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    if variant == "cover":
        d.arc((980, -360, 2440, 1100), start=125, end=235, fill=(255, 255, 255, 26), width=2)
        d.arc((1060, -280, 2360, 1020), start=130, end=230, fill=(232, 33, 39, 55), width=2)
        # Subtle bottom specular line
        d.line((0, h - 220, w, h - 220), fill=(255, 255, 255, 10), width=1)
    else:
        d.arc((1320, -480, 2520, 720), start=135, end=215, fill=(255, 255, 255, 15), width=2)
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=0.3))
    img = Image.alpha_composite(img, overlay).convert("RGB")
    img.save(out, format="PNG")
    return out


def make_recall_chart_dark(safety_data: dict) -> Path:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    out = ASSETS_DIR / "recall_dark.png"

    tp_base = safety_data["baseline_code_only_tp"]
    fn_base = safety_data["baseline_code_only_fn"]
    tp_full = safety_data["full_rules_tp"]
    total_hc = safety_data["hand_checked_total"]

    fig, ax = plt.subplots(figsize=(7.4, 3.62), dpi=300)
    fig.patch.set_alpha(0.0)
    ax.set_facecolor("none")

    xs = [0.0, 1.0]
    w = 0.48
    ax.bar(xs[0], tp_base, width=w, color="#64748B", alpha=0.88, edgecolor="none", zorder=3)
    ax.bar(
        xs[0], fn_base, bottom=tp_base, width=w,
        color="#3D1215", edgecolor=TESLA_RED,
        linewidth=1.7, linestyle=(0, (4, 3)), zorder=3,
    )
    ax.bar(xs[1], tp_full, width=w, color=GREEN, alpha=0.92, edgecolor="none", zorder=3)

    ax.text(xs[0], tp_base / 2, f"{tp_base}\ncaught", ha="center", va="center",
            fontsize=12.5, fontweight="bold", color=TESLA_WHITE, linespacing=1.18, zorder=5)
    ax.text(xs[0], tp_base + fn_base / 2, f"{fn_base} missed\n(no alert code)", ha="center", va="center",
            fontsize=11, fontweight="bold", color="#FF7A7E", linespacing=1.22, zorder=5)
    ax.text(xs[1], tp_full / 2, f"{tp_full} / {total_hc}\n0 missed", ha="center", va="center",
            fontsize=14.5, fontweight="bold", color="#052E16", linespacing=1.22, zorder=5)

    ax.set_ylim(0, 68)
    ax.set_xlim(-0.52, 1.52)
    ax.set_yticks([0, 20, 40, 60])
    ax.tick_params(axis="y", colors="#8E9299", labelsize=9.5, length=0, pad=8)
    ax.set_xticks(xs)
    ax.set_xticklabels(
        ["Alert codes only\n38% recall", "Codes + hidden text rule\n100% recall"],
        fontsize=11, fontweight="semibold", color=TESLA_WHITE, linespacing=1.35,
    )
    ax.tick_params(axis="x", length=0, pad=11)

    ax.yaxis.grid(True, color=(1, 1, 1, 0.09), linewidth=0.8, zorder=0)
    for spine in ("top", "right", "left"):
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set_color((1, 1, 1, 0.28))
    ax.spines["bottom"].set_linewidth(1.2)

    plt.tight_layout(pad=0.45)
    fig.savefig(out, dpi=300, transparent=True)
    plt.close(fig)
    return out


def make_schedule_chart_dark(sched_data: dict) -> Path:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    out = ASSETS_DIR / "schedule_dark.png"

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
    ax.bar(xs, s_vals, width=w, color=TESLA_RED, alpha=0.95, label="safety_urgent (108)", zorder=3)
    ax.bar(xs, o_vals, bottom=s_vals, width=w, color=AMBER, alpha=0.90, label="soon (82)", zorder=3)
    bo = [s_vals[i] + o_vals[i] for i in xs]
    ax.bar(xs, r_vals, bottom=bo, width=w, color=SLATE_BAR, alpha=0.88, label="routine (110)", zorder=3)
    ax.bar(
        xs, free_vals, width=w, color=(34/255, 197/255, 94/255, 0.20),
        edgecolor=GREEN, linewidth=1.6, linestyle=(0, (4, 3)),
        label="walk-in buffer (20)", zorder=3,
    )

    for i in xs:
        tot = s_vals[i] + o_vals[i] + r_vals[i]
        if tot > 0:
            ax.text(i, tot + 1.8, str(tot), ha="center", va="bottom",
                    fontsize=11, fontweight="bold", color=TESLA_WHITE)
        elif free_vals[i] > 0:
            ax.text(i, free_vals[i] + 1.8, f"{free_vals[i]} open", ha="center", va="bottom",
                    fontsize=10, fontweight="bold", color="#4ADE80")

    ax.text(0, s_vals[0] / 2, "24\nbays", ha="center", va="center",
            fontsize=8.2, fontweight="bold", color=TESLA_WHITE, linespacing=1.08)

    ax.set_ylim(0, 78)
    ax.set_yticks([0, 20, 40, 60])
    ax.tick_params(axis="y", colors="#8E9299", labelsize=9.5, length=0, pad=8)
    ax.set_xticks(xs)
    ax.set_xticklabels(labels, fontsize=10, fontweight="semibold", color=TESLA_SILVER, linespacing=1.2)
    ax.tick_params(axis="x", length=0, pad=9)

    ax.yaxis.grid(True, color=(1, 1, 1, 0.09), linewidth=0.8, zorder=0)
    for spine in ("top", "right", "left"):
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set_color((1, 1, 1, 0.28))
    ax.spines["bottom"].set_linewidth(1.2)

    leg = ax.legend(
        loc="upper right", bbox_to_anchor=(1.0, 1.03),
        ncol=2, frameon=False, fontsize=8.8, handlelength=1.1, handletextpad=0.5, columnspacing=1.2,
    )
    for text in leg.get_texts():
        text.set_color(TESLA_SILVER)

    plt.tight_layout(pad=0.45)
    fig.savefig(out, dpi=300, transparent=True)
    plt.close(fig)
    return out


if __name__ == "__main__":
    import json
    root = OUT_DIR.parent
    register_fonts()
    make_tesla_t_logo("tesla_t_red.png", TESLA_RED)
    make_tesla_t_logo("tesla_t_white.png", TESLA_WHITE)
    make_zero_mark("zero_mark.png")
    for v in ("cover", "red_right", "red_left", "dual"):
        make_backdrop(v)
    safety = json.loads((root / "outputs/safety_comparison_summary.json").read_text(encoding="utf-8"))
    sched = json.loads((root / "outputs/schedule_summary.json").read_text(encoding="utf-8"))
    make_recall_chart_dark(safety)
    make_schedule_chart_dark(sched)
    print("Assets generated in", ASSETS_DIR)
