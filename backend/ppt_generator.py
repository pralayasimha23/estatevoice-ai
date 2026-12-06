"""
Executive Boardroom Presentation (.pptx) Generator for EstateVoice AI.
Produces an agency-grade 7-slide 16:9 PowerPoint deck with:
- High-DPI embedded Matplotlib charts (Funnel, 3M Trend, Channel mROI, Next-Month Budget Donut)
- Custom brand logo (generated or user-specified)
- Last 3 months performance metrics, funnel conversion & channel budgets
- Active ad creatives showcase in social-ad mockup frames
- Next month media plan & 30-day strategic execution roadmap
"""

import base64
import glob
import io
import os
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt

from .mmm_engine import _load_df, query_marketing_kpis, run_meridian_mmm_analysis
from .project_aliases import mask_project_names
from .report_generator import REPORTS_DIR, generate_media_plan

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CREATIVES_DIR = os.path.join(BASE_DIR, "data", "generated_creatives")
ELEVATIONS_DIR = os.path.join(BASE_DIR, "data", "project_elevations")

# Executive Boardroom Palette (Light Canvas + Deep Navy Hero)
NAVY_DEEP = RGBColor(11, 18, 34)       # #0B1222
NAVY_MID = RGBColor(20, 32, 58)        # #14203A
CANVAS_LIGHT = RGBColor(248, 250, 252) # #F8FAFC
WHITE = RGBColor(255, 255, 255)
SLATE_DARK = RGBColor(15, 23, 42)      # #0F172A
SLATE_BODY = RGBColor(51, 65, 85)      # #334155
SLATE_MUTED = RGBColor(100, 116, 139)  # #64748B
BORDER_LIGHT = RGBColor(226, 232, 240) # #E2E8F0
BORDER_DARK = RGBColor(51, 65, 85)

COBALT = RGBColor(37, 99, 235)         # #2563EB
CYAN = RGBColor(14, 165, 233)          # #0EA5E9
TEAL = RGBColor(13, 148, 136)          # #0D9488
EMERALD = RGBColor(16, 185, 129)       # #10B981
AMBER = RGBColor(217, 119, 6)          # #D97706
ROSE = RGBColor(225, 29, 72)           # #E11D48
VIOLET = RGBColor(124, 58, 237)        # #7C3AED

HEX_PALETTE = ["#2563EB", "#0D9488", "#D97706", "#7C3AED", "#E11D48"]


def _fmt_inr(val: float) -> str:
    if val >= 1e7:
        return f"₹{val / 1e7:.2f} Cr"
    if val >= 1e5:
        return f"₹{val / 1e5:.2f} L"
    return f"₹{val:,.0f}"


def _next_month_label() -> str:
    now = datetime.now()
    month = now.month + 1
    year = now.year
    if month > 12:
        month = 1
        year += 1
    return datetime(year, month, 1).strftime("%B %Y")


def _load_pil_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = (
        [
            r"C:\Windows\Fonts\segoeuib.ttf",
            r"C:\Windows\Fonts\arialbd.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            r"C:\Windows\Fonts\segoeui.ttf",
            r"C:\Windows\Fonts\arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for p in candidates:
        if os.path.isfile(p):
            try:
                return ImageFont.truetype(p, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _create_brand_logo_png(brand_name: str = "EstateVoice AI", dark_bg: bool = True) -> bytes:
    """Generates a crisp, high-DPI brand logo PNG."""
    w, h = 540, 140
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Geometric emblem
    draw.rounded_rectangle([8, 16, 116, 124], radius=24, fill=(37, 99, 235, 255))
    draw.rounded_rectangle([14, 22, 110, 118], radius=20, fill=(11, 18, 34, 255))
    draw.rectangle([34, 64, 50, 102], fill=(56, 189, 248, 255))
    draw.rectangle([56, 44, 72, 102], fill=(52, 211, 153, 255))
    draw.rectangle([78, 54, 94, 102], fill=(251, 191, 36, 255))
    draw.polygon([(64, 26), (82, 42), (46, 42)], fill=(255, 255, 255, 255))

    font_title = _load_pil_font(38, bold=True)
    font_sub = _load_pil_font(17, bold=True)
    clean_brand = (brand_name or "EstateVoice AI").strip()[:24]
    title_col = (248, 250, 252, 255) if dark_bg else (15, 23, 42, 255)
    sub_col = (56, 189, 248, 255) if dark_bg else (37, 99, 235, 255)

    draw.text((136, 28), clean_brand, font=font_title, fill=title_col)
    draw.text((138, 82), "PERFORMANCE & MERIDIAN MMM", font=font_sub, fill=sub_col)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _find_active_creatives(project: Optional[str] = None, limit: int = 3) -> List[Dict[str, str]]:
    results: List[Dict[str, str]] = []
    proj_token = (project or "").lower().replace(" ", "")

    candidates: List[str] = []
    if os.path.isdir(CREATIVES_DIR):
        all_files = sorted(
            glob.glob(os.path.join(CREATIVES_DIR, "*.png")) + glob.glob(os.path.join(CREATIVES_DIR, "*.jpg")),
            key=os.path.getmtime,
            reverse=True,
        )
        if proj_token:
            matched = [f for f in all_files if proj_token in os.path.basename(f).lower()]
            candidates.extend(matched)
        for f in all_files:
            if f not in candidates:
                candidates.append(f)

    for path in candidates[:limit]:
        fname = os.path.basename(path)
        raw_proj = fname.split("_")[0].title()
        results.append({
            "filename": fname,
            "path": path,
            "url": f"/api/creatives/{fname}",
            "project": mask_project_names(raw_proj),
            "platform": "Meta / Instagram",
            "status": "Active",
            "format": "1080×1080 Static Ad",
        })

    if not results and os.path.isdir(ELEVATIONS_DIR):
        elev_files = sorted(
            glob.glob(os.path.join(ELEVATIONS_DIR, "*.jpg")) + glob.glob(os.path.join(ELEVATIONS_DIR, "*.png"))
        )
        for path in elev_files[:limit]:
            fname = os.path.basename(path)
            results.append({
                "filename": fname,
                "path": path,
                "url": "",
                "project": mask_project_names(fname.split("_")[0].title()),
                "platform": "Meta / Display",
                "status": "Active",
                "format": "Project Elevation",
            })

    return results


# ============================================================
# High-DPI Executive Charts (Matplotlib 250 DPI)
# ============================================================

def _chart_funnel(k: Dict[str, Any]) -> bytes:
    stages = ["Total Leads", "Valid Leads", "Site Visits", "Bookings"]
    vals = [
        int(k["total_leads"]),
        int(k["valid_leads"]),
        int(k["site_visits"]),
        int(k["bookings"]),
    ]
    colors = ["#2563EB", "#0EA5E9", "#0D9488", "#10B981"]

    fig, ax = plt.subplots(figsize=(6.0, 3.3), dpi=250)
    fig.patch.set_facecolor("#FFFFFF")
    ax.set_facecolor("#FFFFFF")

    y_pos = np.arange(len(stages))[::-1]
    max_v = max(vals[0], 1)
    bars = ax.barh(y_pos, vals, height=0.56, color=colors, edgecolor="none")

    for idx, (bar, v) in enumerate(zip(bars, vals)):
        pct_of_top = (v / max_v) * 100
        label = f"  {v:,}  ({pct_of_top:.1f}%)" if idx > 0 else f"  {v:,}  (100%)"
        ax.text(
            v + max_v * 0.015,
            bar.get_y() + bar.get_height() / 2,
            label,
            va="center",
            ha="left",
            fontsize=9.5,
            fontweight="bold",
            color="#0F172A",
        )

    ax.set_yticks(y_pos)
    ax.set_yticklabels(stages, fontsize=10, fontweight="bold", color="#334155")
    ax.set_xlim(0, max_v * 1.32)
    ax.xaxis.set_visible(False)
    for spine in ("top", "right", "bottom"):
        ax.spines[spine].set_visible(False)
    ax.spines["left"].set_color("#CBD5E1")
    ax.set_title("3-Month Lead-to-Booking Funnel Conversion", loc="left", fontsize=11.5, fontweight="bold", color="#0F172A", pad=10)
    plt.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=250)
    plt.close(fig)
    return buf.getvalue()


def _chart_3m_trend(monthly_data: List[Dict[str, Any]]) -> bytes:
    labels = [m["month"] for m in monthly_data]
    spends_l = [m["spend"] / 1e5 for m in monthly_data]
    cpls = [m["cpl"] for m in monthly_data]

    fig, ax1 = plt.subplots(figsize=(6.4, 3.5), dpi=250)
    fig.patch.set_facecolor("#FFFFFF")
    ax1.set_facecolor("#FFFFFF")

    x = np.arange(len(labels))
    bars = ax1.bar(x, spends_l, width=0.44, color="#2563EB", alpha=0.9, label="Ad Spend (₹ Lakhs)")
    ax1.set_ylabel("Ad Spend (₹ Lakhs)", fontsize=9.5, fontweight="bold", color="#2563EB")
    ax1.tick_params(axis="y", labelcolor="#2563EB", labelsize=9)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=10, fontweight="bold", color="#0F172A")
    ax1.set_ylim(0, max(spends_l or [1]) * 1.28)
    ax1.grid(axis="y", linestyle="--", alpha=0.35, color="#CBD5E1")
    ax1.set_axisbelow(True)

    for bar, v in zip(bars, spends_l):
        ax1.text(bar.get_x() + bar.get_width() / 2, v + max(spends_l or [1]) * 0.03, f"₹{v:.1f}L", ha="center", va="bottom", fontsize=9, fontweight="bold", color="#1E3A8A")

    ax2 = ax1.twinx()
    ax2.plot(x, cpls, color="#D97706", marker="o", linewidth=2.6, markersize=7, label="Blended CPL (₹)")
    ax2.set_ylabel("Blended CPL (₹)", fontsize=9.5, fontweight="bold", color="#D97706")
    ax2.tick_params(axis="y", labelcolor="#D97706", labelsize=9)
    ax2.set_ylim(0, max(cpls or [1]) * 1.35)

    for xi, cpl in zip(x, cpls):
        ax2.text(xi, cpl + max(cpls or [1]) * 0.05, f"₹{cpl:,.0f}", ha="center", va="bottom", fontsize=9, fontweight="bold", color="#B45309")

    for spine in ("top",):
        ax1.spines[spine].set_visible(False)
        ax2.spines[spine].set_visible(False)

    ax1.set_title("Monthly Ad Spend (₹L) vs. Blended CPL (₹)", loc="left", fontsize=11.5, fontweight="bold", color="#0F172A", pad=12)
    plt.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=250)
    plt.close(fig)
    return buf.getvalue()


def _chart_channel_mroi(channels: List[Dict[str, Any]]) -> bytes:
    sorted_ch = sorted(channels, key=lambda c: c["marginal_roi"])
    names = [c.get("label") or c["channel"] for c in sorted_ch]
    mrois = [float(c["marginal_roi"]) for c in sorted_ch]
    actions = [c.get("action", "") for c in sorted_ch]
    colors = ["#10B981" if "Scale" in a else "#94A3B8" for a in actions]

    fig, ax = plt.subplots(figsize=(6.0, 3.5), dpi=250)
    fig.patch.set_facecolor("#FFFFFF")
    ax.set_facecolor("#FFFFFF")

    y = np.arange(len(names))
    bars = ax.barh(y, mrois, height=0.52, color=colors)
    max_r = max(mrois or [1.0], default=1.0)

    for bar, val, ch in zip(bars, mrois, sorted_ch):
        sat = round(float(ch["saturation_pct"]), 0)
        ax.text(val + max_r * 0.025, bar.get_y() + bar.get_height() / 2, f"{val:.2f}x  (Sat: {sat:.0f}%)", va="center", ha="left", fontsize=9, fontweight="bold", color="#0F172A")

    ax.set_yticks(y)
    ax.set_yticklabels(names, fontsize=9.5, fontweight="bold", color="#334155")
    ax.set_xlim(0, max_r * 1.38)
    ax.xaxis.set_visible(False)
    for spine in ("top", "right", "bottom"):
        ax.spines[spine].set_visible(False)
    ax.spines["left"].set_color("#CBD5E1")
    ax.set_title("Channel Marginal ROI (mROI) & Saturation", loc="left", fontsize=11.5, fontweight="bold", color="#0F172A", pad=10)
    plt.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=250)
    plt.close(fig)
    return buf.getvalue()


def _chart_media_plan_donut(mp_chart: Dict[str, Any], total_budget: float, next_month: str) -> bytes:
    labels = mp_chart.get("labels", [])
    raw_vals = mp_chart.get("datasets", [{}])[0].get("data", [])
    filtered = [(l, v) for l, v in zip(labels, raw_vals) if v and v > 0]
    if not filtered:
        filtered = [("Paid Media", max(total_budget, 1.0))]
    f_labels = [x[0] for x in filtered]
    f_vals = [float(x[1]) for x in filtered]

    fig, ax = plt.subplots(figsize=(4.8, 3.6), dpi=250)
    fig.patch.set_facecolor("#FFFFFF")
    ax.set_facecolor("#FFFFFF")

    wedges, texts, autotexts = ax.pie(
        f_vals,
        labels=None,
        autopct="%1.0f%%",
        pctdistance=0.77,
        startangle=140,
        colors=HEX_PALETTE[: len(f_vals)],
        wedgeprops={"width": 0.42, "edgecolor": "#FFFFFF", "linewidth": 2},
    )
    for at in autotexts:
        at.set_color("#FFFFFF")
        at.set_fontsize(8.5)
        at.set_fontweight("bold")

    ax.text(0, 0.08, _fmt_inr(total_budget), ha="center", va="center", fontsize=13, fontweight="bold", color="#0F172A")
    ax.text(0, -0.16, f"{next_month}", ha="center", va="center", fontsize=8.5, color="#64748B")
    ax.legend(wedges, f_labels, loc="lower center", bbox_to_anchor=(0.5, -0.14), ncol=2, frameon=False, fontsize=8.5)
    ax.set_title("Next Month Budget Mix", loc="center", fontsize=11.5, fontweight="bold", color="#0F172A", pad=6)
    plt.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=250)
    plt.close(fig)
    return buf.getvalue()


# ============================================================
# PPTX Primitives
# ============================================================

def _set_bg(slide, color: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def _add_rect(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    fill_color: RGBColor = WHITE,
    border_color: Optional[RGBColor] = BORDER_LIGHT,
    rounded: bool = True,
):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(shape_type, Inches(left), Inches(top), Inches(width), Inches(height))
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    if border_color:
        shape.line.color.rgb = border_color
        shape.line.width = Pt(1)
    else:
        shape.line.fill.background()
    if rounded and len(shape.adjustments) > 0:
        shape.adjustments[0] = 0.05
    return shape


def _add_text(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    text: str,
    font_size: int = 13,
    bold: bool = False,
    color: RGBColor = SLATE_DARK,
    align: PP_ALIGN = PP_ALIGN.LEFT,
):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.TOP
    p = tf.paragraphs[0]
    p.text = text
    p.alignment = align
    p.font.name = "Calibri"
    p.font.size = Pt(font_size)
    p.font.bold = bold
    p.font.color.rgb = color
    return tb


def _add_light_header(slide, section: str, title: str, subtitle: str, logo_light_bytes: bytes, slide_num: int, total_slides: int) -> None:
    _set_bg(slide, CANVAS_LIGHT)
    # Top navy & cobalt accent bar
    top_bar = _add_rect(slide, 0, 0, 13.333, 0.08, COBALT, None, rounded=False)
    _add_text(slide, 0.55, 0.24, 5.0, 0.28, section.upper(), font_size=10, bold=True, color=COBALT)
    _add_text(slide, 0.55, 0.48, 9.4, 0.48, title, font_size=23, bold=True, color=SLATE_DARK)
    _add_text(slide, 0.55, 0.96, 9.6, 0.32, subtitle, font_size=11.5, color=SLATE_MUTED)

    # Top-right logo
    slide.shapes.add_picture(io.BytesIO(logo_light_bytes), Inches(10.45), Inches(0.22), width=Inches(2.35))

    # Divider hairline
    _add_rect(slide, 0.55, 1.36, 12.23, 0.015, BORDER_LIGHT, None, rounded=False)

    # Footer
    _add_rect(slide, 0.55, 7.05, 12.23, 0.012, BORDER_LIGHT, None, rounded=False)
    _add_text(
        slide,
        0.55,
        7.12,
        8.5,
        0.28,
        f"EstateVoice AI  •  Executive Digital Marketing Review  •  {datetime.now().strftime('%B %Y')}",
        font_size=9,
        color=SLATE_MUTED,
    )
    _add_text(slide, 11.7, 7.12, 1.08, 0.28, f"{slide_num} / {total_slides}", font_size=9, bold=True, color=SLATE_MUTED, align=PP_ALIGN.RIGHT)


def _style_light_table(table, headers: List[str], rows: List[List[str]], bold_last_row: bool = False) -> None:
    for c_idx, h in enumerate(headers):
        cell = table.cell(0, c_idx)
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY_DEEP
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = cell.text_frame.paragraphs[0]
        p.text = str(h)
        p.font.name = "Calibri"
        p.font.size = Pt(10.5)
        p.font.bold = True
        p.font.color.rgb = WHITE
        p.alignment = PP_ALIGN.LEFT if c_idx == 0 else PP_ALIGN.RIGHT

    for r_idx, row in enumerate(rows, start=1):
        is_last = bold_last_row and (r_idx == len(rows))
        bg = RGBColor(239, 246, 255) if is_last else (WHITE if r_idx % 2 == 1 else RGBColor(241, 245, 249))
        for c_idx, val in enumerate(row):
            cell = table.cell(r_idx, c_idx)
            cell.fill.solid()
            cell.fill.fore_color.rgb = bg
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            p.text = str(val)
            p.font.name = "Calibri"
            p.font.size = Pt(10)
            p.font.bold = (c_idx == 0 or is_last)
            p.font.color.rgb = SLATE_DARK if (c_idx == 0 or is_last) else SLATE_BODY
            p.alignment = PP_ALIGN.LEFT if c_idx == 0 else PP_ALIGN.RIGHT


# ============================================================
# Main Presentation Generator
# ============================================================

def generate_presentation(
    title: str = "Digital Marketing Performance & Next Month Media Plan",
    project: Optional[str] = None,
    brand_name: str = "EstateVoice AI",
    weeks: int = 12,
    next_month_budget: Optional[float] = None,
    next_month: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Generates a boardroom-grade 7-slide 16:9 PowerPoint (.pptx) presentation with
    embedded high-DPI Matplotlib charts, brand logo, last 3 months actuals,
    active creatives, and next month media plan.
    """
    os.makedirs(REPORTS_DIR, exist_ok=True)
    target_next_month = next_month or _next_month_label()
    clean_brand = mask_project_names(brand_name or "EstateVoice AI")

    # 1. Gather Last 3 Months (12 Weeks) KPIs & Monthly Breakdown
    kpi_3m = query_marketing_kpis(project=project, weeks=weeks)
    if "error" in kpi_3m:
        return kpi_3m

    mmm_data = run_meridian_mmm_analysis(project=project, weeks=104)
    raw_3m = _load_df(project=project, weeks=weeks).copy()
    raw_3m["month_key"] = raw_3m["time"].str.slice(0, 7)

    monthly_data: List[Dict[str, Any]] = []
    monthly_rows: List[List[str]] = []
    for m_key, grp in raw_3m.groupby("month_key"):
        sp = float(grp["total_spend"].sum())
        ld = int(grp["leads"].sum())
        sv = int(grp["site_visits"].sum())
        bk = int(grp["bookings"].sum())
        cpl = sp / max(ld, 1)
        cac = sp / max(bk, 1)
        monthly_data.append({"month": m_key, "spend": sp, "leads": ld, "cpl": cpl, "visits": sv, "bookings": bk, "cac": cac})
        monthly_rows.append([m_key, _fmt_inr(sp), f"{ld:,}", _fmt_inr(cpl), f"{sv:,}", f"{bk:,}", _fmt_inr(cac)])

    monthly_data = monthly_data[-3:]
    monthly_rows = monthly_rows[-3:]

    k = kpi_3m["kpis"]
    monthly_rows_with_total = monthly_rows + [[
        "3M Total",
        _fmt_inr(k["total_spend_inr"]),
        f"{k['total_leads']:,}",
        _fmt_inr(k["cpl_inr"]),
        f"{k['site_visits']:,}",
        f"{k['bookings']:,}",
        _fmt_inr(k["cac_inr"]),
    ]]

    # 2. Gather Next Month Media Plan
    media_plan = generate_media_plan(
        target_month=target_next_month,
        project=project,
        total_budget_inr=next_month_budget,
    )

    # 3. Gather Active Creatives & Logos
    active_creatives = _find_active_creatives(project=project, limit=3)
    logo_dark_bytes = _create_brand_logo_png(clean_brand, dark_bg=True)
    logo_light_bytes = _create_brand_logo_png(clean_brand, dark_bg=False)
    logo_data_url = "data:image/png;base64," + base64.b64encode(logo_dark_bytes).decode("ascii")
    logo_light_data_url = "data:image/png;base64," + base64.b64encode(logo_light_bytes).decode("ascii")

    # 4. Render High-DPI Charts
    funnel_png = _chart_funnel(k)
    trend_png = _chart_3m_trend(monthly_data)
    mroi_png = _chart_channel_mroi(mmm_data["channels"])
    donut_png = _chart_media_plan_donut(media_plan["chart"], media_plan["monthly_budget_inr"], target_next_month)

    funnel_data_url = "data:image/png;base64," + base64.b64encode(funnel_png).decode("ascii")
    trend_data_url = "data:image/png;base64," + base64.b64encode(trend_png).decode("ascii")
    mroi_data_url = "data:image/png;base64," + base64.b64encode(mroi_png).decode("ascii")
    donut_data_url = "data:image/png;base64," + base64.b64encode(donut_png).decode("ascii")

    scope_label = mask_project_names(kpi_3m["scope"])
    deck_title = mask_project_names(title or f"Digital Marketing Performance Report — {scope_label}")
    total_slides = 7

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # ==========================================================
    # SLIDE 1: Dramatic Executive Cover (Deep Navy + Snapshot)
    # ==========================================================
    s1 = prs.slides.add_slide(blank)
    _set_bg(s1, NAVY_DEEP)
    _add_rect(s1, 0, 0, 0.2, 7.5, COBALT, None, rounded=False)
    _add_rect(s1, 0.2, 0, 0.06, 7.5, CYAN, None, rounded=False)

    s1.shapes.add_picture(io.BytesIO(logo_dark_bytes), Inches(0.85), Inches(0.75), width=Inches(3.6))
    _add_text(s1, 0.85, 2.15, 7.2, 0.35, "EXECUTIVE MARKETING PERFORMANCE & MEDIA PLAN", font_size=11.5, bold=True, color=CYAN)
    _add_text(s1, 0.85, 2.58, 7.3, 1.8, deck_title, font_size=36, bold=True, color=WHITE)
    _add_text(
        s1,
        0.85,
        4.55,
        7.2,
        0.7,
        f"Portfolio Scope: {scope_label}\nCoverage: Last 3 Months Actuals  •  Active Creatives  •  {target_next_month} Plan",
        font_size=14,
        color=RGBColor(148, 163, 184),
    )
    _add_text(s1, 0.85, 6.65, 7.0, 0.35, f"Prepared by {clean_brand}  •  {datetime.now().strftime('%d %B %Y')}", font_size=11, color=RGBColor(100, 116, 139))

    # Right-side Portfolio Snapshot Panel
    _add_rect(s1, 8.45, 0.85, 4.25, 5.8, NAVY_MID, BORDER_DARK)
    _add_text(s1, 8.75, 1.12, 3.6, 0.35, "EXECUTIVE SNAPSHOT", font_size=11, bold=True, color=CYAN)
    snap_items = [
        ("3-Month Ad Spend", _fmt_inr(k["total_spend_inr"]), CYAN),
        ("Total Leads & CPL", f"{k['total_leads']:,}  ({_fmt_inr(k['cpl_inr'])})", WHITE),
        ("Site Visits & Bookings", f"{k['site_visits']:,} visits  •  {k['bookings']:,} sales", RGBColor(52, 211, 153)),
        ("Meridian Model Fit (R²)", f"{mmm_data['diagnostics']['r2']}  •  -{mmm_data['optimization']['projected_cac_reduction_pct']}% CAC opp.", RGBColor(251, 191, 36)),
        (f"{target_next_month} Budget", _fmt_inr(media_plan["monthly_budget_inr"]), RGBColor(56, 189, 248)),
    ]
    for idx, (lbl, val, col) in enumerate(snap_items):
        y = 1.65 + idx * 0.96
        _add_rect(s1, 8.75, y, 3.65, 0.8, NAVY_DEEP, BORDER_DARK)
        _add_text(s1, 8.95, y + 0.1, 3.25, 0.25, lbl.upper(), font_size=9, bold=True, color=RGBColor(148, 163, 184))
        _add_text(s1, 8.95, y + 0.36, 3.25, 0.35, val, font_size=15.5, bold=True, color=col)

    # ==========================================================
    # SLIDE 2: Executive Summary & Funnel Conversion
    # ==========================================================
    s2 = prs.slides.add_slide(blank)
    _add_light_header(
        s2,
        "01 • Executive Summary",
        "Last 3 Months Performance & Funnel Health",
        f"{scope_label} • 12-Week Funnel Conversion & Meridian MMM Attribution",
        logo_light_bytes,
        2,
        total_slides,
    )

    kpi_cards = [
        ("3M Total Ad Spend", _fmt_inr(k["total_spend_inr"]), "Across 5 Paid Channels", COBALT),
        ("Total Leads & CPL", f"{k['total_leads']:,}", f"Blended CPL: {_fmt_inr(k['cpl_inr'])}", TEAL),
        ("Site Visits", f"{k['site_visits']:,}", f"CPSV: {_fmt_inr(k['cpsv_inr'])}", VIOLET),
        ("Bookings & CAC", f"{k['bookings']:,}", f"Blended CAC: {_fmt_inr(k['cac_inr'])}", AMBER),
    ]
    for idx, (lbl, val, sub, col) in enumerate(kpi_cards):
        x = 0.55 + idx * 3.11
        _add_rect(s2, x, 1.55, 2.91, 1.48, WHITE, BORDER_LIGHT)
        _add_rect(s2, x, 1.55, 2.91, 0.07, col, None, rounded=False)
        _add_text(s2, x + 0.18, 1.72, 2.55, 0.25, lbl.upper(), font_size=9.5, bold=True, color=SLATE_MUTED)
        _add_text(s2, x + 0.18, 2.02, 2.55, 0.48, val, font_size=24, bold=True, color=SLATE_DARK)
        _add_text(s2, x + 0.18, 2.58, 2.55, 0.3, sub, font_size=10.5, bold=True, color=col)

    # Left: Funnel Chart Card
    _add_rect(s2, 0.55, 3.25, 6.25, 3.6, WHITE, BORDER_LIGHT)
    s2.shapes.add_picture(io.BytesIO(funnel_png), Inches(0.68), Inches(3.35), width=Inches(5.98))

    # Right: Meridian Executive Insights Card
    _add_rect(s2, 7.0, 3.25, 5.78, 3.6, WHITE, BORDER_LIGHT)
    _add_rect(s2, 7.0, 3.25, 5.78, 0.07, NAVY_DEEP, None, rounded=False)
    _add_text(s2, 7.22, 3.45, 5.3, 0.32, "MERIDIAN MMM EXECUTIVE TAKEAWAYS", font_size=11, bold=True, color=COBALT)
    bullets_s2 = [
        f"Incremental Media Lift: {mmm_data['attribution']['incremental_share_pct']}% of total revenue is directly driven by paid media (R² = {mmm_data['diagnostics']['r2']}, MAPE = {mmm_data['diagnostics']['mape_pct']}%).",
        f"CAC Reduction Opportunity: Reallocating saturated spend to high-mROI channels reduces blended CAC by ~{mmm_data['optimization']['projected_cac_reduction_pct']}%.",
        f"Funnel Quality: {k['valid_leads']:,} valid leads ({round(k['valid_leads']/max(k['total_leads'],1)*100, 1)}% validity) converted into {k['site_visits']:,} site visits and {k['bookings']:,} bookings.",
    ]
    for b_idx, line in enumerate(bullets_s2):
        by = 3.92 + b_idx * 0.92
        _add_rect(s2, 7.22, by, 5.34, 0.78, RGBColor(248, 250, 252), BORDER_LIGHT)
        _add_text(s2, 7.36, by + 0.1, 5.05, 0.6, line, font_size=10.5, color=SLATE_BODY)

    # ==========================================================
    # SLIDE 3: Last 3 Months Performance Trend & Ledger
    # ==========================================================
    s3 = prs.slides.add_slide(blank)
    _add_light_header(
        s3,
        "02 • 3-Month Performance Trend",
        "Last 3 Months Spend, Leads & CPL Progression",
        "Month-over-month efficiency tracking across spend, lead volume, site visits, and CAC",
        logo_light_bytes,
        3,
        total_slides,
    )

    _add_rect(s3, 0.55, 1.55, 6.55, 5.3, WHITE, BORDER_LIGHT)
    s3.shapes.add_picture(io.BytesIO(trend_png), Inches(0.68), Inches(1.72), width=Inches(6.28))
    _add_text(
        s3,
        0.78,
        5.55,
        6.1,
        1.1,
        f"Trend Insight: Over the trailing 3 months, {scope_label} deployed {_fmt_inr(k['total_spend_inr'])} "
        f"to generate {k['total_leads']:,} leads at an average CPL of {_fmt_inr(k['cpl_inr'])}.",
        font_size=11,
        color=SLATE_BODY,
    )

    _add_rect(s3, 7.28, 1.55, 5.5, 5.3, WHITE, BORDER_LIGHT)
    _add_text(s3, 7.48, 1.72, 5.1, 0.35, "MONTHLY PERFORMANCE LEDGER", font_size=11, bold=True, color=COBALT)
    m_headers = ["Month", "Spend", "Leads", "CPL", "Visits", "Sales", "CAC"]
    tbl_m = s3.shapes.add_table(len(monthly_rows_with_total) + 1, len(m_headers), Inches(7.45), Inches(2.15), Inches(5.16), Inches(3.2)).table
    _style_light_table(tbl_m, m_headers, monthly_rows_with_total, bold_last_row=True)

    # ==========================================================
    # SLIDE 4: Channel Efficiency & Meridian MMM Attribution
    # ==========================================================
    s4 = prs.slides.add_slide(blank)
    _add_light_header(
        s4,
        "03 • Channel Budgets & MMM",
        "Channel Spend Efficiency & Marginal ROI (mROI)",
        "Meridian MMM saturation curve & marginal return analysis across paid channels",
        logo_light_bytes,
        4,
        total_slides,
    )

    _add_rect(s4, 0.55, 1.55, 6.25, 5.3, WHITE, BORDER_LIGHT)
    s4.shapes.add_picture(io.BytesIO(mroi_png), Inches(0.68), Inches(1.75), width=Inches(5.98))
    _add_text(
        s4,
        0.78,
        5.65,
        5.8,
        1.0,
        "Green bars indicate high-mROI channels recommended for scaling; grey bars indicate saturated channels slated for budget reallocation.",
        font_size=10.5,
        color=SLATE_MUTED,
    )

    _add_rect(s4, 7.0, 1.55, 5.78, 5.3, WHITE, BORDER_LIGHT)
    _add_text(s4, 7.2, 1.72, 5.4, 0.35, "CHANNEL BUDGET & EFFICIENCY MATRIX", font_size=11, bold=True, color=COBALT)
    ch_headers = ["Channel", "Spend", "Share", "mROI", "Action"]
    ch_rows = [
        [
            c.get("label") or c["channel"],
            _fmt_inr(c["spend"]),
            f"{c['spend_share_pct']}%",
            f"{c['marginal_roi']}x",
            c["action"],
        ]
        for c in mmm_data["channels"]
    ]
    tbl_c = s4.shapes.add_table(len(ch_rows) + 1, len(ch_headers), Inches(7.18), Inches(2.15), Inches(5.42), Inches(3.7)).table
    _style_light_table(tbl_c, ch_headers, ch_rows)

    # ==========================================================
    # SLIDE 5: Active Creatives Showcase (Social Ad Framing)
    # ==========================================================
    s5 = prs.slides.add_slide(blank)
    _add_light_header(
        s5,
        "04 • Active Creatives",
        "Active Ad Creatives & Campaign Inventory",
        "Live creative assets currently running across Meta, Instagram & Display networks",
        logo_light_bytes,
        5,
        total_slides,
    )
    if active_creatives:
        for idx, cr in enumerate(active_creatives[:3]):
            x = 0.55 + idx * 4.16
            _add_rect(s5, x, 1.55, 3.92, 5.3, WHITE, BORDER_LIGHT)
            # Social Ad Mockup Header
            _add_text(s5, x + 0.18, 1.68, 2.5, 0.28, f"{cr['project']}  •  Sponsored", font_size=10.5, bold=True, color=SLATE_DARK)
            pill = _add_rect(s5, x + 2.95, 1.66, 0.8, 0.28, RGBColor(209, 250, 229), None)
            _add_text(s5, x + 2.95, 1.69, 0.8, 0.24, "ACTIVE", font_size=8.5, bold=True, color=TEAL, align=PP_ALIGN.CENTER)

            try:
                s5.shapes.add_picture(cr["path"], Inches(x + 0.21), Inches(2.05), width=Inches(3.5), height=Inches(3.5))
            except Exception:
                _add_rect(s5, x + 0.21, 2.05, 3.5, 3.5, CANVAS_LIGHT, BORDER_LIGHT)

            _add_text(s5, x + 0.21, 5.68, 3.5, 0.3, f"{cr['platform']}  •  {cr['format']}", font_size=10.5, bold=True, color=COBALT)
            _add_text(s5, x + 0.21, 6.02, 3.5, 0.6, f"Asset: {cr['filename']}\nStatus: Live & Delivering Impressions", font_size=9.5, color=SLATE_MUTED)
    else:
        _add_rect(s5, 0.55, 1.75, 12.23, 4.8, WHITE, BORDER_LIGHT)
        _add_text(s5, 1.0, 3.7, 11.3, 0.7, "Active Creatives synced from Meta & Google Ads accounts.", font_size=15, color=SLATE_MUTED, align=PP_ALIGN.CENTER)

    # ==========================================================
    # SLIDE 6: Next Month Media Plan (Donut Chart + Table)
    # ==========================================================
    s6 = prs.slides.add_slide(blank)
    _add_light_header(
        s6,
        "05 • Next Month Media Plan",
        f"{target_next_month} Recommended Media Plan",
        f"Optimized for {scope_label}  •  Budget {_fmt_inr(media_plan['monthly_budget_inr'])}  •  Est. {media_plan['projected_leads']:,} Leads",
        logo_light_bytes,
        6,
        total_slides,
    )

    _add_rect(s6, 0.55, 1.55, 4.65, 5.3, WHITE, BORDER_LIGHT)
    s6.shapes.add_picture(io.BytesIO(donut_png), Inches(0.65), Inches(1.68), width=Inches(4.45))

    _add_rect(s6, 0.75, 5.45, 4.25, 1.2, RGBColor(239, 246, 255), COBALT)
    _add_text(
        s6,
        0.92,
        5.58,
        3.9,
        0.95,
        f"Projected {target_next_month} Outcomes:\n• {media_plan['projected_leads']:,} Leads @ {_fmt_inr(media_plan['blended_cpl_inr'])} CPL\n• {media_plan['projected_visits']:,} Site Visits  •  CAC {_fmt_inr(media_plan['blended_cac_inr'])}",
        font_size=10.5,
        bold=True,
        color=SLATE_DARK,
    )

    _add_rect(s6, 5.38, 1.55, 7.4, 5.3, WHITE, BORDER_LIGHT)
    _add_text(s6, 5.58, 1.72, 7.0, 0.35, "CHANNEL-WISE ALLOCATION & TARGETS", font_size=11, bold=True, color=COBALT)
    mp_headers = media_plan["table_columns"]
    mp_rows = media_plan["table_rows"]
    tbl_mp = s6.shapes.add_table(len(mp_rows) + 1, len(mp_headers), Inches(5.55), Inches(2.15), Inches(7.05), Inches(4.2)).table
    _style_light_table(tbl_mp, mp_headers, mp_rows)

    # ==========================================================
    # SLIDE 7: 30-Day Strategic Roadmap (Deep Navy Closing Slide)
    # ==========================================================
    s7 = prs.slides.add_slide(blank)
    _set_bg(s7, NAVY_DEEP)
    _add_rect(s7, 0, 0, 13.333, 0.08, CYAN, None, rounded=False)
    _add_text(s7, 0.55, 0.3, 5.0, 0.3, "06 • STRATEGIC EXECUTION ROADMAP", font_size=10.5, bold=True, color=CYAN)
    _add_text(s7, 0.55, 0.6, 9.0, 0.5, f"{target_next_month} 30-Day Action Plan", font_size=24, bold=True, color=WHITE)
    s7.shapes.add_picture(io.BytesIO(logo_dark_bytes), Inches(10.45), Inches(0.25), width=Inches(2.35))

    pillars = [
        (
            "WEEK 1–2 • BUDGET REALLOCATION",
            "Shift Saturated Spend to High-mROI Channels",
            f"Rebalance spend from saturated ad sets toward top marginal-ROI channels to unlock ~{mmm_data['optimization']['projected_cac_reduction_pct']}% CAC reduction.",
            CYAN,
        ),
        (
            "WEEK 2–3 • CREATIVE REFRESH",
            "Scale Top Hooks & Retire Fatigued Ads",
            f"Keep {len(active_creatives)} top-performing static & video creatives active while launching fresh A/B/C variants modeled on competitor winners.",
            RGBColor(52, 211, 153),
        ),
        (
            "WEEK 3–4 • FUNNEL ACCELERATION",
            "Boost Lead-to-Site-Visit Conversion",
            f"Trigger automated WABlast WhatsApp follow-ups on hot leads to convert {media_plan['projected_leads']:,} projected leads into {media_plan['projected_visits']:,}+ site visits.",
            RGBColor(251, 191, 36),
        ),
    ]
    for idx, (tag, p_title, p_desc, col) in enumerate(pillars):
        x = 0.55 + idx * 4.16
        _add_rect(s7, x, 1.55, 3.92, 4.75, NAVY_MID, BORDER_DARK)
        _add_rect(s7, x, 1.55, 3.92, 0.09, col, None, rounded=False)
        _add_text(s7, x + 0.24, 1.88, 3.44, 0.3, tag, font_size=10, bold=True, color=col)
        _add_text(s7, x + 0.24, 2.3, 3.44, 0.85, p_title, font_size=17, bold=True, color=WHITE)
        _add_text(s7, x + 0.24, 3.35, 3.44, 2.4, p_desc, font_size=12, color=RGBColor(203, 213, 225))

    _add_text(
        s7,
        0.55,
        6.78,
        12.23,
        0.35,
        f"Thank You  •  Generated autonomously by {clean_brand}  •  7 / 7",
        font_size=10.5,
        color=RGBColor(148, 163, 184),
        align=PP_ALIGN.CENTER,
    )

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_scope = (project or "all_projects").lower().replace(" ", "_")
    filename = f"estatevoice_presentation_{safe_scope}_{timestamp}.pptx"
    out_path = os.path.join(REPORTS_DIR, filename)
    prs.save(out_path)

    # Structured 7-slide preview matching the exact PPTX slide layouts & embedded charts
    slides_preview = [
        {
            "index": 1,
            "theme": "dark",
            "tag": "Executive Cover",
            "title": deck_title,
            "subtitle": f"Portfolio Scope: {scope_label} • Last 3 Months + {target_next_month} Plan",
            "layout": "cover",
            "accent": "#0EA5E9",
            "snapshot": [
                {"label": "3-Month Ad Spend", "value": _fmt_inr(k["total_spend_inr"]), "color": "#38bdf8"},
                {"label": "Total Leads & CPL", "value": f"{k['total_leads']:,} ({_fmt_inr(k['cpl_inr'])})", "color": "#f8fafc"},
                {"label": "Site Visits & Bookings", "value": f"{k['site_visits']:,} visits • {k['bookings']:,} sales", "color": "#34d399"},
                {"label": "Meridian Model Fit", "value": f"R² {mmm_data['diagnostics']['r2']} • -{mmm_data['optimization']['projected_cac_reduction_pct']}% CAC", "color": "#fbbf24"},
                {"label": f"{target_next_month} Budget", "value": _fmt_inr(media_plan["monthly_budget_inr"]), "color": "#38bdf8"},
            ],
        },
        {
            "index": 2,
            "theme": "light",
            "tag": "01 • Executive Summary",
            "title": "Last 3 Months Performance & Funnel Health",
            "subtitle": f"{scope_label} • 12-Week Funnel Conversion & Meridian MMM Attribution",
            "layout": "funnel_summary",
            "accent": "#2563EB",
            "chart_data_url": funnel_data_url,
            "kpis": [
                {"label": "3M Ad Spend", "value": _fmt_inr(k["total_spend_inr"]), "sub": "5 Paid Channels", "color": "#2563EB"},
                {"label": "Leads & CPL", "value": f"{k['total_leads']:,}", "sub": f"CPL {_fmt_inr(k['cpl_inr'])}", "color": "#0D9488"},
                {"label": "Site Visits", "value": f"{k['site_visits']:,}", "sub": f"CPSV {_fmt_inr(k['cpsv_inr'])}", "color": "#7C3AED"},
                {"label": "Bookings & CAC", "value": f"{k['bookings']:,}", "sub": f"CAC {_fmt_inr(k['cac_inr'])}", "color": "#D97706"},
            ],
            "bullets": bullets_s2,
        },
        {
            "index": 3,
            "theme": "light",
            "tag": "02 • 3-Month Performance Trend",
            "title": "Last 3 Months Spend, Leads & CPL Progression",
            "subtitle": "Month-over-month efficiency tracking across spend, leads, visits & CAC",
            "layout": "chart_table",
            "accent": "#2563EB",
            "chart_data_url": trend_data_url,
            "table_title": "MONTHLY PERFORMANCE LEDGER",
            "table_columns": m_headers,
            "table_rows": monthly_rows_with_total,
        },
        {
            "index": 4,
            "theme": "light",
            "tag": "03 • Channel Budgets & MMM",
            "title": "Channel Spend Efficiency & Marginal ROI (mROI)",
            "subtitle": "Meridian MMM saturation curve & marginal return analysis",
            "layout": "chart_table",
            "accent": "#7C3AED",
            "chart_data_url": mroi_data_url,
            "table_title": "CHANNEL BUDGET & EFFICIENCY MATRIX",
            "table_columns": ch_headers,
            "table_rows": ch_rows,
        },
        {
            "index": 5,
            "theme": "light",
            "tag": "04 • Active Creatives",
            "title": "Active Ad Creatives & Campaign Inventory",
            "subtitle": "Live creative assets running across Meta, Instagram & Display networks",
            "layout": "creatives",
            "accent": "#0D9488",
            "creatives": [
                {
                    "url": cr["url"],
                    "project": cr["project"],
                    "platform": cr["platform"],
                    "status": cr["status"],
                    "format": cr["format"],
                    "filename": cr["filename"],
                }
                for cr in active_creatives
            ],
        },
        {
            "index": 6,
            "theme": "light",
            "tag": "05 • Next Month Media Plan",
            "title": f"{target_next_month} Recommended Media Plan",
            "subtitle": f"Budget {_fmt_inr(media_plan['monthly_budget_inr'])} • Est. {media_plan['projected_leads']:,} Leads",
            "layout": "donut_table",
            "accent": "#2563EB",
            "chart_data_url": donut_data_url,
            "outcome_note": f"{media_plan['projected_leads']:,} Leads @ {_fmt_inr(media_plan['blended_cpl_inr'])} CPL • {media_plan['projected_visits']:,} Visits",
            "table_title": "CHANNEL-WISE ALLOCATION & TARGETS",
            "table_columns": mp_headers,
            "table_rows": mp_rows,
        },
        {
            "index": 7,
            "theme": "dark",
            "tag": "06 • Strategic Execution Roadmap",
            "title": f"{target_next_month} 30-Day Action Plan",
            "subtitle": "Prioritized weekly roadmap across budget, creatives & CRM",
            "layout": "roadmap",
            "accent": "#0EA5E9",
            "pillars": [
                {"tag": p[0], "title": p[1], "desc": p[2], "color": c}
                for p, c in zip(pillars, ["#38bdf8", "#34d399", "#fbbf24"])
            ],
        },
    ]

    return {
        "presentation_id": filename,
        "ppt_id": filename,
        "title": deck_title,
        "report_title": deck_title,
        "download_url": f"/api/reports/{filename}",
        "scope": scope_label,
        "brand_name": clean_brand,
        "next_month": target_next_month,
        "slide_count": len(slides_preview),
        "total_slides": len(slides_preview),
        "total_3m_spend_fmt": _fmt_inr(k["total_spend_inr"]),
        "next_month_budget_fmt": _fmt_inr(media_plan["monthly_budget_inr"]),
        "projected_cac_reduction_pct": mmm_data["optimization"]["projected_cac_reduction_pct"],
        "logo_data_url": logo_data_url,
        "logo_light_data_url": logo_light_data_url,
        "slides": slides_preview,
    }
