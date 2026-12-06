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
        sp_tot, ld_tot, vl_tot, sv_tot, sl_tot = 0, 0, 0, 0, 0
        for r in range(3, ws.max_row + 1):
            s_src = str(ws.cell(r, 1).value or '').strip()
            sub = str(ws.cell(r, 2).value or '').strip()
            if not s_src and not sub:
                continue
            if any(k in (s_src + sub).lower() for k in ['total', 'grand', 'contribution', 'salary', 'salaries', 'incentive', 'cp', 'referral', 'brokerage']):
                continue
            sp_tot += float(ws.cell(r, 12).value or 0)
            ld_tot += float(ws.cell(r, 9).value or 0)
            vl_tot += float(ws.cell(r, 10).value or 0)
            sv_tot += float(ws.cell(r, 15).value or 0)
            sl_tot += float(ws.cell(r, 16).value or 0)
        res[short_name] = {'spend': sp_tot, 'leads': ld_tot, 'valid_leads': vl_tot, 'sv': sv_tot, 'sales': sl_tot}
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

def run_5months_comparison():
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
        ('spend', 'Spend (Rs.)'),
        ('leads', 'Total Leads'),
        ('valid_leads', 'Valid Leads'),
        ('sv', 'Site Visits (SV)'),
        ('sales', 'Sales (Units)')
    ]

    monthly_summary = []
    overall_mapes = {'Weighted Avg': [], 'Google Meridian': [], 'Deep Learning': [], 'ARIMA Forecaster': [], 'XGBoost Planner': []}

    print("\n" + "#"*120)
    print("  URBANRISE 5-MONTH COMPREHENSIVE MULTI-MODEL PERFORMANCE BENCHMARK (JUNE - OCTOBER 2026)")
    print("#"*120)

    for m_label, p_act, p_wgt, p_mmm, p_dl, p_arima, p_xgb in month_configs:
        print("\n" + "="*120)
        print(f"  MONTH: {m_label.upper()}")
        print("="*120)

        act = read_actuals(p_act)
        wgt = read_plan(p_wgt)
        mmm = read_plan(p_mmm)
        dl = read_plan(p_dl)
        arima = read_plan(p_arima)
        xgb_m = read_plan(p_xgb)

        available_models = []
        if wgt: available_models.append(('Weighted Avg', wgt))
        if mmm: available_models.append(('Google Meridian', mmm))
        if dl: available_models.append(('Deep Learning', dl))
        if arima: available_models.append(('ARIMA Forecaster', arima))
        if xgb_m: available_models.append(('XGBoost Planner', xgb_m))

        tot_act = {k: sum(act[p][k] for p in all_tabs if p in act) for k, _ in metrics}
        tot_mods = {name: {k: sum(plan[p][k] for p in all_tabs if p in plan) for k, _ in metrics} for name, plan in available_models}

        # Print Metric Table
        header_names = [f"{name:<16}" for name, _ in available_models]
        header = f"{'METRIC':<20} | {'ACTUAL ACHIEVED':<16} | " + " | ".join(header_names)
        print(header)
        print("-" * len(header))

        for k, lbl in metrics:
            v_a = tot_act[k]
            val_strs = [f"Rs. {v_a:>12,.0f}" if k=='spend' else (f"{v_a:>16.1f}" if k=='sales' else f"{v_a:>16,.0f}")]
            for name, _ in available_models:
                v_m = tot_mods[name][k]
                val_strs.append(f"Rs. {v_m:>12,.0f}" if k=='spend' else (f"{v_m:>16.1f}" if k=='sales' else f"{v_m:>16,.0f}"))
            print(f"{lbl:<20} | " + " | ".join(val_strs))

        # Calculate MAPEs for this month
        print("-" * len(header))
        month_mapes = {}
        for name, _ in available_models:
            errs = []
            for k in ['leads', 'valid_leads', 'sv', 'sales']:
                a = tot_act[k]
                p = tot_mods[name][k]
                err = abs(p - a) / a * 100 if a else 0
                errs.append(err)
            avg_err = np.mean(errs)
            month_mapes[name] = avg_err
            overall_mapes[name].append(avg_err)

        mape_strs = ["   Benchmark    "] + [f"{month_mapes[name]:>15.1f}%" for name, _ in available_models]
        print(f"{'MONTH MAPE ERROR':<20} | " + " | ".join(mape_strs))

        # Ranking
        ranked = sorted(month_mapes.items(), key=lambda x: x[1])
        winner_name, winner_err = ranked[0]
        print(f"\n  -> Winner for {m_label}: {winner_name} (MAPE: {winner_err:.1f}%)")
        monthly_summary.append({
            'Month': m_label,
            'Winner': winner_name,
            'Winner_MAPE': winner_err,
            **month_mapes
        })

    # Overall 5-Month Summary Table
    print("\n\n" + "#"*120)
    print("  OVERALL 5-MONTH LEADERBOARD SUMMARY TABLE")
    print("#"*120)
    df_summary = pd.DataFrame(monthly_summary)
    print(df_summary.to_string(index=False))

    print("\n" + "="*80)
    print("  5-MONTH AVERAGE MEAN ABSOLUTE PERCENTAGE ERROR (MAPE)")
    print("="*80)
    for model_name, err_list in overall_mapes.items():
        if err_list:
            avg_m = np.mean(err_list)
            print(f"  {model_name:<24} : {avg_m:>6.1f}% MAPE (Across {len(err_list)} Months)")
    print("="*80)

if __name__ == '__main__':
    run_5months_comparison()
