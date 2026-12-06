import sqlite3
import pandas as pd
import numpy as np
import openpyxl
import os
import re
import glob
import datetime
import sys

try:
    sys.stdout.reconfigure(encoding='utf-8')
except:
    pass

# ==============================================================================
# RESOLVE DYNAMIC PATHS
# ==============================================================================
script_dir = os.path.dirname(os.path.abspath(__file__))
base_learning_dir = os.path.abspath(os.path.join(script_dir, "..", ".."))

# Database & Input Master Paths
data_folder = os.path.join(script_dir, "..", "Database and Data")
db_path = os.path.join(data_folder, "marketing_data.db")
master_input_file = os.path.join(data_folder, "Marketing_Plan_Inputs_Master.xlsx")
output_analytics_excel = os.path.join(data_folder, "October_Media_Plan_Projections.xlsx")

# Media Plans & Monthly Reports Folders (support both old and numbered structures)
media_plans_dir = os.path.join(base_learning_dir, "Media Plans")
if not os.path.exists(media_plans_dir):
    media_plans_dir = os.path.join(base_learning_dir, "Media Plans")

monthly_reports_dir = os.path.join(base_learning_dir, "Monthly Reports")
if not os.path.exists(monthly_reports_dir):
    monthly_reports_dir = os.path.join(base_learning_dir, "Monthly Reports")

projected_dir = os.path.join(media_plans_dir, "Projected Media Plans")
if not os.path.exists(projected_dir):
    projected_dir = os.path.join(media_plans_dir, "Projected Media Plans")
os.makedirs(projected_dir, exist_ok=True)

print("="*85)
print("  URBANRISE HYDERABAD - UNIVERSAL MONTHLY MEDIA PLAN PROJECTION ENGINE")
print("="*85)

# Helper function to safely set cell values avoiding MergedCell errors
def normalize_agency(s):
    if not s:
        return ""
    a = str(s).strip().lower()
    if '3dm' in a:
        return '3dm'
    if 'aurum' in a:
        return 'aurum'
    if 'bizbuck' in a or 'bizzbuck' in a:
        return 'bizbucks'
    if 'wm' in a:
        return 'wm'
    if 'insomniac' in a:
        return 'insomniacs'
    return a

def get_project_key_rows(ws):
    rows = {}
    for r in range(1, ws.max_row + 1):
        c1 = str(ws.cell(r, 1).value or '').strip().lower()
        c2 = str(ws.cell(r, 2).value or '').strip().lower()
        
        if 'paid digital marketing' in c1 or 'paid digital marketing' in c2:
            rows['paid_digital'] = r
        elif 'overall digital marketing' in c1 or 'overall digital marketing' in c2:
            rows['overall_digital'] = r
        elif 'other marketing' in c1 or 'other marketing' in c2:
            rows['other_marketing'] = r
        elif 'total marketing' in c1 or 'total marketing' in c2:
            rows['total_marketing'] = r
        elif 'direct walkin' in c2 or 'direct walk-in' in c2 or 'direct walkin' in c1:
            rows['direct_walkin'] = r
        elif 'database rechurn' in c2 or 'exisitng database' in c2:
            rows['rechurn'] = r
        elif 'total non marketing' in c1 or 'non marketing total' in c1 or 'total others' in c1:
            rows['non_marketing'] = r
        elif 'grand total' in c1:
            if 'grand_total' not in rows:
                rows['grand_total'] = r
        elif 'organic' in c1 or 'gbl' in c2:
            if 'organic' not in rows:
                rows['organic'] = r

    nm_row = rows.get('non_marketing', ws.max_row)
    tot_mkt_row = rows.get('total_marketing', 1)
    for r in range(tot_mkt_row, nm_row + 1):
        c1 = str(ws.cell(r, 1).value or '').strip().lower()
        c2 = str(ws.cell(r, 2).value or '').strip().lower()
        if 'referral' in c2 or 'referral' in c1:
            rows['referrals'] = r
        elif c2 == 'cp' or c1 == 'cp':
            rows['cp'] = r
        elif 'salaries' in c2 or 'salaries' in c1 or 'salary' in c2 or 'salary' in c1:
            rows['salaries'] = r
        elif 'incentive' in c2 or 'incentive' in c1:
            rows['incentives'] = r

    return rows

def safe_set_cell(ws, row, col, val):
    cell = ws.cell(row, col)
    if type(cell).__name__ == "MergedCell":
        for rng in ws.merged_cells.ranges:
            if cell.coordinate in rng:
                ws.cell(rng.min_row, rng.min_col).value = val
                return
        return
    cell.value = val

# ==============================================================================
# STEP 0: AUTOMATIC DATABASE SYNC SCANNER
# ==============================================================================
def auto_sync_missing_reports(reports_dir, database_path):
    if not os.path.exists(reports_dir) or not os.path.exists(database_path):
        return

    conn = sqlite3.connect(database_path)
    cursor = conn.cursor()
    cursor.execute("SELECT DISTINCT Month FROM monthly_actuals;")
    existing_months = set(r[0] for r in cursor.fetchall())
    conn.close()

    report_files = sorted(glob.glob(os.path.join(reports_dir, "*Marketing Monthly Report*.xlsx")))
    for rf in report_files:
        if "~$" in rf:
            continue
        fname = os.path.basename(rf)
        m_match = re.search(r'(\d{4})-(\d{2})', fname)
        if not m_match:
            continue
        m_key = f"{m_match.group(1)}-{m_match.group(2)}"
        if m_key not in existing_months:
            print(f"[AUTO-SYNC] Found new report for {m_key} ({fname}). Syncing to SQLite...")
            try:
                sync_single_report_to_db(rf, database_path, m_key)
                existing_months.add(m_key)
            except Exception as e:
                print(f"[AUTO-SYNC WARNING] Could not sync {fname}: {e}")

def sync_single_report_to_db(rf, database_path, m_key):
    wb = openpyxl.load_workbook(rf, data_only=True)
    records = []
    month_names = {
        "01": "January", "02": "February", "03": "March", "04": "April",
        "05": "May", "06": "June", "07": "July", "08": "August",
        "09": "September", "10": "October", "11": "November", "12": "December"
    }
    m_name = month_names.get(m_key.split("-")[1], "Unknown")

    def _map(src, sub):
        s = str(src).strip().lower() if src else ""
        sb = str(sub).strip().lower() if sub else ""
        if "google" in sb: return "Google Ads"
        elif "facebook" in sb or "instagram" in sb or "meta" in sb: return "Meta Ads"
        elif any(k in sb for k in ["99acres", "housing", "magicbricks", "partner", "partnership"]) or any(k in s for k in ["aggregators", "partner", "partnership"]):
            return "Portals & Aggregators"
        elif any(k in sb for k in ["hoarding", "paper", "btl", "expo", "tempboard", "temp board", "vdnb", "eeandu", "toi", "fm"]) or any(k in s for k in ["hoarding", "btl", "paper", "outdoor"]):
            return "Outdoor & BTL Marketing"
        elif any(k in sb for k in ["direct walkin", "inbound phone", "outbound", "organic", "gbl", "direct traffic"]) or "organic" in s:
            return "Organic & Direct Walk-in"
        elif "ba" in sb or "referral" in s: return "BA Referral"
        elif "cp" in sb or "cp" in s: return "Channel Partners (CP)"
        elif any(k in sb for k in ["salary", "salaries", "incentive", "incentives", "employee"]) or any(k in s for k in ["salary", "salaries", "incentive", "incentives"]):
            return "Fixed Overhead & Salaries"
        elif "others" in s and (not sb or sb == "others"):
            return "Fixed Overhead & Salaries"
        else: return "Other Marketing"

    for sheet_name in wb.sheetnames:
        if sheet_name.lower().startswith("sheet") or sheet_name.lower() == "summary":
            continue
        ws = wb[sheet_name]
        project_name = sheet_name.strip()
        current_src = None
        for r in range(3, ws.max_row + 1):
            src_val = ws.cell(r, 1).value
            sub_val = ws.cell(r, 2).value
            if src_val is not None and str(src_val).strip() != "":
                current_src = str(src_val).strip()
            sub_str = str(sub_val).strip() if sub_val is not None else ""
            src_str = str(current_src).strip() if current_src is not None else ""

            if not sub_str or "total" in src_str.lower() or "total" in sub_str.lower() or "grand" in src_str.lower():
                continue

            nums = [ws.cell(r, c).value or 0 for c in [3, 4, 6, 7, 8, 9, 10, 12, 15, 16, 17]]
            c_nums = []
            for v in nums:
                try:
                    c_nums.append(float(v) if v is not None and str(v).replace('.','',1).replace('-','',1).isdigit() else 0.0)
                except:
                    c_nums.append(0.0)

            if sum(c_nums) == 0 and not sub_str:
                continue

            records.append({
                "Month": m_key, "Month_Name": m_name, "Project": project_name,
                "Source_Category": src_str, "Sub_Source": sub_str, "Channel_Group": _map(src_str, sub_str),
                "Target_Spends": round(c_nums[4], 2), "Target_Leads": round(c_nums[0], 1), "Target_Valid_Leads": round(c_nums[1], 1),
                "Target_Site_Visits": round(c_nums[2], 1), "Target_Sales": round(c_nums[3], 2),
                "Actual_Spends": round(c_nums[7], 2), "Actual_Leads": round(c_nums[5], 1), "Actual_Valid_Leads": round(c_nums[6], 1),
                "Actual_Site_Visits": round(c_nums[8], 1), "Actual_Sales": round(c_nums[9], 2), "Actual_Revenue": round(c_nums[10], 2)
            })

    if records:
        df_new = pd.DataFrame(records)
        df_new["Actual_CPL"] = np.where(df_new["Actual_Leads"] > 0, np.round(df_new["Actual_Spends"] / df_new["Actual_Leads"], 2), 0.0)
        df_new["Actual_CPVL"] = np.where(df_new["Actual_Valid_Leads"] > 0, np.round(df_new["Actual_Spends"] / df_new["Actual_Valid_Leads"], 2), 0.0)
        df_new["Validity_Pct"] = np.where(df_new["Actual_Leads"] > 0, np.round((df_new["Actual_Valid_Leads"] / df_new["Actual_Leads"]) * 100, 2), 0.0)
        df_new["SV_Pct"] = np.where(df_new["Actual_Valid_Leads"] > 0, np.round((df_new["Actual_Site_Visits"] / df_new["Actual_Valid_Leads"]) * 100, 2), 0.0)
        df_new["Actual_CPSV"] = np.where(df_new["Actual_Site_Visits"] > 0, np.round(df_new["Actual_Spends"] / df_new["Actual_Site_Visits"], 2), 0.0)
        df_new["Closure_Pct"] = np.where(df_new["Actual_Site_Visits"] > 0, np.round((df_new["Actual_Sales"] / df_new["Actual_Site_Visits"]) * 100, 2), 0.0)
        df_new["Actual_CAC"] = np.where(df_new["Actual_Sales"] > 0, np.round(df_new["Actual_Spends"] / df_new["Actual_Sales"], 2), 0.0)
        df_new["Cost_of_Sale_Pct"] = np.where(df_new["Actual_Revenue"] > 0, np.round((df_new["Actual_Spends"] / df_new["Actual_Revenue"]) * 100, 2), 0.0)

        conn = sqlite3.connect(database_path)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM monthly_actuals WHERE Month = ? OR month = ?;", (m_key, m_key))
        df_new.to_sql("monthly_actuals", conn, if_exists="append", index=False)
        conn.close()
        print(f"[AUTO-SYNC] Synced {len(df_new)} rows for {m_key} into database.")

# Run scanner
auto_sync_missing_reports(monthly_reports_dir, db_path)

# ==============================================================================
# STEP 1: READ CONFIGURATION & TARGET MONTH FROM MASTER INPUT FILE / CLI
# ==============================================================================
import argparse
cli_parser = argparse.ArgumentParser(description="Universal Monthly Media Plan Projection Engine")
cli_parser.add_argument("--month", help="Target projection month (e.g. '11', 'nov', 'november', '2026-11'). Defaults to Settings_and_Controls B5.")
cli_parser.add_argument("--mode", help="Planning approach mode (e.g. 'Budget-Driven', 'Lead-Driven', 'Sales-Driven'). Defaults to Settings_and_Controls B6.")
cli_parser.add_argument("--mmm", action="store_true", help="Generate media plan using Google Meridian Bayesian MMM optimization instead of standard 3-month weighted average.")
cli_parser.add_argument("--deep", "--dl", dest="deep", action="store_true", help="Generate media plan using Deep Learning Neural Saturation & Synergy optimization.")
cli_parser.add_argument("--arima", "--sarima", dest="arima", action="store_true", help="Generate media plan using ARIMA / SARIMA Time Series forecasting.")
cli_parser.add_argument("--xgboost", "--xgb", dest="xgb", action="store_true", help="Generate media plan using XGBoost Gradient Boosted Trees optimization.")
cli_parser.add_argument("--mm+timeseries", "--mmm+timeseries", "--mmm-timeseries", "--mm-timeseries", "--hybrid", dest="mmm_ts", action="store_true", help="Generate media plan using Hybrid MMM Budget Allocation + Time Series Funnel/Sales Forecasting.")
cli_args, _ = cli_parser.parse_known_args()
is_mmm_mode = bool(cli_args.mmm)
is_dl_mode = bool(cli_args.deep)
is_arima_mode = bool(cli_args.arima)
is_xgb_mode = bool(cli_args.xgb)
is_mmm_ts_mode = bool(cli_args.mmm_ts)

print(f"\n1. Reading Control Settings from: {os.path.basename(master_input_file)}...")
wb_master = openpyxl.load_workbook(master_input_file, data_only=True)
ws_ctrl = wb_master["Settings_and_Controls"]

target_month = str(ws_ctrl.cell(5, 2).value or "2026-10").strip()
planning_mode = str(ws_ctrl.cell(6, 2).value or "Budget-Driven").strip()
mtd_cutoff_day = int(ws_ctrl.cell(7, 2).value or 0)
festive_cpl_mult = float(ws_ctrl.cell(8, 2).value or 1.15)
festive_sv_mult = float(ws_ctrl.cell(9, 2).value or 1.10)
festive_close_mult = float(ws_ctrl.cell(10, 2).value or 1.10)

if cli_args.month:
    m_str = str(cli_args.month).strip().lower()
    month_map = {
        '1': '01', '01': '01', 'jan': '01', 'january': '01',
        '2': '02', '02': '02', 'feb': '02', 'february': '02',
        '3': '03', '03': '03', 'mar': '03', 'march': '03',
        '4': '04', '04': '04', 'apr': '04', 'april': '04',
        '5': '05', '05': '05', 'may': '05',
        '6': '06', '06': '06', 'jun': '06', 'june': '06',
        '7': '07', '07': '07', 'jul': '07', 'july': '07',
        '8': '08', '08': '08', 'aug': '08', 'august': '08',
        '9': '09', '09': '09', 'sep': '09', 'september': '09',
        '10': '10', 'oct': '10', 'october': '10',
        '11': '11', 'nov': '11', 'november': '11',
        '12': '12', 'dec': '12', 'december': '12',
    }
    if re.match(r'^\d{4}-\d{2}$', m_str):
        target_month = m_str
    else:
        norm_m = month_map.get(m_str, m_str.zfill(2))
        curr_yr = str(datetime.datetime.now().year)
        target_month = f"{curr_yr}-{norm_m}"

if cli_args.mode:
    planning_mode = cli_args.mode

print(f"   Target Month        : {target_month}")
print(f"   Planning Mode       : {planning_mode}")
if is_mmm_ts_mode:
    print(f"   Model Approach      : Hybrid MMM Saturation Budgeting + Time Series Funnel Forecasting")
elif is_dl_mode:
    print(f"   Model Approach      : Deep Learning Neural Saturation & Synergy Network (TensorFlow/Keras)")
elif is_mmm_mode:
    print(f"   Model Approach      : Google Meridian Bayesian MMM (Non-linear Saturation & Adstock)")
elif is_arima_mode:
    print(f"   Model Approach      : ARIMA / SARIMA Time Series Forecasting Model")
elif is_xgb_mode:
    print(f"   Model Approach      : XGBoost Gradient Boosted Trees Optimization")
else:
    print(f"   Model Approach      : Standard 3-Month Weighted Average (50/30/20)")
if mtd_cutoff_day > 0:
    print(f"   MTD Cutoff Day      : Day {mtd_cutoff_day} (Month - 1 uses {mtd_cutoff_day}-day conversion rates)")
print(f"   Festive Multipliers : CPL={festive_cpl_mult}x, SV={festive_sv_mult}x, Closure={festive_close_mult}x")

mmm_results = None
dl_results = None
arima_results = None
xgb_results = None
mmm_ts_results = None
if is_mmm_ts_mode:
    try:
        from mmm_timeseries_planner import run_mmm_timeseries_planner
        mmm_ts_results = run_mmm_timeseries_planner(target_month=target_month, db_path=db_path)
    except Exception as e:
        print(f"[HYBRID MMM+TS WARNING] Hybrid planner failed ({e}). Proceeding with standard mode.")
        is_mmm_ts_mode = False
elif is_dl_mode:
    try:
        from deep_learning_media_planner import run_deep_learning_media_planner
        dl_results = run_deep_learning_media_planner(target_month=target_month, db_path=db_path)
    except Exception as e:
        print(f"[DEEP LEARNING WARNING] Deep Learning optimization failed ({e}). Proceeding with standard mode.")
        is_dl_mode = False
elif is_mmm_mode:
    try:
        from meridian_mmm import run_meridian_mmm
        mmm_results = run_meridian_mmm(target_month=target_month, db_path=db_path)
    except Exception as e:
        print(f"[MMM WARNING] Meridian optimization failed ({e}). Proceeding with standard mode.")
        is_mmm_mode = False
elif is_arima_mode:
    try:
        from arima_media_planner import run_arima_media_planner
        arima_results = run_arima_media_planner(target_month=target_month, db_path=db_path)
    except Exception as e:
        print(f"[ARIMA WARNING] ARIMA time series optimization failed ({e}). Proceeding with standard mode.")
        is_arima_mode = False
elif is_xgb_mode:
    try:
        from xgboost_media_planner import run_xgboost_media_planner
        xgb_results = run_xgboost_media_planner(target_month=target_month, db_path=db_path)
    except Exception as e:
        print(f"[XGBOOST WARNING] XGBoost optimization failed ({e}). Proceeding with standard mode.")
        is_xgb_mode = False

# ==============================================================================
# STEP 2: AUTOMATICALLY FIND THE LAST 3 HISTORICAL MONTHS FROM SQLITE
# ==============================================================================
print(f"\n2. Connecting to SQLite ({os.path.basename(db_path)}) to detect historical months...")
conn = sqlite3.connect(db_path)

sql_available_months = f"""
SELECT DISTINCT Month 
FROM monthly_actuals 
WHERE Month < '{target_month}' 
ORDER BY Month DESC 
LIMIT 3;
"""
cursor = conn.cursor()
cursor.execute(sql_available_months)
recent_months = [row[0] for row in cursor.fetchall()]

if len(recent_months) < 3:
    print(f"   [NOTICE] Found {len(recent_months)} months before {target_month}: {recent_months}. Using all available.")
    while len(recent_months) < 3:
        recent_months.append(recent_months[-1])
else:
    print(f"   [OK] Automatically Selected Last 3 Historical Months:")
    print(f"        - Month - 1 (50% weight): {recent_months[0]}")
    print(f"        - Month - 2 (30% weight): {recent_months[1]}")
    print(f"        - Month - 3 (20% weight): {recent_months[2]}")

m1, m2, m3 = recent_months[0], recent_months[1], recent_months[2]

# ==============================================================================
# STEP 3: CALCULATE 3-MONTH WEIGHTED BENCHMARKS
# ==============================================================================
sql_weighted = f"""
WITH pivot_metrics AS (
    SELECT 
        Project,
        Channel_Group,
        -- CPL
        SUM(CASE WHEN Month = '{m3}' THEN Actual_Spends ELSE 0 END) / 
            NULLIF(SUM(CASE WHEN Month = '{m3}' THEN Actual_Leads ELSE 0 END), 0) AS cpl_m3,
        SUM(CASE WHEN Month = '{m2}' THEN Actual_Spends ELSE 0 END) / 
            NULLIF(SUM(CASE WHEN Month = '{m2}' THEN Actual_Leads ELSE 0 END), 0) AS cpl_m2,
        SUM(CASE WHEN Month = '{m1}' THEN Actual_Spends ELSE 0 END) / 
            NULLIF(SUM(CASE WHEN Month = '{m1}' THEN Actual_Leads ELSE 0 END), 0) AS cpl_m1,
            
        -- Validity %
        (SUM(CASE WHEN Month = '{m3}' THEN Actual_Valid_Leads ELSE 0 END) * 1.0) / 
            NULLIF(SUM(CASE WHEN Month = '{m3}' THEN Actual_Leads ELSE 0 END), 0) AS val_m3,
        (SUM(CASE WHEN Month = '{m2}' THEN Actual_Valid_Leads ELSE 0 END) * 1.0) / 
            NULLIF(SUM(CASE WHEN Month = '{m2}' THEN Actual_Leads ELSE 0 END), 0) AS val_m2,
        (SUM(CASE WHEN Month = '{m1}' THEN Actual_Valid_Leads ELSE 0 END) * 1.0) / 
            NULLIF(SUM(CASE WHEN Month = '{m1}' THEN Actual_Leads ELSE 0 END), 0) AS val_m1,
            
        -- Leads to SV %
        (SUM(CASE WHEN Month = '{m3}' THEN Actual_Site_Visits ELSE 0 END) * 1.0) / 
            NULLIF(SUM(CASE WHEN Month = '{m3}' THEN Actual_Leads ELSE 0 END), 0) AS leads_sv_m3,
        (SUM(CASE WHEN Month = '{m2}' THEN Actual_Site_Visits ELSE 0 END) * 1.0) / 
            NULLIF(SUM(CASE WHEN Month = '{m2}' THEN Actual_Leads ELSE 0 END), 0) AS leads_sv_m2,
        (SUM(CASE WHEN Month = '{m1}' THEN Actual_Site_Visits ELSE 0 END) * 1.0) / 
            NULLIF(SUM(CASE WHEN Month = '{m1}' THEN Actual_Leads ELSE 0 END), 0) AS leads_sv_m1,

        -- SV to Sales %
        (SUM(CASE WHEN Month = '{m3}' THEN Actual_Sales ELSE 0 END) * 1.0) / 
            NULLIF(SUM(CASE WHEN Month = '{m3}' THEN Actual_Site_Visits ELSE 0 END), 0) AS sv_close_m3,
        (SUM(CASE WHEN Month = '{m2}' THEN Actual_Sales ELSE 0 END) * 1.0) / 
            NULLIF(SUM(CASE WHEN Month = '{m2}' THEN Actual_Site_Visits ELSE 0 END), 0) AS sv_close_m2,
        (SUM(CASE WHEN Month = '{m1}' THEN Actual_Sales ELSE 0 END) * 1.0) / 
            NULLIF(SUM(CASE WHEN Month = '{m1}' THEN Actual_Site_Visits ELSE 0 END), 0) AS sv_close_m1

    FROM monthly_actuals
    WHERE Month IN ('{m1}', '{m2}', '{m3}')
      AND Channel_Group IN ('Google Ads', 'Meta Ads', 'Portals & Aggregators')
    GROUP BY Project, Channel_Group
)
SELECT 
    Project,
    Channel_Group,
    ROUND(((0.50 * COALESCE(cpl_m1, cpl_m2, cpl_m3, 0)) + 
           (0.30 * COALESCE(cpl_m2, cpl_m1, cpl_m3, 0)) + 
           (0.20 * COALESCE(cpl_m3, cpl_m2, cpl_m1, 0))) * {festive_cpl_mult}, 0) AS Projected_CPL,

    ROUND((0.50 * COALESCE(val_m1, val_m2, val_m3, 0)) + 
          (0.30 * COALESCE(val_m2, val_m1, val_m3, 0)) + 
          (0.20 * COALESCE(val_m3, val_m2, val_m3, 0)), 3) AS Projected_Validity_Ratio,

    ROUND(((0.50 * COALESCE(leads_sv_m1, leads_sv_m2, leads_sv_m3, 0)) + 
           (0.30 * COALESCE(leads_sv_m2, leads_sv_m1, leads_sv_m3, 0)) + 
           (0.20 * COALESCE(leads_sv_m3, leads_sv_m2, leads_sv_m3, 0))) * {festive_sv_mult}, 3) AS Projected_Leads_To_SV_Ratio,

    ROUND(((0.50 * COALESCE(sv_close_m1, sv_close_m2, sv_close_m3, 0)) + 
           (0.30 * COALESCE(sv_close_m2, sv_close_m1, sv_close_m3, 0)) + 
           (0.20 * COALESCE(sv_close_m3, sv_close_m2, sv_close_m3, 0))) * {festive_close_mult}, 3) AS Projected_SV_To_Sales_Ratio

FROM pivot_metrics
ORDER BY Project ASC, Channel_Group ASC;
"""

df_bench = pd.read_sql_query(sql_weighted, conn)

# Agency-specific benchmark calculation
sql_agency_weighted = f"""
WITH normalized_actuals AS (
    SELECT 
        Project,
        CASE 
            WHEN LOWER(Source_Category) LIKE '%3dm%' THEN '3dm'
            WHEN LOWER(Source_Category) LIKE '%aurum%' THEN 'aurum'
            WHEN LOWER(Source_Category) LIKE '%bizbuck%' THEN 'bizbucks'
            WHEN LOWER(Source_Category) LIKE '%wm%' THEN 'wm'
            WHEN LOWER(Source_Category) LIKE '%insomniac%' THEN 'insomniacs'
            ELSE 'other'
        END AS Agency,
        Channel_Group,
        Month,
        Actual_Spends,
        Actual_Leads,
        Actual_Valid_Leads,
        Actual_Site_Visits,
        Actual_Sales
    FROM monthly_actuals
    WHERE Month IN ('{m1}', '{m2}', '{m3}')
      AND Channel_Group IN ('Google Ads', 'Meta Ads', 'Portals & Aggregators')
),
pivot_metrics AS (
    SELECT 
        Project,
        Agency,
        Channel_Group,
        -- CPL
        SUM(CASE WHEN Month = '{m3}' THEN Actual_Spends ELSE 0 END) / 
            NULLIF(SUM(CASE WHEN Month = '{m3}' THEN Actual_Leads ELSE 0 END), 0) AS cpl_m3,
        SUM(CASE WHEN Month = '{m2}' THEN Actual_Spends ELSE 0 END) / 
            NULLIF(SUM(CASE WHEN Month = '{m2}' THEN Actual_Leads ELSE 0 END), 0) AS cpl_m2,
        SUM(CASE WHEN Month = '{m1}' THEN Actual_Spends ELSE 0 END) / 
            NULLIF(SUM(CASE WHEN Month = '{m1}' THEN Actual_Leads ELSE 0 END), 0) AS cpl_m1,
            
        -- Validity %
        (SUM(CASE WHEN Month = '{m3}' THEN Actual_Valid_Leads ELSE 0 END) * 1.0) / 
            NULLIF(SUM(CASE WHEN Month = '{m3}' THEN Actual_Leads ELSE 0 END), 0) AS val_m3,
        (SUM(CASE WHEN Month = '{m2}' THEN Actual_Valid_Leads ELSE 0 END) * 1.0) / 
            NULLIF(SUM(CASE WHEN Month = '{m2}' THEN Actual_Leads ELSE 0 END), 0) AS val_m2,
        (SUM(CASE WHEN Month = '{m1}' THEN Actual_Valid_Leads ELSE 0 END) * 1.0) / 
            NULLIF(SUM(CASE WHEN Month = '{m1}' THEN Actual_Leads ELSE 0 END), 0) AS val_m1,
            
        -- Leads to SV %
        (SUM(CASE WHEN Month = '{m3}' THEN Actual_Site_Visits ELSE 0 END) * 1.0) / 
            NULLIF(SUM(CASE WHEN Month = '{m3}' THEN Actual_Leads ELSE 0 END), 0) AS leads_sv_m3,
        (SUM(CASE WHEN Month = '{m2}' THEN Actual_Site_Visits ELSE 0 END) * 1.0) / 
            NULLIF(SUM(CASE WHEN Month = '{m2}' THEN Actual_Leads ELSE 0 END), 0) AS leads_sv_m2,
        (SUM(CASE WHEN Month = '{m1}' THEN Actual_Site_Visits ELSE 0 END) * 1.0) / 
            NULLIF(SUM(CASE WHEN Month = '{m1}' THEN Actual_Leads ELSE 0 END), 0) AS leads_sv_m1,

        -- SV to Sales %
        (SUM(CASE WHEN Month = '{m3}' THEN Actual_Sales ELSE 0 END) * 1.0) / 
            NULLIF(SUM(CASE WHEN Month = '{m3}' THEN Actual_Site_Visits ELSE 0 END), 0) AS sv_close_m3,
        (SUM(CASE WHEN Month = '{m2}' THEN Actual_Sales ELSE 0 END) * 1.0) / 
            NULLIF(SUM(CASE WHEN Month = '{m2}' THEN Actual_Site_Visits ELSE 0 END), 0) AS sv_close_m2,
        (SUM(CASE WHEN Month = '{m1}' THEN Actual_Sales ELSE 0 END) * 1.0) / 
            NULLIF(SUM(CASE WHEN Month = '{m1}' THEN Actual_Site_Visits ELSE 0 END), 0) AS sv_close_m1

    FROM normalized_actuals
    GROUP BY Project, Agency, Channel_Group
)
SELECT 
    Project,
    Agency,
    Channel_Group,
    ROUND(((0.50 * COALESCE(cpl_m1, cpl_m2, cpl_m3, 0)) + 
           (0.30 * COALESCE(cpl_m2, cpl_m1, cpl_m3, 0)) + 
           (0.20 * COALESCE(cpl_m3, cpl_m2, cpl_m1, 0))) * {festive_cpl_mult}, 0) AS Projected_CPL,

    ROUND((0.50 * COALESCE(val_m1, val_m2, val_m3, 0)) + 
          (0.30 * COALESCE(val_m2, val_m1, val_m3, 0)) + 
          (0.20 * COALESCE(val_m3, val_m2, val_m3, 0)), 3) AS Projected_Validity_Ratio,

    ROUND(((0.50 * COALESCE(leads_sv_m1, leads_sv_m2, leads_sv_m3, 0)) + 
           (0.30 * COALESCE(leads_sv_m2, leads_sv_m1, leads_sv_m3, 0)) + 
           (0.20 * COALESCE(leads_sv_m3, leads_sv_m2, leads_sv_m3, 0))) * {festive_sv_mult}, 3) AS Projected_Leads_To_SV_Ratio,

    ROUND(((0.50 * COALESCE(sv_close_m1, sv_close_m2, sv_close_m3, 0)) + 
           (0.30 * COALESCE(sv_close_m2, sv_close_m1, sv_close_m3, 0)) + 
           (0.20 * COALESCE(sv_close_m3, sv_close_m2, sv_close_m3, 0))) * {festive_close_mult}, 3) AS Projected_SV_To_Sales_Ratio

FROM pivot_metrics
ORDER BY Project ASC, Agency ASC, Channel_Group ASC;
"""
df_agency_bench = pd.read_sql_query(sql_agency_weighted, conn)
conn.close()

benchmarks = {}
for _, row in df_bench.iterrows():
    p = row['Project']
    ch = row['Channel_Group']
    if p not in benchmarks:
        benchmarks[p] = {}
    benchmarks[p][ch] = {
        'cpl': row['Projected_CPL'],
        'validity': row['Projected_Validity_Ratio'],
        'leads_to_sv': row['Projected_Leads_To_SV_Ratio'],
        'sv_to_sales': row['Projected_SV_To_Sales_Ratio']
    }

agency_benchmarks = {}
for _, row in df_agency_bench.iterrows():
    p = row['Project']
    ag = row['Agency']
    ch = row['Channel_Group']
    agency_benchmarks[(p, ag, ch)] = {
        'cpl': row['Projected_CPL'],
        'validity': row['Projected_Validity_Ratio'],
        'leads_to_sv': row['Projected_Leads_To_SV_Ratio'],
        'sv_to_sales': row['Projected_SV_To_Sales_Ratio']
    }

if is_mmm_ts_mode and mmm_ts_results:
    ts_bench = mmm_ts_results.get('benchmarks', {})
    ts_ag_bench = mmm_ts_results.get('agency_benchmarks', {})
    for p, ch_dict in ts_bench.items():
        if p not in benchmarks:
            benchmarks[p] = {}
        for ch, b_vals in ch_dict.items():
            benchmarks[p][ch] = b_vals
    for k, b_vals in ts_ag_bench.items():
        agency_benchmarks[k] = b_vals
    print("   [HYBRID MMM+TS] Injected dynamic Time Series (ARIMA) forecasted CPL, Validity, and Conversion rates.")

print(f"[OK] Benchmarks calculated successfully for: {list(benchmarks.keys())} (Channel & Agency-specific)")

# ==============================================================================
# STEP 4: READ GRANULAR BUDGETS, LEAD TARGETS & SALES TARGETS
# ==============================================================================
# PRIORITY HIERARCHY:
#   Priority 1 (Primary Authority) : Manually created / approved media plan in 'Media Plans/'
#   Priority 2 (Secondary Input)   : 'Monthly_Budget_Input.xlsx' & Master 'Approved_Budgets'
#   Priority 3 (Fallback)          : Empirical historical 3-month actual spends
# ==============================================================================

month_names = {
    "01": "January", "02": "February", "03": "March", "04": "April",
    "05": "May", "06": "June", "07": "July", "08": "August",
    "09": "September", "10": "October", "11": "November", "12": "December"
}
target_year = target_month.split("-")[0]
target_month_num = target_month.split("-")[1]
target_month_name = month_names.get(target_month_num, "October")
target_month_short = target_month_name[:3]

exec_budgets_lookup = {}
budget_lookup = {} # (Project, agency_norm, sub_source_lower) & (Project, sub_source_lower) -> budget
category_lookup = {} # (Project, sub_source_lower) -> (category, sub_source_orig)
manager_summary_budgets = {}

# PRIORITY 1: Check if manager uploaded a draft / approved media plan into 'Media Plans/'
manager_plan_file = None
for f in os.listdir(media_plans_dir):
    fp = os.path.join(media_plans_dir, f)
    if os.path.isfile(fp) and f.endswith('.xlsx') and not f.startswith('~$') and 'projected' not in f.lower():
        if (target_month in f or target_month_name.lower() in f.lower() or target_month_short.lower() in f.lower()):
            if not any(f.startswith(hm) for hm in [m1, m2, m3] if hm):
                manager_plan_file = fp
                break

if manager_plan_file:
    print(f"\n[BUDGET PRIORITY 1: MANAGER PLAN DETECTED] Found manager's media plan: {os.path.basename(manager_plan_file)}")
    print("   -> Automatically extracting approved budgets directly from manager file (takes precedence)...")
    try:
        wb_m = openpyxl.load_workbook(manager_plan_file, data_only=True)
        
        # 1A. Check for budget summary sheet
        summary_sheets = [s for s in wb_m.sheetnames if 'budget summary' in s.lower()]
        if summary_sheets:
            ws_bs = wb_m[summary_sheets[0]]
            for r in range(2, 12):
                p_raw = str(ws_bs.cell(r, 1).value or '').strip()
                if not p_raw or 'total' in p_raw.lower():
                    continue
                tot_b = float(ws_bs.cell(r, 2).value or 0)
                dig_b = float(ws_bs.cell(r, 3).value or 0)
                mkt_b = float(ws_bs.cell(r, 4).value or 0)
                manager_summary_budgets[p_raw] = {
                    'total': tot_b,
                    'paid_digital': dig_b,
                    'other_marketing': mkt_b
                }

        # 1B. Extract granular sub-source budgets & non-marketing budgets from tabs
        tab_p_map = {'OC33': 'On Cloud 33', 'TWOJ': 'Codename Sky Habitat', 'GG': 'Codename 10X in 10Y', 'SIITA': 'SIITA'}
        manager_extracted_budgets = []
        for tab, proj_name in tab_p_map.items():
            if tab not in wb_m.sheetnames:
                continue
            ws_m = wb_m[tab]
            curr_cat = "Marketing"
            proj_dig_sum = 0.0
            proj_mkt_sum = 0.0
            proj_cp = 0.0
            proj_ref = 0.0
            proj_sal = 0.0
            past_total_marketing = False
            
            for r in range(4, ws_m.max_row + 1):
                c1 = ws_m.cell(r, 1).value
                c2 = ws_m.cell(r, 2).value
                c1_str = str(c1 or '').strip()
                c2_str = str(c2 or '').strip()
                c1_l = c1_str.lower()
                c2_l = c2_str.lower()

                if 'total marketing' in c1_l or 'total marketing' in c2_l:
                    past_total_marketing = True
                    continue

                if any(k in c1_l for k in ['contribution of sales', 'source']) and r > 10:
                    break
                if 'contribution of sales' in c2_l:
                    break
                if 'grand total' in c1_l or 'total non marketing' in c1_l:
                    break

                if c1_str:
                    curr_cat = c1_str
                sub_src = c2_str
                spend = ws_m.cell(r, 11).value
                try: spend_val = float(spend)
                except: spend_val = 0.0

                # Check non-marketing rows
                if 'referral' in c2_l or 'referral' in c1_l:
                    proj_ref += spend_val
                    continue
                elif c2_l == 'cp' or c1_l == 'cp':
                    proj_cp += spend_val
                    continue
                elif any(k in c2_l or k in c1_l for k in ['salary', 'salaries', 'incentive']):
                    proj_sal += spend_val
                    continue

                if past_total_marketing:
                    continue

                if not sub_src or any(k in sub_src.lower() for k in ['overall', 'total', 'grand', 'source', 'summary', 'contribution']):
                    continue
                if re.match(r'^-?\d+(\.\d+)?$', sub_src):
                    continue

                if any(k in curr_cat.lower() or k in sub_src.lower() for k in ['3dm', 'aurum', 'meta', 'google', 'partner']):
                    proj_dig_sum += spend_val
                elif any(k in sub_src.lower() for k in ['hoarding', 'board', 'influencer', 'btl', 'event']):
                    proj_mkt_sum += spend_val

                manager_extracted_budgets.append({
                    'Month': target_month,
                    'Project': proj_name,
                    'Source_Category': curr_cat,
                    'Sub_Source': sub_src,
                    'Approved_Budget': spend_val
                })

            canon_match = None
            for k in manager_summary_budgets:
                if any(w in k.lower() for w in [tab.lower(), proj_name.lower().split()[0]]):
                    canon_match = k
                    break
            if canon_match:
                if proj_cp > 0: manager_summary_budgets[canon_match]['cp'] = proj_cp
                if proj_ref > 0: manager_summary_budgets[canon_match]['referral'] = proj_ref
                if proj_sal > 0: manager_summary_budgets[canon_match]['salaries'] = proj_sal
            else:
                manager_summary_budgets[proj_name] = {
                    'total': proj_dig_sum + proj_mkt_sum,
                    'paid_digital': proj_dig_sum,
                    'other_marketing': proj_mkt_sum,
                    'cp': proj_cp,
                    'referral': proj_ref,
                    'salaries': proj_sal
                }

        # Populate exec_budgets_lookup from manager_summary_budgets
        for p_raw, b_data in manager_summary_budgets.items():
            p_aliases = [p_raw.lower()]
            if 'cloud' in p_raw.lower() or 'oc33' in p_raw.lower():
                p_aliases.extend(['on cloud 33', 'oc33'])
            elif 'joy' in p_raw.lower() or 'habitat' in p_raw.lower() or 'twoj' in p_raw.lower() or 'sky' in p_raw.lower():
                p_aliases.extend(['the world of joy', 'codename sky habitat', 'twoj', 'sky habitat'])
            elif 'garland' in p_raw.lower() or '10x' in p_raw.lower() or 'gg' in p_raw.lower():
                p_aliases.extend(['green garland', 'codename 10x in 10y', 'gg', '10x in 10y'])
            elif 'siita' in p_raw.lower() or 'spring' in p_raw.lower():
                p_aliases.extend(['spring is in the air', 'siita'])
            elif 'nri' in p_raw.lower():
                p_aliases.extend(['nri'])

            entry = {
                'paid_digital': float(b_data.get('paid_digital') or 0),
                'other_marketing': float(b_data.get('other_marketing') or 0),
                'cp': float(b_data.get('cp') or 0),
                'referral': float(b_data.get('referral') or 0),
                'salaries': float(b_data.get('salaries') or 0)
            }
            for al in p_aliases:
                exec_budgets_lookup[al] = entry

        # Populate granular budget_lookup
        if manager_extracted_budgets:
            for b_item in manager_extracted_budgets:
                p_name = b_item['Project']
                s_sub = b_item['Sub_Source'].strip().lower()
                s_cat = b_item['Source_Category'].strip()
                norm_cat = normalize_agency(s_cat)
                s_sub_orig = b_item['Sub_Source'].strip()
                b_val = b_item['Approved_Budget']
                budget_lookup[(p_name, norm_cat, s_sub)] = b_val
                if (p_name, s_sub) not in budget_lookup:
                    budget_lookup[(p_name, s_sub)] = b_val
                category_lookup[(p_name, norm_cat, s_sub)] = (s_cat, s_sub_orig)
                category_lookup[(p_name, s_sub)] = (s_cat, s_sub_orig)

            print(f"   [OK] Loaded {len(manager_extracted_budgets)} source budgets & {len(manager_summary_budgets)} project envelopes from manager's plan.")

            # Sync to master input Excel file (Approved_Budgets)
            try:
                wb_inp = openpyxl.load_workbook(master_input_file)
                ws_ab = wb_inp['Approved_Budgets']
                existing_rows = {}
                for r in range(5, ws_ab.max_row + 1):
                    m_val = str(ws_ab.cell(r, 1).value or '').strip()
                    p_val = str(ws_ab.cell(r, 2).value or '').strip()
                    c_val = normalize_agency(str(ws_ab.cell(r, 3).value or '').strip())
                    s_val = str(ws_ab.cell(r, 4).value or '').strip().lower()
                    if m_val == target_month and p_val and s_val:
                        existing_rows[(p_val, c_val, s_val)] = r

                for b_item in manager_extracted_budgets:
                    p_name = b_item['Project']
                    s_sub = b_item['Sub_Source'].strip().lower()
                    norm_cat = normalize_agency(b_item['Source_Category'])
                    b_val = b_item['Approved_Budget']
                    if (p_name, norm_cat, s_sub) in existing_rows:
                        ws_ab.cell(existing_rows[(p_name, norm_cat, s_sub)], 5).value = b_val
                    else:
                        new_r = ws_ab.max_row + 1
                        ws_ab.cell(new_r, 1).value = target_month
                        ws_ab.cell(new_r, 2).value = p_name
                        ws_ab.cell(new_r, 3).value = b_item['Source_Category']
                        ws_ab.cell(new_r, 4).value = b_item['Sub_Source']
                        ws_ab.cell(new_r, 5).value = b_val
                        existing_rows[(p_name, norm_cat, s_sub)] = new_r
                wb_inp.save(master_input_file)
                print(f"   [OK] Auto-synced {len(manager_extracted_budgets)} budgets into '{os.path.basename(master_input_file)}'!")
            except Exception as e:
                print(f"   [NOTE] Master input file could not be auto-saved: {e}")

        # Auto-sync manager's project envelopes to Monthly_Budget_Input.xlsx
        try:
            high_level_file = os.path.join(script_dir, "..", "Monthly_Budget_Input.xlsx")
            if os.path.exists(high_level_file):
                wb_hl = openpyxl.load_workbook(high_level_file)
                ws_hl = wb_hl.active
                hl_rows = {}
                for r in range(5, ws_hl.max_row + 1):
                    m_val = str(ws_hl.cell(r, 1).value or '').strip()
                    p_val = str(ws_hl.cell(r, 2).value or '').strip().lower()
                    if m_val == target_month and p_val:
                        hl_rows[p_val] = r

                p_name_norm_map = {
                    'on cloud 33': 'On Cloud 33',
                    'the world of joy': 'The World of Joy',
                    'codename sky habitat': 'The World of Joy',
                    'sky habitat': 'The World of Joy',
                    'green garland': 'Green Garland',
                    'codename 10x in 10y': 'Green Garland',
                    '10x in 10y': 'Green Garland',
                    'spring is in the air': 'Spring Is In The Air',
                    'siita': 'Spring Is In The Air',
                }

                for p_raw, b_data in manager_summary_budgets.items():
                    canonical = p_name_norm_map.get(p_raw.lower().strip())
                    if not canonical: continue
                    r_idx = hl_rows.get(canonical.lower())
                    if r_idx:
                        ws_hl.cell(r_idx, 3).value = b_data.get('paid_digital', 0)
                        ws_hl.cell(r_idx, 4).value = b_data.get('other_marketing', 0)
                        if b_data.get('cp', 0) > 0: ws_hl.cell(r_idx, 6).value = b_data.get('cp', 0)
                        if b_data.get('referral', 0) > 0: ws_hl.cell(r_idx, 7).value = b_data.get('referral', 0)
                        if b_data.get('salaries', 0) > 0: ws_hl.cell(r_idx, 8).value = b_data.get('salaries', 0)
                        ws_hl.cell(r_idx, 10).value = f"Synced from Manager Media Plan ({os.path.basename(manager_plan_file)})"
                wb_hl.save(high_level_file)
                print(f"   [OK] Auto-synced manager's project budgets into 'Monthly_Budget_Input.xlsx'.")
        except Exception as e_hl:
            print(f"   [NOTE] Could not update 'Monthly_Budget_Input.xlsx': {e_hl}")

    except Exception as e:
        print(f"   [WARNING] Could not parse manager plan file: {e}")

# PRIORITY 2: If no manager plan found (or for projects not in manager plan), read from Monthly_Budget_Input.xlsx
high_level_file = os.path.join(script_dir, "..", "Monthly_Budget_Input.xlsx")
if os.path.exists(high_level_file):
    try:
        df_hl = pd.read_excel(high_level_file, header=3)
        df_hl_filtered = df_hl[df_hl['Month'] == target_month]
        for _, hl_row in df_hl_filtered.iterrows():
            p_raw = str(hl_row.get('Project', '')).strip()
            if not p_raw: continue
            p_aliases = [p_raw.lower()]
            if 'cloud' in p_raw.lower() or 'oc33' in p_raw.lower():
                p_aliases.extend(['on cloud 33', 'oc33'])
            elif 'joy' in p_raw.lower() or 'habitat' in p_raw.lower() or 'twoj' in p_raw.lower():
                p_aliases.extend(['the world of joy', 'codename sky habitat', 'twoj'])
            elif 'garland' in p_raw.lower() or '10x' in p_raw.lower() or 'gg' in p_raw.lower():
                p_aliases.extend(['green garland', 'codename 10x in 10y', 'gg'])
            elif 'siita' in p_raw.lower() or 'spring' in p_raw.lower():
                p_aliases.extend(['spring is in the air', 'siita'])

            # Only populate if not already provided by Priority 1 (manager plan)
            if not any(al in exec_budgets_lookup for al in p_aliases):
                b_dig = float(hl_row.get('Paid Digital Budget (Rs.)', 0) or 0)
                b_oth = float(hl_row.get('Other Marketing Budget (Rs.)', 0) or 0)
                b_cp = float(hl_row.get('Channel Partner (CP) Budget (Rs.)', 0) or 0)
                b_ref = float(hl_row.get('Referrals & Loyalty Budget (Rs.)', 0) or 0)
                b_sal = float(hl_row.get('Salaries & Incentives (Rs.)', 0) or 0)
                entry = {
                    'paid_digital': b_dig,
                    'other_marketing': b_oth,
                    'cp': b_cp,
                    'referral': b_ref,
                    'salaries': b_sal
                }
                for al in p_aliases:
                    exec_budgets_lookup[al] = entry
        if not manager_plan_file and exec_budgets_lookup:
            print(f"   [BUDGET PRIORITY 2: INPUT FILE] Loaded high-level budgets for {len(df_hl_filtered)} project(s) from 'Monthly_Budget_Input.xlsx'.")
    except Exception as e:
        print(f"   [NOTE] Could not read executive budgets from 'Monthly_Budget_Input.xlsx': {e}")

# PRIORITY 2B: Granular Approved Budgets from master_input_file (if not already set by manager plan)
try:
    df_budgets = pd.read_excel(master_input_file, sheet_name="Approved_Budgets", header=3)
    df_budgets_filtered = df_budgets[df_budgets['Month'] == target_month]
    for _, b_row in df_budgets_filtered.iterrows():
        p_name = str(b_row.get('Project', '')).strip()
        s_cat = str(b_row.get('Source_Category', '')).strip()
        norm_cat = normalize_agency(s_cat)
        s_sub_orig = str(b_row.get('Sub_Source', '')).strip()
        s_sub = s_sub_orig.lower()
        b_val = b_row.get('Approved_Budget (₹)', 0) or b_row.get('Approved_Budget (Rs. )', 0) or b_row.get('Approved_Budget', 0)
        try: b_val = float(b_val)
        except: b_val = 0.0
        if p_name and s_sub:
            if (p_name, norm_cat, s_sub) not in budget_lookup:
                budget_lookup[(p_name, norm_cat, s_sub)] = b_val
            if (p_name, s_sub) not in budget_lookup:
                budget_lookup[(p_name, s_sub)] = b_val
            if (p_name, norm_cat, s_sub) not in category_lookup:
                category_lookup[(p_name, norm_cat, s_sub)] = (s_cat, s_sub_orig)
            if (p_name, s_sub) not in category_lookup:
                category_lookup[(p_name, s_sub)] = (s_cat, s_sub_orig)
except Exception as e_ab:
    print(f"   [NOTE] Could not read Approved_Budgets sheet: {e_ab}")

# 2. Granular Lead Targets
lead_lookup = {}
try:
    df_leads = pd.read_excel(master_input_file, sheet_name="Lead_Targets", header=3)
    df_leads_filtered = df_leads[df_leads['Month'] == target_month]
    for _, l_row in df_leads_filtered.iterrows():
        p_name = str(l_row.get('Project', '')).strip()
        s_cat = str(l_row.get('Source_Category', '')).strip()
        s_sub_orig = str(l_row.get('Sub_Source', '')).strip()
        s_sub = s_sub_orig.lower()
        l_val = l_row.get('Target_Leads', 0)
        try: l_val = float(l_val)
        except: l_val = 0.0
        if p_name and s_sub and l_val > 0:
            lead_lookup[(p_name, s_sub)] = l_val
            if (p_name, s_sub) not in category_lookup:
                category_lookup[(p_name, s_sub)] = (s_cat, s_sub_orig)
except Exception as e:
    df_leads_filtered = pd.DataFrame()

# 3. Sales Targets
try:
    df_sales = pd.read_excel(master_input_file, sheet_name="Sales_Targets", header=3)
    df_sales_filtered = df_sales[df_sales['Month'] == target_month]
except Exception as e:
    df_sales_filtered = pd.DataFrame()

print(f"3. Loaded Inputs for {target_month}:")
print(f"   - Granular Budget items loaded : {len(budget_lookup)}")
print(f"   - Granular Lead Targets loaded : {len(lead_lookup)}")
print(f"   - Sales Targets rows loaded    : {len(df_sales_filtered)}")

# ==============================================================================
# STEP 5: LOAD MEDIA PLAN TEMPLATE & INJECT INPUTS + BENCHMARKS
# ==============================================================================
month_names = {
    "01": "January", "02": "February", "03": "March", "04": "April",
    "05": "May", "06": "June", "07": "July", "08": "August",
    "09": "September", "10": "October", "11": "November", "12": "December"
}
target_year = target_month.split("-")[0]
target_month_num = target_month.split("-")[1]
target_month_name = month_names.get(target_month_num, "October")
target_month_short = target_month_name[:3]

# Search for September template in 02_Media_Plans or Media Plans
if manager_plan_file and os.path.exists(manager_plan_file):
    template_file = manager_plan_file
    print(f"   Using manager's uploaded plan as projection base: {os.path.basename(template_file)}")
else:
    template_file = os.path.join(media_plans_dir, "2026-09 - Hyderabad Projects Monthly Media Plan - September '26 Approved.xlsx")
    if not os.path.exists(template_file):
        alt_mp = os.path.join(base_learning_dir, "Media Plans") if "02_Media_Plans" in media_plans_dir else os.path.join(base_learning_dir, "02_Media_Plans")
        template_file = os.path.join(alt_mp, "2026-09 - Hyderabad Projects Monthly Media Plan - September '26 Approved.xlsx")
if is_mmm_ts_mode:
    mmm_suffix = " Projected (MMM + Time Series).xlsx"
elif is_dl_mode:
    mmm_suffix = " Projected (Deep Learning).xlsx"
elif is_mmm_mode:
    mmm_suffix = " Projected (MMM).xlsx"
elif is_arima_mode:
    mmm_suffix = " Projected (ARIMA).xlsx"
elif is_xgb_mode:
    mmm_suffix = " Projected (XGBoost).xlsx"
else:
    mmm_suffix = " Projected.xlsx"
output_filename = f"{target_year}-{target_month_num} - Hyderabad Projects Monthly Media Plan - {target_month_name} {target_year}{mmm_suffix}"
production_output_path = os.path.join(projected_dir, output_filename)

print(f"\n4. Generating: {output_filename}...")
wb = openpyxl.load_workbook(template_file)

# Rename Summary sheets to Target Month
sales_summary_title = f"{target_month_short}'{target_year[-2:]} Sales Summary"
budget_summary_title = f"{target_month_short}'{target_year[-2:]} Budget Summary"

for s in list(wb.sheetnames):
    if 'sales summary' in s.lower() and s != sales_summary_title:
        wb[s].title = sales_summary_title
    elif 'budget summary' in s.lower() and s != budget_summary_title:
        wb[s].title = budget_summary_title

# Update month texts across all headers
for ws in wb.worksheets:
    for r in range(1, 10):
        for c in range(1, ws.max_column + 1):
            cell = ws.cell(r, c)
            val = cell.value
            if isinstance(val, str) and not val.startswith("="):
                for m_old in ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]:
                    if m_old in val and m_old != target_month_name:
                        val = val.replace(f"{m_old} '26", f"{target_month_name} '{target_year[-2:]}").replace(m_old, target_month_name)
                        safe_set_cell(ws, r, c, val)
                    m_short = m_old[:3]
                    if f"{m_short}'26" in val and m_short != target_month_short:
                        val = val.replace(f"{m_short}'26", f"{target_month_short}'{target_year[-2:]}")
                        safe_set_cell(ws, r, c, val)

tab_proj_map = {
    "OC33": "On Cloud 33",
    "TWOJ": "Codename Sky Habitat",
    "GG": "Codename 10X in 10Y",
    "SIITA": "SIITA"
}

project_key_rows = {}

# Inject Benchmarks & Budgets into Project Tabs + Auto-Equip New Sources
for tab_name, proj_name in tab_proj_map.items():
    if tab_name not in wb.sheetnames:
        continue
    ws = wb[tab_name]
    proj_bench = benchmarks.get(proj_name, {})
    
    print(f"   Injecting benchmarks & planning inputs into '{tab_name}' ({proj_name})...")
    
    matched_sources = set()
    
    # Pass 1: Existing Rows in Worksheet
    curr_agency = ""
    for r in range(4, ws.max_row + 1):
        s1 = ws.cell(r, 1).value
        s2 = ws.cell(r, 2).value
        if s1 and str(s1).strip():
            curr_agency = normalize_agency(str(s1).strip())
        sub_src_orig = str(s2).strip() if s2 is not None else ""
        sub_src = sub_src_orig.lower()
        if not sub_src or any(k in sub_src for k in ["overall", "total", "paid digital", "grand", "source", "summary"]):
            continue
            
        if (proj_name, curr_agency, sub_src) in budget_lookup or (proj_name, sub_src) in budget_lookup or (proj_name, sub_src) in lead_lookup:
            matched_sources.add(sub_src)
            
        ch_key = None
        if "google" in sub_src:
            ch_key = "Google Ads"
        elif "meta" in sub_src or "facebook" in sub_src or "instagram" in sub_src:
            ch_key = "Meta Ads"
        elif any(k in sub_src for k in ["99acres", "housing", "magicbricks", "portal", "partner", "partnership"]) or any(k in str(ws.cell(r, 1).value or '').lower() for k in ["aggregators", "partner"]):
            ch_key = "Portals & Aggregators"
            
        # Update Benchmarks: Agency-specific benchmark first, fallback to Channel benchmark
        bench_cpl = None
        data = None
        if ch_key:
            data = agency_benchmarks.get((proj_name, curr_agency, ch_key))
            if not data or (data.get('cpl', 0) == 0 and data.get('validity', 0) == 0):
                data = proj_bench.get(ch_key)

        if data:
            bench_cpl = data.get('cpl')
            current_cpl = ws.cell(r, 12).value
            if isinstance(current_cpl, (int, float)) and current_cpl > 0 and data.get('cpl', 0) > 0:
                safe_set_cell(ws, r, 12, round(float(data['cpl']), 0))
                
            current_vl = ws.cell(r, 5).value
            if isinstance(current_vl, (int, float)) and current_vl > 0 and data.get('validity', 0) > 0:
                safe_set_cell(ws, r, 5, round(float(data['validity']), 3))
                
            current_sv = ws.cell(r, 4).value
            if isinstance(current_sv, (int, float)) and current_sv > 0 and data.get('leads_to_sv', 0) > 0:
                safe_set_cell(ws, r, 4, round(float(data['leads_to_sv']), 3))
                
            current_close = ws.cell(r, 3).value
            if isinstance(current_close, (int, float)) and current_close > 0 and data.get('sv_to_sales', 0) > 0:
                safe_set_cell(ws, r, 3, round(float(data['sv_to_sales']), 3))
                
        # Determine planning action based on selected mode (agency-specific budget first)
        b_val = budget_lookup.get((proj_name, curr_agency, sub_src))
        if b_val is None:
            b_val = budget_lookup.get((proj_name, sub_src), 0.0)
        has_budget = (b_val is not None and b_val > 0)

        l_val = lead_lookup.get((proj_name, curr_agency, sub_src))
        if l_val is None:
            l_val = lead_lookup.get((proj_name, sub_src), 0.0)
        has_leads = (l_val is not None and l_val > 0)
        
        try:
            cpl_raw = float(ws.cell(r, 12).value)
        except (ValueError, TypeError):
            cpl_raw = 0.0

        # MODE 1: Budget-Driven
        if planning_mode == "Budget-Driven":
            if has_budget:
                safe_set_cell(ws, r, 11, float(b_val))

        # MODE 2: Lead-Driven
        elif planning_mode == "Lead-Driven":
            if has_leads:
                eff_cpl = bench_cpl or cpl_raw
                if eff_cpl > 0:
                    req_spend = round(l_val * eff_cpl, 0)
                    safe_set_cell(ws, r, 11, req_spend)
                    if not str(ws.cell(r, 10).value or "").startswith("="):
                        safe_set_cell(ws, r, 10, l_val)

        # MODE 3: Budget + Lead Targets (Constrained)
        elif "lead" in planning_mode.lower() and "budget" in planning_mode.lower():
            if has_budget and has_leads:
                implied_cpl = round(b_val / l_val, 0)
                safe_set_cell(ws, r, 11, float(b_val))
                safe_set_cell(ws, r, 12, implied_cpl)
                if not str(ws.cell(r, 10).value or "").startswith("="):
                    safe_set_cell(ws, r, 10, l_val)
                if bench_cpl and implied_cpl < bench_cpl * 0.85:
                    pct_diff = ((bench_cpl - implied_cpl) / bench_cpl) * 100
                    print(f"      [FEASIBILITY ALERT] {sub_src_orig}: Implied CPL Rs. {implied_cpl:,.0f} requires {pct_diff:.0f}% efficiency gain over benchmark Rs. {bench_cpl:,.0f}")
            elif has_budget:
                safe_set_cell(ws, r, 11, float(b_val))
            elif has_leads:
                eff_cpl = bench_cpl or cpl_raw
                if eff_cpl > 0:
                    safe_set_cell(ws, r, 11, round(l_val * eff_cpl, 0))

        # MODE 4: Budget + Sales Targets (Constrained)
        elif "sales" in planning_mode.lower() and "budget" in planning_mode.lower():
            if has_budget:
                safe_set_cell(ws, r, 11, float(b_val))

        # MODE 5: Sales-Driven
        elif planning_mode == "Sales-Driven":
            if has_budget:
                safe_set_cell(ws, r, 11, float(b_val))

    # Pass 2: AUTO-EQUIP ANY NEW SOURCES FROM INPUT SHEET
    proj_input_sources = set()
    for item in list(budget_lookup.keys()) + list(lead_lookup.keys()):
        p = item[0]
        s = item[-1]
        if p == proj_name and s:
            proj_input_sources.add(s)
            
    unmatched_sources = proj_input_sources - matched_sources
    unmatched_sources = [
        s for s in unmatched_sources 
        if not any(k in s for k in ["total", "grand", "overall", "source", "summary", "contribution"])
        and not re.match(r'^-?\d+(\.\d+)?$', s)
    ]
    
    if unmatched_sources:
        print(f"   [AUTO-EQUIP] Found {len(unmatched_sources)} new source(s) for '{proj_name}': {unmatched_sources}")
        for new_src in sorted(unmatched_sources):
            cat, orig_sub = category_lookup.get((proj_name, new_src), ("Marketing", new_src.title()))
            cat_lower = cat.lower()
            
            kr = get_project_key_rows(ws)
            if any(k in cat_lower for k in ["3dm", "aurum", "digital", "paid"]):
                ins_idx = kr.get('paid_digital', 11)
            elif any(k in cat_lower for k in ["others", "non marketing", "salary", "cp", "ba"]):
                ins_idx = kr.get('non_marketing', ws.max_row)
            else:
                ins_idx = kr.get('other_marketing', 20)
                
            ws.insert_rows(ins_idx)
            safe_set_cell(ws, ins_idx, 1, cat)
            safe_set_cell(ws, ins_idx, 2, orig_sub)
            
            # Benchmarks
            ch_key = "Meta Ads" if ("meta" in new_src or "facebook" in new_src) else ("Google Ads" if "google" in new_src else None)
            bench_data = proj_bench.get(ch_key, {}) if ch_key else {}
            
            sv_to_sales = round(float(bench_data.get('sv_to_sales', 0.05)), 3)
            leads_to_sv = round(float(bench_data.get('leads_to_sv', 0.04)), 3)
            validity = round(float(bench_data.get('validity', 0.85)), 3)
            default_cpl = round(float(bench_data.get('cpl', 1500 if "digital" in cat_lower else 5000)), 0)
            
            safe_set_cell(ws, ins_idx, 3, sv_to_sales)
            safe_set_cell(ws, ins_idx, 4, leads_to_sv)
            safe_set_cell(ws, ins_idx, 5, validity)
            safe_set_cell(ws, ins_idx, 6, f"=IFERROR(H{ins_idx}*C{ins_idx},0)")
            safe_set_cell(ws, ins_idx, 7, f"=IFERROR(F{ins_idx}*90%,0)")
            safe_set_cell(ws, ins_idx, 8, f"=IFERROR(J{ins_idx}*D{ins_idx},0)")
            safe_set_cell(ws, ins_idx, 9, f"=IFERROR(J{ins_idx}*E{ins_idx},0)")
            
            b_val = budget_lookup.get((proj_name, new_src), 0.0)
            l_val = lead_lookup.get((proj_name, new_src), 0.0)
            
            if l_val > 0 and b_val > 0:
                implied_cpl = round(b_val / l_val, 0)
                safe_set_cell(ws, ins_idx, 10, l_val)
                safe_set_cell(ws, ins_idx, 11, b_val)
                safe_set_cell(ws, ins_idx, 12, implied_cpl)
            elif l_val > 0:
                safe_set_cell(ws, ins_idx, 10, l_val)
                safe_set_cell(ws, ins_idx, 11, round(l_val * default_cpl, 0))
                safe_set_cell(ws, ins_idx, 12, default_cpl)
            elif b_val > 0:
                safe_set_cell(ws, ins_idx, 11, b_val)
                safe_set_cell(ws, ins_idx, 12, default_cpl)
                safe_set_cell(ws, ins_idx, 10, f"=K{ins_idx}/L{ins_idx}")
            else:
                safe_set_cell(ws, ins_idx, 11, 0)
                safe_set_cell(ws, ins_idx, 12, default_cpl)
                safe_set_cell(ws, ins_idx, 10, f"=K{ins_idx}/L{ins_idx}")
                
            safe_set_cell(ws, ins_idx, 13, f"=K{ins_idx}/H{ins_idx}")
            safe_set_cell(ws, ins_idx, 14, f"=K{ins_idx}/I{ins_idx}")
            
            # Refresh key rows after insertion
            kr_new = get_project_key_rows(ws)
            
            # Dynamically update the section sum formulas
            if 'paid_digital' in kr_new and kr_new['paid_digital'] > 4:
                ws.cell(kr_new['paid_digital'], 11).value = f"=SUM(K4:K{kr_new['paid_digital']-1})"
                ws.cell(kr_new['paid_digital'], 10).value = f"=SUM(J4:J{kr_new['paid_digital']-1})"
                ws.cell(kr_new['paid_digital'], 8).value = f"=SUM(H4:H{kr_new['paid_digital']-1})"
                ws.cell(kr_new['paid_digital'], 9).value = f"=SUM(I4:I{kr_new['paid_digital']-1})"
            
            if 'other_marketing' in kr_new and 'overall_digital' in kr_new:
                st_mkt = kr_new['overall_digital'] + 1
                end_mkt = kr_new['other_marketing'] - 1
                if end_mkt >= st_mkt:
                    ws.cell(kr_new['other_marketing'], 11).value = f"=SUM(K{st_mkt}:K{end_mkt})"
                    ws.cell(kr_new['other_marketing'], 10).value = f"=SUM(J{st_mkt}:J{end_mkt})"
                    ws.cell(kr_new['other_marketing'], 8).value = f"=SUM(H{st_mkt}:H{end_mkt})"
                    ws.cell(kr_new['other_marketing'], 9).value = f"=SUM(I{st_mkt}:I{end_mkt})"
                    
            if 'total_marketing' in kr_new and 'overall_digital' in kr_new and 'other_marketing' in kr_new:
                ws.cell(kr_new['total_marketing'], 11).value = f"=SUM(K{kr_new['overall_digital']},K{kr_new['other_marketing']})"
                ws.cell(kr_new['total_marketing'], 8).value = f"=SUM(H{kr_new['overall_digital']},H{kr_new['other_marketing']})"
                ws.cell(kr_new['total_marketing'], 9).value = f"=SUM(I{kr_new['overall_digital']},I{kr_new['other_marketing']})"
                
            if 'non_marketing' in kr_new and 'total_marketing' in kr_new:
                st_nm = kr_new['total_marketing'] + 1
                end_nm = kr_new['non_marketing'] - 1
                if end_nm >= st_nm:
                    ws.cell(kr_new['non_marketing'], 11).value = f"=SUM(K{st_nm}:K{end_nm})"
                    
            if 'grand_total' in kr_new and 'total_marketing' in kr_new and 'non_marketing' in kr_new:
                ws.cell(kr_new['grand_total'], 11).value = f"=SUM(K{kr_new['total_marketing']},K{kr_new['non_marketing']})"

            print(f"      -> Auto-equipped '{orig_sub}' in '{tab_name}' at row {ins_idx} (Budget: Rs. {b_val:,.0f}).")

    # Pass 3: DYNAMIC BUDGET & CHANNEL REBALANCING (EXECUTIVE INPUT & AI OPTIMIZATION)
    kr_curr = get_project_key_rows(ws)
    end_mkt_row = kr_curr.get('total_marketing', ws.max_row)
    paid_dig_row = kr_curr.get('paid_digital', 11)
    oth_mkt_row = kr_curr.get('other_marketing', 20)

    exec_b = exec_budgets_lookup.get(proj_name.lower()) or exec_budgets_lookup.get(tab_name.lower())
    
    # 3A. If Executive High-Level Non-Marketing Budgets exist, update CP, Referrals, Salaries
    if exec_b:
        if exec_b.get('cp', 0) > 0 and 'cp' in kr_curr:
            safe_set_cell(ws, kr_curr['cp'], 11, exec_b['cp'])
            print(f"      [EXECUTIVE BUDGET] Updated CP in '{tab_name}' -> Rs. {exec_b['cp']:,.0f}")
        if exec_b.get('referral', 0) > 0 and 'referral' in kr_curr:
            safe_set_cell(ws, kr_curr['referral'], 11, exec_b['referral'])
            print(f"      [EXECUTIVE BUDGET] Updated Referrals in '{tab_name}' -> Rs. {exec_b['referral']:,.0f}")
        if exec_b.get('salaries', 0) > 0 and 'salaries' in kr_curr:
            safe_set_cell(ws, kr_curr['salaries'], 11, exec_b['salaries'])
            print(f"      [EXECUTIVE BUDGET] Updated Salaries in '{tab_name}' -> Rs. {exec_b['salaries']:,.0f}")

    def _get_val(r_idx):
        v = ws.cell(r_idx, 11).value
        if isinstance(v, (int, float)): return float(v)
        if v and not str(v).strip().startswith('='):
            try: return float(v)
            except: return 0.0
        return 0.0

    # Identify Digital Rows (rows 4 to paid_dig_row - 1)
    digital_rows = []
    for r_p in range(4, paid_dig_row):
        if type(ws.cell(r_p, 11)).__name__ == "MergedCell": continue
        c1_v = str(ws.cell(r_p, 1).value or '').strip().lower()
        c2_v = str(ws.cell(r_p, 2).value or '').strip().lower()
        if not c2_v or any(k in (c1_v + ' ' + c2_v) for k in ["total", "overall", "grand", "source", "summary"]): continue
        digital_rows.append(r_p)

    # Identify Other Marketing Rows (rows overall_digital + 1 to oth_mkt_row - 1)
    st_oth = kr_curr.get('overall_digital', paid_dig_row) + 1
    other_mkt_rows = []
    for r_p in range(st_oth, oth_mkt_row):
        if type(ws.cell(r_p, 11)).__name__ == "MergedCell": continue
        c1_v = str(ws.cell(r_p, 1).value or '').strip().lower()
        c2_v = str(ws.cell(r_p, 2).value or '').strip().lower()
        if not c2_v or any(k in (c1_v + ' ' + c2_v) for k in ["total", "overall", "grand", "direct walkin", "walk-in", "rechurn", "database", "organic", "gbl"]): continue
        other_mkt_rows.append(r_p)

    # 3B. Rebalance Other Marketing (Offline: Hoardings, Influencer, BTL) if executive budget provided
    if exec_b and exec_b.get('other_marketing', 0) > 0 and other_mkt_rows:
        target_oth_spend = exec_b['other_marketing']
        curr_oth_spend = sum(_get_val(r) for r in other_mkt_rows)
        assigned_oth = 0
        largest_oth_row = other_mkt_rows[0]
        largest_oth_val = -1
        for r_p in other_mkt_rows:
            old_sp = _get_val(r_p)
            if curr_oth_spend > 0:
                new_sp = round(target_oth_spend * (old_sp / curr_oth_spend), 0)
            else:
                new_sp = round(target_oth_spend / len(other_mkt_rows), 0)
            safe_set_cell(ws, r_p, 11, new_sp)
            assigned_oth += new_sp
            if new_sp > largest_oth_val:
                largest_oth_val = new_sp
                largest_oth_row = r_p
        diff_oth = round(target_oth_spend - assigned_oth, 0)
        if diff_oth != 0:
            safe_set_cell(ws, largest_oth_row, 11, _get_val(largest_oth_row) + diff_oth)
        print(f"      [EXECUTIVE BUDGET] Rebalanced Other Marketing in '{tab_name}' -> Rs. {target_oth_spend:,.0f}")

    # 3C. Rebalance Paid Digital (Meta, Google, Partnerships)
    # Determine target digital budget: from executive input if present, else maintain current total
    curr_digital_sum = sum(_get_val(r) for r in digital_rows)
    target_digital_spend = exec_b['paid_digital'] if (exec_b and exec_b.get('paid_digital', 0) > 0) else curr_digital_sum

    if target_digital_spend > 0 and digital_rows:
        if (is_dl_mode and dl_results) or (is_mmm_mode and mmm_results) or (is_arima_mode and arima_results) or (is_xgb_mode and xgb_results) or (is_mmm_ts_mode and mmm_ts_results):
            if is_mmm_ts_mode and mmm_ts_results:
                allocations = mmm_ts_results.get('channel_allocations', {})
                mode_tag = "MMM + TIME SERIES"
            elif is_dl_mode and dl_results:
                allocations = dl_results.get('channel_allocations', {})
                mode_tag = "DEEP LEARNING"
            elif is_mmm_mode and mmm_results:
                allocations = mmm_results.get('channel_allocations', {})
                mode_tag = "MERIDIAN MMM"
            elif is_arima_mode and arima_results:
                allocations = arima_results.get('channel_allocations', {})
                mode_tag = "ARIMA TIME SERIES"
            else:
                allocations = xgb_results.get('channel_allocations', {})
                mode_tag = "XGBOOST"

            # Group digital rows by channel: distinguish variable performance channels (Google, Meta) vs fixed Partnerships / Portals
            partnership_rows = []
            variable_dig_rows_by_channel = {}
            for r_p in digital_rows:
                sub_src = str(ws.cell(r_p, 2).value or '').strip().lower()
                c1_src = str(ws.cell(r_p, 1).value or '').strip().lower()
                if any(k in (sub_src + ' ' + c1_src) for k in ["partner", "partnership", "aggregat", "99acres", "housing", "magicbricks"]):
                    partnership_rows.append(r_p)
                elif "google" in sub_src:
                    variable_dig_rows_by_channel.setdefault("Google Ads", []).append(r_p)
                elif any(k in sub_src for k in ["meta", "facebook", "instagram"]):
                    variable_dig_rows_by_channel.setdefault("Meta Ads", []).append(r_p)
                else:
                    variable_dig_rows_by_channel.setdefault("Other Digital", []).append(r_p)

            # 1. Preserve Partnerships / Portals at their approved baseline budget
            assigned_part = 0
            for r_p in partnership_rows:
                sub_src = str(ws.cell(r_p, 2).value or '').strip().lower()
                curr_ag = normalize_agency(str(ws.cell(r_p, 1).value or '').strip())
                b_val = budget_lookup.get((proj_name, curr_ag, sub_src))
                if b_val is None:
                    b_val = budget_lookup.get((proj_name, sub_src))
                if b_val is not None and b_val > 0:
                    part_sp = round(float(b_val), 0)
                else:
                    part_sp = round(_get_val(r_p), 0)
                safe_set_cell(ws, r_p, 11, part_sp)
                assigned_part += part_sp

            # 2. Variable Digital Spend (Google & Meta) optimized by Deep Learning / MMM
            target_var_spend = max(0.0, target_digital_spend - assigned_part)
            active_ch = [ch for ch in variable_dig_rows_by_channel.keys() if ch in allocations]
            tot_w = sum(allocations[ch].get('pct_share', 0) for ch in active_ch)
            if tot_w <= 0: tot_w = 1.0

            assigned_var = 0
            largest_var_row = None
            largest_var_val = -1

            for ch in active_ch:
                rows = variable_dig_rows_by_channel[ch]
                norm_share = allocations[ch]['pct_share'] / tot_w
                target_grp = round(target_var_spend * norm_share, 0)
                curr_grp = sum(_get_val(r) for r in rows)
                for r_p in rows:
                    old_sp = _get_val(r_p)
                    if curr_grp > 0: new_sp = round(target_grp * (old_sp / curr_grp), 0)
                    else: new_sp = round(target_grp / len(rows), 0)
                    safe_set_cell(ws, r_p, 11, new_sp)
                    assigned_var += new_sp
                    if new_sp > largest_var_val:
                        largest_var_val = new_sp
                        largest_var_row = r_p

            diff_var = round(target_var_spend - assigned_var, 0)
            if diff_var != 0 and largest_var_row:
                safe_set_cell(ws, largest_var_row, 11, _get_val(largest_var_row) + diff_var)

            print(f"      [{mode_tag} REBALANCE] Allocated Paid Digital (Rs. {target_digital_spend:,.0f}) in '{tab_name}' to best channels...")
        elif exec_b and exec_b.get('paid_digital', 0) > 0:
            # Weighted Average mode with executive budget
            assigned_dig = 0
            largest_dig_row = digital_rows[0]
            largest_dig_val = -1
            for r_p in digital_rows:
                old_sp = _get_val(r_p)
                if curr_digital_sum > 0: new_sp = round(target_digital_spend * (old_sp / curr_digital_sum), 0)
                else: new_sp = round(target_digital_spend / len(digital_rows), 0)
                safe_set_cell(ws, r_p, 11, new_sp)
                assigned_dig += new_sp
                if new_sp > largest_dig_val:
                    largest_dig_val = new_sp
                    largest_dig_row = r_p
            diff_dig = round(target_digital_spend - assigned_dig, 0)
            if diff_dig != 0:
                safe_set_cell(ws, largest_dig_row, 11, _get_val(largest_dig_row) + diff_dig)
            print(f"      [EXECUTIVE BUDGET] Scaled Paid Digital in '{tab_name}' -> Rs. {target_digital_spend:,.0f}")

    project_key_rows[tab_name] = get_project_key_rows(ws)

print(f"\n5. Synchronizing Summary Sheets using Dynamic Key Rows...")
for p, kr in project_key_rows.items():
    print(f"   - {p} key rows: Digital={kr.get('overall_digital')}, Mkt={kr.get('other_marketing')}, TotMkt={kr.get('total_marketing')}, DW={kr.get('direct_walkin')}")

# ==============================================================================
# SYNCHRONIZE ALL 4 SUMMARY SHEETS
# ==============================================================================
# 1. Update Sales Summary
if sales_summary_title in wb.sheetnames:
    ws = wb[sales_summary_title]
    safe_set_cell(ws, 1, 1, "Project Name")
    
    sales_proj_rows = [
        (3, "TWOJ"),
        (4, "OC33"),
        (5, "GG"),
        (6, "SIITA")
    ]
    for r_idx, tab in sales_proj_rows:
        kr = project_key_rows.get(tab, {})
        r_dig = kr.get('overall_digital', 15)
        r_mkt = kr.get('other_marketing', 23)
        r_ba = kr.get('referrals', 25)
        r_cp = kr.get('cp', 26)
        
        safe_set_cell(ws, r_idx, 2, f"='{tab}'!G{r_dig}")
        safe_set_cell(ws, r_idx, 3, f"=B{r_idx}/$J${r_idx}")
        safe_set_cell(ws, r_idx, 4, f"='{tab}'!G{r_mkt}")
        safe_set_cell(ws, r_idx, 5, f"=D{r_idx}/$J${r_idx}")
        safe_set_cell(ws, r_idx, 6, f"='{tab}'!G{r_ba}")
        safe_set_cell(ws, r_idx, 7, f"=F{r_idx}/$J${r_idx}")
        safe_set_cell(ws, r_idx, 8, f"='{tab}'!G{r_cp}")
        safe_set_cell(ws, r_idx, 9, f"=H{r_idx}/$J${r_idx}")
        safe_set_cell(ws, r_idx, 10, f"=SUM(B{r_idx},D{r_idx},F{r_idx},H{r_idx})")

    # Row 7: Grand Total
    safe_set_cell(ws, 7, 2, "=SUM(B3:B6)")
    safe_set_cell(ws, 7, 3, "=B7/$J$7")
    safe_set_cell(ws, 7, 4, "=SUM(D3:D6)")
    safe_set_cell(ws, 7, 5, "=D7/$J$7")
    safe_set_cell(ws, 7, 6, "=SUM(F3:F6)")
    safe_set_cell(ws, 7, 7, "=F7/$J$7")
    safe_set_cell(ws, 7, 8, "=SUM(H3:H6)")
    safe_set_cell(ws, 7, 9, "=H7/$J$7")
    safe_set_cell(ws, 7, 10, "=SUM(J3:J6)")
    print(f"   [OK] '{sales_summary_title}' formulas synchronized.")

# 2. Update Budget Summary
if budget_summary_title in wb.sheetnames:
    ws = wb[budget_summary_title]
    safe_set_cell(ws, 1, 2, f"Total Budget for {target_month_name} '{target_year[-2:]}")
    safe_set_cell(ws, 1, 3, f"Digital Budget for {target_month_name} '{target_year[-2:]}")
    safe_set_cell(ws, 1, 4, f"Marketing Budget for {target_month_name} '{target_year[-2:]}")
    
    budget_proj_rows = [
        (2, "TWOJ", "E4"),
        (3, "OC33", "E5"),
        (4, "GG", "E6"),
        (5, "SIITA", "E7"),
    ]
    for r_idx, tab, psv_ref in budget_proj_rows:
        kr = project_key_rows.get(tab, {})
        r_dig = kr.get('overall_digital', 15)
        r_mkt = kr.get('other_marketing', 23)
        r_paid = kr.get('paid_digital', 11)
        r_dw = kr.get('direct_walkin', 22)
        r_tot_mkt = kr.get('total_marketing', 24)
        
        safe_set_cell(ws, r_idx, 2, f"=SUM(C{r_idx}:D{r_idx})")
        safe_set_cell(ws, r_idx, 3, f"='{tab}'!K{r_dig}")
        safe_set_cell(ws, r_idx, 4, f"='{tab}'!K{r_mkt}")
        safe_set_cell(ws, r_idx, 5, f"='{tab}'!J{r_paid}")
        safe_set_cell(ws, r_idx, 6, f"='Presales SV Target'!{psv_ref}")
        safe_set_cell(ws, r_idx, 7, f"=F{r_idx}+'{tab}'!H{r_dw}")
        safe_set_cell(ws, r_idx, 8, f"='{tab}'!G{r_tot_mkt}")

    # Row 6: NRI
    safe_set_cell(ws, 6, 2, "=SUM(C6:D6)")
    safe_set_cell(ws, 6, 3, "=NRI!I16")
    safe_set_cell(ws, 6, 4, 0)
    safe_set_cell(ws, 6, 5, "=NRI!H16")
    safe_set_cell(ws, 6, 6, "-")
    safe_set_cell(ws, 6, 7, "-")
    safe_set_cell(ws, 6, 8, "=NRI!F21")

    # Row 7: Grand Total
    safe_set_cell(ws, 7, 2, "=SUM(B2:B6)")
    safe_set_cell(ws, 7, 3, "=SUM(C2:C6)")
    safe_set_cell(ws, 7, 4, "=SUM(D2:D6)")
    safe_set_cell(ws, 7, 5, "=SUM(E2:E6)")
    safe_set_cell(ws, 7, 6, "=SUM(F2:F5)")
    safe_set_cell(ws, 7, 7, "=SUM(G2:G5)")
    safe_set_cell(ws, 7, 8, "=SUM(H2:H6)")
    print(f"   [OK] '{budget_summary_title}' formulas synchronized.")

# 3. Update Presales SV Target
if "Presales SV Target" in wb.sheetnames:
    ws = wb["Presales SV Target"]
    safe_set_cell(ws, 1, 1, f"Digital Marketing Plan Summary - {target_month_name} '{target_year[-2:]}")
    
    budget_ref = f"'{target_month_short}''{target_year[-2:]} Budget Summary'"
    
    psv_rows = [
        (4, "TWOJ", "E2"),
        (5, "OC33", "E3"),
        (6, "GG", "E4"),
        (7, "SIITA", "E5"),
    ]
    for r_idx, tab, b_ref in psv_rows:
        kr = project_key_rows.get(tab, {})
        r_paid = kr.get('paid_digital', 11)
        r_rec = kr.get('rechurn', 14)
        r_mkt = kr.get('other_marketing', 23)
        r_dw = kr.get('direct_walkin', 22)
        
        safe_set_cell(ws, r_idx, 2, f"={budget_ref}!{b_ref}")
        safe_set_cell(ws, r_idx, 3, f"=SUM('{tab}'!H{r_paid},'{tab}'!H{r_rec},'{tab}'!H{r_mkt})-'{tab}'!H{r_dw}")
        safe_set_cell(ws, r_idx, 4, f"='{tab}'!H{r_rec}")
        safe_set_cell(ws, r_idx, 5, f"=SUM(C{r_idx}:D{r_idx})")

    # Row 8: Grand Total
    safe_set_cell(ws, 8, 2, "=SUM(B4:B7)")
    safe_set_cell(ws, 8, 3, "=SUM(C4:C7)")
    safe_set_cell(ws, 8, 4, "=SUM(D4:D7)")
    safe_set_cell(ws, 8, 5, "=SUM(E4:E7)")
    print(f"   [OK] 'Presales SV Target' formulas synchronized.")

# 4. Update Agency Wise
if "Agency Wise" in wb.sheetnames:
    ws = wb["Agency Wise"]
    safe_set_cell(ws, 1, 1, f"Digital Marketing Plan Summary - {target_month_name} '{target_year[-2:]}")
    
    # OC33: 3DM
    safe_set_cell(ws, 3, 4, "=SUM('OC33'!K4:K6)")
    safe_set_cell(ws, 3, 5, "=SUM('OC33'!J4:J6)")
    safe_set_cell(ws, 3, 6, "=IFERROR(D3/E3,0)")
    safe_set_cell(ws, 3, 7, "=SUM('OC33'!I4:I6)")
    safe_set_cell(ws, 3, 8, "=IFERROR(G3/E3,0)")
    safe_set_cell(ws, 3, 9, "=IFERROR(SUM('OC33'!H4:H6)/G3,0)")
    
    # OC33: Aurum
    safe_set_cell(ws, 5, 4, "=SUM('OC33'!K7:K9)")
    safe_set_cell(ws, 5, 5, "=SUM('OC33'!J7:J9)")
    safe_set_cell(ws, 5, 6, "=IFERROR(D5/E5,0)")
    safe_set_cell(ws, 5, 7, "=SUM('OC33'!I7:I9)")
    safe_set_cell(ws, 5, 8, "=IFERROR(G5/E5,0)")
    
    # OC33: Organic
    kr_oc = project_key_rows.get('OC33', {})
    r_org_oc = kr_oc.get('organic', 12)
    safe_set_cell(ws, 7, 4, f"='OC33'!K{r_org_oc}")
    safe_set_cell(ws, 7, 5, f"='OC33'!J{r_org_oc}")
    safe_set_cell(ws, 7, 6, "=IFERROR(D7/E7,0)")
    safe_set_cell(ws, 7, 7, f"='OC33'!I{r_org_oc}")
    safe_set_cell(ws, 7, 8, "=IFERROR(G7/E7,0)")

    # TWOJ: 3DM
    safe_set_cell(ws, 8, 4, "=SUM(TWOJ!K4:K6)")
    safe_set_cell(ws, 8, 5, "=SUM(TWOJ!J4:J6)")
    safe_set_cell(ws, 8, 6, "=IFERROR(D8/E8,0)")
    safe_set_cell(ws, 8, 7, "=SUM(TWOJ!I4:I6)")
    safe_set_cell(ws, 8, 8, "=IFERROR(G8/E8,0)")
    safe_set_cell(ws, 8, 9, "=IFERROR(SUM(TWOJ!H4:H6)/G8,0)")

    # TWOJ: Aurum
    safe_set_cell(ws, 10, 4, "=SUM(TWOJ!K7:K9)")
    safe_set_cell(ws, 10, 5, "=SUM(TWOJ!J7:J9)")
    safe_set_cell(ws, 10, 6, "=IFERROR(D10/E10,0)")
    safe_set_cell(ws, 10, 7, "=SUM(TWOJ!I7:I9)")
    safe_set_cell(ws, 10, 8, "=IFERROR(G10/E10,0)")

    # TWOJ: Organic
    kr_twoj = project_key_rows.get('TWOJ', {})
    r_org_twoj = kr_twoj.get('organic', 12)
    safe_set_cell(ws, 12, 4, f"=TWOJ!K{r_org_twoj}")
    safe_set_cell(ws, 12, 5, f"=TWOJ!J{r_org_twoj}")
    safe_set_cell(ws, 12, 6, "=IFERROR(D12/E12,0)")
    safe_set_cell(ws, 12, 7, f"=TWOJ!I{r_org_twoj}")
    safe_set_cell(ws, 12, 8, "=IFERROR(G12/E12,0)")

    # GG: 3DM
    safe_set_cell(ws, 13, 4, "=SUM(GG!K4:K6)")
    safe_set_cell(ws, 13, 5, "=SUM(GG!J4:J6)")
    safe_set_cell(ws, 13, 6, "=IFERROR(D13/E13,0)")
    safe_set_cell(ws, 13, 7, "=SUM(GG!I4:I6)")
    safe_set_cell(ws, 13, 8, "=IFERROR(G13/E13,0)")
    safe_set_cell(ws, 13, 9, "=IFERROR(SUM(GG!H4:H6)/G13,0)")

    # GG: Aurum
    safe_set_cell(ws, 15, 4, "=SUM(GG!K7:K9)")
    safe_set_cell(ws, 15, 5, "=SUM(GG!J7:J9)")
    safe_set_cell(ws, 15, 6, "=IFERROR(D15/E15,0)")
    safe_set_cell(ws, 15, 7, "=SUM(GG!I7:I9)")
    safe_set_cell(ws, 15, 8, "=IFERROR(G15/E15,0)")

    # GG: Organic
    kr_gg = project_key_rows.get('GG', {})
    r_org_gg = kr_gg.get('organic', 12)
    safe_set_cell(ws, 17, 4, f"=GG!K{r_org_gg}")
    safe_set_cell(ws, 17, 5, f"=GG!J{r_org_gg}")
    safe_set_cell(ws, 17, 6, "=IFERROR(D17/E17,0)")
    safe_set_cell(ws, 17, 7, f"=GG!I{r_org_gg}")
    safe_set_cell(ws, 17, 8, "=IFERROR(G17/E17,0)")

    # SIITA: Aurum
    safe_set_cell(ws, 19, 4, "=SUM(SIITA!K4:K8)")
    safe_set_cell(ws, 19, 5, "=SUM(SIITA!J4:J8)")
    safe_set_cell(ws, 19, 6, "=IFERROR(D19/E19,0)")
    safe_set_cell(ws, 19, 7, "=SUM(SIITA!I4:I8)")
    safe_set_cell(ws, 19, 8, "=IFERROR(G19/E19,0)")
    safe_set_cell(ws, 19, 9, "=IFERROR(SUM(SIITA!H4:H8)/G19,0)")

    # SIITA: Organic
    kr_siita = project_key_rows.get('SIITA', {})
    r_org_siita = kr_siita.get('organic', 10)
    safe_set_cell(ws, 21, 4, f"=SIITA!K{r_org_siita}")
    safe_set_cell(ws, 21, 5, f"=SIITA!J{r_org_siita}")
    safe_set_cell(ws, 21, 6, "=IFERROR(D21/E21,0)")
    safe_set_cell(ws, 21, 7, f"=SIITA!I{r_org_siita}")
    safe_set_cell(ws, 21, 8, "=IFERROR(G21/E21,0)")
    print(f"   [OK] 'Agency Wise' formulas synchronized.")

# ==============================================================================
# STEP 7: SAVE WORKBOOK & PRE-CALCULATE CACHED VALUES VIA EXCEL COM
# ==============================================================================
def safe_save(workbook, target_path):
    try:
        workbook.save(target_path)
        print(f"[OK] Saved: {target_path}")
        return target_path
    except PermissionError:
        timestamp = datetime.datetime.now().strftime("%H%M%S")
        dir_name = os.path.dirname(target_path)
        base_name, ext = os.path.splitext(os.path.basename(target_path))
        fallback = os.path.join(dir_name, f"{base_name}_{timestamp}{ext}")
        print(f"\n[NOTICE] '{os.path.basename(target_path)}' is open in Excel! Saving to fallback: {os.path.basename(fallback)}")
        workbook.save(fallback)
        return fallback

final_file = safe_save(wb, production_output_path)

# Automatically recalculate all formula values using Excel COM so all sheets render instantly
try:
    import win32com.client as win32
    excel_app = win32.DispatchEx('Excel.Application')
    excel_app.Visible = False
    excel_app.DisplayAlerts = False
    wb_com = excel_app.Workbooks.Open(os.path.abspath(final_file))
    excel_app.CalculateFullRebuild()
    wb_com.Save()
    wb_com.Close(False)
    excel_app.Quit()
    print("[OK] Recalculated full rebuild and saved cached values via Excel COM!")
except Exception as e:
    print(f"[NOTICE] Excel COM auto-recalculation skipped ({e}). Values will calculate on open.")

print("\n" + "="*85)
if is_mmm_ts_mode:
    model_desc = "Hybrid MMM Budget Allocation + Time Series Funnel & Sales Forecasting"
elif is_dl_mode:
    model_desc = "Deep Learning Neural Network (TensorFlow/Keras)"
elif is_mmm_mode:
    model_desc = "Google Meridian Bayesian MMM"
elif is_arima_mode:
    model_desc = "ARIMA / SARIMA Time Series Forecasting Model"
elif is_xgb_mode:
    model_desc = "XGBoost Gradient Boosted Trees Model"
else:
    model_desc = "Standard 3-Month Weighted Average"
print(f"SUCCESS: Monthly Media Plan for {target_month_name} {target_year} ({model_desc}) generated & synchronized!")
print(f"File Location:\n{final_file}")
print("="*85)
