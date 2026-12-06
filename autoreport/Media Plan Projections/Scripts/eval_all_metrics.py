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

month_configs = [
    ('June 2026',
     find_file(base_reports, "*2026-06*.xlsx"),
     find_file(base_plans, "*2026-06*Projected.xlsx"),
     find_file(base_plans, "*2026-06*Projected (MMM).xlsx"),
     find_file(base_plans, "*2026-06*Projected (Deep Learning)*.xlsx"),
     find_file(base_plans, "*2026-06*Projected (ARIMA)*.xlsx"),
     find_file(base_plans, "*2026-06*Projected (XGBoost)*.xlsx")
    ),
    ('July 2026',
     find_file(base_reports, "*2026-07*.xlsx"),
     find_file(base_plans, "*2026-07*Projected.xlsx"),
     find_file(base_plans, "*2026-07*Projected (MMM).xlsx"),
     find_file(base_plans, "*2026-07*Projected (Deep Learning)*.xlsx"),
     find_file(base_plans, "*2026-07*Projected (ARIMA)*.xlsx"),
     find_file(base_plans, "*2026-07*Projected (XGBoost)*.xlsx")
    ),
    ('August 2026',
     find_file(base_reports, "*2026-08*.xlsx"),
     find_file(base_plans, "*2026-08*Projected.xlsx"),
     find_file(base_plans, "*2026-08*Projected (MMM).xlsx"),
     find_file(base_plans, "*2026-08*Projected (Deep Learning)*.xlsx"),
     find_file(base_plans, "*2026-08*Projected (ARIMA)*.xlsx"),
     find_file(base_plans, "*2026-08*Projected (XGBoost)*.xlsx")
    ),
    ('September 2026',
     find_file(base_reports, "*2026-09*.xlsx"),
     find_file(base_plans, "*2026-09*Projected.xlsx"),
     find_file(base_plans, "*2026-09*Projected (MMM).xlsx"),
     find_file(base_plans, "*2026-09*Projected (Deep Learning)*.xlsx"),
     find_file(base_plans, "*2026-09*Projected (ARIMA)*.xlsx"),
     find_file(base_plans, "*2026-09*Projected (XGBoost)*.xlsx")
    ),
    ('October 2026',
     find_file(base_reports, "*2026-10*.xlsx"),
     find_file(base_plans, "*2026-10*Projected.xlsx"),
     find_file(base_plans, "*2026-10*Projected (MMM).xlsx"),
     find_file(base_plans, "*2026-10*Projected (Deep Learning)*.xlsx"),
     find_file(base_plans, "*2026-10*Projected (ARIMA)*.xlsx"),
     find_file(base_plans, "*2026-10*Projected (XGBoost)*.xlsx")
    )
]

metrics = [
    ('spend', 'Spend'),
    ('leads', 'Total Leads'),
    ('valid_leads', 'Valid Leads'),
    ('sv', 'Site Visits (SV)'),
    ('sales', 'Sales Units')
]

all_model_names = ['Weighted Avg', 'Google Meridian', 'Deep Learning', 'ARIMA Forecaster', 'XGBoost Planner']
metric_errors = {m[0]: {name: [] for name in all_model_names} for m in metrics}
overall_model_errors = {name: [] for name in all_model_names}

print("="*110)
print("  URBANRISE ALL-METRIC COMPREHENSIVE PERFORMANCE & WINNER RANKINGS")
print("="*110)

month_results = []
for m_label, p_act, p_wgt, p_mmm, p_dl, p_arima, p_xgb in month_configs:
    act = read_actuals(p_act)
    models = [
        ('Weighted Avg', read_plan(p_wgt)),
        ('Google Meridian', read_plan(p_mmm)),
        ('Deep Learning', read_plan(p_dl)),
        ('ARIMA Forecaster', read_plan(p_arima)),
        ('XGBoost Planner', read_plan(p_xgb))
    ]
    tot_act = {k: sum(act[p][k] for p in all_tabs if p in act) for k, _ in metrics}
    
    print(f"\n>>> MONTH: {m_label.upper()} <<<")
    print(f"Actuals -> Spend: Rs.{tot_act['spend']:,.0f} | Leads: {tot_act['leads']:,} | Valid: {tot_act['valid_leads']:,} | SV: {tot_act['sv']:,} | Sales: {tot_act['sales']:.1f}")
    
    m_dict = {'Month': m_label}
    for k, lbl in metrics:
        a = tot_act[k]
        row_errs = []
        for name, plan in models:
            if plan:
                p = sum(plan[p][k] for p in all_tabs if p in plan)
                err = abs(p - a) / a * 100 if a else 0
                metric_errors[k][name].append(err)
                row_errs.append((name, err, p))
        row_errs.sort(key=lambda x: x[1])
        winner = row_errs[0]
        second = row_errs[1]
        m_dict[k + '_winner'] = f"{winner[0]} ({winner[1]:.1f}%)"
        print(f"  - {lbl:<18} Winner: #{1} {winner[0]:<16} (Err: {winner[1]:>5.1f}%, Pred: {winner[2]:>10,.1f}) | 2nd: {second[0]} ({second[1]:.1f}%)")
    
    # Overall month MAPE across leads, valid_leads, sv, sales
    mo_errs = []
    for name, plan in models:
        if plan:
            avg_e = np.mean([abs(sum(plan[p][k] for p in all_tabs if p in plan) - tot_act[k]) / tot_act[k] * 100 for k in ['leads', 'valid_leads', 'sv', 'sales']])
            overall_model_errors[name].append(avg_e)
            mo_errs.append((name, avg_e))
    mo_errs.sort(key=lambda x: x[1])
    print(f"  ==> Overall Month Champion: {mo_errs[0][0]} ({mo_errs[0][1]:.1f}% MAPE)")

print("\n" + "="*110)
print("  5-MONTH AGGREGATE RANKINGS PER INDIVIDUAL METRIC")
print("="*110)

metric_champion_summary = []
for k, lbl in metrics:
    print(f"\n--- Metric: {lbl.upper()} ---")
    ranked = []
    for name in all_model_names:
        errs = metric_errors[k][name]
        if errs:
            ranked.append((name, np.mean(errs), len(errs)))
    ranked.sort(key=lambda x: x[1])
    for rank, (name, avg_err, cnt) in enumerate(ranked, 1):
        medal = "🥇" if rank == 1 else ("🥈" if rank == 2 else ("🥉" if rank == 3 else "  "))
        print(f"  {medal} Rank #{rank}: {name:<18} -> {avg_err:>6.1f}% MAPE (Evaluated across {cnt} months)")
    metric_champion_summary.append({
        'Metric': lbl,
        'Gold (1st)': f"{ranked[0][0]} ({ranked[0][1]:.1f}%)",
        'Silver (2nd)': f"{ranked[1][0]} ({ranked[1][1]:.1f}%)",
        'Bronze (3rd)': f"{ranked[2][0]} ({ranked[2][1]:.1f}%)"
    })

print("\n" + "="*110)
print("  OVERALL GRAND CHAMPIONSHIP LEADERBOARD (Across All Conversion Metrics)")
print("="*110)
final_ranks = []
for name in all_model_names:
    errs = overall_model_errors[name]
    if errs:
        final_ranks.append((name, np.mean(errs), len(errs)))
final_ranks.sort(key=lambda x: x[1])

for rank, (name, score, cnt) in enumerate(final_ranks, 1):
    trophy = "🏆" if rank == 1 else ("🥈" if rank == 2 else ("🥉" if rank == 3 else f" #{rank}"))
    print(f"  {trophy} Rank #{rank}: {name:<20} | 5-Month Average MAPE: {score:>6.1f}% | Evaluated: {cnt} months")
print("="*110)
