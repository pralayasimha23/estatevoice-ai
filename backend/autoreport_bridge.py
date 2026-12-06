"""
Direct Bridge to `D:\autoreport\autoreport`:
- Fetches existing Monthly Reports and Projected Media Plans directly from disk.
- Runs `D:\autoreport\autoreport\generate_monthly_report.py` when a new Monthly Report
  needs to be generated.
- Extracts exact table & chart payloads for live UI rendering + 1-click download.
"""

import glob
import os
import re
import subprocess
import sys
from typing import Any, Dict, List, Optional
from urllib.parse import quote
import openpyxl

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _resolve_autoreport_dir() -> str:
    env_dir = os.getenv("AUTOREPORT_DIR", "").strip()
    if env_dir and os.path.isdir(env_dir):
        return env_dir
    bundled = os.path.join(BASE_DIR, "autoreport")
    if os.path.isdir(bundled):
        return bundled
    return r"D:\autoreport\autoreport"


AUTOREPORT_DIR = _resolve_autoreport_dir()
MONTHLY_DIR = os.path.join(AUTOREPORT_DIR, "Monthly Reports")
MEDIA_PLAN_DIR = os.path.join(AUTOREPORT_DIR, "Media Plans", "Projected Media Plans")
GENERATOR_SCRIPT = os.path.join(AUTOREPORT_DIR, "generate_monthly_report.py")
MEDIA_PLAN_SCRIPT = os.path.join(AUTOREPORT_DIR, "Media Plan Projections", "Scripts", "generate_projected_media_plan.py")

MONTH_MAP = {
    "jan": "01", "january": "01", "01": "01",
    "feb": "02", "february": "02", "02": "02",
    "mar": "03", "march": "03", "03": "03",
    "apr": "04", "april": "04", "04": "04",
    "may": "05", "05": "05",
    "jun": "06", "june": "06", "06": "06",
    "jul": "07", "july": "07", "07": "07",
    "aug": "08", "august": "08", "08": "08",
    "sep": "09", "sept": "09", "september": "09", "09": "09",
    "oct": "10", "october": "10", "10": "10",
    "nov": "11", "november": "11", "11": "11",
    "dec": "12", "december": "12", "12": "12",
}


def _to_float(v: Any) -> float:
    if v is None or isinstance(v, bool):
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("₹", "").replace(",", "").replace("%", "").strip()
    try:
        return float(s) if s else 0.0
    except ValueError:
        return 0.0


def _extract_month_code(query: Optional[str]) -> Optional[str]:
    if not query:
        return None
    from datetime import datetime, timedelta

    q = query.lower()
    now = datetime.now()
    first_of_month = now.replace(day=1)
    if any(k in q for k in ("last month", "previous month", "prev month", "pichla mahina", "pichle mahine")):
        return (first_of_month - timedelta(days=1)).strftime("%Y-%m")
    if any(k in q for k in ("this month", "current month", "is mahine")):
        return first_of_month.strftime("%Y-%m")
    if any(k in q for k in ("next month", "agla mahina", "agle mahine")):
        return (first_of_month + timedelta(days=32)).strftime("%Y-%m")
    m_ym = re.search(r"(20\d{2})[-/](\d{1,2})", q)
    if m_ym:
        return f"{m_ym.group(1)}-{int(m_ym.group(2)):02d}"
    m_yr = re.search(r"(20\d{2})", q)
    yr = m_yr.group(1) if m_yr else str(now.year)
    for token in re.findall(r"[a-z0-9]+", q):
        if token in MONTH_MAP:
            return f"{yr}-{MONTH_MAP[token]}"
    return None


def _find_matching_file(directory: str, month_code: Optional[str]) -> Optional[str]:
    if not os.path.isdir(directory):
        return None
    files = sorted(
        f for f in glob.glob(os.path.join(directory, "*.xlsx")) if not os.path.basename(f).startswith("~$")
    )
    if not files:
        return None
    if month_code:
        matches = [f for f in files if month_code in os.path.basename(f)]
        if matches:
            return matches[-1]
        return None
    # Default to latest completed month (avoid incomplete current month 2026-12 with ₹0 spends)
    from datetime import datetime
    curr_code = datetime.now().strftime("%Y-%m")
    completed = [f for f in files if curr_code not in os.path.basename(f)]
    return completed[-1] if completed else files[-1]


def _match_sheet(wb_sheets: List[str], project: Optional[str]) -> Optional[str]:
    if not project:
        return None
    p = project.lower()
    aliases = {
        "becloud": "On Cloud 33",
        "oc33": "On Cloud 33",
        "cloud": "On Cloud 33",
        "skyisthelimit": "Codename Sky Habitat",
        "twoj": "Codename Sky Habitat",
        "habitat": "Codename Sky Habitat",
        "sky": "Codename Sky Habitat",
        "gusian": "Codename 10X in 10Y",
        "gg": "Codename 10X in 10Y",
        "10x": "Codename 10X in 10Y",
        "sphere": "SIITA",
        "siita": "SIITA",
    }
    for k, target in aliases.items():
        if k in p:
            for s in wb_sheets:
                if target.lower() in s.lower() or k in s.lower():
                    return s
    for s in wb_sheets:
        if p in s.lower():
            return s
    return None


def get_or_generate_monthly_report(
    month_query: Optional[str] = None,
    project: Optional[str] = None,
    force_generate: bool = False,
) -> Optional[Dict[str, Any]]:
    month_code = _extract_month_code(month_query)
    fpath = None if force_generate else _find_matching_file(MONTHLY_DIR, month_code)

    # Only run D:\autoreport\autoreport\generate_monthly_report.py for 2026 months
    if not fpath and os.path.isfile(GENERATOR_SCRIPT) and month_code and month_code.startswith("2026-"):
        try:
            subprocess.run(
                [sys.executable, GENERATOR_SCRIPT, "--month", month_code, "--base-dir", AUTOREPORT_DIR],
                cwd=AUTOREPORT_DIR,
                timeout=90,
                check=False,
                capture_output=True,
                text=True,
            )
            fpath = _find_matching_file(MONTHLY_DIR, month_code)
        except Exception:
            fpath = None

    if not fpath:
        if month_code:
            return {
                "error": f"No monthly report data found for {month_code}. Available monthly reports cover January 2026 through November 2026."
            }
        return None

    fname = os.path.basename(fpath)
    wb = openpyxl.load_workbook(fpath, data_only=True, read_only=True)
    target_sheet = _match_sheet(wb.sheetnames, project)

    table_rows: List[List[str]] = []
    chart_labels: List[str] = []
    chart_spends: List[float] = []
    total_spend = 0.0
    total_leads = 0
    total_visits = 0
    total_sales = 0.0

    if target_sheet:
        ws = wb[target_sheet]
        rows = list(ws.iter_rows(values_only=True))
        cur_src = ""
        for r in rows[2:]:
            if not r or (r[0] is None and r[1] is None):
                continue
            c0 = str(r[0]).strip() if r[0] is not None else ""
            c1 = str(r[1]).strip() if r[1] is not None else ""
            if c0:
                cur_src = c0
            if "total digital" in c0.lower():
                total_leads = int(round(_to_float(r[8]) if len(r) > 8 else 0))
                total_spend = _to_float(r[11]) if len(r) > 11 else 0.0
                total_visits = int(round(_to_float(r[14]) if len(r) > 14 else 0))
                total_sales = _to_float(r[15]) if len(r) > 15 else 0.0
                break
            if "grand total" in c0.lower():
                break
            ach_l = int(round(_to_float(r[8]) if len(r) > 8 else 0))
            ach_vl = int(round(_to_float(r[9]) if len(r) > 9 else 0))
            ach_sp = _to_float(r[11]) if len(r) > 11 else 0.0
            ach_sv = int(round(_to_float(r[14]) if len(r) > 14 else 0))
            ach_sl = round(_to_float(r[15]) if len(r) > 15 else 0.0, 1)
            if ach_l > 0 or ach_sp > 0 or ach_sv > 0:
                cpl = round(ach_sp / max(ach_l, 1), 0)
                table_rows.append([
                    f"{cur_src} — {c1}" if c1 else cur_src,
                    f"₹{ach_sp:,.0f}",
                    f"{ach_l:,}",
                    f"{ach_vl:,}",
                    f"₹{cpl:,.0f}",
                    f"{ach_sv:,}",
                    f"{ach_sl}",
                ])
                if ach_sp > 0:
                    chart_labels.append(f"{cur_src} {c1}".strip()[:22])
                    chart_spends.append(round(ach_sp, 2))
        table_cols = ["Source / Channel", "Spends", "Leads", "Valid Leads", "CPL", "Site Visits", "Sales"]
    else:
        for sname in wb.sheetnames:
            if sname.lower().startswith("sheet"):
                continue
            ws = wb[sname]
            sum_l, sum_vl, sum_sp, sum_sv, sum_sl = 0, 0, 0.0, 0, 0.0
            found_total = False
            for r in list(ws.iter_rows(values_only=True))[2:]:
                if not r or (r[0] is None and r[1] is None):
                    continue
                c0 = str(r[0]).strip().lower() if r[0] is not None else ""
                if "total digital" in c0:
                    l = int(round(_to_float(r[8]) if len(r) > 8 else 0))
                    vl = int(round(_to_float(r[9]) if len(r) > 9 else 0))
                    sp = _to_float(r[11]) if len(r) > 11 else 0.0
                    sv = int(round(_to_float(r[14]) if len(r) > 14 else 0))
                    sl = round(_to_float(r[15]) if len(r) > 15 else 0.0, 1)
                    # Fallback if Excel =SUM(...) formula wasn't cached in openpyxl output
                    if l == 0 and sp == 0.0 and (sum_l > 0 or sum_sp > 0.0):
                        l, vl, sp, sv, sl = sum_l, sum_vl, sum_sp, sum_sv, round(sum_sl, 1)
                    cpl = round(sp / max(l, 1), 0)
                    total_leads += l
                    total_spend += sp
                    total_visits += sv
                    total_sales += sl
                    table_rows.append([sname, f"₹{sp:,.0f}", f"{l:,}", f"{vl:,}", f"₹{cpl:,.0f}", f"{sv:,}", f"{sl}"])
                    chart_labels.append(sname)
                    chart_spends.append(round(sp, 2))
                    found_total = True
                    break
                if "grand total" in c0:
                    break
                sum_l += int(round(_to_float(r[8]) if len(r) > 8 else 0))
                sum_vl += int(round(_to_float(r[9]) if len(r) > 9 else 0))
                sum_sp += _to_float(r[11]) if len(r) > 11 else 0.0
                sum_sv += int(round(_to_float(r[14]) if len(r) > 14 else 0))
                sum_sl += _to_float(r[15]) if len(r) > 15 else 0.0
            if not found_total and (sum_l > 0 or sum_sp > 0.0):
                cpl = round(sum_sp / max(sum_l, 1), 0)
                total_leads += sum_l
                total_spend += sum_sp
                total_visits += sum_sv
                total_sales += round(sum_sl, 1)
                table_rows.append([sname, f"₹{sum_sp:,.0f}", f"{sum_l:,}", f"{sum_vl:,}", f"₹{cpl:,.0f}", f"{sum_sv:,}", f"{round(sum_sl, 1)}"])
                chart_labels.append(sname)
                chart_spends.append(round(sum_sp, 2))
        table_cols = ["Project", "Spends", "Leads", "Valid Leads", "CPL", "Site Visits", "Sales"]
    wb.close()

    return {
        "source": "AutoReport Engine — Monthly Reports",
        "report_id": fname,
        "report_title": fname.replace(".xlsx", ""),
        "download_url": f"/api/autoreport-file?folder=monthly&name={quote(fname)}",
        "scope": target_sheet or "All Projects",
        "total_spend_inr": round(total_spend, 2),
        "total_leads": total_leads,
        "total_visits": total_visits,
        "total_sales": round(total_sales, 1),
        "blended_cpl_inr": round(total_spend / max(total_leads, 1), 2),
        "blended_cac_inr": round(total_spend / max(total_sales, 1), 2),
        "table_columns": table_cols,
        "table_rows": table_rows,
        "chart": {
            "chart_type": "bar",
            "labels": chart_labels,
            "datasets": [{"label": "Achievement Spends (₹)", "data": chart_spends}],
        },
    }


def _eval_sheet_rows(ws) -> Dict[str, Any]:
    """Evaluates numeric values from a project media plan sheet even if Excel formulas are uncached."""
    rows = list(ws.iter_rows(values_only=True))
    is_nri = ws.title.strip().upper() == "NRI"
    detail_rows: List[List[str]] = []
    chart_labels: List[str] = []
    chart_budgets: List[float] = []

    paid_sp = paid_ld = paid_sv = paid_sl = 0.0
    other_sp = other_ld = other_sv = other_sl = 0.0
    dw_sv = 0.0
    rechurn_sv = 0.0
    tot_mkt_sl = 0.0
    in_paid = True
    in_other = False
    cur_src = ""
    c4_ratio = 0.0

    for r in rows[3:]:
        if not r or (r[0] is None and r[1] is None):
            continue
        c0 = str(r[0]).strip() if r[0] is not None else ""
        c1 = str(r[1]).strip() if r[1] is not None else ""
        c0_low = c0.lower()
        c1_low = c1.lower()
        if c0:
            cur_src = c0

        if is_nri:
            if "paid digital" in c0_low:
                in_paid = False
                continue
            if "overall" in c0_low:
                continue
            c_val = _to_float(r[2]) if len(r) > 2 and isinstance(r[2], (int, float)) else 0.03
            d_val = _to_float(r[3]) if len(r) > 3 and isinstance(r[3], (int, float)) else 0.0
            sp = _to_float(r[8]) if len(r) > 8 and isinstance(r[8], (int, float)) else 0.0
            cpl = _to_float(r[9]) if len(r) > 9 and isinstance(r[9], (int, float)) else 0.0
            ld = _to_float(r[7]) if len(r) > 7 and isinstance(r[7], (int, float)) else (sp / cpl if cpl > 0 else 0.0)
            vl = ld * d_val
            gross = vl * c_val
            net = gross * 0.90
            if in_paid:
                paid_sp += sp
                paid_ld += ld
                paid_sl += net
                if sp > 0 or ld > 0:
                    detail_rows.append([f"{cur_src} — {c1}".strip(" —"), f"₹{sp:,.0f}", f"{int(round(ld)):,}", f"₹{cpl:,.0f}", "0", f"{round(net, 2)}"])
                    chart_labels.append(f"{cur_src} {c1}".strip()[:22])
                    chart_budgets.append(round(sp, 2))
            else:
                other_sp += sp
                other_ld += ld
                other_sl += net
            continue

        if "paid digital" in c0_low:
            in_paid = False
            continue
        if "overall digital" in c0_low:
            in_other = True
            continue
        if "other marketing" in c0_low:
            in_other = False
            continue
        if "total marketing" in c0_low:
            tot_mkt_sl = paid_sl + other_sl
            in_other = False
            continue
        if "grand total" in c0_low or "non marketing" in c0_low:
            break

        c_raw = r[2] if len(r) > 2 else None
        if isinstance(c_raw, (int, float)):
            c_val = float(c_raw)
            if c4_ratio == 0.0:
                c4_ratio = c_val
        else:
            c_val = c4_ratio
        d_val = _to_float(r[3]) if len(r) > 3 and isinstance(r[3], (int, float)) else 0.0
        sp = _to_float(r[10]) if len(r) > 10 and isinstance(r[10], (int, float)) else 0.0
        cpl = _to_float(r[11]) if len(r) > 11 and isinstance(r[11], (int, float)) else 0.0
        ld = _to_float(r[9]) if len(r) > 9 and isinstance(r[9], (int, float)) else (sp / cpl if cpl > 0 else 0.0)
        sv = _to_float(r[7]) if len(r) > 7 and isinstance(r[7], (int, float)) else (ld * d_val)
        gross = _to_float(r[5]) if len(r) > 5 and isinstance(r[5], (int, float)) else (sv * c_val)
        net = _to_float(r[6]) if len(r) > 6 and isinstance(r[6], (int, float)) else (gross * 0.90)

        if in_paid:
            paid_sp += sp
            paid_ld += ld
            paid_sv += sv
            paid_sl += net
            if sp > 0 or ld > 0:
                detail_rows.append([f"{cur_src} — {c1}".strip(" —"), f"₹{sp:,.0f}", f"{int(round(ld)):,}", f"₹{cpl:,.0f}", f"{int(round(sv)):,}", f"{round(net, 2)}"])
                chart_labels.append(f"{cur_src} {c1}".strip()[:22])
                chart_budgets.append(round(sp, 2))
        elif in_other:
            if "rechurn" in c1_low or "database" in c0_low:
                rechurn_sv += sv
            else:
                other_sp += sp
                other_ld += ld
                other_sv += sv
                other_sl += net
            if "direct walk" in c1_low or "direct walk" in c0_low:
                dw_sv += sv
        else:
            if "rechurn" in c1_low or "database" in c0_low:
                rechurn_sv += sv
            if "direct walk" in c1_low or "direct walk" in c0_low:
                dw_sv += sv

    return {
        "detail_rows": detail_rows,
        "chart_labels": chart_labels,
        "chart_budgets": chart_budgets,
        "digital_budget": paid_sp,
        "other_budget": other_sp,
        "total_budget": paid_sp + other_sp,
        "paid_leads": paid_ld,
        "paid_sv": paid_sv,
        "total_sv": paid_sv + rechurn_sv + other_sv,
        "paid_sales": paid_sl,
        "total_sales": tot_mkt_sl or (paid_sl + other_sl),
    }


def _compute_media_plan_from_formulas(wb_f, detail_sheet: Optional[str]):
    """Fallback calculator when openpyxl reads uncached formulas (e.g., on Linux without Excel)."""
    try:
        if detail_sheet and detail_sheet in wb_f.sheetnames:
            m = _eval_sheet_rows(wb_f[detail_sheet])
            return (
                ["Source / Network", "Spend", "Target Leads", "CPL", "Target SV", "Net Sales"],
                m["detail_rows"],
                m["chart_labels"],
                m["chart_budgets"],
                m["paid_sp"] if "paid_sp" in m else m["digital_budget"],
                int(round(m["paid_leads"])),
                int(round(m["paid_sv"])),
                round(m["paid_sales"], 2),
            )

        proj_tabs = [
            ("TWOJ", "Codename Sky Habitat"),
            ("OC33", "On Cloud 33"),
            ("GG", "Codename 10X in 10Y"),
            ("SIITA", "SIITA"),
            ("NRI", "NRI"),
        ]
        table_rows: List[List[str]] = []
        chart_labels: List[str] = []
        chart_budgets: List[float] = []
        tot_b = tot_l = tot_sv = tot_sl = 0.0
        for tab, pname in proj_tabs:
            if tab not in wb_f.sheetnames:
                continue
            m = _eval_sheet_rows(wb_f[tab])
            tb = m["total_budget"]
            db = m["digital_budget"]
            tl = int(round(m["paid_leads"]))
            sv = int(round(m["total_sv"]))
            sl = round(m["total_sales"], 2)
            tot_b += tb
            tot_l += tl
            tot_sv += sv
            tot_sl += sl
            table_rows.append([pname, f"₹{tb:,.0f}", f"₹{db:,.0f}", f"{tl:,}", f"{sv:,}", f"{sl}"])
            chart_labels.append(pname)
            chart_budgets.append(round(tb, 2))
        if not table_rows:
            return None
        return (
            ["Project", "Total Budget", "Digital Budget", "Target Leads", "Total SV", "Target Sales"],
            table_rows,
            chart_labels,
            chart_budgets,
            tot_b,
            int(round(tot_l)),
            int(round(tot_sv)),
            round(tot_sl, 2),
        )
    except Exception:
        return None


def get_existing_media_plan(
    month_query: Optional[str] = None,
    project: Optional[str] = None,
    mode: str = "Budget-Driven",
    force_generate: bool = False,
) -> Optional[Dict[str, Any]]:
    month_code = _extract_month_code(month_query)
    fpath = None if force_generate else _find_matching_file(MEDIA_PLAN_DIR, month_code)

    # Generate using D:\autoreport\autoreport's exact MMM + TimeSeries script (--mmm+timeseries)
    if not fpath and os.path.isfile(MEDIA_PLAN_SCRIPT):
        target_m = month_code or "2026-12"
        try:
            subprocess.run(
                [
                    sys.executable,
                    MEDIA_PLAN_SCRIPT,
                    "--month",
                    target_m,
                    "--mode",
                    mode or "Budget-Driven",
                    "--mmm+timeseries",
                ],
                cwd=os.path.dirname(MEDIA_PLAN_SCRIPT),
                timeout=120,
                check=False,
                capture_output=True,
                text=True,
            )
            fpath = _find_matching_file(MEDIA_PLAN_DIR, target_m)
        except Exception:
            fpath = None

    if not fpath:
        if month_code:
            return {
                "error": f"No monthly report data found for {month_code}. Available monthly reports cover January 2026 through November 2026."
            }
        return None

    fname = os.path.basename(fpath)
    wb = openpyxl.load_workbook(fpath, data_only=True, read_only=True)
    target_sheet = _match_sheet(wb.sheetnames, project)

    table_rows: List[List[str]] = []
    chart_labels: List[str] = []
    chart_budgets: List[float] = []
    total_budget = 0.0
    total_leads = 0
    total_visits = 0
    total_sales = 0.0

    has_budget_summary = any("budget" in s.lower() for s in wb.sheetnames)
    has_summary_or_multi = (
        has_budget_summary
        or any("plan" in s.lower() or "summary" in s.lower() for s in wb.sheetnames)
        or len(wb.sheetnames) > 2
    )
    detail_sheet = target_sheet or (wb.sheetnames[0] if not has_summary_or_multi and wb.sheetnames else None)

    if detail_sheet:
        ws = wb[detail_sheet]
        rows = list(ws.iter_rows(values_only=True))
        cur_src = ""
        for r in rows[3:]:
            if not r or (r[0] is None and r[1] is None):
                continue
            c0 = str(r[0]).strip() if r[0] is not None else ""
            c1 = str(r[1]).strip() if r[1] is not None else ""
            if c0:
                cur_src = c0
            if "paid digital" in c0.lower():
                total_sales = round(_to_float(r[6]) if len(r) > 6 else 0.0, 2)
                total_visits = int(round(_to_float(r[7]) if len(r) > 7 else 0))
                total_leads = int(round(_to_float(r[9]) if len(r) > 9 else 0))
                total_budget = _to_float(r[10]) if len(r) > 10 else 0.0
                break
            sp = _to_float(r[10]) if len(r) > 10 else 0.0
            ld = int(round(_to_float(r[9]) if len(r) > 9 else 0))
            sv = int(round(_to_float(r[7]) if len(r) > 7 else 0))
            cpl = _to_float(r[11]) if len(r) > 11 else 0.0
            sl = round(_to_float(r[6]) if len(r) > 6 else 0.0, 2)
            if sp > 0 or ld > 0:
                table_rows.append([f"{cur_src} — {c1}".strip(" —"), f"₹{sp:,.0f}", f"{ld:,}", f"₹{cpl:,.0f}", f"{sv:,}", f"{sl}"])
                chart_labels.append(f"{cur_src} {c1}".strip()[:22])
                chart_budgets.append(round(sp, 2))
        table_cols = ["Source / Network", "Spend", "Target Leads", "CPL", "Target SV", "Net Sales"]
    elif has_budget_summary:
        sum_sheet = next(s for s in wb.sheetnames if "budget" in s.lower())
        ws = wb[sum_sheet]
        for r in list(ws.iter_rows(values_only=True))[1:]:
            if not r or not r[0]:
                continue
            pname = str(r[0]).strip()
            if "grand total" in pname.lower():
                total_budget = _to_float(r[1])
                total_leads = int(round(_to_float(r[4])))
                total_visits = int(round(_to_float(r[6])))
                total_sales = round(_to_float(r[7]), 2)
                break
            tb = _to_float(r[1])
            db = _to_float(r[2])
            tl = int(round(_to_float(r[4])))
            sv = int(round(_to_float(r[6])))
            sl = round(_to_float(r[7]), 2)
            table_rows.append([pname, f"₹{tb:,.0f}", f"₹{db:,.0f}", f"{tl:,}", f"{sv:,}", f"{sl}"])
            chart_labels.append(pname)
            chart_budgets.append(round(tb, 2))
        table_cols = ["Project", "Total Budget", "Digital Budget", "Target Leads", "Total SV", "Target Sales"]
    else:
        table_cols = ["Project", "Total Budget", "Digital Budget", "Target Leads", "Total SV", "Target Sales"]
    if total_budget == 0.0 and total_leads == 0:
        wb.close()
        wb_f = openpyxl.load_workbook(fpath, data_only=False, read_only=True)
        computed = _compute_media_plan_from_formulas(wb_f, detail_sheet)
        wb_f.close()
        if computed:
            table_cols, table_rows, chart_labels, chart_budgets, total_budget, total_leads, total_visits, total_sales = computed
    else:
        wb.close()

    return {
        "source": "AutoReport Engine — Projected Media Plans",
        "report_id": fname,
        "report_title": fname.replace(".xlsx", ""),
        "download_url": f"/api/autoreport-file?folder=mediaplan&name={quote(fname)}",
        "scope": target_sheet or "All Projects",
        "monthly_budget_inr": round(total_budget, 2),
        "projected_leads": total_leads,
        "projected_visits": total_visits,
        "projected_bookings": total_sales,
        "blended_cpl_inr": round(total_budget / max(total_leads, 1), 2),
        "blended_cac_inr": round(total_budget / max(total_sales, 1), 2),
        "table_columns": table_cols,
        "table_rows": table_rows,
        "chart": {
            "chart_type": "bar",
            "labels": chart_labels,
            "datasets": [{"label": "Allocated Budget (₹)", "data": chart_budgets}],
        },
    }
