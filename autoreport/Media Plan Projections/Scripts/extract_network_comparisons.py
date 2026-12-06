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

def classify_channel(s1, s2):
    txt = (str(s1 or '') + ' ' + str(s2 or '')).lower().strip()
    if not txt:
        return None
    if any(k in txt for k in ['total', 'grand', 'contribution', 'salary', 'salaries', 'cp', 'referral', 'incentive', 'brokerage']):
        return None
    if 'google' in txt:
        return 'Google Ads'
    if any(k in txt for k in ['meta', 'facebook', 'instagram', 'fb']):
        return 'Meta Ads'
    if any(k in txt for k in ['housing', '99acres', 'magicbricks', 'portal', 'aggregator', 'nobroker', 'partner', 'partnership']):
        return 'Portals & Aggregators'
    if any(k in txt for k in ['hoarding', 'outdoor', 'btl', 'print', 'radio', 'newspaper', 'event', 'influencer', 'paper', 'transit', 'bus']):
        return 'Outdoor & BTL'
    return 'Other Marketing'

def read_actuals_by_network(report_path):
    if not report_path or not os.path.exists(report_path):
        return None
    wb = openpyxl.load_workbook(report_path, data_only=True)
    networks = {'Google Ads': {'spend': 0, 'leads': 0, 'valid_leads': 0, 'sv': 0, 'sales': 0},
                'Meta Ads': {'spend': 0, 'leads': 0, 'valid_leads': 0, 'sv': 0, 'sales': 0},
                'Portals & Aggregators': {'spend': 0, 'leads': 0, 'valid_leads': 0, 'sv': 0, 'sales': 0},
                'Outdoor & BTL': {'spend': 0, 'leads': 0, 'valid_leads': 0, 'sv': 0, 'sales': 0},
                'Total': {'spend': 0, 'leads': 0, 'valid_leads': 0, 'sv': 0, 'sales': 0}}
    
    for sheet, short_name in tab_map.items():
        if sheet not in wb.sheetnames:
            continue
        ws = wb[sheet]
        for r in range(3, ws.max_row + 1):
            s1 = ws.cell(r, 1).value
            s2 = ws.cell(r, 2).value
            net = classify_channel(s1, s2)
            if not net:
                continue
            
            sp = float(ws.cell(r, 12).value or 0)
            ld = float(ws.cell(r, 9).value or 0)
            vl = float(ws.cell(r, 10).value or 0)
            sv = float(ws.cell(r, 15).value or 0)
            sl = float(ws.cell(r, 16).value or 0)
            
            if net in networks:
                networks[net]['spend'] += sp
                networks[net]['leads'] += ld
                networks[net]['valid_leads'] += vl
                networks[net]['sv'] += sv
                networks[net]['sales'] += sl

            networks['Total']['spend'] += sp
            networks['Total']['leads'] += ld
            networks['Total']['valid_leads'] += vl
            networks['Total']['sv'] += sv
            networks['Total']['sales'] += sl
            
    return networks

def read_plan_by_network(plan_path):
    if not plan_path or not os.path.exists(plan_path):
        return None
    wb = openpyxl.load_workbook(plan_path, data_only=True)
    networks = {'Google Ads': {'spend': 0, 'leads': 0, 'valid_leads': 0, 'sv': 0, 'sales': 0},
                'Meta Ads': {'spend': 0, 'leads': 0, 'valid_leads': 0, 'sv': 0, 'sales': 0},
                'Portals & Aggregators': {'spend': 0, 'leads': 0, 'valid_leads': 0, 'sv': 0, 'sales': 0},
                'Outdoor & BTL': {'spend': 0, 'leads': 0, 'valid_leads': 0, 'sv': 0, 'sales': 0},
                'Total': {'spend': 0, 'leads': 0, 'valid_leads': 0, 'sv': 0, 'sales': 0}}
    
    for p_name, tab in tab_map.items():
        if tab not in wb.sheetnames:
            continue
        ws = wb[tab]
        
        # Find end of marketing section
        end_row = ws.max_row
        for r in range(1, ws.max_row + 1):
            c1 = str(ws.cell(r, 1).value or '').lower()
            if 'total non marketing' in c1 or 'non marketing total' in c1:
                end_row = r
                break
                
        for r in range(4, end_row):
            s1 = ws.cell(r, 1).value
            s2 = ws.cell(r, 2).value
            net = classify_channel(s1, s2)
            if not net:
                continue
            
            sp = float(ws.cell(r, 11).value or 0)
            ld = float(ws.cell(r, 10).value or 0)
            vl = float(ws.cell(r, 9).value or 0)
            sv = float(ws.cell(r, 8).value or 0)
            sl = float(ws.cell(r, 6).value or 0)
            
            if net in networks:
                networks[net]['spend'] += sp
                networks[net]['leads'] += ld
                networks[net]['valid_leads'] += vl
                networks[net]['sv'] += sv
                networks[net]['sales'] += sl

            networks['Total']['spend'] += sp
            networks['Total']['leads'] += ld
            networks['Total']['valid_leads'] += vl
            networks['Total']['sv'] += sv
            networks['Total']['sales'] += sl
            
    return networks

def find_file(directory, pattern):
    matches = glob.glob(os.path.join(directory, pattern))
    return matches[0] if matches else None

base_plans = r"D:\autoreport\autoreport\Media Plans\Projected Media Plans"
base_reports = r"D:\autoreport\autoreport\Monthly Reports"

month_configs = [
    ('September 2026',
     find_file(base_reports, "*2026-09*.xlsx"),
     {
         'Weighted Avg': find_file(base_plans, "*2026-09*Projected.xlsx"),
         'Meridian MMM': find_file(base_plans, "*2026-09*Projected (MMM).xlsx"),
         'Deep Learning': find_file(base_plans, "*2026-09*Projected (Deep Learning)*.xlsx"),
         'ARIMA Forecaster': find_file(base_plans, "*2026-09*Projected (ARIMA)*.xlsx"),
         'XGBoost Planner': find_file(base_plans, "*2026-09*Projected (XGBoost)*.xlsx"),
         'Coupled ARIMAX+MMM': find_file(base_plans, "*2026-09*Projected (MMM + Time Series)*.xlsx")
     }
    ),
    ('October 2026',
     find_file(base_reports, "*2026-10*.xlsx"),
     {
         'Weighted Avg': find_file(base_plans, "*2026-10*Projected.xlsx"),
         'Meridian MMM': find_file(base_plans, "*2026-10*Projected (MMM).xlsx"),
         'Deep Learning': find_file(base_plans, "*2026-10*Projected (Deep Learning)*.xlsx"),
         'ARIMA Forecaster': find_file(base_plans, "*2026-10*Projected (ARIMA)*.xlsx"),
         'XGBoost Planner': find_file(base_plans, "*2026-10*Projected (XGBoost)*.xlsx"),
         'Coupled ARIMAX+MMM': find_file(base_plans, "*2026-10*Projected (MMM + Time Series)*.xlsx")
     }
    ),
    ('November 2026 (MTD Day 14)',
     find_file(base_reports, "*2026-11*.xlsx"),
     {
         'Weighted Avg': find_file(base_plans, "*2026-11*Projected.xlsx"),
         'Meridian MMM': find_file(base_plans, "*2026-11*Projected (MMM).xlsx"),
         'Deep Learning': find_file(base_plans, "*2026-11*Projected (Deep Learning)*.xlsx"),
         'ARIMA Forecaster': find_file(base_plans, "*2026-11*Projected (ARIMA)*.xlsx"),
         'XGBoost Planner': find_file(base_plans, "*2026-11*Projected (XGBoost)*.xlsx"),
         'Coupled ARIMAX+MMM': find_file(base_plans, "*2026-11*Projected (MMM + Time Series)*.xlsx")
     }
    )
]

for m_label, r_path, models in month_configs:
    print("\n" + "="*130)
    print(f"  NETWORK-WISE MULTI-MODEL PERFORMANCE COMPARISON: {m_label.upper()}")
    print("="*130)
    
    act = read_actuals_by_network(r_path)
    if not act:
        print("Actuals report not found.")
        continue
        
    plans = {}
    for m_name, p_path in models.items():
        if p_path and os.path.exists(p_path):
            plans[m_name] = read_plan_by_network(p_path)

    channels = ['Meta Ads', 'Google Ads', 'Portals & Aggregators', 'Outdoor & BTL', 'Total']
    
    for ch in channels:
        print(f"\n--- [NETWORK: {ch.upper()}] ---")
        ch_act = act.get(ch, {})
        print(f"ACTUALS -> Spend: Rs.{ch_act.get('spend', 0):>11,.0f} | Leads: {ch_act.get('leads', 0):>7,.0f} | Valid: {ch_act.get('valid_leads', 0):>6,.0f} | SV: {ch_act.get('sv', 0):>5,.0f} | Sales: {ch_act.get('sales', 0):>4.1f}")
        
        row_fmt = "{:<20} | {:>14} | {:>9} | {:>9} | {:>6} | {:>6} | {:>8}"
        print(row_fmt.format("Model", "Spend (Rs.)", "Leads", "Valid Ld", "SV", "Sales", "SV MAPE"))
        print("-" * 85)
        
        for m_name, p_net in plans.items():
            if not p_net or ch not in p_net:
                continue
            data = p_net[ch]
            act_sv = ch_act.get('sv', 0)
            sv_err = (abs(data['sv'] - act_sv) / act_sv * 100) if act_sv > 0 else 0.0
            print(row_fmt.format(
                m_name,
                f"Rs.{data['spend']:>10,.0f}",
                f"{data['leads']:>8,.0f}",
                f"{data['valid_leads']:>8,.0f}",
                f"{data['sv']:>5,.0f}",
                f"{data['sales']:>5.1f}",
                f"{sv_err:>7.1f}%"
            ))
