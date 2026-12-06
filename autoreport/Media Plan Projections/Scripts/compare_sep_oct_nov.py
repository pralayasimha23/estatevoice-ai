import openpyxl
import os
import glob
import numpy as np
import pandas as pd

tab_map = {
    'On Cloud 33': 'OC33',
    'Codename Sky Habitat': 'TWOJ',
    'Codename 10X in 10Y': 'GG',
    'SIITA': 'SIITA'
}
all_tabs = ['OC33', 'TWOJ', 'GG', 'SIITA']

def read_actuals(report_path):
    if not report_path or not os.path.exists(report_path):
        return None
    wb = openpyxl.load_workbook(report_path, data_only=True)
    res = {}
    for sheet, short_name in tab_map.items():
        if sheet not in wb.sheetnames:
            continue
        ws = wb[sheet]
        sp, ld, vl, sv, sl = 0, 0, 0, 0, 0
        for r in range(3, ws.max_row + 1):
            s_src = str(ws.cell(r, 1).value or '').strip()
            sub = str(ws.cell(r, 2).value or '').strip()
            if not s_src and not sub:
                continue
            if any(k in (s_src + sub).lower() for k in ['total', 'grand', 'contribution', 'salary', 'salaries', 'incentive', 'cp', 'referral', 'brokerage']):
                continue
            sp += float(ws.cell(r, 12).value or 0)
            ld += float(ws.cell(r, 9).value or 0)
            vl += float(ws.cell(r, 10).value or 0)
            sv += float(ws.cell(r, 15).value or 0)
            sl += float(ws.cell(r, 16).value or 0)
        res[short_name] = {'spend': sp, 'leads': ld, 'valid_leads': vl, 'sv': sv, 'sales': sl}
    return res

def read_plan(plan_path):
    if not plan_path or not os.path.exists(plan_path):
        return None
    wb = openpyxl.load_workbook(plan_path, data_only=True)
    res = {}
    for p_name, tab in tab_map.items():
        if tab not in wb.sheetnames:
            continue
        ws = wb[tab]
        tot_mkt_row = 24
        for r in range(1, ws.max_row + 1):
            c1 = str(ws.cell(r, 1).value or '').strip().lower()
            if 'total marketing' in c1:
                tot_mkt_row = r
                break
        sp = float(ws.cell(tot_mkt_row, 11).value or 0)
        ld = float(ws.cell(tot_mkt_row, 10).value or 0)
        vl = float(ws.cell(tot_mkt_row, 9).value or 0)
        sv = float(ws.cell(tot_mkt_row, 8).value or 0)
        sl = float(ws.cell(tot_mkt_row, 6).value or 0)
        res[tab] = {'spend': sp, 'leads': ld, 'valid_leads': vl, 'sv': sv, 'sales': sl}
    return res

def find_file(directory, pattern):
    matches = glob.glob(os.path.join(directory, pattern))
    return matches[0] if matches else None

base_plans = r"D:\autoreport\autoreport\Media Plans\Projected Media Plans"
base_reports = r"D:\autoreport\autoreport\Monthly Reports"

months_eval = [
    ('September 2026',
     find_file(base_reports, "*2026-09*.xlsx"),
     find_file(base_plans, "*2026-09*Projected.xlsx"),
     find_file(base_plans, "*2026-09*Projected (MMM).xlsx"),
     find_file(base_plans, "*2026-09*Projected (Deep Learning)*.xlsx"),
     find_file(base_plans, "*2026-09*Projected (ARIMA)*.xlsx"),
     find_file(base_plans, "*2026-09*Projected (XGBoost)*.xlsx"),
     find_file(base_plans, "*2026-09*Projected (MMM + Time Series)*.xlsx")
    ),
    ('October 2026',
     find_file(base_reports, "*2026-10*.xlsx"),
     find_file(base_plans, "*2026-10*Projected.xlsx"),
     find_file(base_plans, "*2026-10*Projected (MMM).xlsx"),
     find_file(base_plans, "*2026-10*Projected (Deep Learning)*.xlsx"),
     find_file(base_plans, "*2026-10*Projected (ARIMA)*.xlsx"),
     find_file(base_plans, "*2026-10*Projected (XGBoost)*.xlsx"),
     find_file(base_plans, "*2026-10*Projected (MMM + Time Series)*.xlsx")
    ),
    ('November 2026 (MTD Day 14 Actuals)',
     find_file(base_reports, "*2026-11*.xlsx"),
     find_file(base_plans, "*2026-11*Projected.xlsx"),
     find_file(base_plans, "*2026-11*Projected (MMM).xlsx"),
     find_file(base_plans, "*2026-11*Projected (Deep Learning)*.xlsx"),
     find_file(base_plans, "*2026-11*Projected (ARIMA)*.xlsx"),
     find_file(base_plans, "*2026-11*Projected (XGBoost)*.xlsx"),
     find_file(base_plans, "*2026-11*Projected (MMM + Time Series)*.xlsx")
    )
]

metrics = [
    ('spend', 'Spend (Rs.)'),
    ('leads', 'Total Leads'),
    ('valid_leads', 'Valid Leads'),
    ('sv', 'Site Visits (SV)'),
    ('sales', 'Sales Units')
]

model_keys = ['Weighted Avg', 'Google Meridian', 'Deep Learning', 'ARIMA Forecaster', 'XGBoost Planner', 'MMM + Time Series']

print("="*120)
print("  MULTI-MODEL BENCHMARK FOR SEPTEMBER, OCTOBER & NOVEMBER 2026")
print("  Including New: Hybrid MMM Budget Allocation + Time Series Funnel Forecasting")
print("="*120)

for m_label, p_act, p_wgt, p_mmm, p_dl, p_arima, p_xgb, p_hybrid in months_eval:
    print("\n" + "#"*120)
    print(f"  TARGET EVALUATION MONTH: {m_label.upper()}")
    print("#"*120)
    
    act = read_actuals(p_act)
    mods = {
        'Weighted Avg': read_plan(p_wgt),
        'Google Meridian': read_plan(p_mmm),
        'Deep Learning': read_plan(p_dl),
        'ARIMA Forecaster': read_plan(p_arima),
        'XGBoost Planner': read_plan(p_xgb),
        'MMM + Time Series': read_plan(p_hybrid)
    }
    
    tot_act = {k: sum(act[p][k] for p in all_tabs if p in act) for k, _ in metrics}
    print(f"\nACTUAL PERFORMANCE: Spend: Rs.{tot_act['spend']:>12,.0f} | Leads: {tot_act['leads']:>8,.0f} | Valid: {tot_act['valid_leads']:>6,.0f} | SV: {tot_act['sv']:>5,.0f} | Sales: {tot_act['sales']:>4.1f}")
    
    # Table header
    header = f"{'Model Architecture':<22} | {'Spend (Rs.)':>15} | {'Leads':>8} | {'Valid Leads':>11} | {'SV':>6} | {'Sales':>6} | {'Avg MAPE':>9}"
    print("-" * len(header))
    print(header)
    print("-" * len(header))
    
    model_scores = {}
    for m_name, plan in mods.items():
        if not plan:
            print(f"{m_name:<22} | {'[NOT RUN FOR THIS MONTH]':^65}")
            continue
        tot_p = {k: sum(plan[p][k] for p in all_tabs if p in plan) for k, _ in metrics}
        
        mapes = []
        for k, _ in metrics:
            a = tot_act[k]
            p = tot_p[k]
            if a > 0:
                err = abs(p - a) / a * 100
                mapes.append(err)
        avg_m = np.mean(mapes) if mapes else 0.0
        model_scores[m_name] = avg_m
        
        print(f"{m_name:<22} | Rs.{tot_p['spend']:>12,.0f} | {tot_p['leads']:>8,.0f} | {tot_p['valid_leads']:>11,.0f} | {tot_p['sv']:>6,.0f} | {tot_p['sales']:>6.1f} | {avg_m:>8.1f}%")

    print("-" * len(header))
    if model_scores:
        best_m = min(model_scores, key=model_scores.get)
        print(f"⭐ Winner for {m_label}: {best_m} (Average Error: {model_scores[best_m]:.1f}%)")

print("\n" + "="*120)
print("  EVALUATION FINISHED")
print("="*120)
