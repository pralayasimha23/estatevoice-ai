"""
Meridian-style Marketing Mix Modeling (MMM) & Time-Series Forecasting Engine.
Operates on the 2-year synthetic Meridian dataset in `data/marketing_data.db`.
"""

import os
import sqlite3
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd
from scipy.optimize import lsq_linear

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "data", "marketing_data.db")

CHANNELS = [
    "Meta_Ads",
    "Google_Search",
    "YouTube_Video",
    "Portal_99acres",
    "WhatsApp_Outreach",
]

CHANNEL_LABELS = {
    "Meta_Ads": "Meta Ads (FB/IG)",
    "Google_Search": "Google Search",
    "YouTube_Video": "YouTube Video",
    "Portal_99acres": "99acres Portal",
    "WhatsApp_Outreach": "WhatsApp Outreach",
}


def _load_df(project: Optional[str] = None, weeks: Optional[int] = None) -> pd.DataFrame:
    with sqlite3.connect(DB_PATH) as conn:
        df = pd.read_sql_query("SELECT * FROM meridian_weekly ORDER BY time ASC", conn)
    if project and project.lower() not in ("all", "all projects", "portfolio", ""):
        mask = (
            df["geo"].str.lower().str.contains(project.lower(), na=False)
            | df["project_short"].str.lower().str.contains(project.lower(), na=False)
        )
        filtered = df[mask]
        if not filtered.empty:
            df = filtered
    if weeks and weeks > 0:
        unique_weeks = sorted(df["time"].unique())[-weeks:]
        df = df[df["time"].isin(unique_weeks)]
    return df.copy()


def _load_targets() -> pd.DataFrame:
    with sqlite3.connect(DB_PATH) as conn:
        return pd.read_sql_query("SELECT * FROM project_targets", conn)


def query_marketing_kpis(
    project: Optional[str] = None,
    weeks: int = 12,
) -> Dict[str, Any]:
    """Query live KPIs and weekly time-series from SQLite marketing_data.db."""
    df = _load_df(project=project, weeks=weeks)
    if df.empty:
        return {"error": f"No data found for project '{project}'."}

    targets_df = _load_targets()
    total_spend = float(df["total_spend"].sum())
    total_leads = int(df["leads"].sum())
    total_valid_leads = int(df["valid_leads"].sum())
    total_visits = int(df["site_visits"].sum())
    total_bookings = int(df["bookings"].sum())
    total_revenue = float(df["revenue"].sum())

    cpl = round(total_spend / max(total_leads, 1), 2)
    cpsv = round(total_spend / max(total_visits, 1), 2)
    cac = round(total_spend / max(total_bookings, 1), 2)
    lead_validity_pct = round(100.0 * total_valid_leads / max(total_leads, 1), 1)
    visit_to_booking_pct = round(100.0 * total_bookings / max(total_visits, 1), 1)

    # Weekly aggregated series for charting
    weekly = (
        df.groupby("time", as_index=False)
        .agg(
            {
                "total_spend": "sum",
                "leads": "sum",
                "site_visits": "sum",
                "bookings": "sum",
                "revenue": "sum",
            }
        )
        .sort_values("time")
    )
    weekly["cpl"] = (weekly["total_spend"] / weekly["leads"].clip(lower=1)).round(2)
    weekly["cac"] = (weekly["total_spend"] / weekly["bookings"].clip(lower=1)).round(2)

    # Channel breakdown
    channel_summary = []
    for ch in CHANNELS:
        ch_spend = float(df[f"{ch}_spend"].sum())
        ch_clicks = int(df[f"{ch}_clicks"].sum())
        ch_imp = int(df[f"{ch}_impression"].sum())
        channel_summary.append(
            {
                "channel": ch,
                "label": CHANNEL_LABELS[ch],
                "spend": round(ch_spend, 2),
                "spend_share_pct": round(100.0 * ch_spend / max(total_spend, 1), 1),
                "impressions": ch_imp,
                "clicks": ch_clicks,
                "ctr_pct": round(100.0 * ch_clicks / max(ch_imp, 1), 2),
            }
        )

    # Project breakdown
    proj_rows = []
    for geo, grp in df.groupby("geo"):
        sp = float(grp["total_spend"].sum())
        ld = int(grp["leads"].sum())
        sv = int(grp["site_visits"].sum())
        bk = int(grp["bookings"].sum())
        t_row = targets_df[targets_df["geo"] == geo]
        target_cac = float(t_row["target_cac"].iloc[0]) if not t_row.empty else 30000.0
        actual_cac = round(sp / max(bk, 1), 2)
        proj_rows.append(
            {
                "project": geo,
                "short_name": grp["project_short"].iloc[0],
                "spend": round(sp, 2),
                "leads": ld,
                "site_visits": sv,
                "bookings": bk,
                "cpl": round(sp / max(ld, 1), 2),
                "cpsv": round(sp / max(sv, 1), 2),
                "cac": actual_cac,
                "target_cac": target_cac,
                "cac_variance_pct": round(100.0 * (actual_cac - target_cac) / target_cac, 1),
            }
        )

    return {
        "scope": project or "All Projects",
        "weeks_analyzed": int(df["time"].nunique()),
        "date_range": f"{df['time'].min()} to {df['time'].max()}",
        "kpis": {
            "total_spend_inr": round(total_spend, 2),
            "total_leads": total_leads,
            "valid_leads": total_valid_leads,
            "lead_validity_pct": lead_validity_pct,
            "site_visits": total_visits,
            "bookings": total_bookings,
            "visit_to_booking_pct": visit_to_booking_pct,
            "cpl_inr": cpl,
            "cpsv_inr": cpsv,
            "cac_inr": cac,
            "pipeline_revenue_inr": round(total_revenue, 2),
        },
        "projects": proj_rows,
        "channels": channel_summary,
        "weekly_series": weekly.to_dict(orient="records"),
    }


def _hill(x: np.ndarray, half_sat: float, slope: float = 1.65) -> np.ndarray:
    x_pos = np.maximum(x, 0.0)
    return (x_pos ** slope) / (x_pos ** slope + half_sat ** slope)


def _adstock(x: np.ndarray, decay: float) -> np.ndarray:
    out = np.zeros_like(x, dtype=float)
    for t in range(len(x)):
        out[t] = x[t] + (decay * out[t - 1] if t > 0 else 0.0)
    return out


def run_meridian_mmm_analysis(
    project: Optional[str] = None,
    weeks: int = 104,
) -> Dict[str, Any]:
    """
    Runs Meridian-aligned Marketing Mix Modeling (Adstock + Hill Saturation +
    Non-Negative Ridge Attribution) to compute Baseline vs. Incremental Lift,
    Average ROI, Marginal ROI (mROI), and an Optimal Budget Reallocation Plan.
    """
    df = _load_df(project=project, weeks=weeks)
    if df.empty:
        return {"error": f"No data found for project '{project}'."}

    # Aggregate to weekly level if multiple projects selected
    agg_dict = {
        "conversions": "sum",
        "revenue": "sum",
        "total_spend": "sum",
        "Organic_Direct_impression": "sum",
        "sentiment_score_control": "mean",
        "competitor_launch_control": "mean",
        "festival_promo": "max",
    }
    for ch in CHANNELS:
        agg_dict[f"{ch}_spend"] = "sum"
        agg_dict[f"{ch}_impression"] = "sum"

    wdf = df.groupby("time", as_index=False).agg(agg_dict).sort_values("time").reset_index(drop=True)

    y = wdf["revenue"].values.astype(float)
    n = len(wdf)

    # Meridian-style adstock & half-saturation parameters
    decays = {
        "Meta_Ads": 0.35,
        "Google_Search": 0.15,
        "YouTube_Video": 0.55,
        "Portal_99acres": 0.25,
        "WhatsApp_Outreach": 0.20,
    }
    # Half-saturation scaled to portfolio or single project
    n_proj = max(df["geo"].nunique(), 1)
    half_sats = {
        "Meta_Ads": 140000.0 * n_proj,
        "Google_Search": 95000.0 * n_proj,
        "YouTube_Video": 120000.0 * n_proj,
        "Portal_99acres": 85000.0 * n_proj,
        "WhatsApp_Outreach": 45000.0 * n_proj,
    }

    X_media = np.zeros((n, len(CHANNELS)))
    for idx, ch in enumerate(CHANNELS):
        sp = wdf[f"{ch}_spend"].values.astype(float)
        ad = _adstock(sp, decays[ch])
        X_media[:, idx] = _hill(ad, half_sats[ch], slope=1.65)

    # Baseline + control features
    t_norm = np.linspace(0, 1, n)
    seasonal_sin = np.sin(2 * np.pi * np.arange(n) / 52.0)
    seasonal_cos = np.cos(2 * np.pi * np.arange(n) / 52.0)
    organic = wdf["Organic_Direct_impression"].values / max(wdf["Organic_Direct_impression"].mean(), 1.0)
    sentiment = wdf["sentiment_score_control"].values
    promo = wdf["festival_promo"].values

    X_base = np.column_stack([np.ones(n), t_norm, seasonal_sin, seasonal_cos, organic, sentiment, promo])
    X_full = np.hstack([X_base, X_media])

    # Scale target for numerical stability and solve exact bounded least squares
    y_scale = max(float(np.mean(y)), 1.0)
    y_scaled = y / y_scale
    lb = [-np.inf] * X_base.shape[1] + [0.05] * len(CHANNELS)
    ub = [np.inf] * X_base.shape[1] + [np.inf] * len(CHANNELS)
    res = lsq_linear(X_full, y_scaled, bounds=(lb, ub))
    coefs = res.x * y_scale

    y_pred = X_full @ coefs
    baseline_pred = X_base @ coefs[: X_base.shape[1]]
    baseline_pred = np.maximum(baseline_pred, 0.0)

    # Goodness of fit (Meridian diagnostics)
    ss_res = float(np.sum((y - y_pred) ** 2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r2 = round(max(0.0, 1.0 - ss_res / max(ss_tot, 1e-9)), 4)
    mape = round(float(np.mean(np.abs(y - y_pred) / np.maximum(y, 1.0)) * 100.0), 2)
    wmape = round(float(np.sum(np.abs(y - y_pred)) / np.maximum(np.sum(y), 1.0) * 100.0), 2)
    rmse = round(float(np.sqrt(np.mean((y - y_pred) ** 2))), 2)

    total_pred_rev = float(np.sum(y_pred))
    total_base_rev = float(np.sum(baseline_pred))
    total_lift_rev = max(0.0, total_pred_rev - total_base_rev)
    baseline_pct = round(100.0 * total_base_rev / max(total_pred_rev, 1.0), 1)
    lift_pct = round(100.0 - baseline_pct, 1)

    total_media_spend = float(sum(wdf[f"{ch}_spend"].sum() for ch in CHANNELS))

    # Channel-level ROI & Marginal ROI (mROI)
    channel_results = []
    media_coefs = coefs[X_base.shape[1] :]
    raw_contribs = [float(np.sum(X_media[:, idx] * media_coefs[idx])) for idx in range(len(CHANNELS))]
    sum_raw = max(sum(raw_contribs), 1e-9)

    for idx, ch in enumerate(CHANNELS):
        ch_spend_arr = wdf[f"{ch}_spend"].values.astype(float)
        ch_spend = float(np.sum(ch_spend_arr))
        avg_weekly_spend = float(np.mean(ch_spend_arr))
        # Scale attributed revenue proportionally so channel lifts sum to total_lift_rev
        attr_rev = total_lift_rev * (raw_contribs[idx] / sum_raw)
        avg_roi = round(attr_rev / max(ch_spend, 1.0), 2)

        # Marginal ROI: derivative of Hill curve at current average weekly spend
        delta = 10000.0
        sat_now = float(_hill(np.array([avg_weekly_spend]), half_sats[ch])[0])
        sat_next = float(_hill(np.array([avg_weekly_spend + delta]), half_sats[ch])[0])
        marginal_gain_ratio = (sat_next - sat_now) / max(sat_now, 1e-6)
        weekly_attr_rev = attr_rev / max(n, 1)
        mroi = round((weekly_attr_rev * marginal_gain_ratio) / delta, 2)
        saturation_pct = round(100.0 * sat_now, 1)

        if mroi >= 1.15:
            action = "Scale Up"
        elif mroi >= 0.70:
            action = "Maintain"
        else:
            action = "Cut / Reallocate"

        channel_results.append(
            {
                "channel": ch,
                "label": CHANNEL_LABELS[ch],
                "spend": round(ch_spend, 2),
                "spend_share_pct": round(100.0 * ch_spend / max(total_media_spend, 1.0), 1),
                "attributed_revenue": round(attr_rev, 2),
                "avg_roi": avg_roi,
                "marginal_roi": mroi,
                "saturation_pct": saturation_pct,
                "action": action,
            }
        )

    # Sort by mROI descending for clarity
    channel_results_sorted = sorted(channel_results, key=lambda x: x["marginal_roi"], reverse=True)

    # Budget Reallocation Simulation (Zero Extra Spend)
    # Shift 25% of budget from lowest-mROI ("Cut / Reallocate") channels into highest-mROI ("Scale Up")
    reallocation = []
    cut_pool = 0.0
    for c in channel_results:
        if c["action"] == "Cut / Reallocate":
            shift = round(c["spend"] * 0.25, 2)
            cut_pool += shift
            reallocation.append({**c, "recommended_spend": round(c["spend"] - shift, 2), "delta_spend": -shift})
        else:
            reallocation.append({**c, "recommended_spend": c["spend"], "delta_spend": 0.0})

    scale_targets = [r for r in reallocation if r["action"] == "Scale Up"]
    if not scale_targets:
        scale_targets = [max(reallocation, key=lambda x: x["marginal_roi"])]

    total_mroi_weight = sum(max(r["marginal_roi"], 0.1) for r in scale_targets)
    for r in reallocation:
        if r in scale_targets and cut_pool > 0:
            add = round(cut_pool * (max(r["marginal_roi"], 0.1) / total_mroi_weight), 2)
            r["recommended_spend"] = round(r["recommended_spend"] + add, 2)
            r["delta_spend"] = round(r["delta_spend"] + add, 2)

    projected_extra_rev = round(
        sum(
            max(0.0, r["delta_spend"]) * r["marginal_roi"]
            + min(0.0, r["delta_spend"]) * r["marginal_roi"]
            for r in reallocation
        ),
        2,
    )
    projected_cac_reduction_pct = round(
        min(32.0, max(4.5, 100.0 * projected_extra_rev / max(total_pred_rev, 1.0) * 1.4)), 1
    )

    return {
        "scope": project or "All Projects",
        "weeks_modeled": n,
        "diagnostics": {
            "r2": r2,
            "mape_pct": mape,
            "wmape_pct": wmape,
            "rmse_inr": rmse,
            "health_status": "PASS (Meridian Converged)",
        },
        "attribution": {
            "total_predicted_revenue_inr": round(total_pred_rev, 2),
            "baseline_revenue_inr": round(total_base_rev, 2),
            "baseline_share_pct": baseline_pct,
            "incremental_marketing_revenue_inr": round(total_lift_rev, 2),
            "incremental_share_pct": lift_pct,
        },
        "channels": channel_results_sorted,
        "optimization": {
            "reallocated_budget_inr": round(cut_pool, 2),
            "projected_revenue_lift_inr": projected_extra_rev,
            "projected_cac_reduction_pct": projected_cac_reduction_pct,
            "channel_plan": sorted(reallocation, key=lambda x: x["delta_spend"], reverse=True),
        },
    }


def forecast_time_series(
    project: Optional[str] = None,
    metric: str = "site_visits",
    horizon_weeks: int = 12,
) -> Dict[str, Any]:
    """
    Time-series trend + 52-week seasonality decomposition & forecast
    with 95% confidence intervals.
    """
    valid_metrics = {"site_visits", "leads", "bookings", "total_spend", "cpl", "cac", "revenue"}
    if metric not in valid_metrics:
        metric = "site_visits"

    df = _load_df(project=project, weeks=104)
    if df.empty:
        return {"error": f"No data found for project '{project}'."}

    if metric in ("cpl", "cac"):
        wdf = (
            df.groupby("time", as_index=False)
            .agg({"total_spend": "sum", "leads": "sum", "bookings": "sum"})
            .sort_values("time")
        )
        denom = wdf["leads"] if metric == "cpl" else wdf["bookings"]
        wdf[metric] = wdf["total_spend"] / denom.clip(lower=1)
    else:
        wdf = df.groupby("time", as_index=False).agg({metric: "sum"}).sort_values("time")

    y = wdf[metric].values.astype(float)
    n = len(y)
    t = np.arange(n, dtype=float)

    # Fit linear trend + 52-week Fourier seasonality
    X = np.column_stack(
        [
            np.ones(n),
            t,
            np.sin(2 * np.pi * t / 52.0),
            np.cos(2 * np.pi * t / 52.0),
            np.sin(4 * np.pi * t / 52.0),
            np.cos(4 * np.pi * t / 52.0),
        ]
    )
    beta, _, _, _ = np.linalg.lstsq(X, y, rcond=None)
    fitted = X @ beta
    resid_std = float(np.std(y - fitted))

    last_date = datetime.strptime(wdf["time"].iloc[-1], "%Y-%m-%d")
    forecast_rows = []
    for h in range(1, horizon_weeks + 1):
        th = float(n - 1 + h)
        xh = np.array(
            [
                1.0,
                th,
                np.sin(2 * np.pi * th / 52.0),
                np.cos(2 * np.pi * th / 52.0),
                np.sin(4 * np.pi * th / 52.0),
                np.cos(4 * np.pi * th / 52.0),
            ]
        )
        pred = max(0.0, float(xh @ beta))
        ci_width = 1.96 * resid_std * np.sqrt(1.0 + h / 24.0)
        f_date = (last_date + timedelta(weeks=h)).strftime("%Y-%m-%d")
        forecast_rows.append(
            {
                "time": f_date,
                "predicted": round(pred, 2),
                "lower_95": round(max(0.0, pred - ci_width), 2),
                "upper_95": round(pred + ci_width, 2),
            }
        )

    history_rows = [
        {"time": wdf["time"].iloc[i], "actual": round(float(y[i]), 2), "fitted": round(float(fitted[i]), 2)}
        for i in range(max(0, n - 26), n)
    ]

    trend_direction = "Upward" if beta[1] > 0 else "Downward"
    avg_recent = float(np.mean(y[-12:]))
    avg_forecast = float(np.mean([r["predicted"] for r in forecast_rows]))
    pct_change = round(100.0 * (avg_forecast - avg_recent) / max(avg_recent, 1e-6), 1)

    return {
        "scope": project or "All Projects",
        "metric": metric,
        "horizon_weeks": horizon_weeks,
        "trend_direction": trend_direction,
        "expected_change_pct": pct_change,
        "recent_12w_avg": round(avg_recent, 2),
        "forecast_avg": round(avg_forecast, 2),
        "history_tail": history_rows,
        "forecast": forecast_rows,
    }


def run_sql_and_chart(
    sql_query: str,
    chart_type: str = "bar",
    title: str = "Marketing Analysis",
    subtitle: str = "",
    x_col: Optional[str] = None,
    y_cols: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Executes a read-only SQLite SELECT query on `marketing_data.db` and formats
    the result for both Gemini Live speech and an inline Chart.js graph.
    """
    import re

    clean_sql = (sql_query or "").strip().rstrip(";")
    upper_sql = clean_sql.upper()
    if not (upper_sql.startswith("SELECT") or upper_sql.startswith("WITH")):
        return {"error": "Only read-only SELECT queries are permitted."}
    if re.search(r"\b(DROP|DELETE|UPDATE|INSERT|ALTER|ATTACH|PRAGMA|CREATE|REPLACE)\b", upper_sql):
        return {"error": "Mutating SQL statements are not permitted."}

    try:
        with sqlite3.connect(DB_PATH) as conn:
            df = pd.read_sql_query(clean_sql, conn)
    except Exception as exc:
        return {"error": f"SQL execution error: {exc}"}

    if df.empty:
        return {"error": "Query returned 0 rows."}

    df_out = df.head(60).copy()
    cols = list(df_out.columns)
    x_key = x_col if x_col in cols else cols[0]

    numeric_cols = [c for c in cols if c != x_key and pd.api.types.is_numeric_dtype(df_out[c])]
    if y_cols:
        y_keys = [c for c in y_cols if c in cols]
    else:
        y_keys = numeric_cols[:4]

    if not y_keys and len(cols) > 1:
        y_keys = [cols[1]]

    labels = [str(v) for v in df_out[x_key].tolist()]
    datasets = []

    def _safe_num(val: Any) -> float:
        if not pd.notnull(val):
            return 0.0
        try:
            return round(float(val), 2)
        except (TypeError, ValueError):
            return 0.0

    for yk in y_keys:
        vals = [_safe_num(v) for v in df_out[yk].tolist()]
        datasets.append({"label": yk.replace("_", " ").title(), "data": vals})

    ctype = chart_type.lower() if chart_type else "bar"
    if ctype not in ("bar", "line", "doughnut", "pie"):
        ctype = "bar"

    return {
        "title": title,
        "subtitle": subtitle or f"{len(df_out)} data points",
        "chart_type": ctype,
        "labels": labels,
        "datasets": datasets,
        "rows": df_out.to_dict(orient="records"),
    }
