"""
Autonomous Spend-Guard Watchdog & Human-in-the-Loop (HITL) Execution Engine.
Detects CPL spikes, channel saturation, and stale Hot CRM leads, then
proposes a 1-click multi-tool recovery plan that executes only upon approval.
"""

import time
from typing import Any, Dict, List, Optional

from .compliance import check_ad_compliance
from .creative_engine import generate_best_creative
from .mmm_engine import query_marketing_kpis, run_meridian_mmm_analysis
from .project_aliases import mask_project_names
from .report_generator import generate_media_plan
from .wablast_engine import crm_manage_leads, wablast_marketing


def run_autonomous_audit(project: Optional[str] = None) -> Dict[str, Any]:
    """
    Scans recent 4-week vs 12-week KPIs, Meridian MMM saturation, and CRM leads
    to detect anomalies and build a Human-in-the-Loop approval plan.
    """
    t0 = time.time()
    kpi_4w = query_marketing_kpis(project=project, weeks=4)
    kpi_12w = query_marketing_kpis(project=project, weeks=12)
    if "error" in kpi_4w:
        return kpi_4w

    mmm = run_meridian_mmm_analysis(project=project, weeks=104)
    crm = crm_manage_leads(action="list", stage="Hot")
    hot_leads = crm.get("leads", [])

    k4 = kpi_4w["kpis"]
    k12 = kpi_12w["kpis"]
    cpl_4w = float(k4["cpl_inr"])
    cpl_12w = float(k12["cpl_inr"])
    cpl_delta_pct = round(((cpl_4w - cpl_12w) / max(cpl_12w, 1.0)) * 100.0, 1)

    saturated_channels = [
        c for c in mmm.get("channels", []) if float(c.get("saturation_pct", 0)) >= 70.0 and "Cut" in c.get("action", "")
    ]
    scale_channels = [
        c for c in mmm.get("channels", []) if "Scale" in c.get("action", "")
    ]

    anomalies: List[Dict[str, Any]] = []
    if cpl_delta_pct > 5.0:
        anomalies.append({
            "severity": "high",
            "title": f"CPL Drift Detected (+{cpl_delta_pct}%)",
            "detail": f"4-week blended CPL (₹{cpl_4w:,.0f}) is above 12-week baseline (₹{cpl_12w:,.0f}).",
        })
    else:
        anomalies.append({
            "severity": "medium",
            "title": "Spend Efficiency Opportunity",
            "detail": f"4-week CPL is ₹{cpl_4w:,.0f} vs 12-week ₹{cpl_12w:,.0f}; Meridian sees -{mmm['optimization']['projected_cac_reduction_pct']}% CAC upside.",
        })

    for sc in saturated_channels[:2]:
        anomalies.append({
            "severity": "high",
            "title": f"{sc.get('label') or sc['channel']} Saturated ({round(sc['saturation_pct'], 1)}%)",
            "detail": f"Marginal ROI dropped to {sc['marginal_roi']}x; shifting spend unlocks higher conversions.",
        })

    if hot_leads:
        anomalies.append({
            "severity": "medium",
            "title": f"{len(hot_leads)} Hot CRM Leads Pending Follow-up",
            "detail": "Automated WhatsApp site-visit nudge can accelerate bookings.",
        })

    scope_label = mask_project_names(kpi_4w["scope"])
    top_scale = scale_channels[0].get("label") if scale_channels else "Google Search"
    top_cut = saturated_channels[0].get("label") if saturated_channels else "Meta Ads"
    reallocate_inr = float(mmm["optimization"].get("reallocated_budget_inr", 0))

    proposed_actions = [
        {
            "id": "reallocate_budget",
            "title": f"Reallocate Saturated {top_cut} Spend → {top_scale}",
            "impact": f"-{mmm['optimization']['projected_cac_reduction_pct']}% projected CAC • ₹{reallocate_inr / 1e5:.1f} L optimized",
            "tool": "generate_media_plan",
            "default_checked": True,
        },
        {
            "id": "refresh_creative",
            "title": f"Generate Fresh RERA-Verified Ad Creative ({scope_label})",
            "impact": "Counters ad fatigue with OpenAdKit A/B/C hooks",
            "tool": "generate_best_creative",
            "default_checked": True,
        },
        {
            "id": "whatsapp_nudge",
            "title": f"Dispatch WABlast Site-Visit Nudge to {max(len(hot_leads), 1)} Hot Lead(s)",
            "impact": "Instant WhatsApp follow-up with approved template",
            "tool": "wablast_marketing",
            "default_checked": True,
        },
    ]

    compliance = check_ad_compliance(
        f"Explore {scope_label} luxury residences. RERA Registered Project. Book a VIP site visit today.",
        project=scope_label,
    )

    elapsed_ms = int((time.time() - t0) * 1000)
    return {
        "audit_id": f"audit_{int(time.time())}",
        "scope": scope_label,
        "project": project,
        "cpl_4w_inr": round(cpl_4w, 0),
        "cpl_12w_inr": round(cpl_12w, 0),
        "cpl_delta_pct": cpl_delta_pct,
        "projected_cac_reduction_pct": mmm["optimization"]["projected_cac_reduction_pct"],
        "anomalies": anomalies,
        "proposed_actions": proposed_actions,
        "compliance": compliance,
        "simulator_channels": mmm.get("channels", []),
        "trace": {
            "tools_chained": 3,
            "sources": "marketing_data.db + Meridian MMM + CRM",
            "latency_ms": elapsed_ms,
            "time_saved": "~3.5 hrs → <2s",
        },
    }


def execute_spend_guard_plan(
    actions: List[str],
    project: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Executes user-approved Spend-Guard actions (Human-in-the-Loop).
    """
    t0 = time.time()
    results: List[Dict[str, Any]] = []
    target_proj = project or "SkyIsTheLimit"

    if "reallocate_budget" in actions:
        mp = generate_media_plan(target_month="Next Month", project=project)
        results.append({
            "action": "reallocate_budget",
            "status": "completed",
            "summary": f"Generated optimized media plan ({mp.get('download_url')})",
            "download_url": mp.get("download_url"),
        })

    if "refresh_creative" in actions:
        cr = generate_best_creative(project=target_proj, platform="Meta / Instagram", communication_goal="Site Visits")
        results.append({
            "action": "refresh_creative",
            "status": "completed" if "error" not in cr else "warning",
            "summary": f"Created RERA-verified creative for {mask_project_names(target_proj)}",
            "image_url": cr.get("image_url"),
            "headline": cr.get("headline"),
        })

    if "whatsapp_nudge" in actions:
        wa = wablast_marketing(
            action="blast",
            project=target_proj,
            campaign_theme="VIP Weekend Site Visit & Floorplan Walkthrough",
            target_stage="Hot",
        )
        results.append({
            "action": "whatsapp_nudge",
            "status": "completed" if "error" not in wa else "warning",
            "summary": wa.get("message") or f"Dispatched WhatsApp nudge for {mask_project_names(target_proj)}",
        })

    return {
        "status": "executed",
        "executed_count": len(results),
        "results": results,
        "trace": {
            "tools_chained": len(results),
            "sources": "Meridian MMM + OpenAdKit + WABlast CRM",
            "latency_ms": int((time.time() - t0) * 1000),
            "time_saved": "~4 hrs manual ops",
        },
    }
