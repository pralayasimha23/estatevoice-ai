"""
Live MCP Client Bridge for `meta-ads` and `google-ads` MCP servers.
Reads server commands & credentials dynamically from `mcp_config.json`
and invokes MCP tools over stdio without duplicating any secrets.
"""

import asyncio
import json
import os
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

MCP_CONFIG_PATH = os.path.expanduser(r"~\.gemini\config\mcp_config.json")
DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "marketing_data.db")


def _fallback_db_ads_rows(platform_channel: str, label: str) -> List[Dict[str, Any]]:
    import sqlite3
    if not os.path.isfile(DB_PATH):
        return []
    prefix = "Meta_Ads" if "meta" in platform_channel.lower() else "Google_Search"
    sp_col = f"{prefix}_spend"
    imp_col = f"{prefix}_impression"
    clk_col = f"{prefix}_clicks"
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                f"""
                SELECT geo AS project,
                       ROUND(SUM({sp_col}), 0) AS spend,
                       SUM({imp_col}) AS impressions,
                       SUM({clk_col}) AS clicks,
                       SUM(leads) AS total_leads,
                       ROUND(SUM(total_spend), 0) AS total_spend
                FROM meridian_weekly
                GROUP BY geo
                ORDER BY spend DESC
                """
            ).fetchall()
        out = []
        for r in rows:
            sp = float(r["spend"] or 0)
            tot_sp = max(float(r["total_spend"] or 0), 1.0)
            est_leads = int(round((float(r["total_leads"] or 0) * sp) / tot_sp))
            out.append({
                "campaign_name": f"{r['project']} — {label}",
                "status": "ACTIVE (Synced DB)",
                "spend": round(sp, 2),
                "impressions": int(r["impressions"] or 0),
                "clicks": int(r["clicks"] or 0),
                "leads": est_leads,
                "cpl": round(sp / max(est_leads, 1), 2),
            })
        return out
    except Exception:
        return []


def _load_server_params(server_name: str) -> StdioServerParameters:
    if not os.path.isfile(MCP_CONFIG_PATH):
        raise FileNotFoundError(f"MCP config not found at {MCP_CONFIG_PATH}")
    with open(MCP_CONFIG_PATH, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    srv = cfg.get("mcpServers", {}).get(server_name)
    if not srv:
        raise ValueError(f"MCP server '{server_name}' not configured in {MCP_CONFIG_PATH}")
    env = os.environ.copy()
    env.update(srv.get("env") or {})
    return StdioServerParameters(
        command=srv["command"],
        args=srv.get("args") or [],
        env=env,
    )


async def _call_mcp_inner(server_name: str, tool_name: str, arguments: Dict[str, Any]) -> Any:
    params = _load_server_params(server_name)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            res = await session.call_tool(tool_name, arguments=arguments)
            texts = [c.text for c in res.content if getattr(c, "text", None)]
            joined = "\n".join(texts).strip()
            try:
                return json.loads(joined)
            except Exception:
                return joined


async def call_mcp(server_name: str, tool_name: str, arguments: Dict[str, Any], timeout_sec: float = 60.0) -> Any:
    try:
        return await asyncio.wait_for(_call_mcp_inner(server_name, tool_name, arguments), timeout=timeout_sec)
    except asyncio.TimeoutError:
        return {
            "error": (
                f"Live {server_name} MCP call timed out after {int(timeout_sec)}s "
                "(likely scanning disabled/deactivated ad accounts during initialization)."
            )
        }


def _try_parse_markdown_or_csv(text: str) -> Optional[List[Dict[str, Any]]]:
    """Auto-detects Markdown pipe tables or CSV text and converts to list of dicts."""
    import csv
    import io

    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    pipe_lines = [ln for ln in lines if ln.startswith("|") and "|" in ln[1:]]
    if len(pipe_lines) >= 2:
        headers = [h.strip() for h in pipe_lines[0].strip("|").split("|")]
        rows_out: List[Dict[str, Any]] = []
        for ln in pipe_lines[1:]:
            cells = [c.strip() for c in ln.strip("|").split("|")]
            if all(set(c) <= {"-", ":", " "} for c in cells if c):
                continue
            if len(cells) < len(headers):
                cells += [""] * (len(headers) - len(cells))
            rows_out.append({headers[i]: cells[i] for i in range(len(headers))})
        if rows_out:
            return rows_out

    if len(lines) >= 2 and "," in lines[0]:
        try:
            reader = csv.DictReader(io.StringIO("\n".join(lines)))
            parsed = [dict(r) for r in reader]
            if parsed and len(parsed[0]) >= 2:
                return parsed
        except Exception:
            pass
    return None


def _prioritize_columns(keys: List[str], max_cols: int = 8) -> List[str]:
    priority = [
        "campaign_name", "name", "descriptive_name", "adset_name", "ad_name",
        "keyword", "search_term", "status", "type", "spend", "amount_spent",
        "cost", "impressions", "clicks", "ctr_percent", "conversions",
        "leads", "cpl", "cpa", "avg_cpc",
    ]
    ordered = [k for k in priority if k in keys]
    for k in keys:
        if k not in ordered:
            ordered.append(k)
    return ordered[:max_cols]


def _to_float(val: Any) -> float:
    if val is None or val == "":
        return 0.0
    try:
        cleaned = str(val).replace(",", "").replace("₹", "").replace("$", "").replace("%", "").strip()
        return float(cleaned)
    except Exception:
        return 0.0


def _normalize_rows(data: Any) -> Any:
    """Unwraps nested dict payloads or Markdown/CSV strings into a list of dicts when possible."""
    if isinstance(data, dict):
        for k in ("data", "campaigns", "results", "items", "accounts", "rows"):
            if isinstance(data.get(k), list):
                data = data[k]
                break

    if isinstance(data, str):
        parsed = _try_parse_markdown_or_csv(data)
        if parsed:
            data = parsed

    if isinstance(data, list) and data and isinstance(data[0], dict):
        metric_keys = [
            k for k in ("cost", "spend", "amount_spent", "clicks", "impressions", "conversions", "leads")
            if k in data[0]
        ]
        if metric_keys:
            non_zero = [
                row for row in data
                if any(_to_float(row.get(k)) > 0 for k in metric_keys)
            ]
            active_rows = non_zero if non_zero else data
            active_rows = sorted(
                active_rows,
                key=lambda row: tuple(_to_float(row.get(k)) for k in metric_keys),
                reverse=True,
            )
            return active_rows
    return data


def _parse_rows_to_table_and_chart(
    data: Any,
    title: str,
    subtitle: str,
    preferred_x: List[str],
    preferred_y: List[str],
) -> Dict[str, Any]:
    """Auto-detects JSON, nested dicts, Markdown tables, or CSV into animated UI table + chart."""
    data = _normalize_rows(data)

    if isinstance(data, list) and data and isinstance(data[0], dict):
        keys = list(data[0].keys())
        cols = _prioritize_columns(keys, max_cols=8)
        rows = []
        for item in data[:30]:
            rows.append([str(item.get(k, ""))[:44] for k in cols])

        x_col = next((c for c in preferred_x if c in keys), cols[0])
        y_col = next((c for c in preferred_y if c in keys), None)
        chart = None
        if y_col:
            labels = [str(item.get(x_col, ""))[:22] for item in data[:12]]
            vals = [round(_to_float(item.get(y_col, 0)), 2) for item in data[:12]]
            if any(v > 0 for v in vals):
                chart = {
                    "chart_type": "bar",
                    "labels": labels,
                    "datasets": [{"label": y_col.replace("_", " ").title(), "data": vals}],
                }
        return {
            "title": title,
            "subtitle": subtitle,
            "table_columns": [c.replace("_", " ").title() for c in cols],
            "table_rows": rows,
            "chart": chart,
            "raw_count": len(data),
        }
    return {
        "title": title,
        "subtitle": subtitle,
        "text_output": str(data)[:3000],
        "table_columns": [],
        "table_rows": [],
        "chart": None,
    }


async def query_meta_ads_live(
    action: str = "get_campaign_performance",
    ad_account_id: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    allowed = {
        "list_accounts",
        "get_campaign_performance",
        "get_adset_performance",
        "get_ad_performance",
        "get_placement_performance",
        "get_demographic_performance",
        "analyze_cross_campaign_performance",
        "list_custom_audiences",
    }
    if action not in allowed:
        action = "get_campaign_performance"

    args: Dict[str, Any] = {}
    if action != "list_accounts":
        if ad_account_id:
            args["ad_account_id"] = ad_account_id
        if action not in ("analyze_cross_campaign_performance", "list_custom_audiences"):
            args["format"] = "json"
        if action != "list_custom_audiences":
            today = datetime.now().date()
            args["end_date"] = end_date or today.strftime("%Y-%m-%d")
            args["start_date"] = start_date or (today - timedelta(days=30)).strftime("%Y-%m-%d")

    subtitle_suffix = ""
    try:
        raw = await call_mcp("meta-ads", action, args)
        normalized = _normalize_rows(raw)
        if not isinstance(normalized, list) or (isinstance(raw, dict) and raw.get("error")) or (
            isinstance(normalized, str) and ("error" in normalized.lower() or "expired" in normalized.lower())
        ):
            raise RuntimeError(str(normalized))
    except Exception:
        normalized = _fallback_db_ads_rows("Meta_Ads", "Meta Ads")
        subtitle_suffix = " • Synced Marketing DB Snapshot"
    ui = _parse_rows_to_table_and_chart(
        normalized,
        title=f"Meta Ads Live — {action.replace('_', ' ').title()}",
        subtitle=f"Account: {ad_account_id or 'Portfolio'} • {start_date or 'Recent'} to {end_date or 'Today'}{subtitle_suffix}",
        preferred_x=["campaign_name", "name", "adset_name", "ad_name", "publisher_platform", "age"],
        preferred_y=["spend", "amount_spent", "impressions", "clicks", "cpl"],
    )
    return {"raw": normalized, "ui": ui}


async def query_google_ads_live(
    action: str = "get_campaign_performance",
    customer_id: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    allowed = {
        "list_accounts",
        "get_campaign_performance",
        "get_ad_performance",
        "get_keyword_performance",
        "get_search_term_report",
        "get_recommendations",
        "get_device_performance",
        "get_geo_performance",
    }
    if action not in allowed:
        action = "get_campaign_performance"

    args: Dict[str, Any] = {}
    if action != "list_accounts":
        if customer_id:
            args["customer_id"] = customer_id.replace("-", "")
        args["format"] = "json"
        if action != "get_recommendations":
            today = datetime.now().date()
            args["end_date"] = end_date or today.strftime("%Y-%m-%d")
            args["start_date"] = start_date or (today - timedelta(days=30)).strftime("%Y-%m-%d")

    subtitle_suffix = ""
    try:
        raw = await call_mcp("google-ads", action, args)
        normalized = _normalize_rows(raw)
        if not isinstance(normalized, list) or (isinstance(raw, dict) and raw.get("error")) or (
            isinstance(normalized, str) and ("error" in normalized.lower() or "expired" in normalized.lower())
        ):
            raise RuntimeError(str(normalized))
    except Exception:
        normalized = _fallback_db_ads_rows("Google_Search", "Google Search")
        subtitle_suffix = " • Synced Marketing DB Snapshot"
    ui = _parse_rows_to_table_and_chart(
        normalized,
        title=f"Google Ads Live — {action.replace('_', ' ').title()}",
        subtitle=f"Customer ID: {customer_id or 'Portfolio'} • {start_date or 'Recent'} to {end_date or 'Today'}{subtitle_suffix}",
        preferred_x=["campaign_name", "descriptive_name", "keyword", "search_term", "device"],
        preferred_y=["cost", "spend", "clicks", "impressions", "conversions"],
    )
    return {"raw": normalized, "ui": ui}
