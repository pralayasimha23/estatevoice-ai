import openpyxl
import os
import glob
import pandas as pd
import numpy as np
from compare_three_methods import read_actuals, read_plan, tab_map, all_tabs

base_plans = r"D:\autoreport\autoreport\Media Plans\Projected Media Plans"
base_reports = r"D:\autoreport\autoreport\Monthly Reports"

def project_comparison(month_label, act_file, wgt_file, mmm_file, dl_file):
    print("\n" + "="*125)
    print(f"  PROJECT-BY-PROJECT COMPARISON: {month_label.upper()} 2026 (SAME CONSTANT BUDGET ACROSS ALL 3 PLANS)")
    print("="*125)

    act_data = read_actuals(act_file)
    wgt_data = read_plan(wgt_file)
    mmm_data = read_plan(mmm_file)
    dl_data = read_plan(dl_file)

    proj_full_names = {
        'OC33': 'On Cloud 33',
        'TWOJ': 'Codename Sky Habitat',
        'GG': 'Codename 10X in 10Y',
        'SIITA': 'SIITA'
    }

    metrics = [
        ('leads', 'Total Leads'),
        ('valid_leads', 'Valid Leads'),
        ('sv', 'Site Visits (SV)'),
        ('sales', 'Sales (Units)')
    ]

    for p in all_tabs:
        p_name = proj_full_names.get(p, p)
        b_act = act_data[p]['spend']
        b_plan = wgt_data[p]['spend']
        
        print("\n" + "-"*125)
        print(f"  PROJECT: {p} ({p_name})  |  Constant Plan Budget: Rs. {b_plan:,.0f}  |  Actual Spend: Rs. {b_act:,.0f}")
        print("-"*125)
        print(f"{'METRIC':<20} | {'ACTUAL ACHIEVED':<16} | {'WEIGHTED (50/30/20)':<22} | {'MERIDIAN MMM':<22} | {'DEEP LEARNING':<22} | {'CLOSEST'}")
        print("-"*125)

        p_errors = {'wgt': [], 'mmm': [], 'dl': []}

        for m_key, m_label in metrics:
            a = act_data[p][m_key]
            w = wgt_data[p][m_key]
            m = mmm_data[p][m_key]
            d = dl_data[p][m_key]

            var_w = ((w - a) / a * 100) if a else 0
            var_m = ((m - a) / a * 100) if a else 0
            var_d = ((d - a) / a * 100) if a else 0

            p_errors['wgt'].append(abs(var_w))
            p_errors['mmm'].append(abs(var_m))
            p_errors['dl'].append(abs(var_d))

            # Find closest
            diffs = {'Weighted': abs(var_w), 'Meridian': abs(var_m), 'Deep Learning': abs(var_d)}
            best = min(diffs, key=diffs.get)

            if m_key == 'sales':
                print(f"{m_label:<20} | {a:>16.1f} | {w:>10.1f} ({var_w:>+7.1f}%) | {m:>10.1f} ({var_m:>+7.1f}%) | {d:>10.1f} ({var_d:>+7.1f}%) | {best}")
            else:
                print(f"{m_label:<20} | {a:>16,.0f} | {w:>10,.0f} ({var_w:>+7.1f}%) | {m:>10,.0f} ({var_m:>+7.1f}%) | {d:>10,.0f} ({var_d:>+7.1f}%) | {best}")

        # Unit economics
        print("  - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -")
        cpl_a = b_act / act_data[p]['leads'] if act_data[p]['leads'] else 0
        cpl_w = b_plan / wgt_data[p]['leads'] if wgt_data[p]['leads'] else 0
        cpl_m = b_plan / mmm_data[p]['leads'] if mmm_data[p]['leads'] else 0
        cpl_d = b_plan / dl_data[p]['leads'] if dl_data[p]['leads'] else 0
        print(f"{'CPL (Rs.)':<20} | Rs. {cpl_a:>12,.0f} | Rs. {cpl_w:>18,.0f} | Rs. {cpl_m:>18,.0f} | Rs. {cpl_d:>18,.0f} |")

        cpvl_a = b_act / act_data[p]['valid_leads'] if act_data[p]['valid_leads'] else 0
        cpvl_w = b_plan / wgt_data[p]['valid_leads'] if wgt_data[p]['valid_leads'] else 0
        cpvl_m = b_plan / mmm_data[p]['valid_leads'] if mmm_data[p]['valid_leads'] else 0
        cpvl_d = b_plan / dl_data[p]['valid_leads'] if dl_data[p]['valid_leads'] else 0
        print(f"{'CPVL (Rs.)':<20} | Rs. {cpvl_a:>12,.0f} | Rs. {cpvl_w:>18,.0f} | Rs. {cpvl_m:>18,.0f} | Rs. {cpvl_d:>18,.0f} |")

        cpsv_a = b_act / act_data[p]['sv'] if act_data[p]['sv'] else 0
        cpsv_w = b_plan / wgt_data[p]['sv'] if wgt_data[p]['sv'] else 0
        cpsv_m = b_plan / mmm_data[p]['sv'] if mmm_data[p]['sv'] else 0
        cpsv_d = b_plan / dl_data[p]['sv'] if dl_data[p]['sv'] else 0
        print(f"{'CPSV (Rs.)':<20} | Rs. {cpsv_a:>12,.0f} | Rs. {cpsv_w:>18,.0f} | Rs. {cpsv_m:>18,.0f} | Rs. {cpsv_d:>18,.0f} |")

        avg_err_w = np.mean(p_errors['wgt'])
        avg_err_m = np.mean(p_errors['mmm'])
        avg_err_d = np.mean(p_errors['dl'])
        ranks = sorted([('Weighted (50/30/20)', avg_err_w), ('Meridian MMM', avg_err_m), ('Deep Learning', avg_err_d)], key=lambda x: x[1])
        print(f"  >>> Winner for {p}: {ranks[0][0]} (Avg Error: {ranks[0][1]:.1f}%) vs 2nd {ranks[1][0]} ({ranks[1][1]:.1f}%)")

if __name__ == '__main__':
    # October
    oct_act = os.path.join(base_reports, "2026-10 - Marketing Monthly Report - October 2026.xlsx")
    oct_wgt = os.path.join(base_plans, "2026-10 - Hyderabad Projects Monthly Media Plan - October 2026 Projected.xlsx")
    oct_mmm = os.path.join(base_plans, "2026-10 - Hyderabad Projects Monthly Media Plan - October 2026 Projected (MMM).xlsx")
    oct_dl = os.path.join(base_plans, "2026-10 - Hyderabad Projects Monthly Media Plan - October 2026 Projected (Deep Learning).xlsx")

    # September
    sep_act = os.path.join(base_reports, "2026-09 - Marketing Monthly Report - September 2026 (Updated 2).xlsx")
    sep_wgt = os.path.join(base_plans, "2026-09 - Hyderabad Projects Monthly Media Plan - September 2026 Projected.xlsx")
    sep_mmm = os.path.join(base_plans, "2026-09 - Hyderabad Projects Monthly Media Plan - September 2026 Projected (MMM).xlsx")
    sep_dl = os.path.join(base_plans, "2026-09 - Hyderabad Projects Monthly Media Plan - September 2026 Projected (Deep Learning).xlsx")

    project_comparison("October", oct_act, oct_wgt, oct_mmm, oct_dl)
    project_comparison("September", sep_act, sep_wgt, sep_mmm, sep_dl)
