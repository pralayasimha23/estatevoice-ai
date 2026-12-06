"""
EstateVoice AI — FastAPI Backend Server
Serves the Voice Command Center UI, REST endpoints for reports/KPIs,
and the Gemini Live WebSocket bridge.
"""

import asyncio
import os
from typing import Any, Dict, Optional
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .ads_mcp_bridge import query_google_ads_live, query_meta_ads_live
from .autoreport_bridge import (
    MEDIA_PLAN_DIR,
    MONTHLY_DIR,
    _extract_month_code,
    get_existing_media_plan,
    get_or_generate_monthly_report,
)
from .competitor_store import query_competitor_creatives
from .compliance import check_ad_compliance
from .creative_engine import CREATIVES_DIR, generate_best_creative
from .creatives_archive import (
    ARCHIVE_DIR as CREATIVES_ARCHIVE_DIR,
    ensure_creatives_archive_seeded,
    search_creatives_archive,
)
from .media_inventory_engine import (
    generate_offline_media_plan,
    get_last_shown_inventory,
    get_offline_marketing_channels_overview,
    manage_offline_shortlist,
    query_media_inventory,
    submit_media_enquiry,
)
from .gemini_live import handle_gemini_live_session
from .meeting_engine import (
    MEETING_INVITES_DIR,
    MEETING_NOTES_DIR,
    append_meeting_transcript,
    execute_meeting_action,
    finish_meeting_recording,
    get_active_meeting,
    list_meetings_overview,
    schedule_meeting,
    send_meeting_notes_to_participants,
    start_meeting_recording,
)
from .mmm_engine import (
    forecast_time_series,
    query_marketing_kpis,
    run_meridian_mmm_analysis,
)
from .project_aliases import mask_payload, resolve_to_db_project
from .ppt_generator import generate_presentation
from .rag_engine import BROCHURES_DIR, query_brochures_rag
from .reconciliation_engine import (
    INVOICES_DIR,
    ensure_invoices_seeded,
    reconcile_ad_spends,
)
from .report_generator import REPORTS_DIR, generate_auto_report, generate_media_plan
from .spend_guard import execute_spend_guard_plan, run_autonomous_audit
from .vision_audit import audit_uploaded_asset
from .wablast_engine import (
    crm_manage_leads,
    list_campaigns,
    list_templates,
    upload_raw_leads_csv,
    wablast_marketing,
)
from .youtube_engine import youtube_upload_videos

load_dotenv()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")

app = FastAPI(title="EstateVoice AI — Gemini Live & Meridian MMM", version="1.0.0")

# Ensure 1-year 55-theme creatives archive & 1-year PDF invoices are seeded
ensure_creatives_archive_seeded()
ensure_invoices_seeded()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if os.path.isdir(FRONTEND_DIR):
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


class CommandRequest(BaseModel):
    text: str
    project: Optional[str] = None


@app.get("/")
async def root() -> FileResponse:
    return FileResponse(
        os.path.join(FRONTEND_DIR, "index.html"),
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/health")
async def health() -> Dict[str, Any]:
    use_vertex = os.getenv("USE_VERTEXAI", "false").strip().lower() in ("true", "1", "yes")
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    has_key = use_vertex or bool(api_key and api_key != "your_gemini_api_key_here")
    return {
        "status": "ok",
        "gemini_live_configured": has_key,
        "provider": "vertexai" if use_vertex else "aistudio",
        "model": os.getenv("GEMINI_LIVE_MODEL", "gemini-live-2.5-flash-native-audio"),
    }


@app.post("/api/simli-token")
async def create_simli_token() -> Dict[str, Any]:
    """Mint a short-lived Simli WebRTC session token without exposing SIMLI_API_KEY."""
    import json as _json
    import urllib.request

    simli_key = os.getenv("SIMLI_API_KEY", "").strip()
    face_id = os.getenv("SIMLI_FACE_ID", "14c60d62-6ebf-424d-b626-1f4f91c33b04").strip()
    if not simli_key:
        return {"available": False, "reason": "SIMLI_API_KEY not configured"}

    payload = _json.dumps(
        {
            "faceId": face_id,
            "maxSessionLength": 1800,
            "maxIdleTime": 600,
            "apiVersion": "v2",
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        "https://api.simli.ai/compose/token",
        data=payload,
        headers={
            "x-simli-api-key": simli_key,
            "Content-Type": "application/json",
            "User-Agent": "EstateVoiceAI/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            token_data = _json.loads(resp.read().decode("utf-8"))
        ice_servers = None
        try:
            ice_req = urllib.request.Request(
                "https://api.simli.ai/compose/ice",
                headers={"x-simli-api-key": simli_key, "User-Agent": "EstateVoiceAI/1.0"},
                method="GET",
            )
            with urllib.request.urlopen(ice_req, timeout=8) as ice_resp:
                ice_servers = _json.loads(ice_resp.read().decode("utf-8"))
        except Exception:
            pass
        token_data["available"] = True
        token_data["ice_servers"] = ice_servers
        return token_data
    except Exception as exc:
        return {"available": False, "reason": f"Simli video unavailable ({exc})"}


@app.get("/api/bootstrap")
async def bootstrap() -> Dict[str, Any]:
    """Initial dashboard state using the 2-year synthetic Meridian dataset."""
    kpis = query_marketing_kpis(project=None, weeks=24)
    mmm = run_meridian_mmm_analysis(project=None, weeks=104)
    forecast = forecast_time_series(project=None, metric="site_visits", horizon_weeks=12)

    os.makedirs(REPORTS_DIR, exist_ok=True)
    files = sorted(
        [f for f in os.listdir(REPORTS_DIR) if f.endswith(".xlsx")],
        reverse=True,
    )
    reports = [
        {"report_id": f, "download_url": f"/api/reports/{f}"}
        for f in files[:15]
    ]
    return mask_payload({
        "kpi_dashboard": kpis,
        "meridian_mmm": mmm,
        "time_series_forecast": forecast,
        "reports": reports,
    })


@app.post("/api/command")
async def run_text_command(req: CommandRequest) -> Dict[str, Any]:
    """
    Human-like conversational command handler for Voice Fallback & text mode.
    Handles greetings, small talk, clarifications, KPIs, Meridian MMM,
    time-series forecasts, and Excel auto-reports with natural spoken phrasing.
    """
    import random

    q = req.text.lower().strip()

    # 1. Natural human greetings & conversational turns
    if any(
        w in q
        for w in ["hello", "hi ", "hey", "namaste", "good morning", "good afternoon", "good evening"]
    ) or q in ("hi", "hey", "hello"):
        greetings = [
            "Hey! Great to hear from you. Which project should we dive into—Bachupally, Kokapet, Rajendranagar, or Kompally?",
            "Hi there! I'm all set with your 2-year Meridian data. Want me to check CPL, run a budget optimization, or build an Excel report?",
            "Hello! Ready whenever you are. Tell me which project or metric you'd like to look at first.",
        ]
        return {"reply": random.choice(greetings), "artifact": None}

    if any(w in q for w in ["how are you", "kaise ho", "kya haal"]):
        return {
            "reply": "Doing great, thanks for asking! I've got all four real estate projects loaded up and ready. What are we analyzing today?",
            "artifact": None,
        }

    if any(w in q for w in ["thank", "shukriya", "dhanyawad", "awesome", "great job", "nice"]):
        return {
            "reply": "Anytime! Let me know if you want to slice another project, forecast next quarter, or export a fresh Excel deck.",
            "artifact": None,
        }

    if any(w in q for w in ["what can you do", "help me", "kya kar sakte"]):
        return {
            "reply": "I can check live CPL, site visits, and CAC across your projects, run Google Meridian budget optimization to cut wasted spend, forecast the next 12 weeks, and generate downloadable Excel reports—all by voice. Just tell me what you need!",
            "artifact": None,
        }

    proj = resolve_to_db_project(req.project)
    for kw, name in [
        ("becloud", "On Cloud 33"),
        ("on cloud 33", "On Cloud 33"),
        ("oc33", "On Cloud 33"),
        ("skyisthelimit", "Codename Sky Habitat"),
        ("sky habitat", "Codename Sky Habitat"),
        ("twoj", "Codename Sky Habitat"),
        ("gusian", "Codename 10X in 10Y"),
        ("galleria", "Codename 10X in 10Y"),
        ("10x", "Codename 10X in 10Y"),
        ("gg", "Codename 10X in 10Y"),
        ("sphere", "SIITA"),
        ("siita", "SIITA"),
        ("opulence", "Opulence"),
    ]:
        if kw in q:
            proj = name
            break

    weeks = 24
    if "2 year" in q or "104" in q or "all time" in q:
        weeks = 104
    elif "1 year" in q or "52" in q or "annual" in q:
        weeks = 52
    elif "month" in q or "4 week" in q:
        weeks = 8 if "2 month" in q else 4

    scope_label = proj or "the full portfolio"

    # Offline Marketing Media Plan (uses saved shortlist memory + 7 Media Hub offline channels)
    if "media plan" in q and any(k in q for k in ("offline", "hoarding", "newspaper", "shortlist", "ooh", "radio", "cinema", "tv", "magazine")):
        loc = "Hyderabad"
        for c_kw, c_lbl in [("mumbai", "Mumbai"), ("bengaluru", "Bengaluru"), ("bangalore", "Bangalore"), ("delhi", "Delhi"), ("chennai", "Chennai"), ("pune", "Pune"), ("hyderabad", "Hyderabad")]:
            if c_kw in q:
                loc = c_lbl
                break
        off_mp = generate_offline_media_plan(target_month="December 2026", location=loc, include_shortlist=True)
        return {
            "reply": (
                f"Generated the Offline Marketing Media Plan for {loc} "
                f"({'using ' + str(off_mp['shortlist_used_count']) + ' shortlisted item(s) from memory' if off_mp['shortlist_used_count'] else 'across all 7 offline channels'}) "
                f"with a total budget of ₹{off_mp['monthly_budget_inr']:,.0f} and {off_mp['projected_leads']:,} projected leads."
            ),
            "artifact": {"type": "media_plan", "data": off_mp},
        }

    # Persistent Offline Shortlist Memory (e.g. "shortlist 1 hoarding and 1 newspaper", "show my shortlist", "clear shortlist")
    if any(k in q for k in ("shortlist", "short list")):
        act = "clear" if "clear" in q else ("view" if any(v in q for v in ("show my shortlist", "view shortlist", "what is shortlisted", "list shortlist")) else "add")
        send_enq = any(eq in q for eq in ("enquire", "enquiry", "send enquiry", "send inquiry", "book"))
        sl = manage_offline_shortlist(action=act, query=req.text, location="Hyderabad", send_enquiry=send_enq)
        if act == "clear":
            return {"reply": "Cleared your offline marketing shortlist from memory.", "artifact": {"type": "offline_shortlist", "data": sl}}
        names = ", ".join(it["name"].split(",")[0] for it in sl["shortlist"][:4])
        enq_note = " Your enquiry has also been sent." if (sl.get("enquiry_result") and sl["enquiry_result"].get("submitted")) else ""
        return {
            "reply": f"Saved {sl['total_items']} offline media item(s) in shortlist memory ({names}) totaling ₹{sl['total_min_budget_inr']:,.0f}.{enq_note}",
            "artifact": {"type": "offline_shortlist", "data": sl},
        }

    # All 7 Offline Marketing Channels Overview
    if any(k in q for k in ("offline marketing", "offline channel", "offline media", "offline ads")) and "media plan" not in q:
        ov = get_offline_marketing_channels_overview(location="Hyderabad")
        return {
            "reply": (
                f"Here are all {ov['channel_count']} Offline Marketing Channels in {ov['location']} "
                f"(Newspaper, Outdoor & Billboards, Radio, Cinema, Non-Traditional, Magazine, and Television) "
                f"with live rates, Key Insights, and Demographics."
            ),
            "artifact": {"type": "offline_channels_overview", "data": ov},
        }

    # Media Hub Marketing Services (Hoardings/Outdoor, Newspaper, Radio, Cinema, Influencer, Transit, Magazine, TV, Digital)
    # Excludes Database & Server-Side Tracking as requested.
    media_kw_map = [
        (["hoarding", "hoardings", "horading", "holding", "holdings", "hording", "hordings", "billboard", "dooh", "ooh", "bus shelter", "unipole", "metro pillar", "road median", "outdoor"], "outdoor"),
        (["newspaper", "news paper", "new paper", "new aper", "print ad", "eenadu", "times of india", "deccan chronicle"], "newspaper"),
        (["radio", "fm ", "mirchi", "red fm", "rj mention"], "radio"),
        (["cinema", "multiplex", "pvr", "inox", "theatre"], "cinema"),
        (["influencer", "creator", "creators"], "influencer-marketing"),
        (["nontraditional", "non-traditional", "metro train", "transit", "cab branding"], "nontraditional"),
        (["magazine", "magazines"], "magazine"),
        (["television", "tv ad", "tv channel"], "television"),
        (["digital media", "hotstar", "jiohotstar", "media_hub"], "digital"),
    ]
    matched_service = None
    for kws, svc_slug in media_kw_map:
        if any(kw in q for kw in kws):
            matched_service = svc_slug
            break

    is_shortlist_or_enquire = any(
        eq in q
        for eq in (
            "enquire", "enquiry", "inquire", "inquiry",
            "shortlist", "short list", "send enquiry", "send inquiry",
            "appointment", "book ", "booking", "request proposal",
        )
    )
    if not matched_service and is_shortlist_or_enquire and get_last_shown_inventory():
        matched_service = get_last_shown_inventory().get("service_slug") or "outdoor"

    if matched_service and not any(excl in q for excl in ("server side", "server-side", "capi", "database service")):
        is_enquiry_intent = is_shortlist_or_enquire
        if is_enquiry_intent:
            import re as _re
            email_m = _re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", req.text)
            phone_m = _re.search(r"(?:\+91[\s-]?)?[6-9]\d{9}\b", req.text)
            name_m = _re.search(r"(?:name\s*(?:is|:)?\s*|i am\s+|i'm\s+)([A-Za-z][A-Za-z .]{1,35}?)(?:,|\.|email|phone|mobile|number|for|and|$)", req.text, _re.I)

            service_name = None
            for brand_kw, brand_label in [
                ("eenadu", "Eenadu, Hyderabad, Telugu"),
                ("times of india", "Times Of India, Hyderabad, English"),
                ("deccan chronicle", "Deccan Chronicle, Hyderabad, English"),
                ("hans india", "The Hans India, Hyderabad, English"),
                ("sakshi", "Sakshi, Hyderabad, Telugu"),
                ("shamshabad", "Hoarding - Shamshabad Hyderabad, 89140"),
                ("begumpet", "Digital OOH - Begumpet Hyderabad, 57476"),
                ("gachibowli", "Digital OOH - Gachibowli Hyderabad, 111699"),
                ("hitec", "Hoarding - HITEC City Hyderabad, 91725"),
                ("hitech", "Hoarding - HITEC City Hyderabad, 91725"),
                ("radio mirchi", "Radio Mirchi, Hyderabad"),
                ("pvr", "PVR INOX Inorbit Mall(Hyderabad), Screen - 1, Hyderabad"),
            ]:
                if brand_kw in q:
                    service_name = brand_label
                    break

            enq = submit_media_enquiry(
                name=name_m.group(1).strip() if name_m else None,
                email=email_m.group(0) if email_m else None,
                phone=phone_m.group(0) if phone_m else None,
                service_name=service_name,
                service_type=matched_service,
                message=req.text,
            )
            if enq.get("submitted"):
                reply = (
                    f"Done! Sent your booking & appointment enquiry for {enq['service_name']} "
                    f"under {enq['name']} ({enq['phone']})."
                )
            elif enq.get("needs_details"):
                reply = (
                    f"I've opened the booking & appointment enquiry form for {enq['service_name']}. "
                    f"Please enter your {', '.join(enq['missing'])} and click Submit Enquiry."
                )
            else:
                reply = enq.get("error") or "Could not submit enquiry right now."
            return {"reply": reply, "artifact": {"type": "media_enquiry", "data": enq}}

        loc = "Hyderabad"
        for city_kw, city_label in [
            ("begumpet", "Begumpet"),
            ("gachibowli", "Gachibowli"),
            ("shamshabad", "Shamshabad"),
            ("hitec", "HITEC City"),
            ("hitech", "HITEC City"),
            ("madhapur", "Madhapur"),
            ("miyapur", "Miyapur"),
            ("banjara", "Banjara Hills"),
            ("jubilee", "Jubilee Hills"),
            ("hyderabad", "Hyderabad"),
            ("mumbai", "Mumbai"),
            ("bengaluru", "Bengaluru"),
            ("bangalore", "Bangalore"),
            ("delhi", "Delhi"),
            ("chennai", "Chennai"),
            ("pune", "Pune"),
            ("pan india", "All"),
            ("all india", "All"),
        ]:
            if city_kw in q:
                loc = city_label
                break
        res = query_media_inventory(
            service_type=matched_service,
            location=loc,
            query=req.text,
            limit=12,
        )
        if "error" in res:
            return {"reply": res["error"], "artifact": None}
        top = res["items"][:3]
        top_str = "; ".join(
            f"{it['name']} (₹{it['min_billing_inr']:,.0f})" for it in top
        )
        map_note = " I've also pinned the hoarding images on an interactive Google Map mockup on your screen." if res["show_google_map_mockup"] else ""
        return {
            "reply": (
                f"Found {res['total_matches']} {res['service_label']} options in {res['location']}, "
                f"starting from ₹{res['summary']['starting_rate_inr']:,.0f}. Top picks: {top_str}.{map_note}"
            ),
            "artifact": {"type": "media_inventory", "data": res},
        }

    if any(w in q for w in ["select option", "tick option", "approve all", "execute all", "execute option", "select all"]):
        chosen = []
        if "all" in q:
            chosen = ["reallocate_budget", "refresh_creative", "whatsapp_nudge"]
        else:
            if "1" in q or "budget" in q or "reallocate" in q:
                chosen.append("reallocate_budget")
            if "2" in q or "creative" in q:
                chosen.append("refresh_creative")
            if "3" in q or "whatsapp" in q or "lead" in q:
                chosen.append("whatsapp_nudge")
        if not chosen:
            chosen = ["reallocate_budget", "refresh_creative", "whatsapp_nudge"]
        exec_res = execute_spend_guard_plan(actions=chosen, project=proj)
        return mask_payload({
            "reply": f"Ticked and executed {len(chosen)} option(s): {', '.join(chosen)}.",
            "artifact": {
                "type": "spend_guard_voice_select",
                "data": {"selected_actions": chosen, "execute_now": True, "execution": exec_res},
            },
        })

    if any(w in q for w in ["audit", "spend guard", "spend-guard", "anomaly", "watchdog"]):
        audit = run_autonomous_audit(project=proj)
        return mask_payload({
            "reply": (
                f"Spend-Guard audit complete for {scope_label}: detected {len(audit['anomalies'])} key signal(s) "
                f"and prepared a {len(audit['proposed_actions'])}-step recovery plan with a potential "
                f"{audit['projected_cac_reduction_pct']}% CAC reduction. Review and click Approve & Execute on screen."
            ),
            "artifact": {"type": "spend_guard_audit", "data": audit},
        })

    if any(w in q for w in ["simulate", "simulator", "what if", "what-if", "slider"]):
        mmm = run_meridian_mmm_analysis(project=proj, weeks=104)
        return mask_payload({
            "reply": (
                f"Opened the interactive What-If Meridian Budget Simulator for {scope_label}. "
                f"Drag any channel slider to preview live Leads, Site Visits, and CAC impact."
            ),
            "artifact": {"type": "budget_simulator", "data": mmm},
        })

    # Meeting Notes Recording & Sending (Google Meet & Offline)
    if any(w in q for w in ["record meeting", "meeting notes", "start recording", "take notes", "record notes"]):
        import re as _re
        emails = _re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]+", req.text)
        mode = "offline" if any(k in q for k in ("offline", "in-person", "in person", "room")) else "google_meet"
        res = start_meeting_recording(
            title="Offline Marketing Review" if mode == "offline" else "Google Meet Strategy Sync",
            meeting_mode=mode,
            participants=emails,
        )
        return {
            "reply": (
                f"Started recording {'Offline' if mode == 'offline' else 'Google Meet'} meeting notes "
                f"(Session {res['session_id']}). Speak or type points anytime, and say 'meeting done' when finished."
            ),
            "artifact": {"type": "meeting_recording", "data": res},
        }

    if any(w in q for w in ["meeting done", "stop recording", "finish meeting", "end meeting", "summarize meeting", "send meeting notes", "send notes"]):
        import re as _re
        emails = _re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]+", req.text)
        res = finish_meeting_recording(participants=emails, send_to_participants=True)
        kp_count = len((res.get("notes") or {}).get("key_points", []))
        return {
            "reply": (
                f"Meeting completed! Synthesized {kp_count} creative point-by-point notes, saved to "
                f"{res['download_url']}, and {res['email_dispatch']['detail']}"
            ),
            "artifact": {"type": "meeting_notes", "data": res},
        }

    # While a meeting is actively recording, do NOT run any queries/charts/tools — only capture notes!
    active_mtg = get_active_meeting()
    if active_mtg:
        append_meeting_transcript(req.text, session_id=active_mtg["id"], speaker="Meeting")
        return {
            "reply": f"Noted in active meeting ({active_mtg['id']}). Listening silently — say 'meeting done' when finished.",
            "artifact": None,
        }

    if any(w in q for w in ["schedule meeting", "schedule a meeting", "schedule meet", "book meeting", "set up a meeting", "calendar invite"]):
        import re as _re
        emails = _re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]+", req.text)
        mode = "offline" if any(k in q for k in ("offline", "in-person", "in person", "office", "room")) else "google_meet"
        time_match = _re.search(r"(\d{4}-\d{2}-\d{2}(?:\s+\d{1,2}:\d{2})?)", req.text)
        sched_at = time_match.group(1) if time_match else "2026-12-05 11:00"
        res = schedule_meeting(
            title="Real Estate Marketing Sync",
            scheduled_at=sched_at,
            participants=emails,
            meeting_mode=mode,
            agenda=req.text,
        )
        return {
            "reply": (
                f"Scheduled {'Offline' if mode == 'offline' else 'Google Meet'} '{res['title']}' for {res['scheduled_at']}. "
                f"{res['email_dispatch']['detail']}"
            ),
            "artifact": {"type": "meeting_scheduled", "data": res},
        }

    # Ad Spend & PDF Invoice Reconciliation (Google Ads, Meta Ads, Aurum Analytica, 3DM)
    if any(w in q for w in ["reconcile", "reconciliation", "tally", "invoice", "invoices", "aurum", "3dm"]):
        import re as _re
        m_match = _re.search(r"(\d+)\s*month", q)
        months_n = int(m_match.group(1)) if m_match else (12 if "year" in q or "12" in q else (6 if "6" in q else 3))
        ag = "Aurum Analytica" if "aurum" in q else ("3DM" if "3dm" in q else None)
        pl = "Google Ads" if "google" in q else ("Meta Ads" if "meta" in q else None)
        res = reconcile_ad_spends(months=months_n, project=proj, agency=ag, platform=pl)
        s = res["summary"]
        return mask_payload({
            "reply": (
                f"Reconciled last {res['months_count']} month(s) ({', '.join(res['months'])}) across "
                f"{s['invoices_parsed']} parsed PDF invoices: Monthly Report ₹{s['monthly_report_spend']:,.0f} vs "
                f"Invoice Pre-GST ₹{s['invoice_pre_gst']:,.0f} (Net Variance ₹{s['net_variance']:,.0f}, "
                f"{s['tallied_count']} tallied, {s['mismatch_count']} mismatch(es)). Excel file is ready to download."
            ),
            "artifact": {"type": "reconciliation_report", "data": res},
        })

    # 1-Year Synthesized Creatives Archive Search (55+ themes & offers like 10:90)
    if any(
        w in q
        for w in [
            "10:90", "10 90", "10-90", "20:80", "20 80", "offer", "offers", "months back",
            "few months", "last year", "archive", "fetch", "past creative", "all creative",
            "50 theme", "themes", "stamp duty", "no emi", "subvention", "diwali", "sankranti",
        ]
    ):
        res = search_creatives_archive(query=req.text, project=proj, limit=12)
        return mask_payload({
            "reply": (
                f"Fetched {res['returned_count']} matching creative(s) (from {res['total_archive_count']} "
                f"synthesized themes over the last 12 months) for '{res['query']}'."
            ),
            "artifact": {"type": "creatives_archive", "data": res},
        })

    if any(w in q for w in ["competitor", "competitors", "long-running", "long running", "ad spy"]):
        is_generic_comp = any(g in q for g in ("top", "long-running", "long running", "show ", "analyze", "all"))
        res = await asyncio.to_thread(
            query_competitor_creatives,
            query=None if is_generic_comp else req.text,
            scope="all",
            limit=12,
            project=proj,
        )
        return mask_payload({
            "reply": res.get("message") or "Here are the top long-running competitor and project creatives.",
            "artifact": {"type": "ads_live", "data": res["ui"]},
        })

    if any(w in q for w in ["youtube", "yt upload", "upload video"]):
        act = "list_channels" if "channel" in q else ("upload" if any(u in q for u in ["upload now", "confirm upload", "publish to youtube"]) else "preview")
        res = await asyncio.to_thread(youtube_upload_videos, action=act, topic_hint=req.text)
        return mask_payload({
            "reply": res.get("message") or "Generated YouTube SEO metadata preview.",
            "artifact": {"type": "ads_live", "data": res.get("ui") or {"title": "YouTube Uploader", "text_output": res.get("message", "")}},
        })

    if any(w in q for w in ["wablast", "whatsapp blast", "whatsapp broadcast", "send whatsapp"]):
        stage = "Warm" if "warm" in q else ("Cold" if "cold" in q else ("All" if "all leads" in q else "Hot"))
        act = "status" if "status" in q else "blast"
        res = await asyncio.to_thread(
            wablast_marketing,
            action=act,
            project=proj or "SkyIsTheLimit",
            target_stage=stage,
        )
        return mask_payload({
            "reply": res.get("message") or f"WABlast {act} complete for {stage} leads.",
            "artifact": {"type": "ads_live", "data": res.get("ui") or {"title": "WABlast Marketing", "text_output": res.get("message", "")}},
        })

    if any(w in q for w in ["meta ads", "google ads", "live ads"]):
        if "google" in q and "meta" not in q:
            res = await query_google_ads_live(action="get_campaign_performance")
            return mask_payload({"reply": "Fetched Google Ads campaign performance.", "artifact": {"type": "ads_live", "data": res["ui"]}})
        res = await query_meta_ads_live(action="get_campaign_performance")
        return mask_payload({"reply": "Fetched Meta Ads campaign performance.", "artifact": {"type": "ads_live", "data": res["ui"]}})

    if any(w in q for w in ["creative", "ad ", "poster", "banner"]):
        target_cr_proj = proj or "BeCloud"
        cr = generate_best_creative(project=target_cr_proj, platform="Meta / Instagram")
        cr["compliance"] = check_ad_compliance(
            f"{cr.get('headline', '')} {cr.get('primary_text', '')}",
            project=cr.get("project", target_cr_proj),
        )
        return mask_payload({
            "reply": (
                f"Generated a new {cr['compliance']['badge']} ad creative for {cr['project']} "
                f"with OpenAdKit A/B/C variants."
            ),
            "artifact": {"type": "creative_studio", "data": cr},
        })

    if any(w in q for w in ["brochure", "rera", "amenities", "sqft", "possession"]):
        res = await asyncio.to_thread(query_brochures_rag, query=req.text, top_k=5)
        return mask_payload({
            "reply": f"Found {len(res.get('matches', []))} matching brochure section(s) for '{req.text}'.",
            "artifact": {"type": "ads_live", "data": res["ui"]},
        })

    if any(w in q for w in ["ppt", "pptx", "presentation", "powerpoint", "slide", "deck"]):
        deck = generate_presentation(
            title=f"Digital Marketing Performance Report — {proj or 'Portfolio'}",
            project=proj,
            brand_name="EstateVoice AI",
            weeks=12,
        )
        return mask_payload({
            "reply": (
                f"Done! I've generated your {deck['slide_count']}-slide PowerPoint presentation for {scope_label} "
                f"with the brand logo, last 3 months performance ({deck['total_3m_spend_fmt']} spend), "
                f"active creatives, and next month's {deck['next_month_budget_fmt']} media plan. "
                f"You can preview all slides and download the .pptx right from your screen."
            ),
            "artifact": {"type": "presentation", "data": deck},
        })

    if "media plan" in q or "budget plan" in q:
        mode = "Lead-Driven" if "lead" in q else ("Sales-Driven" if "sales" in q else "Budget-Driven")
        existing_mp = await asyncio.to_thread(
            get_existing_media_plan,
            month_query=req.text,
            project=proj,
            mode=mode,
        )
        if existing_mp and "error" not in existing_mp:
            masked_mp = mask_payload(existing_mp)
            masked_mp["download_url"] = existing_mp["download_url"]
            return {
                "reply": (
                    f"Generated {masked_mp['report_title']} for {masked_mp['scope']}: "
                    f"₹{masked_mp['monthly_budget_inr']:,.0f} total budget, {masked_mp['projected_leads']:,} target leads, "
                    f"and {masked_mp['projected_visits']:,} projected site visits. Excel download is ready."
                ),
                "artifact": {"type": "media_plan", "data": masked_mp},
            }
        mp = generate_media_plan(target_month=req.text, project=proj)
        return mask_payload({
            "reply": (
                f"Generated the Meridian-optimized media plan for {scope_label}: "
                f"₹{mp['monthly_budget_inr']:,.0f} budget targeting {mp['projected_leads']:,} leads."
            ),
            "artifact": {"type": "media_plan", "data": mp},
        })

    if any(w in q for w in ["report", "excel", "xlsx", "banao", "export", "download"]):
        month_code = _extract_month_code(req.text)
        if month_code or "monthly report" in q:
            ar = await asyncio.to_thread(get_or_generate_monthly_report, month_query=req.text, project=proj)
            if ar and "error" not in ar:
                masked_ar = mask_payload(ar)
                masked_ar["download_url"] = ar["download_url"]
                return {
                    "reply": (
                        f"Loaded {masked_ar['report_title']} ({masked_ar['scope']}): "
                        f"₹{masked_ar['total_spend_inr']:,.0f} spend, {masked_ar['total_leads']:,} leads, "
                        f"{masked_ar['total_visits']:,} site visits, and {masked_ar['total_sales']} sales."
                    ),
                    "artifact": {"type": "media_plan", "data": {**masked_ar, "monthly_budget_inr": masked_ar["total_spend_inr"], "projected_leads": masked_ar["total_leads"], "projected_visits": masked_ar["total_visits"]}},
                }
        metric = "cac" if "cac" in q else ("leads" if "lead" in q else "site_visits")
        report = generate_auto_report(
            report_title=f"EstateVoice AI — {proj or 'Portfolio'} Auto Report",
            project=proj,
            weeks=weeks,
            forecast_horizon=12,
            forecast_metric=metric,
        )
        r2 = report["mmm_summary"]["diagnostics"]["r2"]
        cac_red = report["mmm_summary"]["optimization"]["projected_cac_reduction_pct"]
        return mask_payload({
            "reply": (
                f"Done! I just put together the executive Excel report for {scope_label}. "
                f"The Meridian model fits really well at {r2} R-squared, and shifting saturated spend "
                f"can bring your CAC down by about {cac_red} percent. You can download the file right from your screen."
            ),
            "artifact": {"type": "auto_report", "data": report},
        })

    if any(w in q for w in ["forecast", "predict", "next", "future", "time series", "trend"]):
        metric = "cac" if "cac" in q else ("leads" if "lead" in q else ("cpl" if "cpl" in q else "site_visits"))
        ts = forecast_time_series(project=proj, metric=metric, horizon_weeks=12)
        metric_spoken = metric.replace("_", " ")
        return mask_payload({
            "reply": (
                f"Looking at the 12-week {metric_spoken} forecast for {scope_label}, we're seeing an "
                f"{ts['trend_direction'].lower()} trajectory—about {abs(ts['expected_change_pct']):.1f} percent "
                f"{'higher' if ts['expected_change_pct'] >= 0 else 'lower'} than your recent 12-week average of {ts['recent_12w_avg']:,.0f}. "
                f"I've plotted the confidence band on your screen."
            ),
            "artifact": {"type": "time_series_forecast", "data": ts},
        })

    if any(w in q for w in ["meridian", "mmm", "roi", "mroi", "budget", "reallocate", "saturation"]):
        mmm = run_meridian_mmm_analysis(project=proj, weeks=104)
        opt = mmm["optimization"]
        top_ch = mmm["channels"][0]
        return mask_payload({
            "reply": (
                f"So, running Meridian across {scope_label}, your organic baseline drives {mmm['attribution']['baseline_share_pct']} percent "
                f"and paid media drives {mmm['attribution']['incremental_share_pct']} percent. "
                f"{top_ch['label']} has your strongest marginal ROI at {top_ch['marginal_roi']}x—scaling high-mROI channels "
                f"can cut CAC by {opt['projected_cac_reduction_pct']} percent without spending an extra rupee."
            ),
            "artifact": {"type": "meridian_mmm", "data": mmm},
        })

    has_kpi_intent = bool(proj) or any(
        w in q
        for w in [
            "cpl", "cac", "cpsv", "lead", "visit", "booking", "spend",
            "kpi", "performance", "compare", "metric", "portfolio", "how did", "numbers"
        ]
    )

    if not has_kpi_intent:
        return {
            "reply": (
                "Got it! Just let me know which project you want to check—Bachupally, Kokapet, "
                "Rajendranagar, or Kompally—or ask for a Meridian budget optimization, 12-week forecast, or Excel report."
            ),
            "artifact": None,
        }

    kpis = query_marketing_kpis(project=proj, weeks=weeks)
    k = kpis["kpis"]
    spend_lakhs = k["total_spend_inr"] / 100000.0
    return mask_payload({
        "reply": (
            f"Here's how {scope_label} performed over the last {kpis['weeks_analyzed']} weeks: "
            f"you spent {spend_lakhs:.1f} Lakhs, bringing in {k['total_leads']:,} leads at a CPL of ₹{k['cpl_inr']:,.0f}, "
            f"{k['site_visits']:,} site visits, and {k['bookings']:,} bookings at a blended CAC of ₹{k['cac_inr']:,.0f}. "
            f"Want me to turn this into an Excel report or run a forecast?"
        ),
        "artifact": {"type": "kpi_dashboard", "data": kpis},
    })


@app.get("/api/reports")
async def list_reports() -> Dict[str, Any]:
    os.makedirs(REPORTS_DIR, exist_ok=True)
    files = sorted([f for f in os.listdir(REPORTS_DIR) if f.endswith(".xlsx")], reverse=True)
    return {"reports": [{"report_id": f, "download_url": f"/api/reports/{f}"} for f in files]}


@app.get("/api/autoreport-file")
async def download_autoreport_file(folder: str, name: str) -> FileResponse:
    safe_name = os.path.basename(name)
    base = MONTHLY_DIR if folder == "monthly" else MEDIA_PLAN_DIR
    path = os.path.join(base, safe_name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="AutoReport file not found")
    return FileResponse(
        path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=safe_name,
    )


@app.get("/api/reports/{filename}")
async def download_report(filename: str) -> FileResponse:
    safe_name = os.path.basename(filename)
    path = os.path.join(REPORTS_DIR, safe_name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Report not found")
    media_type = (
        "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        if safe_name.lower().endswith(".pptx")
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    return FileResponse(
        path,
        media_type=media_type,
        filename=safe_name,
    )


@app.post("/api/presentation")
async def api_generate_presentation(body: Dict[str, Any]) -> Dict[str, Any]:
    raw_proj = body.get("project")
    proj = resolve_to_db_project(raw_proj) if raw_proj else None
    return generate_presentation(
        title=body.get("title") or "Digital Marketing Performance & Next Month Media Plan",
        project=proj,
        brand_name=body.get("brand_name") or "EstateVoice AI",
        weeks=int(body.get("weeks") or 12),
        next_month_budget=body.get("next_month_budget"),
    )


@app.post("/api/spend-guard/audit")
async def api_spend_guard_audit(body: Dict[str, Any]) -> Dict[str, Any]:
    raw_proj = body.get("project")
    proj = resolve_to_db_project(raw_proj) if raw_proj else None
    return mask_payload(run_autonomous_audit(project=proj))


@app.post("/api/spend-guard/execute")
async def api_spend_guard_execute(body: Dict[str, Any]) -> Dict[str, Any]:
    raw_proj = body.get("project")
    proj = resolve_to_db_project(raw_proj) if raw_proj else None
    actions = body.get("actions") or ["reallocate_budget", "refresh_creative", "whatsapp_nudge"]
    return mask_payload(execute_spend_guard_plan(actions=actions, project=proj))


@app.post("/api/vision-audit")
async def api_vision_audit(
    file: UploadFile = File(...),
    prompt: str = Form(""),
    project: str = Form(""),
) -> Dict[str, Any]:
    file_bytes = await file.read()
    proj = resolve_to_db_project(project) if project else None
    res = audit_uploaded_asset(
        file_bytes=file_bytes,
        filename=file.filename or "asset",
        mime_type=file.content_type or "application/octet-stream",
        user_prompt=prompt,
        project=proj,
    )
    return mask_payload({"reply": f"Audited {file.filename}: Hook score {res['hook_score']}/10 ({res['compliance']['badge']}).", "artifact": {"type": "vision_audit", "data": res}})


@app.get("/api/creatives/archive/search")
async def api_search_creatives_archive(
    q: str = "",
    offer: Optional[str] = None,
    project: Optional[str] = None,
    months_back: Optional[int] = None,
    limit: int = 12,
) -> Dict[str, Any]:
    return mask_payload(
        search_creatives_archive(
            query=q,
            offer=offer,
            project=resolve_to_db_project(project) if project else None,
            months_back=months_back,
            limit=limit,
        )
    )


@app.get("/api/creatives/archive/{filename}")
async def download_archive_creative(filename: str) -> FileResponse:
    safe_name = os.path.basename(filename)
    path = os.path.join(CREATIVES_ARCHIVE_DIR, safe_name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Archive creative image not found")
    return FileResponse(path, media_type="image/png", filename=safe_name)


@app.get("/api/creatives/{filename}")
async def download_creative(filename: str) -> FileResponse:
    safe_name = os.path.basename(filename)
    path = os.path.join(CREATIVES_DIR, safe_name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Creative image not found")
    return FileResponse(path, media_type="image/png", filename=safe_name)


@app.get("/api/brochures/{filename}")
async def download_brochure(filename: str) -> FileResponse:
    safe_name = os.path.basename(filename)
    path = os.path.join(BROCHURES_DIR, safe_name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Brochure PDF not found")
    return FileResponse(path, media_type="application/pdf", filename=safe_name)


@app.get("/api/wablast/overview")
async def wablast_overview() -> Dict[str, Any]:
    status_res = wablast_marketing(action="status")
    leads_res = crm_manage_leads(action="list")
    return {
        "wablast": status_res,
        "leads": leads_res.get("leads", []),
        "templates": list_templates(),
        "campaigns": list_campaigns(),
    }


@app.post("/api/crm/leads")
async def api_crm_upsert_lead(body: Dict[str, Any]) -> Dict[str, Any]:
    return crm_manage_leads(
        action="create",
        name=body.get("name"),
        phone=body.get("phone"),
        stage=body.get("stage"),
        project=body.get("project"),
        notes=body.get("notes"),
    )


@app.post("/api/crm/leads/clean")
async def api_crm_clean_leads() -> Dict[str, Any]:
    return crm_manage_leads(action="clean")


@app.post("/api/crm/leads/upload")
async def api_crm_upload_leads(body: Dict[str, Any]) -> Dict[str, Any]:
    return upload_raw_leads_csv(
        csv_text=body.get("csv_text") or "",
        default_stage=body.get("default_stage") or "Hot",
        default_project=body.get("default_project") or "SkyIsTheLimit",
        sync_to_wablast=bool(body.get("sync_to_wablast", True)),
    )


@app.post("/api/wablast/templates")
async def api_wablast_create_template(body: Dict[str, Any]) -> Dict[str, Any]:
    res = wablast_marketing(
        action="create_template",
        project=body.get("project"),
        campaign_theme=body.get("campaign_theme"),
        template_name=body.get("template_name"),
    )
    if body.get("auto_approve") and res.get("template"):
        res = wablast_marketing(
            action="submit_approval",
            template_name=res["template"]["name"],
        )
    return res


@app.post("/api/wablast/templates/approve")
async def api_wablast_approve_template(body: Dict[str, Any]) -> Dict[str, Any]:
    return wablast_marketing(
        action="submit_approval",
        template_name=body.get("template_name"),
    )


@app.post("/api/wablast/upload-contacts")
async def api_wablast_upload_contacts(body: Dict[str, Any]) -> Dict[str, Any]:
    return wablast_marketing(
        action="upload_contacts",
        target_stage=body.get("target_stage") or "Hot",
        project=body.get("project"),
        phone=body.get("phone"),
    )


@app.post("/api/wablast/blast")
async def api_wablast_blast(body: Dict[str, Any]) -> Dict[str, Any]:
    return wablast_marketing(
        action="blast",
        project=body.get("project"),
        campaign_theme=body.get("campaign_theme"),
        template_name=body.get("template_name"),
        target_stage=body.get("target_stage") or "Hot",
        phone=body.get("phone"),
        lead_name=body.get("lead_name"),
        message_text=body.get("message_text"),
    )


@app.get("/api/meetings/overview")
async def api_meetings_overview() -> Dict[str, Any]:
    return list_meetings_overview()


@app.post("/api/meetings/start")
async def api_meetings_start(body: Dict[str, Any]) -> Dict[str, Any]:
    return start_meeting_recording(
        title=body.get("title"),
        meeting_mode=body.get("meeting_mode") or "google_meet",
        participants=body.get("participants"),
        meet_link=body.get("meet_link"),
        location=body.get("location"),
    )


@app.post("/api/meetings/append")
async def api_meetings_append(body: Dict[str, Any]) -> Dict[str, Any]:
    res = append_meeting_transcript(
        text=body.get("text") or "",
        session_id=body.get("session_id"),
        speaker=body.get("speaker") or "Participant",
    )
    if not res:
        raise HTTPException(status_code=404, detail="No active recording session found")
    return res


@app.post("/api/meetings/finish")
async def api_meetings_finish(body: Dict[str, Any]) -> Dict[str, Any]:
    return finish_meeting_recording(
        session_id=body.get("session_id"),
        extra_transcript=body.get("extra_transcript"),
        participants=body.get("participants"),
        send_to_participants=bool(body.get("send_to_participants", True)),
    )


@app.post("/api/meetings/send")
async def api_meetings_send(body: Dict[str, Any]) -> Dict[str, Any]:
    try:
        return send_meeting_notes_to_participants(
            session_id=body.get("session_id"),
            participants=body.get("participants"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/api/meetings/approve-action")
async def api_meetings_approve_action(body: Dict[str, Any]) -> Dict[str, Any]:
    return execute_meeting_action(
        action_type=body.get("action_type") or "",
        params=body.get("params") or {},
        session_id=body.get("session_id"),
    )


@app.post("/api/meetings/schedule")
async def api_meetings_schedule(body: Dict[str, Any]) -> Dict[str, Any]:
    return schedule_meeting(
        title=body.get("title") or "Real Estate Marketing Sync",
        scheduled_at=body.get("scheduled_at") or "",
        participants=body.get("participants"),
        meeting_mode=body.get("meeting_mode") or "google_meet",
        duration_minutes=int(body.get("duration_minutes") or 30),
        agenda=body.get("agenda"),
        location=body.get("location"),
    )


@app.get("/api/meetings/notes/{filename}")
async def download_meeting_notes(filename: str) -> FileResponse:
    safe_name = os.path.basename(filename)
    path = os.path.join(MEETING_NOTES_DIR, safe_name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Meeting notes file not found")
    return FileResponse(path, media_type="text/markdown", filename=safe_name)


@app.get("/api/meetings/invites/{filename}")
async def download_meeting_invite(filename: str) -> FileResponse:
    safe_name = os.path.basename(filename)
    path = os.path.join(MEETING_INVITES_DIR, safe_name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Calendar invite not found")
    return FileResponse(path, media_type="text/calendar", filename=safe_name)


@app.get("/api/reconcile")
async def api_reconcile(
    months: int = 3,
    project: Optional[str] = None,
    agency: Optional[str] = None,
    platform: Optional[str] = None,
) -> Dict[str, Any]:
    return reconcile_ad_spends(
        months=months,
        project=resolve_to_db_project(project) if project else None,
        agency=agency,
        platform=platform,
    )


@app.get("/api/invoices/{filename}")
async def download_invoice_pdf(filename: str) -> FileResponse:
    safe_name = os.path.basename(filename)
    path = os.path.join(INVOICES_DIR, safe_name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Invoice PDF not found")
    return FileResponse(path, media_type="application/pdf", filename=safe_name)


@app.get("/api/media/services")
async def api_media_services(
    service_type: str = "outdoor",
    location: str = "Hyderabad",
    query: Optional[str] = None,
    limit: int = 12,
) -> Dict[str, Any]:
    return query_media_inventory(
        service_type=service_type,
        location=location,
        query=query,
        limit=limit,
    )


@app.post("/api/media/enquiry")
async def api_media_enquiry(body: Dict[str, Any]) -> Dict[str, Any]:
    return submit_media_enquiry(
        name=body.get("name"),
        email=body.get("email"),
        phone=body.get("phone"),
        service_name=body.get("service_name") or body.get("serviceName"),
        service_type=body.get("service_type") or body.get("serviceCategory"),
        service_slug=body.get("service_slug") or body.get("serviceSlug"),
        message=body.get("message"),
    )


@app.get("/api/media/offline-channels")
async def api_media_offline_channels(location: str = "Hyderabad") -> Dict[str, Any]:
    return get_offline_marketing_channels_overview(location=location)


@app.get("/api/media/shortlist")
async def api_offline_shortlist_get(location: str = "Hyderabad") -> Dict[str, Any]:
    return manage_offline_shortlist(action="view", location=location)


@app.websocket("/ws/voice")
async def websocket_voice(websocket: WebSocket) -> None:
    await handle_gemini_live_session(websocket)
