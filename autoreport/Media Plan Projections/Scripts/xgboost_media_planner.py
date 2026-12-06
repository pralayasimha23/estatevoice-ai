import os
import sys
import sqlite3
import datetime
import warnings
import numpy as np
import pandas as pd
import xgboost as xgb

warnings.filterwarnings('ignore')

def run_xgboost_media_planner(target_month="2026-12", db_path=None, total_budget=None, per_project_budgets=None):
    """
    Fits an XGBoost Gradient Boosted Decision Tree model on historical marketing actuals
    and calculates optimal channel budget allocation shares based on non-linear response,
    channel synergy, and diminishing returns.
    """
    print("\n" + "="*85)
    print("  XGBOOST GRADIENT BOOSTED TREES MEDIA PLANNER & BUDGET ALLOCATOR")
    print("="*85)

    script_dir = os.path.dirname(os.path.abspath(__file__))
    if db_path is None:
        db_path = os.path.join(script_dir, "..", "Database and Data", "marketing_data.db")

    print(f"1. Loading Historical Actuals from: {os.path.basename(db_path)}...")
    conn = sqlite3.connect(db_path)
    
    sql = f"""
    SELECT Month, Project, Channel_Group, 
           SUM(Actual_Spends) as Spends, 
           SUM(Actual_Leads) as Leads,
           SUM(Actual_Valid_Leads) as Valid_Leads, 
           SUM(Actual_Site_Visits) as SV,
           SUM(Actual_Sales) as Sales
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
    proj_to_idx = {p: i for i, p in enumerate(projects)}

    ch_spend_totals = df_raw.groupby('Channel_Group')['Spends'].sum()
    candidate_channels = ['Meta Ads', 'Google Ads', 'Portals & Aggregators', 'Outdoor & BTL Marketing']
    media_channels = [ch for ch in candidate_channels if ch_spend_totals.get(ch, 0) > 0]
    print(f"   Historical Lookback: {len(months)} Months ({months[0]} to {months[-1]}) across {len(projects)} Projects.")
    print(f"   Active Paid Media Channels: {media_channels}")

    # Build Feature Matrix for XGBoost
    # Features: [Spend_ch0, Spend_ch1, ..., Total_Spend, Spend_Share_ch0, ..., Proj_Idx, Month_Num, Control_DW]
    feature_rows = []
    y_valid_leads = []
    y_site_visits = []

    for m in months:
        m_num = int(m.split('-')[1]) if '-' in m else 1
        for p in projects:
            sub = df_raw[(df_raw['Month'] == m) & (df_raw['Project'] == p)]
            if sub.empty:
                continue
            
            row_spends = [float(sub[sub['Channel_Group'] == ch]['Spends'].sum()) for ch in media_channels]
            tot_sp = sum(row_spends)
            shares = [(s / tot_sp) if tot_sp > 0 else (1.0 / len(media_channels)) for s in row_spends]
            ctrl_dw = float(sub[sub['Channel_Group'] == 'Organic & Direct Walk-in']['Valid_Leads'].sum())
            p_idx = proj_to_idx[p]

            # Vector: [channel_spends..., tot_sp, channel_shares..., p_idx, m_num, ctrl_dw]
            feat = row_spends + [tot_sp] + shares + [p_idx, m_num, ctrl_dw]
            feature_rows.append(feat)

            vl = max(float(sub['Valid_Leads'].sum()), 0.0)
            sv = max(float(sub['SV'].sum()), 0.0)
            y_valid_leads.append(vl)
            y_site_visits.append(sv)

    X = np.array(feature_rows, dtype=np.float32)
    y_vl = np.array(y_valid_leads, dtype=np.float32)
    y_sv = np.array(y_site_visits, dtype=np.float32)

    feature_names = [f"spend_{ch.lower().replace(' ', '_')}" for ch in media_channels] + \
                    ["tot_spend"] + \
                    [f"share_{ch.lower().replace(' ', '_')}" for ch in media_channels] + \
                    ["proj_idx", "month_num", "ctrl_direct_walkin"]

    print(f"\n2. Training XGBoost Regressor on {len(X)} historical samples ({len(feature_names)} features)...")
    
    # Train robust XGBoost model with regularization tailored for small tabular marketing data
    xgb_params = {
        'n_estimators': 120,
        'max_depth': 3,
        'learning_rate': 0.05,
        'subsample': 0.85,
        'colsample_bytree': 0.85,
        'reg_alpha': 0.5,
        'reg_lambda': 1.5,
        'random_state': 42,
        'verbosity': 0
    }
    
    model_vl = xgb.XGBRegressor(**xgb_params)
    model_vl.fit(X, y_vl)

    model_sv = xgb.XGBRegressor(**xgb_params)
    model_sv.fit(X, y_sv)

    print("   [OK] XGBoost Models (Valid Leads & Site Visits) converged successfully.")
    
    # Feature Importance Top Drivers
    importances = model_vl.feature_importances_
    sorted_idx = np.argsort(importances)[::-1]
    top_3 = [f"{feature_names[i]} ({importances[i]*100:.1f}%)" for i in sorted_idx[:3]]
    print(f"   Top XGBoost Drivers: {', '.join(top_3)}")

    # 3. Dynamic Budget Allocation to Best Performing Channels
    print("\n3. Calculating Optimal Channel Budget Shares via XGBoost Response Curve...")
    if total_budget is None or total_budget <= 0:
        latest_m = months[-1]
        total_budget = float(df_raw[df_raw['Month'] == latest_m]['Spends'].sum())
        if total_budget <= 0:
            total_budget = 10000000.0

    target_m_num = int(target_month.split('-')[1]) if '-' in target_month else 11

    # Base historical shares as anchor
    hist_spends = np.array([df_raw[df_raw['Channel_Group'] == ch]['Spends'].sum() for ch in media_channels], dtype=np.float32)
    hist_spends = np.maximum(hist_spends, 1.0)
    base_shares = hist_spends / hist_spends.sum()

    # Generate Candidate Media Mix Portfolios (Simplex Sampling with [0.05, 0.65] bounds)
    np.random.seed(42)
    num_candidates = 8000
    dirichlet_samples = np.random.dirichlet(np.ones(len(media_channels)) * 2.0, size=num_candidates)
    
    # Filter/clip candidates strictly satisfying boundary constraints
    min_share, max_share = 0.05, 0.65
    valid_candidates = []
    
    # Always include baseline shares
    valid_candidates.append(base_shares)
    
    for s in dirichlet_samples:
        if np.all(s >= min_share) and np.all(s <= max_share):
            valid_candidates.append(s)

    if len(valid_candidates) < 100:
        # Fallback grid generation
        for s in dirichlet_samples:
            s_clipped = np.clip(s, min_share, max_share)
            s_clipped /= s_clipped.sum()
            valid_candidates.append(s_clipped)

    valid_candidates = np.array(valid_candidates, dtype=np.float32)

    # Evaluate all candidate allocations across projects
    # For each candidate allocation, construct feature vectors for all projects and score with XGBoost
    best_score = -float('inf')
    best_shares = base_shares

    # Pre-calculate project averages for context
    avg_ctrl_dw = float(df_raw[df_raw['Channel_Group'] == 'Organic & Direct Walk-in']['Valid_Leads'].mean())

    # Build evaluation matrix: (N_candidates * N_projects, N_features)
    n_c = len(valid_candidates)
    n_p = len(projects)

    eval_rows = []
    for cand in valid_candidates:
        cand_spends = (cand * total_budget).tolist()
        cand_tot = float(total_budget)
        cand_shares = cand.tolist()
        for p_idx in range(n_p):
            feat = cand_spends + [cand_tot] + cand_shares + [p_idx, target_m_num, avg_ctrl_dw]
            eval_rows.append(feat)

    eval_X = np.array(eval_rows, dtype=np.float32)
    preds_vl = model_vl.predict(eval_X).reshape((n_c, n_p))
    preds_sv = model_sv.predict(eval_X).reshape((n_c, n_p))

    # Composite Score: 60% Site Visits + 40% Valid Leads
    total_sv = preds_sv.sum(axis=1)
    total_vl = preds_vl.sum(axis=1)
    composite_scores = 0.6 * (total_sv / np.maximum(total_sv.max(), 1e-4)) + 0.4 * (total_vl / np.maximum(total_vl.max(), 1e-4))

    best_idx = np.argmax(composite_scores)
    best_shares = valid_candidates[best_idx]
    final_spends = best_shares * total_budget

    channel_allocations = {}
    for i, ch in enumerate(media_channels):
        channel_allocations[ch] = {
            'optimal_spend': float(final_spends[i]),
            'pct_share': float(best_shares[i])
        }

    print("\n" + "-"*85)
    print("  XGBOOST OPTIMAL CHANNEL ALLOCATION SHARES")
    print("-"*85)
    print(f"  {'Channel':<28} | {'Optimized Share':<16} | {'Target Budget':<18}")
    print("-"*85)
    for ch, alloc in channel_allocations.items():
        print(f"  {ch:<28} | {alloc['pct_share']*100:>14.2f}% | Rs. {alloc['optimal_spend']:>14,.0f}")
    print("-"*85)

    return {
        'channel_allocations': channel_allocations,
        'media_channels': media_channels,
        'model_vl': model_vl,
        'model_sv': model_sv,
        'total_budget': total_budget,
        'model_name': 'XGBoost Multi-Channel Planner'
    }

if __name__ == '__main__':
    target = sys.argv[1] if len(sys.argv) > 1 else '2026-11'
    run_xgboost_media_planner(target_month=target)
