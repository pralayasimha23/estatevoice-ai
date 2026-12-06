import os
import sys
import sqlite3
import datetime
import warnings
import numpy as np
import pandas as pd

# Suppress ConvergenceWarnings from statsmodels for clean CLI output
from statsmodels.tools.sm_exceptions import ConvergenceWarning
warnings.simplefilter('ignore', ConvergenceWarning)
warnings.simplefilter('ignore', UserWarning)

from statsmodels.tsa.arima.model import ARIMA

def fit_best_arima(series, max_p=2, max_d=1, max_q=2):
    """
    Fits ARIMA model over candidate (p, d, q) orders and selects best model via AIC.
    Gracefully falls back to simpler models if convergence issues occur.
    """
    series = np.asarray(series, dtype=float)
    n = len(series)
    
    if n < 3:
        # Fallback to mean if series is too short
        return float(np.mean(series)) if n > 0 else 0.0

    # If series is constant
    if np.all(series == series[0]):
        return float(series[0])

    candidate_orders = [
        (1, 1, 0),
        (0, 1, 1),
        (1, 0, 0),
        (0, 1, 0),
        (1, 1, 1),
        (2, 1, 0),
        (0, 0, 1)
    ]
    
    best_aic = float('inf')
    best_forecast = None
    
    for order in candidate_orders:
        p, d, q = order
        if p + d + q >= n:
            continue
        try:
            mod = ARIMA(series, order=order, enforce_stationarity=False, enforce_invertibility=False)
            res = mod.fit()
            if not np.isnan(res.aic) and res.aic < best_aic:
                fc = res.forecast(steps=1)[0]
                if not np.isnan(fc) and not np.isinf(fc):
                    best_aic = res.aic
                    best_forecast = fc
        except Exception:
            continue
            
    if best_forecast is None:
        # Fallback: simple exponentially weighted or moving average
        weights = np.linspace(0.5, 1.0, n)
        weights /= weights.sum()
        best_forecast = float(np.dot(series, weights))
        
    return max(0.0, float(best_forecast))

def run_arima_media_planner(target_month="2026-12", db_path=None, total_budget=None, per_project_budgets=None):
    """
    Fits ARIMA Time Series Forecasting models on historical channel spends and KPIs
    prior to target_month, forecasting optimal channel distribution based on autoregressive
    temporal momentum and channel trends while strictly locking the total budget envelope.
    """
    print("\n" + "="*85)
    print("  ARIMA / SARIMA TIME SERIES MEDIA PLAN PROJECTION ENGINE")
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
    print(f"   Historical Lookback: {len(months)} Months ({months[0]} to {months[-1]}) across {len(projects)} Projects.")

    # Identify candidate channels with active spends
    ch_spend_totals = df_raw.groupby('Channel_Group')['Spends'].sum()
    candidate_channels = ['Meta Ads', 'Google Ads', 'Portals & Aggregators', 'Outdoor & BTL Marketing']
    media_channels = [ch for ch in candidate_channels if ch_spend_totals.get(ch, 0) > 0]
    print(f"   Active Paid Media Channels for ARIMA: {media_channels}")

    print("\n2. Fitting Auto-Regressive ARIMA Models for each Media Channel...")
    raw_forecasts = {}
    channel_history = {}

    for ch in media_channels:
        # Build aggregated monthly time-series for channel across projects
        ch_df = df_raw[df_raw['Channel_Group'] == ch].groupby('Month')['Spends'].sum().reindex(months, fill_value=0.0)
        sp_series = ch_df.values
        channel_history[ch] = sp_series
        
        fc = fit_best_arima(sp_series)
        raw_forecasts[ch] = fc
        print(f"   - {ch:<24} : Historical Avg = Rs. {np.mean(sp_series):>12,.0f} | ARIMA 1-Step Forecast = Rs. {fc:>12,.0f}")

    # 3. Determine reference total budget
    if total_budget is None or total_budget <= 0:
        latest_m = months[-1]
        total_budget = float(df_raw[df_raw['Month'] == latest_m]['Spends'].sum())
        if total_budget <= 0:
            total_budget = 10000000.0

    print(f"\n3. Normalizing to Locked Total Budget Envelope: Rs. {total_budget:,.2f}...")
    sum_forecasts = sum(raw_forecasts.values())
    if sum_forecasts <= 0:
        sum_forecasts = 1.0

    channel_allocations = {}
    for ch in media_channels:
        share = raw_forecasts[ch] / sum_forecasts
        optimal_spend = share * total_budget
        channel_allocations[ch] = {
            'optimal_spend': float(optimal_spend),
            'pct_share': float(share),
            'raw_arima_forecast': float(raw_forecasts[ch])
        }

    print("\n" + "-"*85)
    print("  ARIMA TIME SERIES OPTIMAL CHANNEL MIX ALLOCATION")
    print("-"*85)
    print(f"  {'Channel':<28} | {'Forecast Share':<16} | {'Target Budget':<18}")
    print("-"*85)
    for ch, alloc in channel_allocations.items():
        print(f"  {ch:<28} | {alloc['pct_share']*100:>14.2f}% | Rs. {alloc['optimal_spend']:>14,.0f}")
    print("-"*85)

    return {
        'channel_allocations': channel_allocations,
        'media_channels': media_channels,
        'raw_forecasts': raw_forecasts,
        'total_budget': total_budget,
        'model_name': 'ARIMA Time Series Forecaster'
    }

if __name__ == '__main__':
    target = sys.argv[1] if len(sys.argv) > 1 else '2026-11'
    run_arima_media_planner(target_month=target)
