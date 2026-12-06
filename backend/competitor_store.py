"""
Competitor & Own-Project Creative Intelligence Store (`data/competitors/`).
Loads scraped creative & performance metrics from `data/competitors/*.json` or `*.csv`,
applies project codename masking (BeCloud, SkyIsTheLimit, Gusian, Sphere),
and surfaces top long-running / high-performing creatives.
"""

import csv
import json
import os
from typing import Any, Dict, List, Optional

from .project_aliases import mask_payload

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMPETITORS_DIR = os.path.join(BASE_DIR, "data", "competitors")
MEDIA_SITE_BASE = os.getenv("COMPETITOR_PORTAL_URL", "").rstrip("/")


def _abs_media_url(rel_or_abs: Optional[str]) -> Optional[str]:
    if not rel_or_abs or not isinstance(rel_or_abs, str):
        return None
    u = rel_or_abs.strip()
    if not u:
        return None
    if u.startswith("http://") or u.startswith("https://"):
        return u
    return f"{MEDIA_SITE_BASE}{u if u.startswith('/') else '/' + u}"


def _to_float(val: Any) -> float:
    if val is None or val == "":
        return 0.0
    try:
        return float(str(val).replace(",", "").replace("₹", "").replace("%", "").strip())
    except Exception:
        return 0.0


def load_competitor_records() -> Dict[str, Any]:
    os.makedirs(COMPETITORS_DIR, exist_ok=True)
    files = sorted(
        f for f in os.listdir(COMPETITORS_DIR)
        if f.lower().endswith((".json", ".csv"))
    )
    records: List[Dict[str, Any]] = []
    for fname in files:
        if fname == "competitors_summary.json":
            continue
        fpath = os.path.join(COMPETITORS_DIR, fname)
        default_section = (
            "our_creatives"
            if ("our" in fname.lower() or "home" in fname.lower())
            else "competitor_ads"
        )
        try:
            if fname.lower().endswith(".json"):
                with open(fpath, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                items: List[Dict[str, Any]] = []
                if isinstance(raw, list):
                    items = [r for r in raw if isinstance(r, dict)]
                elif isinstance(raw, dict):
                    for key in ("creatives", "competitors", "our_creatives", "items", "data", "rows"):
                        if isinstance(raw.get(key), list):
                            items.extend(item for item in raw[key] if isinstance(item, dict))
                for item in items:
                    row = dict(item)
                    row.setdefault("source_section", default_section)
                    delivery = row.get("delivery")
                    if isinstance(delivery, dict):
                        row.setdefault("days_running", delivery.get("days"))
                        row.setdefault("spend", delivery.get("spend"))
                        row.setdefault("leads", delivery.get("meta_leads"))
                    metrics = row.get("metrics")
                    if isinstance(metrics, dict):
                        for mk in ("spend", "impressions", "ctr", "cpl", "site_visits"):
                            if metrics.get(mk) is not None:
                                row.setdefault(mk, metrics.get(mk))
                        if metrics.get("crm_leads") is not None:
                            row.setdefault("leads", metrics.get("crm_leads"))
                    records.append(row)
            elif fname.lower().endswith(".csv"):
                with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                    reader = csv.DictReader(f)
                    records.extend({**dict(r), "source_section": default_section} for r in reader)
        except Exception:
            continue

    masked_records = mask_payload(records)
    return {
        "files": files,
        "count": len(masked_records),
        "records": masked_records,
    }


_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "is",
    "it", "me", "my", "of", "on", "or", "our", "ours", "the", "to", "with",
    "show", "get", "list", "find", "give", "pull", "fetch", "top", "best",
    "project", "projects", "creative", "creatives", "ad", "ads", "campaign",
    "competitor", "competitors", "update", "creative", "marketing",
    "codename", "code", "name", "names", "latest", "recent", "all",
}

_PROJECT_CODENAMES = ("becloud", "skyisthelimit", "gusian", "sphere")


def _extract_project_codename(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    masked = mask_payload(text).lower()
    for code in _PROJECT_CODENAMES:
        if code in masked:
            return code
    low = text.lower()
    if any(k in low for k in ("sky hab", "skyhab", "sky is the limit", "twoj")):
        return "skyisthelimit"
    if any(k in low for k in ("be cloud", "cloud 33", "cloud33", "oc33")):
        return "becloud"
    if any(k in low for k in ("galleria", "10x", "10 x")):
        return "gusian"
    if "siita" in low:
        return "sphere"
    return None


def query_competitor_creatives(
    query: Optional[str] = None,
    scope: str = "all",
    limit: int = 12,
    project: Optional[str] = None,
) -> Dict[str, Any]:
    """Queries scraped creative & metrics data from `data/competitors/`."""
    loaded = load_competitor_records()
    records = loaded["records"]

    if not records:
        return {
            "status": "no_scraped_data",
            "folder": COMPETITORS_DIR,
            "files": loaded["files"],
            "records": [],
            "message": (
                "No scraped creative files found in data/competitors/ yet. "
                "Please allow Chrome remote debugging so I can scrape "
                "the configured COMPETITOR_PORTAL_URL, or place JSON/CSV exports in data/competitors/."
            ),
            "ui": {
                "title": "Competitor & Project Creative Analysis",
                "subtitle": "Waiting for scraped data in data/competitors/",
                "table_columns": [],
                "table_rows": [],
                "text_output": (
                    "No scraped creative data found in data/competitors/ yet. "
                    "Allow Chrome remote debugging to scrape the configured COMPETITOR_PORTAL_URL."
                ),
            },
        }

    target_project = _extract_project_codename(project) or _extract_project_codename(query)

    filtered = records
    if target_project:
        # Strict project isolation: never fall back to other projects' creatives
        filtered = [
            r for r in filtered
            if str(r.get("project") or "").strip().lower() == target_project
        ]
    elif scope in ("competitors", "competitor"):
        filtered = [
            r for r in filtered
            if "our" not in str(r.get("source_section", "")).lower()
            and str(r.get("project") or "").strip().lower() not in _PROJECT_CODENAMES
        ]
    elif scope in ("ours", "our_projects", "own"):
        filtered = [
            r for r in filtered
            if "our" in str(r.get("source_section", "")).lower()
            or str(r.get("project") or "").strip().lower() in _PROJECT_CODENAMES
        ]

    if query and filtered:
        masked_q = mask_payload(query).lower()
        q_tokens = [
            t for t in masked_q.split()
            if len(t) >= 2 and t not in _STOP_WORDS and t != target_project
        ]
        if q_tokens:
            search_fields = (
                "project", "competitor", "advertiser", "ad_name", "campaign_name",
                "adset_name", "title", "text", "creative_type", "format",
                "platform", "cta", "link_description",
            )
            matched = [
                r for r in filtered
                if all(
                    t in " ".join(str(r.get(f) or "") for f in search_fields).lower()
                    for t in q_tokens
                )
            ]
            # If a specific project was matched, don't let noisy ASR words wipe out all its creatives
            if matched or not target_project:
                filtered = matched

    if not filtered:
        proj_label = target_project or (query or scope)
        return {
            "status": "no_matching_creatives",
            "files": loaded["files"],
            "total_records": len(records),
            "returned": 0,
            "creatives": [],
            "message": (
                f"No scraped creatives found for '{proj_label}' in data/competitors/. "
                "Currently stored project creatives are for: BeCloud, SkyIsTheLimit, and Gusian."
            ),
            "ui": {
                "title": "Competitor & Project Creative Analysis",
                "subtitle": f"0 creatives found for '{proj_label}'",
                "preview_cards": [],
                "table_columns": [],
                "table_rows": [],
                "chart": None,
                "raw_count": len(records),
                "text_output": (
                    f"No scraped creatives found for '{proj_label}' in data/competitors/. "
                    "Stored project creatives cover BeCloud, SkyIsTheLimit, and Gusian."
                ),
            },
        }

    # Rank by longevity (run_days / active_days / days_active) then performance
    def _rank_key(r: Dict[str, Any]):
        days = max(
            _to_float(r.get("run_days")),
            _to_float(r.get("active_days")),
            _to_float(r.get("days_running")),
            _to_float(r.get("longevity_days")),
        )
        perf = max(
            _to_float(r.get("ctr")),
            _to_float(r.get("leads")),
            _to_float(r.get("impressions")),
            _to_float(r.get("score")),
        )
        return (days, perf)

    ranked = sorted(filtered, key=_rank_key, reverse=True)[:max(1, min(limit, 30))]

    keys = list(ranked[0].keys()) if ranked else []
    priority_cols = [
        "competitor", "advertiser", "project", "ad_name", "title", "text",
        "format", "creative_type", "platform", "days_running", "spend", "leads",
        "cta", "is_active", "versions",
    ]
    cols = [k for k in priority_cols if k in keys]
    for k in keys:
        if k not in cols and k != "source_section":
            cols.append(k)
    cols = cols[:8]

    table_rows = [[str(r.get(k, ""))[:44] for k in cols] for r in ranked]

    y_col = next((c for c in ("days_running", "run_days", "active_days", "spend", "leads", "impressions", "ctr", "score") if c in keys), None)
    x_col = next((c for c in ("competitor", "advertiser", "project", "ad_name", "title") if c in keys), cols[0] if cols else "")
    chart = None
    if y_col and x_col:
        vals = [round(_to_float(r.get(y_col)), 2) for r in ranked[:12]]
        if any(v > 0 for v in vals):
            chart = {
                "chart_type": "bar",
                "labels": [str(r.get(x_col, ""))[:22] for r in ranked[:12]],
                "datasets": [{"label": y_col.replace("_", " ").title(), "data": vals}],
            }

    preview_cards: List[Dict[str, Any]] = []
    for idx_pc, r in enumerate(ranked[:6]):
        img_url = _abs_media_url(r.get("thumbnail_url") or r.get("image_url"))
        if not img_url and r.get("logo_url"):
            img_url = _abs_media_url(r.get("logo_url"))
        fallback_img = f"/api/creatives/archive/cr-2026-{(idx_pc % 15) + 1:03d}.png"
        if not img_url:
            img_url = fallback_img
        brand = r.get("competitor") or r.get("advertiser") or r.get("project") or "Creative"
        headline = r.get("title") or r.get("ad_name") or brand
        days = int(_to_float(r.get("days_running") or r.get("run_days") or r.get("active_days")))
        meta_parts = [p for p in [
            r.get("platform"),
            f"{days}d active" if days > 0 else None,
            r.get("media") or r.get("creative_type") or r.get("format"),
            r.get("cta"),
        ] if p]
        preview_cards.append({
            "brand": str(brand),
            "title": str(headline)[:70],
            "subtitle": " • ".join(str(x) for x in meta_parts),
            "text": str(r.get("text") or "")[:160],
            "image_url": img_url,
            "fallback_image_url": fallback_img,
            "ad_url": r.get("ad_url"),
        })

    return {
        "status": "ok",
        "files": loaded["files"],
        "total_records": len(records),
        "returned": len(ranked),
        "creatives": ranked,
        "ui": {
            "title": "Competitor & Project Creative Analysis",
            "subtitle": f"Source: data/competitors/ ({len(ranked)} top creatives shown)",
            "preview_cards": preview_cards,
            "table_columns": [c.replace("_", " ").title() for c in cols],
            "table_rows": table_rows,
            "chart": chart,
            "raw_count": len(records),
        },
    }
