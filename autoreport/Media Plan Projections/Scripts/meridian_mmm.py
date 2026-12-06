import os
import sys
import sqlite3
import datetime
import pandas as pd
import numpy as np

# Suppress verbose TensorFlow / JAX logs
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'
os.environ['TF_ENABLE_ONEDNN_OPTS'] = '0'

import meridian
from meridian.data import data_frame_input_data_builder as df_builder
from meridian.model import model, spec
from meridian.analysis import optimizer

def run_meridian_mmm(target_month="2026-12", db_path=None, total_budget=None, per_project_budgets=None):
    """
    Fits Google Meridian Bayesian Marketing Mix Model on historical actuals
    and calculates optimal budget allocations based on saturation curves and adstock carryover.
    """
    print("\n" + "="*85)
    print("  GOOGLE MERIDIAN BAYESIAN MARKETING MIX MODEL (MMM) ENGINE")
    print("="*85)

    script_dir = os.path.dirname(os.path.abspath(__file__))
    if db_path is None:
        db_path = os.path.join(script_dir, "..", "Database and Data", "marketing_data.db")

    print(f"1. Loading Historical Actuals from: {os.path.basename(db_path)}...")
    conn = sqlite3.connect(db_path)
    
    # Filter historical months strictly before target_month
    sql = f"""
    SELECT Month, Project, Channel_Group, 
           SUM(Actual_Spends) as Spends, 
           SUM(Actual_Leads) as Leads,
           SUM(Actual_Valid_Leads) as Valid_Leads, 
           SUM(Actual_Site_Visits) as SV
    FROM monthly_actuals
    WHERE Month < '{target_month}'
      AND Project IN ('On Cloud 33', 'Codename Sky Habitat', 'Codename 10X in 10Y', 'SIITA')
    GROUP BY Month, Project, Channel_Group
    ORDER BY Month, Project;
    """
    df_raw = pd.read_sql_query(sql, conn)
    conn.close()

    if df_raw.empty:
        raise ValueError(f"No historical actuals found prior to {target_month} in {db_path}!")

    months = sorted(df_raw['Month'].unique())
    projects = sorted(df_raw['Project'].unique())
    print(f"   Historical Lookback: {len(months)} Months ({months[0]} to {months[-1]}) across {len(projects)} Projects.")

    # Identify active media channels with positive spends
    ch_spend_totals = df_raw.groupby('Channel_Group')['Spends'].sum()
    candidate_channels = ['Meta Ads', 'Google Ads', 'Portals & Aggregators', 'Outdoor & BTL Marketing']
    media_channels = [ch for ch in candidate_channels if ch_spend_totals.get(ch, 0) > 0]
    print(f"   Active Paid Media Channels: {media_channels}")

    # Build Geo x Time panel dataframe
    grid = []
    for m in months:
        for p in projects:
            row = {'time': f"{m}-01", 'geo': p}
            sub = df_raw[(df_raw['Month'] == m) & (df_raw['Project'] == p)]
            
            # KPI: Total Valid Leads (with fallback floor to avoid 0)
            kpi_val = float(sub['Valid_Leads'].sum())
            row['kpi'] = max(kpi_val, 1.0)
            
            # Channel spends
            for ch in media_channels:
                col_name = f"spend_{ch.replace(' ', '_').replace('&', 'and')}"
                ch_spend = sub[sub['Channel_Group'] == ch]['Spends'].sum()
                row[col_name] = float(ch_spend)
                
            # Control: Direct walk-in / Organic valid leads (varies across projects)
            ctrl_dw = sub[sub['Channel_Group'] == 'Organic & Direct Walk-in']['Valid_Leads'].sum()
            row['ctrl_direct_walkin'] = float(ctrl_dw)
            
            # Population proxy per project
            row['population'] = 100000.0
            
            grid.append(row)

    df_panel = pd.DataFrame(grid)
    spend_cols = [f"spend_{ch.replace(' ', '_').replace('&', 'and')}" for ch in media_channels]

    print("\n2. Building Meridian Input Data Structure...")
    builder = (
        df_builder.DataFrameInputDataBuilder(
            kpi_type='non_revenue',
            default_geo_column='geo',
            default_time_column='time',
            default_population_column='population',
            default_kpi_column='kpi'
        )
        .with_kpi(df_panel)
        .with_media(
            df_panel,
            media_cols=spend_cols,
            media_spend_cols=spend_cols,
            media_channels=media_channels
        )
        .with_controls(df_panel, control_cols=['ctrl_direct_walkin'])
        .with_population(df_panel)
    )
    input_data = builder.build()
    print("   [OK] Meridian Input Data initialized.")

    print("\n3. Initializing Bayesian Model Spec (Geometric Adstock + Hill Saturation)...")
    knots_count = max(2, min(4, len(months) // 3))
    mmm_spec = spec.ModelSpec(
        max_lag=1,
        knots=knots_count,
        adstock_decay_spec='geometric',
        saturation_spec='hill'
    )
    meridian_model = model.Meridian(input_data=input_data, model_spec=mmm_spec)

    print("\n4. Fitting Posterior via MCMC (Hamiltonian Monte Carlo / NUTS)...")
    meridian_model.sample_posterior(
        n_chains=2,
        n_adapt=100,
        n_burnin=100,
        n_keep=200,
        seed=42
    )
    print("   [OK] MCMC sampling completed.")

    print("\n5. Running Meridian Non-Linear Budget Optimizer...")
    opt = optimizer.BudgetOptimizer(meridian=meridian_model)

    # Determine reference budget to optimize
    if total_budget is None or total_budget <= 0:
        # Default to latest month's total paid media spend
        latest_m = months[-1]
        total_budget = float(df_raw[df_raw['Month'] == latest_m]['Spends'].sum())
        if total_budget <= 0:
            total_budget = 10000000.0  # 1 Crore fallback

    print(f"   Target Allocation Budget: Rs. {total_budget:,.2f}")
    res = opt.optimize(
        budget=total_budget,
        fixed_budget=True
    )
    
    opt_spend_array = res.optimized_data['spend'].values
    opt_pct_array = res.optimized_data['pct_of_spend'].values
    
    channel_allocations = {}
    total_opt = float(np.sum(opt_spend_array))
    
    for i, ch in enumerate(media_channels):
        sp = float(opt_spend_array[i])
        pct = float(opt_pct_array[i]) if hasattr(opt_pct_array[i], '__float__') else (sp / total_opt if total_opt > 0 else 0.0)
        channel_allocations[ch] = {
            'optimal_spend': sp,
            'pct_share': pct
        }

    print("\n" + "-"*85)
    print("  MERIDIAN MMM OPTIMAL CHANNEL MIX ALLOCATION")
    print("-"*85)
    print(f"  {'Channel':<28} | {'Optimized Share':<16} | {'Target Budget':<18}")
    print("-"*85)
    for ch, alloc in channel_allocations.items():
        print(f"  {ch:<28} | {alloc['pct_share']*100:>14.2f}% | Rs. {alloc['optimal_spend']:>14,.0f}")
    print("-"*85)

    return {
        'channel_allocations': channel_allocations,
        'media_channels': media_channels,
        'model': meridian_model,
        'optimization_results': res
    }

if __name__ == '__main__':
    target = sys.argv[1] if len(sys.argv) > 1 else '2026-12'
    run_meridian_mmm(target_month=target)
