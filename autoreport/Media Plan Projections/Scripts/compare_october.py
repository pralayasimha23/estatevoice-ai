import openpyxl
import os
import glob
import pandas as pd
import numpy as np

p_act = r"D:\autoreport\autoreport\Monthly Reports\2026-10 - Marketing Monthly Report - October 2026.xlsx"
p_mgr = glob.glob(r"D:\autoreport\autoreport\Media Plans\*Oct*.xlsx")[0]
p_wgt = r"D:\autoreport\autoreport\Media Plans\Projected Media Plans\2026-10 - Hyderabad Projects Monthly Media Plan - October 2026 Projected.xlsx"
p_mmm = r"D:\autoreport\autoreport\Media Plans\Projected Media Plans\2026-10 - Hyderabad Projects Monthly Media Plan - October 2026 Projected (MMM).xlsx"

print(f"Actuals File : {os.path.basename(p_act)}")
print(f"Manager File : {os.path.basename(p_mgr)}")
print(f"Weighted File: {os.path.basename(p_wgt)}")
print(f"MMM File     : {os.path.basename(p_mmm)}")

# 1. ACTUALS FROM MONTHLY REPORT
wb_act = openpyxl.load_workbook(p_act, data_only=True)
actuals_by_proj = {}
actuals_by_channel = {}

tab_map = {
    'On Cloud 33': 'OC33',
    'Codename Sky Habitat': 'TWOJ',
    'Codename 10X in 10Y': 'GG',
    'SIITA': 'SIITA'
}

for sheet, short_name in tab_map.items():
    ws = wb_act[sheet]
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
        
        # Determine channel group
        sub_l = sub.lower()
        if 'google' in sub_l:
            ch = 'Google Ads'
        elif any(k in sub_l for k in ['facebook', 'instagram', 'meta']):
            ch = 'Meta Ads'
        elif any(k in sub_l for k in ['hoarding', 'paper', 'btl', 'expo', 'tempboard', 'outdoor']):
            ch = 'Outdoor & BTL Marketing'
        elif any(k in sub_l for k in ['direct walkin', 'organic', 'gbl']):
            ch = 'Direct / Organic'
        else:
            ch = 'Other Marketing'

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
        
    actuals_by_proj[short_name] = {'spend': sp_tot, 'leads': ld_tot, 'valid_leads': vl_tot, 'sv': sv_tot, 'sales': sl_tot, 'by_channel': ch_map}

def read_plan(path):
    wb = openpyxl.load_workbook(path, data_only=True)
    res_proj = {}
    for p_name, tab in tab_map.items():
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
        
        # Channel breakdown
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
            if 'google' in sub_l:
                ch = 'Google Ads'
            elif any(k in sub_l for k in ['meta', 'facebook', 'instagram']):
                ch = 'Meta Ads'
            elif any(k in sub_l for k in ['outdoor', 'btl', 'hoarding', 'paper', 'expo', 'transit', 'bus']):
                ch = 'Outdoor & BTL Marketing'
            elif any(k in sub_l for k in ['direct walkin', 'organic', 'gbl']):
                ch = 'Direct / Organic'
            else:
                ch = 'Other Marketing'
                
            if ch not in ch_map:
                ch_map[ch] = {'spend': 0, 'leads': 0, 'valid_leads': 0, 'sv': 0, 'sales': 0}
            ch_map[ch]['spend'] += r_sp
            ch_map[ch]['leads'] += r_ld
            ch_map[ch]['valid_leads'] += r_vl
            ch_map[ch]['sv'] += r_sv
            ch_map[ch]['sales'] += r_sl
            
        res_proj[tab] = {'spend': sp, 'leads': ld, 'valid_leads': vl, 'sv': sv, 'sales': sl, 'by_channel': ch_map}
    return res_proj

mgr_proj = read_plan(p_mgr)
wgt_proj = read_plan(p_wgt)
mmm_proj = read_plan(p_mmm)

# PRINT DETAILED COMPARISON TABLE
print("\n" + "="*105)
print(f"{'PROJECT & METRIC':<25} | {'ACTUAL ACHIEVED':<16} | {'MANAGER PLAN':<16} | {'WEIGHTED (50/30/20)':<18} | {'MERIDIAN MMM':<16}")
print("="*105)

all_tabs = ['OC33', 'TWOJ', 'GG', 'SIITA']
metrics = [('spend', 'Spend (₹)'), ('leads', 'Total Leads'), ('valid_leads', 'Valid Leads'), ('sv', 'Site Visits'), ('sales', 'Sales (Units)')]

totals = {
    'actual': {'spend': 0, 'leads': 0, 'valid_leads': 0, 'sv': 0, 'sales': 0},
    'mgr': {'spend': 0, 'leads': 0, 'valid_leads': 0, 'sv': 0, 'sales': 0},
    'wgt': {'spend': 0, 'leads': 0, 'valid_leads': 0, 'sv': 0, 'sales': 0},
    'mmm': {'spend': 0, 'leads': 0, 'valid_leads': 0, 'sv': 0, 'sales': 0}
}

for tab in all_tabs:
    print(f"\n--- {tab} ---")
    for m_key, m_label in metrics:
        val_act = actuals_by_proj[tab][m_key]
        val_mgr = mgr_proj[tab][m_key]
        val_wgt = wgt_proj[tab][m_key]
        val_mmm = mmm_proj[tab][m_key]
        
        totals['actual'][m_key] += val_act
        totals['mgr'][m_key] += val_mgr
        totals['wgt'][m_key] += val_wgt
        totals['mmm'][m_key] += val_mmm

        if m_key == 'spend':
            print(f"  {m_label:<23} | ₹{val_act:>14,.0f} | ₹{val_mgr:>14,.0f} | ₹{val_wgt:>16,.0f} | ₹{val_mmm:>14,.0f}")
        elif m_key == 'sales':
            print(f"  {m_label:<23} | {val_act:>16.1f} | {val_mgr:>16.1f} | {val_wgt:>18.1f} | {val_mmm:>16.1f}")
        else:
            print(f"  {m_label:<23} | {val_act:>16,.0f} | {val_mgr:>16,.0f} | {val_wgt:>18,.0f} | {val_mmm:>16,.0f}")

print("\n" + "="*105)
print(f"{'OVERALL TOTALS':<25} | {'ACTUAL ACHIEVED':<16} | {'MANAGER PLAN':<16} | {'WEIGHTED (50/30/20)':<18} | {'MERIDIAN MMM':<16}")
print("="*105)
for m_key, m_label in metrics:
    val_act = totals['actual'][m_key]
    val_mgr = totals['mgr'][m_key]
    val_wgt = totals['wgt'][m_key]
    val_mmm = totals['mmm'][m_key]
    if m_key == 'spend':
        print(f"{m_label:<25} | ₹{val_act:>14,.0f} | ₹{val_mgr:>14,.0f} | ₹{val_wgt:>16,.0f} | ₹{val_mmm:>14,.0f}")
    elif m_key == 'sales':
        print(f"{m_label:<25} | {val_act:>16.1f} | {val_mgr:>16.1f} | {val_wgt:>18.1f} | {val_mmm:>16.1f}")
    else:
        print(f"{m_label:<25} | {val_act:>16,.0f} | {val_mgr:>16,.0f} | {val_wgt:>18,.0f} | {val_mmm:>16,.0f}")

# EFFICIENCY & UNIT METRICS
cpl_act = totals['actual']['spend'] / totals['actual']['leads'] if totals['actual']['leads'] else 0
cpl_mgr = totals['mgr']['spend'] / totals['mgr']['leads'] if totals['mgr']['leads'] else 0
cpl_wgt = totals['wgt']['spend'] / totals['wgt']['leads'] if totals['wgt']['leads'] else 0
cpl_mmm = totals['mmm']['spend'] / totals['mmm']['leads'] if totals['mmm']['leads'] else 0

cpsv_act = totals['actual']['spend'] / totals['actual']['sv'] if totals['actual']['sv'] else 0
cpsv_mgr = totals['mgr']['spend'] / totals['mgr']['sv'] if totals['mgr']['sv'] else 0
cpsv_wgt = totals['wgt']['spend'] / totals['wgt']['sv'] if totals['wgt']['sv'] else 0
cpsv_mmm = totals['mmm']['spend'] / totals['mmm']['sv'] if totals['mmm']['sv'] else 0

val_rate_act = (totals['actual']['valid_leads'] / totals['actual']['leads']) * 100 if totals['actual']['leads'] else 0
val_rate_mgr = (totals['mgr']['valid_leads'] / totals['mgr']['leads']) * 100 if totals['mgr']['leads'] else 0
val_rate_wgt = (totals['wgt']['valid_leads'] / totals['wgt']['leads']) * 100 if totals['wgt']['leads'] else 0
val_rate_mmm = (totals['mmm']['valid_leads'] / totals['mmm']['leads']) * 100 if totals['mmm']['leads'] else 0

print("\n" + "-"*105)
print(f"{'EFFICIENCY METRICS':<25} | {'ACTUAL ACHIEVED':<16} | {'MANAGER PLAN':<16} | {'WEIGHTED (50/30/20)':<18} | {'MERIDIAN MMM':<16}")
print("-"*105)
print(f"{'Overall CPL (₹)':<25} | ₹{cpl_act:>14,.0f} | ₹{cpl_mgr:>14,.0f} | ₹{cpl_wgt:>16,.0f} | ₹{cpl_mmm:>14,.0f}")
print(f"{'Overall CPSV (₹)':<25} | ₹{cpsv_act:>14,.0f} | ₹{cpsv_mgr:>14,.0f} | ₹{cpsv_wgt:>16,.0f} | ₹{cpsv_mmm:>14,.0f}")
print(f"{'Validity Ratio (%)':<25} | {val_rate_act:>15.1f}% | {val_rate_mgr:>15.1f}% | {val_rate_wgt:>17.1f}% | {val_rate_mmm:>15.1f}%")

# ACCURACY / CLOSENESS CALCULATION (MAPE - Mean Absolute Percentage Error)
print("\n" + "="*105)
print("  CLOSENESS ANALYSIS (Variance from Actual Achieved)")
print("="*105)
print(f"{'Metric':<20} | {'Manager Variance':<25} | {'Weighted Avg Variance':<25} | {'Meridian MMM Variance':<25}")
print("-"*105)

for m_key, m_label in [('leads', 'Total Leads'), ('valid_leads', 'Valid Leads'), ('sv', 'Site Visits'), ('sales', 'Sales (Units)')]:
    act = totals['actual'][m_key]
    m_diff = ((totals['mgr'][m_key] - act) / act) * 100 if act else 0
    w_diff = ((totals['wgt'][m_key] - act) / act) * 100 if act else 0
    mm_diff = ((totals['mmm'][m_key] - act) / act) * 100 if act else 0
    print(f"{m_label:<20} | {m_diff:>+23.1f}% | {w_diff:>+23.1f}% | {mm_diff:>+23.1f}%")

m_cpl_diff = ((cpl_mgr - cpl_act) / cpl_act) * 100 if cpl_act else 0
w_cpl_diff = ((cpl_wgt - cpl_act) / cpl_act) * 100 if cpl_act else 0
mm_cpl_diff = ((cpl_mmm - cpl_act) / cpl_act) * 100 if cpl_act else 0
print(f"{'CPL Accuracy':<20} | {m_cpl_diff:>+23.1f}% | {w_cpl_diff:>+23.1f}% | {mm_cpl_diff:>+23.1f}%")

m_cpsv_diff = ((cpsv_mgr - cpsv_act) / cpsv_act) * 100 if cpsv_act else 0
w_cpsv_diff = ((cpsv_wgt - cpsv_act) / cpsv_act) * 100 if cpsv_act else 0
mm_cpsv_diff = ((cpsv_mmm - cpsv_act) / cpsv_act) * 100 if cpsv_act else 0
print(f"{'CPSV Accuracy':<20} | {m_cpsv_diff:>+23.1f}% | {w_cpsv_diff:>+23.1f}% | {mm_cpsv_diff:>+23.1f}%")

# CHANNEL MIX COMPARISON
print("\n" + "="*105)
print("  CHANNEL MIX SPEND ALLOCATION (Across All Projects)")
print("="*105)
print(f"{'Channel Group':<28} | {'Actual Spend':<16} | {'Manager Spend':<16} | {'Weighted Spend':<16} | {'Meridian MMM Spend':<18}")
print("-"*105)

channel_list = ['Google Ads', 'Meta Ads', 'Outdoor & BTL Marketing', 'Other Marketing']
for ch in channel_list:
    sp_a = sum(actuals_by_proj[p]['by_channel'].get(ch, {}).get('spend', 0) for p in all_tabs)
    sp_m = sum(mgr_proj[p]['by_channel'].get(ch, {}).get('spend', 0) for p in all_tabs)
    sp_w = sum(wgt_proj[p]['by_channel'].get(ch, {}).get('spend', 0) for p in all_tabs)
    sp_mm = sum(mmm_proj[p]['by_channel'].get(ch, {}).get('spend', 0) for p in all_tabs)
    pct_a = (sp_a / totals['actual']['spend']) * 100 if totals['actual']['spend'] else 0
    pct_m = (sp_m / totals['mgr']['spend']) * 100 if totals['mgr']['spend'] else 0
    pct_w = (sp_w / totals['wgt']['spend']) * 100 if totals['wgt']['spend'] else 0
    pct_mm = (sp_mm / totals['mmm']['spend']) * 100 if totals['mmm']['spend'] else 0
    print(f"{ch:<28} | ₹{sp_a:>9,.0f} ({pct_a:>4.1f}%) | ₹{sp_m:>9,.0f} ({pct_m:>4.1f}%) | ₹{sp_w:>9,.0f} ({pct_w:>4.1f}%) | ₹{sp_mm:>10,.0f} ({pct_mm:>4.1f}%)")
