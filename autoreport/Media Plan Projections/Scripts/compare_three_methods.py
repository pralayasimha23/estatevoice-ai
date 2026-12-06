import openpyxl
import os
import glob
import pandas as pd
import numpy as np

tab_map = {
    'On Cloud 33': 'OC33',
    'Codename Sky Habitat': 'TWOJ',
    'Codename 10X in 10Y': 'GG',
    'SIITA': 'SIITA'
}

all_tabs = ['OC33', 'TWOJ', 'GG', 'SIITA']

def read_actuals(report_path):
    wb = openpyxl.load_workbook(report_path, data_only=True)
    res = {}
    for sheet, short_name in tab_map.items():
        if sheet not in wb.sheetnames:
            continue
        ws = wb[sheet]
        sp_tot, ld_tot, vl_tot, sv_tot, sl_tot = 0, 0, 0, 0, 0
        ch_map = {}
        for r in range(3, ws.max_row + 1):
            s_src = str(ws.cell(r, 1).value or '').strip()
            sub = str(ws.cell(r, 2).value or '').strip()
            if not s_src and not sub:
                continue
            if any(k in (s_src + sub).lower() for k in ['total', 'grand', 'contribution', 'salary', 'salaries', 'incentive', 'cp', 'referral', 'brokerage']):
                continue
            
            sp = float(ws.cell(r, 12).value or 0)
            ld = float(ws.cell(r, 9).value or 0)
            vl = float(ws.cell(r, 10).value or 0)
            sv = float(ws.cell(r, 15).value or 0)
            sl = float(ws.cell(r, 16).value or 0)

            sub_l = sub.lower()
            if 'google' in sub_l: ch = 'Google Ads'
            elif any(k in sub_l for k in ['facebook', 'instagram', 'meta']): ch = 'Meta Ads'
            elif any(k in sub_l for k in ['hoarding', 'paper', 'btl', 'expo', 'tempboard', 'outdoor']): ch = 'Outdoor & BTL Marketing'
            elif any(k in sub_l for k in ['direct walkin', 'organic', 'gbl']): ch = 'Direct / Organic'
            else: ch = 'Other Marketing'

            if ch not in ch_map:
                ch_map[ch] = {'spend': 0, 'leads': 0, 'valid_leads': 0, 'sv': 0, 'sales': 0}
            ch_map[ch]['spend'] += sp
            ch_map[ch]['leads'] += ld
            ch_map[ch]['valid_leads'] += vl
            ch_map[ch]['sv'] += sv
            ch_map[ch]['sales'] += sl

            sp_tot += sp
            ld_tot += ld
            vl_tot += vl
            sv_tot += sv
            sl_tot += sl

        res[short_name] = {'spend': sp_tot, 'leads': ld_tot, 'valid_leads': vl_tot, 'sv': sv_tot, 'sales': sl_tot, 'by_channel': ch_map}
    return res

def read_plan(plan_path):
    wb = openpyxl.load_workbook(plan_path, data_only=True)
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

        ch_map = {}
        for r in range(4, tot_mkt_row):
            c1 = str(ws.cell(r, 1).value or '').strip()
            c2 = str(ws.cell(r, 2).value or '').strip()
            if any(k in (c1 + c2).lower() for k in ['overall', 'total', 'paid digital', 'grand', 'source', 'summary']):
                continue
            r_sp = float(ws.cell(r, 11).value or 0)
            r_ld = float(ws.cell(r, 10).value or 0)
            r_vl = float(ws.cell(r, 9).value or 0)
            r_sv = float(ws.cell(r, 8).value or 0)
            r_sl = float(ws.cell(r, 6).value or 0)

            sub_l = c2.lower()
            if 'google' in sub_l: ch = 'Google Ads'
            elif any(k in sub_l for k in ['meta', 'facebook', 'instagram']): ch = 'Meta Ads'
            elif any(k in sub_l for k in ['outdoor', 'btl', 'hoarding', 'paper', 'expo', 'transit', 'bus']): ch = 'Outdoor & BTL Marketing'
            elif any(k in sub_l for k in ['direct walkin', 'organic', 'gbl']): ch = 'Direct / Organic'
            else: ch = 'Other Marketing'

            if ch not in ch_map:
                ch_map[ch] = {'spend': 0, 'leads': 0, 'valid_leads': 0, 'sv': 0, 'sales': 0}
            ch_map[ch]['spend'] += r_sp
            ch_map[ch]['leads'] += r_ld
            ch_map[ch]['valid_leads'] += r_vl
            ch_map[ch]['sv'] += r_sv
            ch_map[ch]['sales'] += r_sl

        res[tab] = {'spend': sp, 'leads': ld, 'valid_leads': vl, 'sv': sv, 'sales': sl, 'by_channel': ch_map}
    return res

def analyze_month(month_name, report_path, wgt_path, mmm_path, dl_path):
    print("\n" + "="*115)
    print(f"  PERFORMANCE & CLOSENESS BENCHMARK FOR {month_name.upper()} 2026")
    print("="*115)
    print(f"  Actuals File     : {os.path.basename(report_path)}")
    print(f"  Weighted (50/30) : {os.path.basename(wgt_path)}")
    print(f"  Google Meridian  : {os.path.basename(mmm_path)}")
    print(f"  Deep Learning    : {os.path.basename(dl_path)}")

    act_data = read_actuals(report_path)
    wgt_data = read_plan(wgt_path)
    mmm_data = read_plan(mmm_path)
    dl_data = read_plan(dl_path)

    metrics = [
        ('spend', 'Spend (Rs.)'),
        ('leads', 'Total Leads'),
        ('valid_leads', 'Valid Leads'),
        ('sv', 'Site Visits (SV)'),
        ('sales', 'Sales (Units)')
    ]

    totals = {
        'actual': {m[0]: sum(act_data[p][m[0]] for p in all_tabs if p in act_data) for m in metrics},
        'wgt': {m[0]: sum(wgt_data[p][m[0]] for p in all_tabs if p in wgt_data) for m in metrics},
        'mmm': {m[0]: sum(mmm_data[p][m[0]] for p in all_tabs if p in mmm_data) for m in metrics},
        'dl': {m[0]: sum(dl_data[p][m[0]] for p in all_tabs if p in dl_data) for m in metrics}
    }

    # Print Comparison Table
    print("\n" + "-"*115)
    print(f"{'METRIC':<22} | {'ACTUAL ACHIEVED':<16} | {'WEIGHTED (50/30/20)':<18} | {'MERIDIAN MMM':<16} | {'DEEP LEARNING':<16}")
    print("-"*115)
    for m_key, m_label in metrics:
        v_a = totals['actual'][m_key]
        v_w = totals['wgt'][m_key]
        v_m = totals['mmm'][m_key]
        v_d = totals['dl'][m_key]
        if m_key == 'spend':
            print(f"{m_label:<22} | Rs. {v_a:>12,.0f} | Rs. {v_w:>14,.0f} | Rs. {v_m:>12,.0f} | Rs. {v_d:>12,.0f}")
        elif m_key == 'sales':
            print(f"{m_label:<22} | {v_a:>16.1f} | {v_w:>18.1f} | {v_m:>16.1f} | {v_d:>16.1f}")
        else:
            print(f"{m_label:<22} | {v_a:>16,.0f} | {v_w:>18,.0f} | {v_m:>16,.0f} | {v_d:>16,.0f}")

    # Unit Rates
    print("\n" + "-"*115)
    print(f"{'UNIT ECONOMICS':<22} | {'ACTUAL ACHIEVED':<16} | {'WEIGHTED (50/30/20)':<18} | {'MERIDIAN MMM':<16} | {'DEEP LEARNING':<16}")
    print("-"*115)
    for label, num, den in [
        ('Overall CPL (Rs.)', 'spend', 'leads'),
        ('Overall CPVL (Rs.)', 'spend', 'valid_leads'),
        ('Overall CPSV (Rs.)', 'spend', 'sv'),
        ('Validity Rate (%)', 'valid_leads', 'leads')
    ]:
        u_a = (totals['actual'][num] / totals['actual'][den]) * (100 if '%' in label else 1) if totals['actual'][den] else 0
        u_w = (totals['wgt'][num] / totals['wgt'][den]) * (100 if '%' in label else 1) if totals['wgt'][den] else 0
        u_m = (totals['mmm'][num] / totals['mmm'][den]) * (100 if '%' in label else 1) if totals['mmm'][den] else 0
        u_d = (totals['dl'][num] / totals['dl'][den]) * (100 if '%' in label else 1) if totals['dl'][den] else 0
        if '%' in label:
            print(f"{label:<22} | {u_a:>15.1f}% | {u_w:>17.1f}% | {u_m:>15.1f}% | {u_d:>15.1f}%")
        else:
            print(f"{label:<22} | Rs. {u_a:>12,.0f} | Rs. {u_w:>14,.0f} | Rs. {u_m:>12,.0f} | Rs. {u_d:>12,.0f}")

    # Closeness / Variance Analysis
    print("\n" + "-"*115)
    print(f"{'CLOSENESS (% VARIANCE)':<22} | {'WEIGHTED VARIANCE':<20} | {'MERIDIAN MMM VARIANCE':<22} | {'DEEP LEARNING VARIANCE':<22}")
    print("-"*115)
    errors = {'wgt': [], 'mmm': [], 'dl': []}
    for m_key, m_label in [('leads', 'Total Leads'), ('valid_leads', 'Valid Leads'), ('sv', 'Site Visits (SV)'), ('sales', 'Sales (Units)')]:
        act = totals['actual'][m_key]
        var_w = ((totals['wgt'][m_key] - act) / act) * 100 if act else 0
        var_m = ((totals['mmm'][m_key] - act) / act) * 100 if act else 0
        var_d = ((totals['dl'][m_key] - act) / act) * 100 if act else 0
        errors['wgt'].append(abs(var_w))
        errors['mmm'].append(abs(var_m))
        errors['dl'].append(abs(var_d))
        print(f"{m_label:<22} | {var_w:>+18.1f}% | {var_m:>+20.1f}% | {var_d:>+20.1f}%")

    mape_wgt = np.mean(errors['wgt'])
    mape_mmm = np.mean(errors['mmm'])
    mape_dl = np.mean(errors['dl'])

    print("-"*115)
    print(f"{'MEAN ABS ERROR (MAPE)':<22} | {mape_wgt:>18.1f}% | {mape_mmm:>20.1f}% | {mape_dl:>20.1f}%")
    
    # Best model selection
    ranking = sorted([('Weighted Avg (50/30/20)', mape_wgt), ('Google Meridian MMM', mape_mmm), ('Deep Learning (Neural MMM)', mape_dl)], key=lambda x: x[1])
    print(f"\n>>> RANKING FOR {month_name.upper()}:")
    for rank, (name, err) in enumerate(ranking, 1):
        print(f"    {rank}. {name:<28} (Average Error: {err:.1f}%)")

    return {
        'month': month_name,
        'totals': totals,
        'mape': {'Weighted': mape_wgt, 'Meridian': mape_mmm, 'DeepLearning': mape_dl}
    }

if __name__ == '__main__':
    base_plans = r"D:\autoreport\autoreport\Media Plans\Projected Media Plans"
    base_reports = r"D:\autoreport\autoreport\Monthly Reports"

    # September files
    sep_act = os.path.join(base_reports, "2026-09 - Marketing Monthly Report - September 2026 (Updated 2).xlsx")
    sep_wgt = os.path.join(base_plans, "2026-09 - Hyderabad Projects Monthly Media Plan - September 2026 Projected.xlsx")
    sep_mmm = os.path.join(base_plans, "2026-09 - Hyderabad Projects Monthly Media Plan - September 2026 Projected (MMM).xlsx")
    sep_dl = os.path.join(base_plans, "2026-09 - Hyderabad Projects Monthly Media Plan - September 2026 Projected (Deep Learning).xlsx")

    # October files
    oct_act = os.path.join(base_reports, "2026-10 - Marketing Monthly Report - October 2026.xlsx")
    oct_wgt = os.path.join(base_plans, "2026-10 - Hyderabad Projects Monthly Media Plan - October 2026 Projected.xlsx")
    oct_mmm = os.path.join(base_plans, "2026-10 - Hyderabad Projects Monthly Media Plan - October 2026 Projected (MMM).xlsx")
    oct_dl_cand = glob.glob(os.path.join(base_plans, "*October 2026 Projected (Deep Learning)*.xlsx"))
    oct_dl = oct_dl_cand[0] if oct_dl_cand else ""

    res_sep = analyze_month("September", sep_act, sep_wgt, sep_mmm, sep_dl)
    res_oct = analyze_month("October", oct_act, oct_wgt, oct_mmm, oct_dl)
