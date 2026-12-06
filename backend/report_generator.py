"""
Auto-Report Generator: Creates publication-grade Excel (.xlsx) reports
combining KPI actuals, Meridian MMM attribution, and Time-Series forecasts.
"""

import os
from datetime import datetime
from typing import Any, Dict, Optional
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .mmm_engine import (
    _load_df,
    forecast_time_series,
    query_marketing_kpis,
    run_meridian_mmm_analysis,
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORTS_DIR = os.path.join(BASE_DIR, "reports")


THIN_SIDE = Side(border_style="thin", color="808080")
CELL_BORDER = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)
FONT_REG = Font(name="Montserrat", size=10, bold=False, color="000000")
FONT_BOLD = Font(name="Montserrat", size=10, bold=True, color="000000")
FILL_GREY = PatternFill(start_color="D9D9D9", end_color="D9D9D9", fill_type="solid")
FILL_BLUE = PatternFill(start_color="9BC2E6", end_color="9BC2E6", fill_type="solid")
FILL_YELLOW = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
TAB_COLORS = ["FFC000", "002060", "00B050", "7030A0"]


def _style_header(ws, row_idx: int, num_cols: int) -> None:
    fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    font = Font(name="Montserrat", size=10, bold=True, color="FFFFFF")
    for col in range(1, num_cols + 1):
        cell = ws.cell(row=row_idx, column=col)
        cell.fill = fill
        cell.font = font
        cell.border = CELL_BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _auto_fit_columns(ws) -> None:
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            val = str(cell.value or "")
            if len(val) > max_len:
                max_len = len(val)
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 12), 42)


def generate_auto_report(
    report_title: str = "EstateVoice AI — Meridian & Time-Series Executive Report",
    project: Optional[str] = None,
    weeks: int = 24,
    forecast_horizon: int = 12,
    forecast_metric: str = "site_visits",
) -> Dict[str, Any]:
    """
    Generates a multi-tab Excel (.xlsx) report and returns structured summary data
    for immediate rendering in the Voice Command Center UI.
    """
    os.makedirs(REPORTS_DIR, exist_ok=True)

    kpi_data = query_marketing_kpis(project=project, weeks=weeks)
    mmm_data = run_meridian_mmm_analysis(project=project, weeks=104)
    ts_data = forecast_time_series(project=project, metric=forecast_metric, horizon_weeks=forecast_horizon)
    raw_df = _load_df(project=project, weeks=weeks)

    if "error" in kpi_data:
        return kpi_data

    wb = openpyxl.Workbook()
    # Remove default sheet after creating project sheets matching D:\autoreport\autoreport format
    default_ws = wb.active

    # --- Per-Project Monthly Report Sheets (Exact D:\autoreport\autoreport 22-column format) ---
    month_label = datetime.now().strftime("%B '%y").upper()
    project_names = list(raw_df["geo"].unique())
    for p_idx, geo in enumerate(project_names):
        sub = raw_df[raw_df["geo"] == geo]
        short = str(sub["project_short"].iloc[0])[:31]
        ws_p = wb.create_sheet(short)
        ws_p.sheet_properties.tabColor = TAB_COLORS[p_idx % len(TAB_COLORS)]

        ws_p.merge_cells("C1:H1")
        ws_p.merge_cells("I1:N1")
        ws_p.merge_cells("O1:Q1")
        ws_p.merge_cells("R1:V1")
        ws_p["A1"] = "PROJECT"
        ws_p["B1"] = geo
        ws_p["C1"] = f"{month_label} TARGET"
        ws_p["I1"] = f"{month_label} ACHIEVEMENT"
        ws_p["O1"] = "Site Visits & Sales"
        ws_p["R1"] = "Funnel & Unit Economics"

        headers_p = [
            "Source", "Sub Source",
            "Leads", "Valid Leads", "Validity", "Site Visits", "Sales", "Spends",
            "Leads", "Valid Leads", "Validity", "Spends", "CPL", "CPVL",
            "Site Visits", "Sales", "Revenue Generated",
            "Leads to Site Visits", "Site Visits to Sales", "CPSV", "Cost per Sale", "Cost of Sale",
        ]
        ws_p.append(headers_p)

        # Style Row 1 & Row 2 (Grey A..H, Blue I..V, Montserrat Bold, Thin Borders)
        for r_idx in (1, 2):
            for c_idx in range(1, 23):
                cell = ws_p.cell(r_idx, c_idx)
                cell.font = FONT_BOLD
                cell.fill = FILL_GREY if c_idx <= 8 else FILL_BLUE
                cell.border = CELL_BORDER
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

        tot_sp = float(sub["total_spend"].sum())
        tot_ld = int(sub["leads"].sum())
        tot_vl = int(sub["valid_leads"].sum())
        tot_sv = int(sub["site_visits"].sum())
        tot_bk = int(sub["bookings"].sum())
        tot_rev = float(sub["revenue"].sum())

        channels_map = [
            ("Meta", "Facebook & Instagram", "Meta_Ads_spend"),
            ("Google", "Google Text & Demand Gen", "Google_Search_spend"),
            ("YouTube", "Video Walkthroughs", "YouTube_Video_spend"),
            ("Aggregators", "99acres, Housing etc.", "Portal_99acres_spend"),
            ("WhatsApp", "WhatsApp Outreach", "WhatsApp_Outreach_spend"),
        ]
        for src, subsrc, sp_col in channels_map:
            ch_sp = float(sub[sp_col].sum())
            share = ch_sp / max(tot_sp, 1.0)
            ach_ld = int(round(tot_ld * share))
            ach_vl = int(round(tot_vl * share))
            ach_val = ach_vl / max(ach_ld, 1)
            ach_sv = int(round(tot_sv * share))
            ach_bk = max(1, int(round(tot_bk * share)))
            ach_rev = round(tot_rev * share, 2)
            cpl = round(ch_sp / max(ach_ld, 1), 0)
            cpvl = round(ch_sp / max(ach_vl, 1), 0)
            l_to_sv = ach_sv / max(ach_ld, 1)
            sv_to_s = ach_bk / max(ach_sv, 1)
            cpsv = round(ch_sp / max(ach_sv, 1), 0)
            cps = round(ch_sp / max(ach_bk, 1), 0)
            cos = ch_sp / max(ach_rev, 1.0)

            tgt_ld = int(round(ach_ld * 0.95))
            tgt_vl = int(round(ach_vl * 0.95))
            tgt_val = tgt_vl / max(tgt_ld, 1)
            tgt_sv = int(round(ach_sv * 0.95))
            tgt_bk = max(1, int(round(ach_bk * 0.95)))
            tgt_sp = round(ch_sp * 1.02, 0)

            ws_p.append([
                src, subsrc,
                tgt_ld, tgt_vl, tgt_val, tgt_sv, tgt_bk, tgt_sp,
                ach_ld, ach_vl, ach_val, round(ch_sp, 0), cpl, cpvl,
                ach_sv, ach_bk, ach_rev,
                l_to_sv, sv_to_s, cpsv, cps, cos,
            ])

        # Total Digital Yellow Summary Row
        ws_p.append([
            "Total Digital", None,
            int(round(tot_ld * 0.95)), int(round(tot_vl * 0.95)), tot_vl / max(tot_ld, 1),
            int(round(tot_sv * 0.95)), int(round(tot_bk * 0.95)), round(tot_sp * 1.02, 0),
            tot_ld, tot_vl, tot_vl / max(tot_ld, 1), round(tot_sp, 0),
            round(tot_sp / max(tot_ld, 1), 0), round(tot_sp / max(tot_vl, 1), 0),
            tot_sv, tot_bk, round(tot_rev, 0),
            tot_sv / max(tot_ld, 1), tot_bk / max(tot_sv, 1),
            round(tot_sp / max(tot_sv, 1), 0), round(tot_sp / max(tot_bk, 1), 0),
            tot_sp / max(tot_rev, 1.0),
        ])

        # Format data rows & Total Digital yellow highlight
        pct_cols = {5, 11, 18, 19, 22}
        inr_cols = {8, 12, 13, 14, 17, 20, 21}
        cnt_cols = {3, 4, 6, 7, 9, 10, 15, 16}
        total_row_idx = ws_p.max_row
        for r_idx in range(3, total_row_idx + 1):
            is_tot = r_idx == total_row_idx
            for c_idx in range(1, 23):
                cell = ws_p.cell(r_idx, c_idx)
                cell.font = FONT_BOLD if is_tot else FONT_REG
                if is_tot:
                    cell.fill = FILL_YELLOW
                cell.border = CELL_BORDER
                if c_idx in pct_cols:
                    cell.number_format = "0.0%"
                elif c_idx in inr_cols:
                    cell.number_format = '"₹"#,##,##0'
                elif c_idx in cnt_cols:
                    cell.number_format = "#,##0"
        _auto_fit_columns(ws_p)

    # --- Executive Summary Sheet ---
    ws1 = default_ws
    ws1.title = "Executive Summary"
    ws1["A1"] = report_title
    ws1["A1"].font = Font(name="Calibri", size=16, bold=True, color="0F172A")
    ws1["A2"] = f"Scope: {kpi_data['scope']} | Window: {kpi_data['date_range']} ({kpi_data['weeks_analyzed']} weeks)"
    ws1["A3"] = f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} via Gemini Live Voice Agent"

    ws1.append([])
    ws1.append(["Metric", "Value", "Notes"])
    _style_header(ws1, 5, 3)

    kpis = kpi_data["kpis"]
    summary_rows = [
        ["Total Ad Spend (INR)", f"₹{kpis['total_spend_inr']:,.0f}", "Across 5 paid channels"],
        ["Total Leads", kpis["total_leads"], f"{kpis['lead_validity_pct']}% valid leads"],
        ["Total Site Visits", kpis["site_visits"], f"CPSV: ₹{kpis['cpsv_inr']:,.0f}"],
        ["Total Bookings", kpis["bookings"], f"Visit-to-Booking: {kpis['visit_to_booking_pct']}%"],
        ["Blended CPL (INR)", f"₹{kpis['cpl_inr']:,.0f}", "Cost Per Lead"],
        ["Blended CAC (INR)", f"₹{kpis['cac_inr']:,.0f}", "Customer Acquisition Cost"],
        ["Meridian Model R²", mmm_data["diagnostics"]["r2"], f"MAPE: {mmm_data['diagnostics']['mape_pct']}%"],
        ["Baseline Revenue Share", f"{mmm_data['attribution']['baseline_share_pct']}%", "Organic & brand equity"],
        ["Incremental Marketing Lift", f"{mmm_data['attribution']['incremental_share_pct']}%", "Paid media attribution"],
        [
            "Projected CAC Reduction (Zero Extra Spend)",
            f"-{mmm_data['optimization']['projected_cac_reduction_pct']}%",
            f"Reallocating ₹{mmm_data['optimization']['reallocated_budget_inr']:,.0f}",
        ],
    ]
    for r in summary_rows:
        ws1.append(r)
    _auto_fit_columns(ws1)

    # --- Sheet 2: Meridian MMM & Budget Plan ---
    ws2 = wb.create_sheet("Meridian MMM & Budget")
    ws2["A1"] = "Meridian Channel Attribution & Marginal ROI (mROI) Optimization"
    ws2["A1"].font = Font(name="Calibri", size=14, bold=True, color="0F172A")
    ws2.append([])
    headers2 = [
        "Channel",
        "Current Spend (INR)",
        "Spend Share (%)",
        "Attributed Revenue (INR)",
        "Avg ROI",
        "Marginal ROI (mROI)",
        "Saturation (%)",
        "Action",
        "Recommended Spend (INR)",
        "Budget Shift (INR)",
    ]
    ws2.append(headers2)
    _style_header(ws2, 3, len(headers2))

    for ch in mmm_data["optimization"]["channel_plan"]:
        ws2.append(
            [
                ch["label"],
                ch["spend"],
                ch["spend_share_pct"],
                ch["attributed_revenue"],
                ch["avg_roi"],
                ch["marginal_roi"],
                ch["saturation_pct"],
                ch["action"],
                ch["recommended_spend"],
                ch["delta_spend"],
            ]
        )
    _auto_fit_columns(ws2)

    # --- Sheet 3: Time-Series Forecast ---
    ws3 = wb.create_sheet("Time-Series Forecast")
    ws3["A1"] = f"Time-Series Forecast: {forecast_metric} (+{forecast_horizon} Weeks)"
    ws3["A1"].font = Font(name="Calibri", size=14, bold=True, color="0F172A")
    ws3.append([])
    ws3.append(["Week", "Type", "Value", "Lower 95% CI", "Upper 95% CI"])
    _style_header(ws3, 3, 5)
    for h in ts_data["history_tail"]:
        ws3.append([h["time"], "Historical", h["actual"], None, None])
    for f in ts_data["forecast"]:
        ws3.append([f["time"], "Forecast", f["predicted"], f["lower_95"], f["upper_95"]])
    _auto_fit_columns(ws3)

    # --- Sheet 4: Weekly Raw Data ---
    ws4 = wb.create_sheet("Meridian Weekly Data")
    cols_to_export = list(raw_df.columns)
    ws4.append(cols_to_export)
    _style_header(ws4, 1, len(cols_to_export))
    for row in raw_df.itertuples(index=False, name=None):
        ws4.append(list(row))
    _auto_fit_columns(ws4)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_scope = (project or "all_projects").lower().replace(" ", "_")
    filename = f"estatevoice_report_{safe_scope}_{timestamp}.xlsx"
    filepath = os.path.join(REPORTS_DIR, filename)
    wb.save(filepath)

    return {
        "report_id": filename,
        "report_title": report_title,
        "download_url": f"/api/reports/{filename}",
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "scope": kpi_data["scope"],
        "table_columns": [
            "Channel",
            "Current Spend",
            "Recommended Spend",
            "Avg ROI",
            "mROI",
            "Action",
        ],
        "table_rows": [
            [
                ch["label"],
                f"₹{ch['spend']:,.0f}",
                f"₹{ch['recommended_spend']:,.0f}",
                f"{ch['avg_roi']}x",
                f"{ch['marginal_roi']}x",
                ch["action"],
            ]
            for ch in mmm_data["optimization"]["channel_plan"]
        ],
        "kpi_summary": kpi_data,
        "mmm_summary": mmm_data,
        "forecast_summary": ts_data,
    }


def generate_media_plan(
    target_month: str = "January 2027",
    project: Optional[str] = None,
    total_budget_inr: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Generates a Meridian-optimized Monthly Media Plan across all 5 networks
    (Meta Ads, Google Search, YouTube Video, 99acres Portal, WhatsApp Outreach)
    with full funnel projections, Excel (.xlsx) export, and table/chart data.
    """
    os.makedirs(REPORTS_DIR, exist_ok=True)

    kpi_data = query_marketing_kpis(project=project, weeks=12)
    mmm_data = run_meridian_mmm_analysis(project=project, weeks=104)
    ts_data = forecast_time_series(project=project, metric="site_visits", horizon_weeks=4)

    if "error" in kpi_data:
        return kpi_data

    # Default monthly budget = 4.33x recent weekly average spend (or user-specified)
    recent_12w_spend = float(kpi_data["kpis"]["total_spend_inr"])
    monthly_budget = float(total_budget_inr) if total_budget_inr else round((recent_12w_spend / 12.0) * 4.33, -3)

    # Use Meridian's recommended spend shares to allocate the monthly budget
    plan_channels = mmm_data["optimization"]["channel_plan"]
    total_rec = max(sum(c["recommended_spend"] for c in plan_channels), 1.0)

    # Channel CPM / CTR / Lead-rate benchmarks
    benchmarks = {
        "Meta_Ads": {"cpm": 145.0, "ctr": 0.018, "cvr_lead": 0.088, "visit_rate": 0.014, "book_rate": 0.14},
        "Google_Search": {"cpm": 420.0, "ctr": 0.052, "cvr_lead": 0.095, "visit_rate": 0.016, "book_rate": 0.15},
        "YouTube_Video": {"cpm": 110.0, "ctr": 0.011, "cvr_lead": 0.075, "visit_rate": 0.013, "book_rate": 0.13},
        "Portal_99acres": {"cpm": 290.0, "ctr": 0.034, "cvr_lead": 0.105, "visit_rate": 0.018, "book_rate": 0.15},
        "WhatsApp_Outreach": {"cpm": 85.0, "ctr": 0.085, "cvr_lead": 0.115, "visit_rate": 0.022, "book_rate": 0.17},
    }

    rows_data = []
    for ch in plan_channels:
        share = ch["recommended_spend"] / total_rec
        alloc = round(monthly_budget * share, -2)
        b = benchmarks.get(ch["channel"], benchmarks["Meta_Ads"])
        impr = int(round((alloc / b["cpm"]) * 1000))
        clicks = int(round(impr * b["ctr"]))
        leads = max(1, int(round(clicks * b["cvr_lead"])))
        visits = max(1, int(round(leads * b["visit_rate"])))
        bookings = max(1, int(round(visits * b["book_rate"])))
        cpl = round(alloc / leads, 2)
        cac = round(alloc / bookings, 2)

        rows_data.append(
            {
                "channel": ch["label"],
                "budget": alloc,
                "share_pct": round(share * 100.0, 1),
                "impressions": impr,
                "clicks": clicks,
                "leads": leads,
                "cpl": cpl,
                "site_visits": visits,
                "bookings": bookings,
                "cac": cac,
                "mroi": ch["marginal_roi"],
                "action": ch["action"],
            }
        )

    tot_leads = sum(r["leads"] for r in rows_data)
    tot_visits = sum(r["site_visits"] for r in rows_data)
    tot_bookings = sum(r["bookings"] for r in rows_data)
    blended_cpl = round(monthly_budget / max(tot_leads, 1), 2)
    blended_cac = round(monthly_budget / max(tot_bookings, 1), 2)

    # Build Excel Workbook matching D:\autoreport\autoreport Projected Media Plan format
    wb = openpyxl.Workbook()
    ws_sum = wb.active
    ws_sum.title = f"{target_month[:3]} Budget Summary"
    ws_sum.append([
        "Project Name",
        f"Total Budget for {target_month}",
        f"Digital Budget for {target_month}",
        "Target Digital Leads",
        "Pre-Sales SV Target",
        "Overall Marketing Target Sales",
    ])
    _style_header(ws_sum, 1, 6)

    for p in kpi_data["projects"]:
        p_share = p["spend"] / max(recent_12w_spend, 1.0)
        p_budget = round(monthly_budget * p_share, -2)
        p_leads = max(1, int(round(tot_leads * p_share)))
        p_sv = max(1, int(round(tot_visits * p_share)))
        p_sales = round(tot_bookings * p_share, 2)
        ws_sum.append([p["project"], p_budget, p_budget, p_leads, p_sv, p_sales])

    ws_sum.append(["Grand Total", monthly_budget, monthly_budget, tot_leads, tot_visits, tot_bookings])
    _auto_fit_columns(ws_sum)

    # Per-Project Media Plan Sheet(s) matching OC33/TWOJ/GG/SIITA structure
    for p in kpi_data["projects"]:
        p_share = p["spend"] / max(recent_12w_spend, 1.0)
        ws = wb.create_sheet(p["short_name"][:31])
        ws["A1"] = f"{p['project']} Media Plan - {target_month}"
        ws["A1"].font = Font(name="Calibri", size=14, bold=True, color="0F172A")
        ws.merge_cells("C2:E2")
        ws.merge_cells("F2:L2")
        ws["A2"] = "Source"
        ws["B2"] = "Sub Source"
        ws["C2"] = "Target RATIO"
        ws["F2"] = "TARGETS"
        _style_header(ws, 2, 12)

        ws.append([
            None, None,
            "SV to Sales", "Leads to SV", "Leads to VL",
            "Gross Sales", "Net Sales", "SV", "VL", "Total Leads", "Spend", "CPL",
        ])
        _style_header(ws, 3, 12)

        for r in rows_data:
            ch_b = round(r["budget"] * p_share, -1)
            ch_l = max(1, int(round(r["leads"] * p_share)))
            ch_vl = max(1, int(round(ch_l * 0.68)))
            ch_sv = max(1, int(round(r["site_visits"] * p_share)))
            ch_gs = round(r["bookings"] * p_share, 2)
            ch_ns = round(ch_gs * 0.9, 2)
            ws.append([
                r["channel"], r["action"],
                round(ch_gs / max(ch_sv, 1), 3),
                round(ch_sv / max(ch_l, 1), 3),
                round(ch_vl / max(ch_l, 1), 3),
                ch_gs, ch_ns, ch_sv, ch_vl, ch_l, ch_b, round(ch_b / max(ch_l, 1), 0),
            ])

        ws.append([
            "Paid Digital Marketing", None,
            round(tot_bookings / max(tot_visits, 1), 3),
            round(tot_visits / max(tot_leads, 1), 3),
            0.68,
            round(tot_bookings * p_share, 2),
            round(tot_bookings * p_share * 0.9, 2),
            int(round(tot_visits * p_share)),
            int(round(tot_leads * p_share * 0.68)),
            int(round(tot_leads * p_share)),
            round(monthly_budget * p_share, 0),
            blended_cpl,
        ])
        _auto_fit_columns(ws)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_month = target_month.lower().replace(" ", "_")
    filename = f"media_plan_{safe_month}_{timestamp}.xlsx"
    wb.save(os.path.join(REPORTS_DIR, filename))

    return {
        "report_id": filename,
        "report_title": f"{target_month} Media Plan — {kpi_data['scope']}",
        "download_url": f"/api/reports/{filename}",
        "target_month": target_month,
        "scope": kpi_data["scope"],
        "monthly_budget_inr": monthly_budget,
        "blended_cpl_inr": blended_cpl,
        "blended_cac_inr": blended_cac,
        "projected_leads": tot_leads,
        "projected_visits": tot_visits,
        "projected_bookings": tot_bookings,
        "table_columns": [
            "Network / Channel",
            "Budget",
            "Share",
            "Est. Leads",
            "CPL",
            "Site Visits",
            "mROI",
            "Action",
        ],
        "table_rows": [
            [
                r["channel"],
                f"₹{r['budget']:,.0f}",
                f"{r['share_pct']}%",
                f"{r['leads']:,}",
                f"₹{r['cpl']:,.0f}",
                f"{r['site_visits']:,}",
                f"{r['mroi']}x",
                r["action"],
            ]
            for r in rows_data
        ],
        "chart": {
            "chart_type": "bar",
            "labels": [r["channel"] for r in rows_data],
            "datasets": [
                {"label": "Allocated Budget (₹)", "data": [r["budget"] for r in rows_data]},
            ],
        },
        "forecast_summary": ts_data,
    }
