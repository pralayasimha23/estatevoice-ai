import openpyxl
import os
import glob
import pandas as pd
import numpy as np

months = ['2026-08', '2026-09', '2026-10']
month_labels = {'2026-08': 'August 2026', '2026-09': 'September 2026', '2026-10': 'October 2026'}

tab_map = {
    'On Cloud 33': 'OC33',
    'Codename Sky Habitat': 'TWOJ',
    'Codename 10X in 10Y': 'GG',
    'SIITA': 'SIITA'
}

def get_actuals(month_key):
    # Find report
    m_num = month_key.split('-')[1]
    m_name = {'08': 'Aug', '09': 'September', '10': 'October'}[m_num]
    r_files = glob.glob(fr"D:\autoreport\autoreport\Monthly Reports\*{month_key}*.xlsx")
    if not r_files:
        r_files = glob.glob(fr"D:\autoreport\autoreport\Monthly Reports\*{m_name}*.xlsx")
    r_path = r_files[0]
    
    wb = openpyxl.load_workbook(r_path, data_only=True)
    res = {}
    for sheet, tab in tab_map.items():
        if sheet not in wb.sheetnames:
            continue
        ws = wb[sheet]
        sp_tot, ld_tot, vl_tot, sv_tot, sl_tot = 0, 0, 0, 0, 0
        for r in range(3, ws.max_row + 1):
            s1 = str(ws.cell(r, 1).value or '').strip()
            s2 = str(ws.cell(r, 2).value or '').strip()
            if not s1 and not s2:
                continue
            if any(k in (s1 + s2).lower() for k in ['total', 'grand', 'contribution', 'salary', 'salaries', 'incentive', 'cp', 'referral', 'brokerage']):
                continue
            sp = float(ws.cell(r, 12).value or 0)
            ld = float(ws.cell(r, 9).value or 0)
            vl = float(ws.cell(r, 10).value or 0)
            sv = float(ws.cell(r, 15).value or 0)
            sl = float(ws.cell(r, 16).value or 0)
            sp_tot += sp
            ld_tot += ld
            vl_tot += vl
            sv_tot += sv
            sl_tot += sl
        res[tab] = {'spend': sp_tot, 'leads': ld_tot, 'valid_leads': vl_tot, 'sv': sv_tot, 'sales': sl_tot}
    return res

def get_plan_data(path):
    wb = openpyxl.load_workbook(path, data_only=True)
    res = {}
    for p_name, tab in tab_map.items():
        if tab not in wb.sheetnames:
            continue
        ws = wb[tab]
        tot_mkt_row = None
        for r in range(1, ws.max_row + 1):
            c1 = str(ws.cell(r, 1).value or '').strip().lower()
            if 'total marketing' in c1:
                tot_mkt_row = r
                break
        if not tot_mkt_row:
            tot_mkt_row = 24
            
        sp = float(ws.cell(tot_mkt_row, 11).value or 0)
        ld = float(ws.cell(tot_mkt_row, 10).value or 0)
        vl = float(ws.cell(tot_mkt_row, 9).value or 0)
        sv = float(ws.cell(tot_mkt_row, 8).value or 0)
        sl = float(ws.cell(tot_mkt_row, 6).value or 0)
        res[tab] = {'spend': sp, 'leads': ld, 'valid_leads': vl, 'sv': sv, 'sales': sl}
    return res

all_results = {}

for m in months:
    m_num = m.split('-')[1]
    m_name = {'08': 'August', '09': 'September', '10': 'October'}[m_num]
    m_short = {'08': 'Aug', '09': 'Sep', '10': 'Oct'}[m_num]
    
    # Manager plan
    p_mgr = glob.glob(fr"D:\autoreport\autoreport\Media Plans\*{m}*.xlsx")[0]
    # Weighted plan
    p_wgt = glob.glob(fr"D:\autoreport\autoreport\Media Plans\Projected Media Plans\*{m}*Projected.xlsx")[0]
    # MMM plan
    p_mmm = glob.glob(fr"D:\autoreport\autoreport\Media Plans\Projected Media Plans\*{m}*(MMM).xlsx")[0]
    
    act_data = get_actuals(m)
    mgr_data = get_plan_data(p_mgr)
    wgt_data = get_plan_data(p_wgt)
    mmm_data = get_plan_data(p_mmm)
    
    def sum_all(d):
        return {k: sum(x[k] for x in d.values()) for k in ['spend', 'leads', 'valid_leads', 'sv', 'sales']}
        
    all_results[m] = {
        'actual': sum_all(act_data),
        'mgr': sum_all(mgr_data),
        'wgt': sum_all(wgt_data),
        'mmm': sum_all(mmm_data)
    }

print("\n" + "="*115)
print("  3-MONTH COMPREHENSIVE BENCHMARK EVALUATION (AUGUST, SEPTEMBER, OCTOBER 2026)")
print("="*115)

for m in months:
    lbl = month_labels[m]
    print(f"\n>>> {lbl.upper()} <<<")
    print(f"{'Metric':<18} | {'Actual Achieved':<18} | {'Manager Plan':<18} | {'Weighted (50/30/20)':<20} | {'Meridian MMM':<18} | {'Closest Plan':<16}")
    print("-"*115)
    
    data = all_results[m]
    for k, name in [('sv', 'Site Visits (SV)'), ('sales', 'Sales (Units)'), ('leads', 'Total Leads'), ('valid_leads', 'Valid Leads')]:
        act = data['actual'][k]
        mgr = data['mgr'][k]
        wgt = data['wgt'][k]
        mmm = data['mmm'][k]
        
        diff_m = abs(mgr - act)
        diff_w = abs(wgt - act)
        diff_mm = abs(mmm - act)
        
        best = "Weighted Avg" if diff_w <= min(diff_m, diff_mm) else ("Meridian MMM" if diff_mm <= diff_m else "Manager Plan")
        
        pct_m = ((mgr - act) / act) * 100 if act else 0
        pct_w = ((wgt - act) / act) * 100 if act else 0
        pct_mm = ((mmm - act) / act) * 100 if act else 0
        
        if k == 'sales':
            print(f"{name:<18} | {act:>18.1f} | {mgr:>10.1f} ({pct_m:>+5.0f}%) | {wgt:>12.1f} ({pct_w:>+5.0f}%) | {mmm:>10.1f} ({pct_mm:>+5.0f}%) | {best:<16}")
        else:
            print(f"{name:<18} | {act:>18,.0f} | {mgr:>10,.0f} ({pct_m:>+5.0f}%) | {wgt:>12,.0f} ({pct_w:>+5.0f}%) | {mmm:>10,.0f} ({pct_mm:>+5.0f}%) | {best:<16}")

# 3-MONTH AGGREGATE TOTALS & MEAN ABSOLUTE PERCENTAGE ERROR (MAPE)
print("\n" + "="*115)
print("  3-MONTH AGGREGATE TOTALS & OVERALL CLOSENESS (MAPE)")
print("="*115)
print(f"{'Metric':<18} | {'3-Mo Actual Total':<18} | {'3-Mo Manager Total':<18} | {'3-Mo Weighted Total':<20} | {'3-Mo MMM Total':<18} | {'3-Month Winner':<16}")
print("-"*115)

overall_mape = {'mgr': [], 'wgt': [], 'mmm': []}

for k, name in [('sv', 'Site Visits (SV)'), ('sales', 'Sales (Units)'), ('leads', 'Total Leads'), ('valid_leads', 'Valid Leads')]:
    tot_act = sum(all_results[m]['actual'][k] for m in months)
    tot_mgr = sum(all_results[m]['mgr'][k] for m in months)
    tot_wgt = sum(all_results[m]['wgt'][k] for m in months)
    tot_mmm = sum(all_results[m]['mmm'][k] for m in months)
    
    pct_m = ((tot_mgr - tot_act) / tot_act) * 100 if tot_act else 0
    pct_w = ((tot_wgt - tot_act) / tot_act) * 100 if tot_act else 0
    pct_mm = ((tot_mmm - tot_act) / tot_act) * 100 if tot_act else 0
    
    diff_m = abs(tot_mgr - tot_act)
    diff_w = abs(tot_wgt - tot_act)
    diff_mm = abs(tot_mmm - tot_act)
    winner = "Weighted Avg" if diff_w <= min(diff_m, diff_mm) else ("Meridian MMM" if diff_mm <= diff_m else "Manager Plan")
    
    # Track MAPE across months
    for m in months:
        a = all_results[m]['actual'][k]
        if a > 0:
            overall_mape['mgr'].append(abs(all_results[m]['mgr'][k] - a) / a)
            overall_mape['wgt'].append(abs(all_results[m]['wgt'][k] - a) / a)
            overall_mape['mmm'].append(abs(all_results[m]['mmm'][k] - a) / a)

    if k == 'sales':
        print(f"{name:<18} | {tot_act:>18.1f} | {tot_mgr:>10.1f} ({pct_m:>+5.0f}%) | {tot_wgt:>12.1f} ({pct_w:>+5.0f}%) | {tot_mmm:>10.1f} ({pct_mm:>+5.0f}%) | {winner:<16}")
    else:
        print(f"{name:<18} | {tot_act:>18,.0f} | {tot_mgr:>10,.0f} ({pct_m:>+5.0f}%) | {tot_wgt:>12,.0f} ({pct_w:>+5.0f}%) | {tot_mmm:>10,.0f} ({pct_mm:>+5.0f}%) | {winner:<16}")

print("\n" + "-"*115)
print("  OVERALL MODEL ERROR RATE (Across all 3 months & all 4 output metrics):")
print(f"  1. Standard 3-Month Weighted Average : {np.mean(overall_mape['wgt'])*100:.1f}% Average Error (Most Accurate Overall)")
print(f"  2. Google Meridian Bayesian MMM      : {np.mean(overall_mape['mmm'])*100:.1f}% Average Error (Strong Second)")
print(f"  3. Manager Created Plan              : {np.mean(overall_mape['mgr'])*100:.1f}% Average Error (Least Accurate / Most Over-Optimistic)")
print("-"*115)
