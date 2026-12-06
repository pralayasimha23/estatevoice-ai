"""
Generates 2 years (104 weeks) of synthetic real estate marketing data in
Google Meridian MMM + Time-Series format across 4 synthetic projects.
Populates both `data/meridian_2yr_synthetic.csv` and `data/marketing_data.db`.
"""

import os
import sqlite3
from datetime import datetime, timedelta
import numpy as np
import pandas as pd

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
CSV_PATH = os.path.join(DATA_DIR, "meridian_2yr_synthetic.csv")
DB_PATH = os.path.join(DATA_DIR, "marketing_data.db")

PROJECTS = [
    {
        "geo": "Meridian Heights (Bachupally)",
        "short_name": "Bachupally",
        "segment": "3BHK Luxury Apartments",
        "population": 420000,
        "base_weekly_visits": 18.0,
        "avg_ticket_lakhs": 92.0,  # Avg unit value ₹92L
        "booking_rate": 0.14,
        "target_cpl": 450.0,
        "target_cpsv": 3400.0,
        "target_cac": 28000.0,
        "spend_scale": 1.15,
    },
    {
        "geo": "Skyline Vista (Kokapet)",
        "short_name": "Kokapet",
        "segment": "4BHK Ultra-Luxury",
        "population": 310000,
        "base_weekly_visits": 14.0,
        "avg_ticket_lakhs": 165.0,
        "booking_rate": 0.12,
        "target_cpl": 680.0,
        "target_cpsv": 5200.0,
        "target_cac": 45000.0,
        "spend_scale": 1.35,
    },
    {
        "geo": "Emerald Enclave (Rajendranagar)",
        "short_name": "Rajendranagar",
        "segment": "Gated Villa Community",
        "population": 265000,
        "base_weekly_visits": 12.0,
        "avg_ticket_lakhs": 135.0,
        "booking_rate": 0.13,
        "target_cpl": 540.0,
        "target_cpsv": 4100.0,
        "target_cac": 35000.0,
        "spend_scale": 0.95,
    },
    {
        "geo": "Aurora Plotted (Kompally)",
        "short_name": "Kompally",
        "segment": "HMDA Plotted Development",
        "population": 380000,
        "base_weekly_visits": 22.0,
        "avg_ticket_lakhs": 58.0,
        "booking_rate": 0.16,
        "target_cpl": 310.0,
        "target_cpsv": 2200.0,
        "target_cac": 18500.0,
        "spend_scale": 0.85,
    },
]

CHANNELS = [
    "Meta_Ads",
    "Google_Search",
    "YouTube_Video",
    "Portal_99acres",
    "WhatsApp_Outreach",
]


def hill_saturation(x: np.ndarray, half_sat: float, slope: float = 1.6) -> np.ndarray:
    """Meridian-style Hill saturation curve for diminishing returns."""
    x_pos = np.maximum(x, 0.0)
    return (x_pos ** slope) / (x_pos ** slope + half_sat ** slope)


def geometric_adstock(x: np.ndarray, decay: float) -> np.ndarray:
    """Meridian-style geometric adstock carryover."""
    out = np.zeros_like(x, dtype=float)
    for t in range(len(x)):
        out[t] = x[t] + (decay * out[t - 1] if t > 0 else 0.0)
    return out


def generate_dataset(seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    n_weeks = 104  # 2 full years
    start_date = datetime(2024, 12, 2)
    weeks = [start_date + timedelta(weeks=i) for i in range(n_weeks)]

    rows = []
    for p_idx, proj in enumerate(PROJECTS):
        t = np.arange(n_weeks, dtype=float)

        # Seasonal real estate cycle (Diwali Oct-Nov, Ugadi Mar-Apr, Jan spike)
        month_arr = np.array([w.month for w in weeks])
        festival_promo = np.where(np.isin(month_arr, [3, 4, 10, 11]), 1.0, 0.0)
        seasonality = (
            1.0
            + 0.22 * np.sin(2 * np.pi * (t - 6) / 52.0)
            + 0.18 * festival_promo
            + 0.0025 * t  # steady 2-year market growth
        )

        # Controls
        sentiment_score = np.clip(
            0.65 + 0.12 * np.sin(2 * np.pi * t / 52.0) + rng.normal(0, 0.04, n_weeks),
            0.35,
            0.95,
        )
        competitor_launch = (rng.random(n_weeks) < 0.14).astype(float)

        # Channel weekly spends (INR)
        scale = proj["spend_scale"]
        spends = {
            "Meta_Ads": np.maximum(
                45000,
                scale * (95000 + 22000 * festival_promo + rng.normal(0, 14000, n_weeks)),
            ),
            # Intentionally overspend Google_Search to create realistic Meridian saturation insight
            "Google_Search": np.maximum(
                60000,
                scale * (165000 + 30000 * festival_promo + rng.normal(0, 18000, n_weeks)),
            ),
            "YouTube_Video": np.maximum(
                25000,
                scale * (55000 + 18000 * festival_promo + rng.normal(0, 11000, n_weeks)),
            ),
            "Portal_99acres": np.maximum(
                30000,
                scale * (65000 + 10000 * festival_promo + rng.normal(0, 8000, n_weeks)),
            ),
            "WhatsApp_Outreach": np.maximum(
                10000,
                scale * (24000 + 15000 * festival_promo + rng.normal(0, 4500, n_weeks)),
            ),
        }

        # CPM / CPC characteristics per channel
        cpm = {
            "Meta_Ads": 145.0,
            "Google_Search": 420.0,
            "YouTube_Video": 110.0,
            "Portal_99acres": 290.0,
            "WhatsApp_Outreach": 85.0,
        }
        ctr = {
            "Meta_Ads": 0.018,
            "Google_Search": 0.052,
            "YouTube_Video": 0.011,
            "Portal_99acres": 0.034,
            "WhatsApp_Outreach": 0.085,
        }

        impressions = {}
        clicks = {}
        for ch in CHANNELS:
            noise_cpm = cpm[ch] * rng.uniform(0.9, 1.12, n_weeks)
            impressions[ch] = np.round((spends[ch] / noise_cpm) * 1000).astype(int)
            clicks[ch] = np.round(
                impressions[ch] * ctr[ch] * rng.uniform(0.88, 1.15, n_weeks)
            ).astype(int)

        # Meridian Adstock + Hill Saturation -> Incremental Site Visits per channel
        adstock_decay = {
            "Meta_Ads": 0.35,
            "Google_Search": 0.15,
            "YouTube_Video": 0.55,
            "Portal_99acres": 0.25,
            "WhatsApp_Outreach": 0.20,
        }
        half_sat = {
            "Meta_Ads": 140000.0 * scale,
            "Google_Search": 95000.0 * scale,   # Saturates early -> low mROI!
            "YouTube_Video": 120000.0 * scale,
            "Portal_99acres": 85000.0 * scale,
            "WhatsApp_Outreach": 45000.0 * scale,
        }
        max_lift_visits = {
            "Meta_Ads": 16.0 * scale,
            "Google_Search": 11.5 * scale,
            "YouTube_Video": 11.0 * scale,
            "Portal_99acres": 8.5 * scale,
            "WhatsApp_Outreach": 9.5 * scale,
        }

        channel_visits = {}
        for ch in CHANNELS:
            adstocked = geometric_adstock(spends[ch], adstock_decay[ch])
            sat = hill_saturation(adstocked, half_sat[ch], slope=1.65)
            channel_visits[ch] = max_lift_visits[ch] * sat * (0.9 + 0.2 * festival_promo)

        organic_imp = np.round(
            (38000 + 9000 * seasonality + rng.normal(0, 3500, n_weeks))
        ).astype(int)

        baseline_visits = (
            proj["base_weekly_visits"]
            * seasonality
            * (0.85 + 0.25 * sentiment_score)
            * (1.0 - 0.08 * competitor_launch)
        )

        total_paid_visits = sum(channel_visits[ch] for ch in CHANNELS)
        site_visits = np.maximum(
            5,
            np.round(baseline_visits + total_paid_visits + rng.normal(0, 2.2, n_weeks)).astype(int),
        )

        # Leads & Bookings funnel
        total_clicks = sum(clicks[ch] for ch in CHANNELS)
        leads = np.maximum(
            site_visits * 3,
            np.round(total_clicks * 0.082 + site_visits * 2.1 + rng.normal(0, 12, n_weeks)).astype(int),
        )
        valid_leads = np.round(leads * rng.uniform(0.62, 0.76, n_weeks)).astype(int)
        bookings = np.maximum(
            1,
            np.round(site_visits * proj["booking_rate"] * rng.uniform(0.85, 1.18, n_weeks)).astype(int),
        )

        # Meridian KPI: conversions = site_visits (high-intent pipeline KPI), revenue_per_conversion = expected value
        rev_per_conv = np.round(
            proj["avg_ticket_lakhs"] * 100000 * proj["booking_rate"] * rng.uniform(0.95, 1.05, n_weeks),
            2,
        )

        for i, w in enumerate(weeks):
            total_spend = sum(float(spends[ch][i]) for ch in CHANNELS)
            row = {
                "time": w.strftime("%Y-%m-%d"),
                "geo": proj["geo"],
                "project_short": proj["short_name"],
                "segment": proj["segment"],
                "population": proj["population"],
                "conversions": int(site_visits[i]),
                "revenue_per_conversion": float(rev_per_conv[i]),
                "revenue": round(float(site_visits[i] * rev_per_conv[i]), 2),
                "leads": int(leads[i]),
                "valid_leads": int(valid_leads[i]),
                "site_visits": int(site_visits[i]),
                "bookings": int(bookings[i]),
                "total_spend": round(total_spend, 2),
                "cpl": round(total_spend / max(int(leads[i]), 1), 2),
                "cpsv": round(total_spend / max(int(site_visits[i]), 1), 2),
                "cac": round(total_spend / max(int(bookings[i]), 1), 2),
                "Organic_Direct_impression": int(organic_imp[i]),
                "sentiment_score_control": round(float(sentiment_score[i]), 4),
                "competitor_launch_control": float(competitor_launch[i]),
                "festival_promo": float(festival_promo[i]),
            }
            for ch in CHANNELS:
                row[f"{ch}_impression"] = int(impressions[ch][i])
                row[f"{ch}_clicks"] = int(clicks[ch][i])
                row[f"{ch}_spend"] = round(float(spends[ch][i]), 2)
            rows.append(row)

    df = pd.DataFrame(rows)
    return df


def save_all(df: pd.DataFrame) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    df.to_csv(CSV_PATH, index=False)

    targets_df = pd.DataFrame(PROJECTS)[
        [
            "geo",
            "short_name",
            "segment",
            "population",
            "avg_ticket_lakhs",
            "target_cpl",
            "target_cpsv",
            "target_cac",
        ]
    ]

    with sqlite3.connect(DB_PATH) as conn:
        df.to_sql("meridian_weekly", conn, if_exists="replace", index=False)
        targets_df.to_sql("project_targets", conn, if_exists="replace", index=False)

    print(f"Saved {len(df)} rows ({df['time'].nunique()} weeks x {df['geo'].nunique()} projects)")
    print(f"CSV: {CSV_PATH}")
    print(f"DB : {DB_PATH}")


if __name__ == "__main__":
    dataframe = generate_dataset()
    save_all(dataframe)
