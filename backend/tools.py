"""
Tool declarations and execution dispatcher for Gemini Live Voice Agent.
Each tool returns both a concise voice-ready summary for Gemini and a
rich `ui_artifact` payload for live dashboard rendering.
"""

import asyncio
from typing import Any, Dict, Tuple
from google.genai import types

from .ads_mcp_bridge import query_google_ads_live, query_meta_ads_live
from .autoreport_bridge import get_existing_media_plan, get_or_generate_monthly_report
from .competitor_store import query_competitor_creatives
from .compliance import check_ad_compliance
from .creative_engine import generate_best_creative
from .creatives_archive import search_creatives_archive
from .media_inventory_engine import (
    generate_offline_media_plan,
    get_offline_marketing_channels_overview,
    manage_offline_shortlist,
    query_media_inventory,
    submit_media_enquiry,
)
from .meeting_engine import (
    append_meeting_transcript,
    finish_meeting_recording,
    list_meetings_overview,
    schedule_meeting as schedule_meeting_fn,
    send_meeting_notes_to_participants,
    start_meeting_recording,
)
from .mmm_engine import (
    forecast_time_series,
    query_marketing_kpis,
    run_meridian_mmm_analysis,
    run_sql_and_chart,
)
from .project_aliases import mask_payload, resolve_to_db_project
from .ppt_generator import generate_presentation
from .rag_engine import query_brochures_rag
from .reconciliation_engine import reconcile_ad_spends
from .report_generator import generate_auto_report, generate_media_plan
from .spend_guard import execute_spend_guard_plan, run_autonomous_audit
from .wablast_engine import crm_manage_leads, wablast_marketing
from .youtube_engine import youtube_upload_videos

TOOL_DECLARATIONS = [
    types.Tool(
        function_declarations=[
            types.FunctionDeclaration(
                name="query_marketing_kpis",
                description=(
                    "Query live real estate marketing KPIs (Spend, Leads, Valid Leads, "
                    "Site Visits, Bookings, CPL, CPSV, CAC) from the 2-year SQLite database. "
                    "Use this whenever the user asks about project performance, CPL, CAC, "
                    "leads, site visits, or channel spend."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "project": types.Schema(
                            type=types.Type.STRING,
                            description=(
                                "Project name or locality (e.g., 'Bachupally', 'Kokapet', "
                                "'Rajendranagar', 'Kompally', or 'All')."
                            ),
                        ),
                        "weeks": types.Schema(
                            type=types.Type.INTEGER,
                            description="Number of recent weeks to analyze (e.g. 4, 12, 24, 52, 104). Default 12.",
                        ),
                    },
                ),
            ),
            types.FunctionDeclaration(
                name="run_meridian_mmm_analysis",
                description=(
                    "Run Google Meridian-style Marketing Mix Modeling (MMM) to compute "
                    "Baseline vs. Incremental Marketing Lift, Channel Average ROI, "
                    "Marginal ROI (mROI), saturation levels, and a zero-extra-spend "
                    "budget reallocation plan to reduce CAC."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "project": types.Schema(
                            type=types.Type.STRING,
                            description="Project name/locality or 'All' for portfolio-wide MMM.",
                        ),
                        "weeks": types.Schema(
                            type=types.Type.INTEGER,
                            description="Historical weeks to model (default 104 for full 2 years).",
                        ),
                    },
                ),
            ),
            types.FunctionDeclaration(
                name="forecast_time_series",
                description=(
                    "Run a seasonal time-series forecast (trend + 52-week seasonality + "
                    "95% confidence intervals) for future weeks."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "project": types.Schema(
                            type=types.Type.STRING,
                            description="Project name/locality or 'All'.",
                        ),
                        "metric": types.Schema(
                            type=types.Type.STRING,
                            description="Metric to forecast: 'site_visits', 'leads', 'bookings', 'cpl', 'cac', 'total_spend', or 'revenue'.",
                        ),
                        "horizon_weeks": types.Schema(
                            type=types.Type.INTEGER,
                            description="Number of future weeks to forecast (default 12).",
                        ),
                    },
                ),
            ),
            types.FunctionDeclaration(
                name="generate_auto_report",
                description=(
                    "Generate a complete downloadable Excel (.xlsx) report and interactive "
                    "dashboard report card combining KPI actuals, Meridian MMM attribution, "
                    "budget reallocation plan, and time-series forecast."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "month": types.Schema(
                            type=types.Type.STRING,
                            description="Target month (e.g. 'last month', 'November 2026', 'January 2026', '2026-11'). Always pass this when the user mentions any month.",
                        ),
                        "report_title": types.Schema(
                            type=types.Type.STRING,
                            description="Custom title for the generated report.",
                        ),
                        "project": types.Schema(
                            type=types.Type.STRING,
                            description="Project name/locality or 'All'.",
                        ),
                        "weeks": types.Schema(
                            type=types.Type.INTEGER,
                            description="Lookback window in weeks for actuals (default 24).",
                        ),
                        "forecast_horizon": types.Schema(
                            type=types.Type.INTEGER,
                            description="Forecast horizon in weeks (default 12).",
                        ),
                        "forecast_metric": types.Schema(
                            type=types.Type.STRING,
                            description="Primary metric to forecast: 'site_visits', 'leads', 'bookings', 'cac', or 'cpl'.",
                        ),
                    },
                ),
            ),
            types.FunctionDeclaration(
                name="generate_media_plan",
                description=(
                    "Generate a complete Monthly Media Plan table & downloadable Excel (.xlsx) "
                    "across all 5 networks (Meta Ads, Google Search, YouTube Video, 99acres Portal, "
                    "WhatsApp Outreach) using Meridian MMM mROI optimization and Time-Series seasonality. "
                    "Use this whenever the user asks for a media plan, monthly budget table, or network allocation table."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "target_month": types.Schema(
                            type=types.Type.STRING,
                            description="Target month/year (e.g. 'January 2027', 'February 2027').",
                        ),
                        "project": types.Schema(
                            type=types.Type.STRING,
                            description="Project name/locality or 'All'.",
                        ),
                        "total_budget_inr": types.Schema(
                            type=types.Type.NUMBER,
                            description="Optional total monthly budget in INR. Omit to use recent run-rate.",
                        ),
                        "mode": types.Schema(
                            type=types.Type.STRING,
                            description="Planning mode: 'Budget-Driven' (default), 'Lead-Driven', or 'Sales-Driven'.",
                        ),
                        "channel_scope": types.Schema(
                            type=types.Type.STRING,
                            description="Channel scope: 'digital' (default 5 digital networks), 'offline' (7 offline media channels + saved offline shortlist), or 'combined'.",
                        ),
                        "location": types.Schema(
                            type=types.Type.STRING,
                            description="City for offline media plan (default 'Hyderabad').",
                        ),
                        "force_generate": types.Schema(
                            type=types.Type.BOOLEAN,
                            description="Set true to run D:\\autoreport MMM+TimeSeries generator script fresh instead of returning existing file.",
                        ),
                    },
                ),
            ),
            types.FunctionDeclaration(
                name="generate_presentation",
                description=(
                    "Generate a complete downloadable PowerPoint (.pptx) presentation deck "
                    "with a brand logo, last 3 months performance metrics and budgets, "
                    "active ad creatives showcase, and next month media plan. "
                    "Use this whenever the user asks to create a presentation, PPT, PowerPoint, "
                    "slide deck, or digital marketing performance report PPT."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "title": types.Schema(
                            type=types.Type.STRING,
                            description="Presentation title (default: 'Digital Marketing Performance & Next Month Media Plan').",
                        ),
                        "project": types.Schema(
                            type=types.Type.STRING,
                            description="Project name/locality (e.g. 'BeCloud', 'SkyIsTheLimit', 'Gusian', 'Sphere', 'Opulence', or 'All').",
                        ),
                        "brand_name": types.Schema(
                            type=types.Type.STRING,
                            description="Brand name for the slide logo (default: 'EstateVoice AI').",
                        ),
                        "next_month_budget": types.Schema(
                            type=types.Type.NUMBER,
                            description="Optional target next-month budget in INR.",
                        ),
                    },
                ),
            ),
            types.FunctionDeclaration(
                name="run_autonomous_audit",
                description=(
                    "Run the autonomous Spend-Guard Watchdog audit across recent 4-week vs 12-week KPIs, "
                    "Meridian MMM saturation, and CRM Hot leads. Detects CPL spikes and proposes a "
                    "numbered multi-option recovery plan (Options 1, 2, 3) for voice selection."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "project": types.Schema(
                            type=types.Type.STRING,
                            description="Project name/locality or 'All' for portfolio-wide audit.",
                        ),
                    },
                ),
            ),
            types.FunctionDeclaration(
                name="select_and_execute_spend_guard",
                description=(
                    "Select/tick specific options (1, 2, 3, or all) from the Spend-Guard recovery plan "
                    "by voice and optionally execute them immediately. Use whenever the user says "
                    "'select option 1', 'tick 1 and 2', 'approve all', 'execute option 3', etc."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "selected_options": types.Schema(
                            type=types.Type.ARRAY,
                            items=types.Schema(type=types.Type.STRING),
                            description="List of option numbers ('1', '2', '3') or 'all' or action IDs.",
                        ),
                        "execute_now": types.Schema(
                            type=types.Type.BOOLEAN,
                            description="True to tick AND execute immediately (default True). False to only tick/select.",
                        ),
                        "project": types.Schema(
                            type=types.Type.STRING,
                            description="Optional project name/locality.",
                        ),
                    },
                ),
            ),
            types.FunctionDeclaration(
                name="open_budget_simulator",
                description=(
                    "Open the interactive What-If Meridian Budget Simulator in the UI, optionally "
                    "pre-adjusting channel budgets by voice (e.g. 'shift 20% from Meta to Google Search')."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "project": types.Schema(
                            type=types.Type.STRING,
                            description="Project name/locality or 'All'.",
                        ),
                        "scale_google_pct": types.Schema(
                            type=types.Type.NUMBER,
                            description="Optional percentage adjustment for Google Search (e.g. 25 for +25%).",
                        ),
                        "scale_meta_pct": types.Schema(
                            type=types.Type.NUMBER,
                            description="Optional percentage adjustment for Meta Ads (e.g. -20 for -20%).",
                        ),
                    },
                ),
            ),
            types.FunctionDeclaration(
                name="run_sql_and_chart",
                description=(
                    "Run ANY custom read-only SQLite SELECT query on `marketing_data.db` "
                    "(tables: `meridian_weekly` and `project_targets`) AND render a live "
                    "bar, line, or doughnut/pie chart directly in the chat. Use this for "
                    "custom date comparisons (e.g. Jan 2025 vs Jan 2026), monthly/quarterly "
                    "trends, project-by-project comparisons, or any chart/graph request."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "sql_query": types.Schema(
                            type=types.Type.STRING,
                            description=(
                                "Valid SQLite SELECT query against `meridian_weekly` "
                                "(columns: time, geo, project_short, segment, leads, valid_leads, "
                                "site_visits, bookings, total_spend, cpl, cpsv, cac, revenue, "
                                "Meta_Ads_spend, Google_Search_spend, YouTube_Video_spend, "
                                "Portal_99acres_spend, WhatsApp_Outreach_spend, festival_promo) "
                                "OR `autoreport_monthly` (columns: month, project, project_short, "
                                "source, sub_source, channel_group, tgt_leads, tgt_valid_leads, "
                                "tgt_site_visits, tgt_sales, tgt_spends, ach_leads, ach_valid_leads, "
                                "ach_spends, ach_site_visits, ach_sales, ach_revenue)."
                            ),
                        ),
                        "chart_type": types.Schema(
                            type=types.Type.STRING,
                            description="Chart type to render: 'bar', 'line', or 'doughnut'.",
                        ),
                        "title": types.Schema(
                            type=types.Type.STRING,
                            description="Clear chart title.",
                        ),
                        "subtitle": types.Schema(
                            type=types.Type.STRING,
                            description="Short subtitle describing the slice/comparison.",
                        ),
                        "x_col": types.Schema(
                            type=types.Type.STRING,
                            description="Column name for the X-axis / category labels.",
                        ),
                        "y_cols": types.Schema(
                            type=types.Type.ARRAY,
                            items=types.Schema(type=types.Type.STRING),
                            description="One or more numeric column names to plot.",
                        ),
                    },
                    required=["sql_query", "chart_type", "title"],
                ),
            ),
            types.FunctionDeclaration(
                name="query_meta_ads_live",
                description=(
                    "Query LIVE Meta Ads (Facebook & Instagram) accounts, campaigns, ad sets, "
                    "ad creatives, placements, demographics, or cross-campaign optimization "
                    "via the Meta Ads MCP server."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "action": types.Schema(
                            type=types.Type.STRING,
                            description=(
                                "One of: 'list_accounts', 'get_campaign_performance', 'get_adset_performance', "
                                "'get_ad_performance', 'get_placement_performance', 'get_demographic_performance', "
                                "'analyze_cross_campaign_performance', 'list_custom_audiences'."
                            ),
                        ),
                        "ad_account_id": types.Schema(
                            type=types.Type.STRING,
                            description="Meta Ad Account ID (e.g. 'act_2958516471144132' for BeCloud Main, 'act_527544350392704' for SkyIsTheLimit).",
                        ),
                        "start_date": types.Schema(
                            type=types.Type.STRING,
                            description="Start date YYYY-MM-DD.",
                        ),
                        "end_date": types.Schema(
                            type=types.Type.STRING,
                            description="End date YYYY-MM-DD.",
                        ),
                    },
                    required=["action"],
                ),
            ),
            types.FunctionDeclaration(
                name="query_google_ads_live",
                description=(
                    "Query LIVE Google Ads accounts, campaigns, keywords, search terms, "
                    "recommendations, device, or geo performance via the Google Ads MCP server."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "action": types.Schema(
                            type=types.Type.STRING,
                            description=(
                                "One of: 'list_accounts', 'get_campaign_performance', 'get_ad_performance', "
                                "'get_keyword_performance', 'get_search_term_report', 'get_recommendations', "
                                "'get_device_performance', 'get_geo_performance'."
                            ),
                        ),
                        "customer_id": types.Schema(
                            type=types.Type.STRING,
                            description="Google Ads 10-digit Customer ID (e.g. '8779138678' for BeCloud Main, '2372763760' for SkyIsTheLimit).",
                        ),
                        "start_date": types.Schema(
                            type=types.Type.STRING,
                            description="Start date YYYY-MM-DD.",
                        ),
                        "end_date": types.Schema(
                            type=types.Type.STRING,
                            description="End date YYYY-MM-DD.",
                        ),
                    },
                    required=["action"],
                ),
            ),
            types.FunctionDeclaration(
                name="query_brochures_rag",
                description=(
                    "Search the 100+ competitor real estate brochure PDFs in `data/brochures/` using RAG. "
                    "Use this whenever the user asks about competitor projects, pricing per sq.ft., unit sizes, "
                    "RERA IDs, amenities, possession timelines, payment plans, or USPs."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "query": types.Schema(
                            type=types.Type.STRING,
                            description="Natural language search query (e.g. 'Kokapet 3 BHK pricing Aparna or My Home').",
                        ),
                        "top_k": types.Schema(
                            type=types.Type.INTEGER,
                            description="Number of matching brochures to retrieve (default 5).",
                        ),
                    },
                    required=["query"],
                ),
            ),
            types.FunctionDeclaration(
                name="query_competitor_creatives",
                description=(
                    "Query scraped creative & metrics analysis for our projects (BeCloud, SkyIsTheLimit, Gusian, Sphere) "
                    "and competitors from `data/competitors/`, ranked by longevity (long-run days) and performance."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "project": types.Schema(
                            type=types.Type.STRING,
                            description="Optional project codename filter: 'BeCloud', 'SkyIsTheLimit', 'Gusian', or 'Sphere'.",
                        ),
                        "query": types.Schema(
                            type=types.Type.STRING,
                            description="Optional keyword filter (e.g. builder, format, hook, or project codename).",
                        ),
                        "scope": types.Schema(
                            type=types.Type.STRING,
                            description="One of: 'all', 'competitors', 'ours'. Default 'all'.",
                        ),
                        "limit": types.Schema(
                            type=types.Type.INTEGER,
                            description="Max number of creatives to return (default 12).",
                        ),
                    },
                ),
            ),
            types.FunctionDeclaration(
                name="generate_best_creative",
                description=(
                    "Generate a high-converting ad creative (AI image + headline + primary text + CTA + communication angle) "
                    "inspired by competitors' best-performing long-run creatives for BeCloud, SkyIsTheLimit, Gusian, or Sphere."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "project": types.Schema(
                            type=types.Type.STRING,
                            description="Target project codename: 'BeCloud', 'SkyIsTheLimit', 'Gusian', or 'Sphere'.",
                        ),
                        "communication_goal": types.Schema(
                            type=types.Type.STRING,
                            description="Desired messaging hook or communication angle (e.g. 'NRI ROI + zero pre-EMI').",
                        ),
                        "platform": types.Schema(
                            type=types.Type.STRING,
                            description="Target ad platform (e.g. 'Meta / Instagram', 'YouTube', 'Google Display').",
                        ),
                        "elevation_competitor": types.Schema(
                            type=types.Type.STRING,
                            description=(
                                "Optional competitor name (e.g. 'Aparna', 'Rajapushpa', 'Honer Homes', 'ASBL', 'Godrej') "
                                "ONLY if the user explicitly asks to use a specific competitor's elevation image."
                            ),
                        ),
                    },
                ),
            ),
            types.FunctionDeclaration(
                name="crm_manage_leads",
                description=(
                    "Create, update, list, or clean/deduplicate CRM leads (name, phone, stage like Hot/Warm/Cold/Site Visit Scheduled, project) "
                    "in EstateVoice's CRM pipeline."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "action": types.Schema(
                            type=types.Type.STRING,
                            description="One of: 'list', 'create', 'update', 'clean'.",
                        ),
                        "name": types.Schema(
                            type=types.Type.STRING,
                            description="Lead name (e.g. 'Test', 'Arjun Reddy').",
                        ),
                        "phone": types.Schema(
                            type=types.Type.STRING,
                            description="Lead phone number (e.g. '9618602516' or '+919618602516').",
                        ),
                        "stage": types.Schema(
                            type=types.Type.STRING,
                            description="CRM stage: 'Hot', 'Warm', 'Site Visit Scheduled', or 'Cold'.",
                        ),
                        "project": types.Schema(
                            type=types.Type.STRING,
                            description="Project codename: 'BeCloud', 'SkyIsTheLimit', 'Gusian', or 'Sphere'.",
                        ),
                        "notes": types.Schema(
                            type=types.Type.STRING,
                            description="Optional notes on the lead.",
                        ),
                    },
                    required=["action"],
                ),
            ),
            types.FunctionDeclaration(
                name="wablast_marketing",
                description=(
                    "Run WhatsApp marketing & blasting via WABlast (WABlast Cloud API): "
                    "check API connection ('status'), generate a Meta-compliant template from a campaign theme ('create_template'), "
                    "submit/approve a template ('submit_approval'), clean & upload CRM contacts ('upload_contacts'), "
                    "create a segmented campaign ('create_campaign'), or dispatch a WhatsApp blast ('blast') to a phone or CRM stage."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "action": types.Schema(
                            type=types.Type.STRING,
                            description="One of: 'status', 'create_template', 'submit_approval', 'upload_contacts', 'create_campaign', 'blast'.",
                        ),
                        "project": types.Schema(
                            type=types.Type.STRING,
                            description="Target project codename: 'BeCloud', 'SkyIsTheLimit', 'Gusian', or 'Sphere'.",
                        ),
                        "campaign_theme": types.Schema(
                            type=types.Type.STRING,
                            description="Campaign theme for template/campaign generation (e.g. 'VIP Twilight Tour', 'Zero Pre-EMI NRI Offer').",
                        ),
                        "template_name": types.Schema(
                            type=types.Type.STRING,
                            description="WhatsApp template name (e.g. 'skyisthelimit_vip_tour').",
                        ),
                        "target_stage": types.Schema(
                            type=types.Type.STRING,
                            description="CRM stage to target for upload/campaign/blast (default 'Hot').",
                        ),
                        "phone": types.Schema(
                            type=types.Type.STRING,
                            description="Optional specific phone number to blast (e.g. '9618602516').",
                        ),
                        "lead_name": types.Schema(
                            type=types.Type.STRING,
                            description="Optional lead name if blasting a specific phone.",
                        ),
                        "message_text": types.Schema(
                            type=types.Type.STRING,
                            description="Optional custom WhatsApp message text.",
                        ),
                    },
                    required=["action"],
                ),
            ),
            types.FunctionDeclaration(
                name="youtube_upload_videos",
                description=(
                    "Analyze user-provided local video file(s) or folder(s) (never AI-generated videos), "
                    "generate SEO titles, descriptions, tags, and hashtags with Gemini, and upload each video "
                    "to the best matching connected YouTube channel ('Smart Wala' or 'Tech & Growth')."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "action": types.Schema(
                            type=types.Type.STRING,
                            description="One of: 'upload' (default), 'preview' (generate metadata & channel routing without uploading), 'list_channels'.",
                        ),
                        "video_path": types.Schema(
                            type=types.Type.STRING,
                            description="Local file path, comma-separated file paths, or folder path containing videos (e.g. 'C:\\Users\\prala\\Videos\\project_tour').",
                        ),
                        "channel": types.Schema(
                            type=types.Type.STRING,
                            description="Optional target channel ('Smart Wala', 'Tech & Growth', or 'auto' to let AI decide per video).",
                        ),
                        "topic_hint": types.Schema(
                            type=types.Type.STRING,
                            description="Optional context/topic about the video(s) for title & description generation.",
                        ),
                        "privacy_status": types.Schema(
                            type=types.Type.STRING,
                            description="One of: 'unlisted' (default), 'public', 'private'.",
                        ),
                    },
                    required=["action"],
                ),
            ),
            types.FunctionDeclaration(
                name="manage_meeting_notes",
                description=(
                    "Record live meeting voice/notes (for both Google Meet and Offline in-person meetings), "
                    "save creative point-by-point structured notes, and send all notes to meeting participants. "
                    "Use 'start_recording' when the user asks to record meeting notes, 'add_note' to capture a point, "
                    "'finish_and_send' when the meeting is done to display all points and email participants, "
                    "'send_notes' to resend to participants, or 'list' to view saved meeting notes."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "action": types.Schema(
                            type=types.Type.STRING,
                            description="One of: 'start_recording', 'add_note', 'finish_and_send', 'send_notes', 'list'.",
                        ),
                        "title": types.Schema(
                            type=types.Type.STRING,
                            description="Meeting title (e.g. 'Weekly Growth Sync', 'Kokapet Launch Review').",
                        ),
                        "meeting_mode": types.Schema(
                            type=types.Type.STRING,
                            description="Either 'google_meet' (default) or 'offline' for in-person meetings.",
                        ),
                        "participants": types.Schema(
                            type=types.Type.STRING,
                            description="Comma-separated participant email IDs or names (e.g. 'rahul@company.com, priya@company.com').",
                        ),
                        "meet_link": types.Schema(
                            type=types.Type.STRING,
                            description="Optional Google Meet URL.",
                        ),
                        "location": types.Schema(
                            type=types.Type.STRING,
                            description="Optional physical location for offline meetings.",
                        ),
                        "note_text": types.Schema(
                            type=types.Type.STRING,
                            description="Transcript/point text to append or include when finishing.",
                        ),
                        "session_id": types.Schema(
                            type=types.Type.STRING,
                            description="Optional meeting session ID.",
                        ),
                    },
                    required=["action"],
                ),
            ),
            types.FunctionDeclaration(
                name="schedule_meeting",
                description=(
                    "Schedule a Google Meet or Offline meeting for given participant email IDs, "
                    "generate a calendar invite (.ics) and Google Meet link, and send/queue email invitations."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "title": types.Schema(
                            type=types.Type.STRING,
                            description="Meeting title.",
                        ),
                        "scheduled_at": types.Schema(
                            type=types.Type.STRING,
                            description="Date and time (e.g. '2026-12-05 11:00' or 'Tomorrow at 3 PM').",
                        ),
                        "participants": types.Schema(
                            type=types.Type.STRING,
                            description="Comma-separated participant email IDs.",
                        ),
                        "meeting_mode": types.Schema(
                            type=types.Type.STRING,
                            description="'google_meet' (default) or 'offline'.",
                        ),
                        "duration_minutes": types.Schema(
                            type=types.Type.INTEGER,
                            description="Duration in minutes (default 30).",
                        ),
                        "agenda": types.Schema(
                            type=types.Type.STRING,
                            description="Optional meeting agenda.",
                        ),
                        "location": types.Schema(
                            type=types.Type.STRING,
                            description="Physical location if offline.",
                        ),
                    },
                    required=["title", "participants"],
                ),
            ),
            types.FunctionDeclaration(
                name="search_creatives_archive",
                description=(
                    "Search and display synthesized ad creatives from the last 1 year (55+ themes and offers "
                    "such as 10:90 Payment Plan, 20:80 Subvention, No EMI Till Possession, Zero Stamp Duty, "
                    "Diwali Gold Coin, NRI Special, Early Bird Pre-Launch, etc.). Use this whenever the user "
                    "asks to fetch or show past creatives or offers like '10:90 offer from a few months back'."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "query": types.Schema(
                            type=types.Type.STRING,
                            description="Search query, offer name, or theme (e.g. '10:90', 'zero stamp duty', 'diwali', 'nri').",
                        ),
                        "offer": types.Schema(
                            type=types.Type.STRING,
                            description="Optional specific offer tag (e.g. '10:90', '20:80', 'No EMI').",
                        ),
                        "project": types.Schema(
                            type=types.Type.STRING,
                            description="Optional project filter ('BeCloud', 'SkyIsTheLimit', 'Gusian', 'Sphere', 'Opulence', or 'All').",
                        ),
                        "months_back": types.Schema(
                            type=types.Type.INTEGER,
                            description="Optional max months back (1-12).",
                        ),
                        "limit": types.Schema(
                            type=types.Type.INTEGER,
                            description="Max creatives to return (default 12).",
                        ),
                    },
                ),
            ),
            types.FunctionDeclaration(
                name="reconcile_ad_spends",
                description=(
                    "Reconcile Media Plan budgets, Monthly Report actuals, Google Ads & Meta Ads platform spend, "
                    "and parsed PDF invoices (Google Ads, Meta Ads, Aurum Analytica, 3DM) project-wise and agency-wise. "
                    "Displays a full reconciliation window and generates a downloadable multi-tab Excel (.xlsx) file."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "months": types.Schema(
                            type=types.Type.INTEGER,
                            description="Number of recent months to reconcile (e.g. 3 for last 3 months, 6, 12). Default 3.",
                        ),
                        "project": types.Schema(
                            type=types.Type.STRING,
                            description="Optional project filter ('BeCloud', 'SkyIsTheLimit', 'Gusian', 'Sphere', 'Opulence', or 'All').",
                        ),
                        "agency": types.Schema(
                            type=types.Type.STRING,
                            description="Optional agency filter ('Aurum Analytica', '3DM', or omit for both).",
                        ),
                        "platform": types.Schema(
                            type=types.Type.STRING,
                            description="Optional platform filter ('Google Ads', 'Meta Ads', or omit for both).",
                        ),
                    },
                ),
            ),
            types.FunctionDeclaration(
                name="query_media_inventory_services",
                description=(
                    "Query live Pan-India marketing & media inventory across all 9 offline & media marketing services "
                    "(Outdoor/Hoardings/DOOH/Bus Shelters, Newspaper Ads, Radio, Cinema, Influencer Marketing, "
                    "Non-Traditional/Metro Transit, Magazine, Television, Digital Media — excluding Database & Server-Side Tracking). "
                    "Use this whenever the user asks for hoarding inventory, outdoor billboards, Google Map hoarding preview, "
                    "newspaper ad rates/details, radio, cinema, influencer, metro transit, magazine, TV, or digital media inventory."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "service_type": types.Schema(
                            type=types.Type.STRING,
                            description=(
                                "Marketing service category: 'outdoor' (hoarding, billboard, DOOH, bus shelter), "
                                "'newspaper', 'radio', 'cinema', 'influencer-marketing', 'nontraditional', "
                                "'magazine', 'television', or 'digital'."
                            ),
                        ),
                        "location": types.Schema(
                            type=types.Type.STRING,
                            description="City or locality filter, e.g. 'Hyderabad', 'Begumpet', 'Gachibowli', 'HITEC City', 'Shamshabad', 'Mumbai', 'Bengaluru', or 'All'. Default 'Hyderabad'.",
                        ),
                        "query": types.Schema(
                            type=types.Type.STRING,
                            description="Optional keyword filter such as 'hoarding', 'LED', 'Eenadu', 'Times of India', 'Telugu', 'English', etc.",
                        ),
                        "max_budget_inr": types.Schema(
                            type=types.Type.NUMBER,
                            description="Optional maximum minimum-billing budget in INR.",
                        ),
                        "limit": types.Schema(
                            type=types.Type.INTEGER,
                            description="Max inventory items to return (default 12).",
                        ),
                    },
                ),
            ),
            types.FunctionDeclaration(
                name="submit_media_enquiry",
                description=(
                    "Submit a booking, rate-card request, or appointment enquiry directly to Media Hub.com's "
                    "enquiry form (media enquiry API) for any marketing service "
                    "(Newspaper Ads, Hoardings/Outdoor, Radio, Cinema, Influencer, Transit, Magazine, TV, Digital). "
                    "If name, email, or phone are not yet provided, still call this tool so the UI opens the pre-filled enquiry form."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "service_name": types.Schema(
                            type=types.Type.STRING,
                            description="Specific media/listing name, e.g. 'Eenadu, Hyderabad, Telugu' or 'Hoarding - Shamshabad Hyderabad, 89140'.",
                        ),
                        "service_type": types.Schema(
                            type=types.Type.STRING,
                            description="Category: 'outdoor', 'newspaper', 'radio', 'cinema', 'influencer-marketing', 'nontraditional', 'magazine', 'television', or 'digital'.",
                        ),
                        "service_slug": types.Schema(
                            type=types.Type.STRING,
                            description="Optional urlSlug of the listing if known.",
                        ),
                        "name": types.Schema(
                            type=types.Type.STRING,
                            description="Contact person's full name.",
                        ),
                        "email": types.Schema(
                            type=types.Type.STRING,
                            description="Business or personal email address.",
                        ),
                        "phone": types.Schema(
                            type=types.Type.STRING,
                            description="Phone or WhatsApp number.",
                        ),
                        "message": types.Schema(
                            type=types.Type.STRING,
                            description="Campaign details, preferred dates, or appointment request.",
                        ),
                    },
                ),
            ),
            types.FunctionDeclaration(
                name="get_offline_marketing_channels",
                description=(
                    "Show all 7 Offline Marketing Channels across all 7 Offline Channels (Newspaper Advertising, "
                    "Outdoor & Billboards, Radio Advertising, Cinema Advertising, Non-Traditional Media, "
                    "Magazine Advertising, Television Advertising) with live inventory counts, starting rates, "
                    "Key Insights, and Demographics."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "location": types.Schema(
                            type=types.Type.STRING,
                            description="City/location filter (default 'Hyderabad').",
                        ),
                    },
                ),
            ),
            types.FunctionDeclaration(
                name="manage_offline_shortlist",
                description=(
                    "Save, view, or clear shortlisted offline marketing items (e.g. '1 hoarding and 1 newspaper', "
                    "'Shamshabad hoarding', 'Eenadu newspaper') in persistent memory so they can be used for "
                    "offline media planning or sent as a media enquiry."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "action": types.Schema(
                            type=types.Type.STRING,
                            description="'add' (default), 'view', or 'clear'.",
                        ),
                        "query": types.Schema(
                            type=types.Type.STRING,
                            description="Items to shortlist, e.g. '1 hoarding and 1 newspaper' or 'Begumpet hoarding, Eenadu'.",
                        ),
                        "location": types.Schema(
                            type=types.Type.STRING,
                            description="City/location (default 'Hyderabad').",
                        ),
                        "send_enquiry": types.Schema(
                            type=types.Type.BOOLEAN,
                            description="Set true if the user also asks to send enquiry for the shortlisted items.",
                        ),
                    },
                ),
            ),
        ]
    )
]


async def execute_tool_call(name: str, args: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """
    Executes a tool call and returns:
      1. `model_response`: concise JSON for Gemini Live to summarize verbally
      2. `ui_artifact`: full data payload for the frontend interactive cards
    """
    model_resp, ui_artifact = await _execute_tool_call_inner(name, args or {})
    return mask_payload(model_resp), mask_payload(ui_artifact)


async def _execute_tool_call_inner(name: str, args: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    if name == "query_marketing_kpis":
        project = resolve_to_db_project(args.get("project"))
        weeks = int(args.get("weeks") or 12)
        result = await asyncio.to_thread(query_marketing_kpis, project=project, weeks=weeks)
        if "error" in result:
            return result, None
        model_resp = {
            "scope": result["scope"],
            "date_range": result["date_range"],
            "kpis": result["kpis"],
            "projects": result["projects"],
            "top_channels": result["channels"][:5],
        }
        return model_resp, {"type": "kpi_dashboard", "data": result}

    if name == "run_meridian_mmm_analysis":
        project = resolve_to_db_project(args.get("project"))
        weeks = int(args.get("weeks") or 104)
        result = await asyncio.to_thread(run_meridian_mmm_analysis, project=project, weeks=weeks)
        if "error" in result:
            return result, None
        model_resp = {
            "scope": result["scope"],
            "diagnostics": result["diagnostics"],
            "attribution": result["attribution"],
            "channels": result["channels"],
            "optimization": result["optimization"],
        }
        return model_resp, {"type": "meridian_mmm", "data": result}

    if name == "forecast_time_series":
        project = resolve_to_db_project(args.get("project"))
        metric = args.get("metric") or "site_visits"
        horizon = int(args.get("horizon_weeks") or 12)
        result = await asyncio.to_thread(
            forecast_time_series, project=project, metric=metric, horizon_weeks=horizon
        )
        if "error" in result:
            return result, None
        model_resp = {
            "scope": result["scope"],
            "metric": result["metric"],
            "horizon_weeks": result["horizon_weeks"],
            "trend_direction": result["trend_direction"],
            "expected_change_pct": result["expected_change_pct"],
            "recent_12w_avg": result["recent_12w_avg"],
            "forecast_avg": result["forecast_avg"],
        }
        return model_resp, {"type": "time_series_forecast", "data": result}

    if name == "generate_auto_report":
        month_q = (args.get("month") or args.get("report_title") or "last month").strip()
        title = args.get("report_title") or f"Monthly Report — {month_q}"
        project = resolve_to_db_project(args.get("project"))
        # First check / run D:\autoreport\autoreport directly!
        ar = await asyncio.to_thread(get_or_generate_monthly_report, month_query=month_q, project=project)
        if ar and "error" in ar:
            return {"status": "not_available", "error": ar["error"]}, None
        if ar:
            ar_masked = mask_payload(ar)
            ar_masked["download_url"] = ar["download_url"]
            model_resp = {
                "status": "monthly_report_ready",
                "source": ar_masked["source"],
                "report_id": ar_masked["report_id"],
                "report_title": ar_masked["report_title"],
                "download_url": ar_masked["download_url"],
                "scope": ar_masked["scope"],
                "total_spend_inr": ar_masked["total_spend_inr"],
                "total_leads": ar_masked["total_leads"],
                "total_visits": ar_masked["total_visits"],
                "total_sales": ar_masked["total_sales"],
                "blended_cpl_inr": ar_masked["blended_cpl_inr"],
            }
            return model_resp, {"type": "media_plan", "data": {**ar_masked, "monthly_budget_inr": ar_masked["total_spend_inr"], "projected_leads": ar_masked["total_leads"], "projected_visits": ar_masked["total_visits"]}}

        weeks = int(args.get("weeks") or 24)
        horizon = int(args.get("forecast_horizon") or 12)
        metric = args.get("forecast_metric") or "site_visits"
        result = await asyncio.to_thread(
            generate_auto_report,
            report_title=title,
            project=project,
            weeks=weeks,
            forecast_horizon=horizon,
            forecast_metric=metric,
        )
        if "error" in result:
            return result, None
        model_resp = {
            "status": "report_generated",
            "report_id": result["report_id"],
            "report_title": result["report_title"],
            "download_url": result["download_url"],
            "scope": result["scope"],
            "kpis": result["kpi_summary"]["kpis"],
            "mmm_r2": result["mmm_summary"]["diagnostics"]["r2"],
            "projected_cac_reduction_pct": result["mmm_summary"]["optimization"]["projected_cac_reduction_pct"],
            "forecast_change_pct": result["forecast_summary"]["expected_change_pct"],
        }
        return model_resp, {"type": "auto_report", "data": result}

    if name == "generate_media_plan":
        target_month = args.get("target_month") or "December 2026"
        project = args.get("project")
        mode = args.get("mode") or "Budget-Driven"
        channel_scope = (args.get("channel_scope") or "").strip().lower()
        force_gen = bool(args.get("force_generate", False))

        if channel_scope in ("offline", "combined") or (project and "offline" in project.lower()):
            off_mp = await asyncio.to_thread(
                generate_offline_media_plan,
                target_month=target_month,
                location=args.get("location") or "Hyderabad",
                total_budget_inr=args.get("total_budget_inr"),
                include_shortlist=True,
            )
            return {
                "status": "offline_media_plan_generated",
                "source": off_mp["source"],
                "report_title": off_mp["report_title"],
                "download_url": off_mp["download_url"],
                "monthly_budget_inr": off_mp["monthly_budget_inr"],
                "projected_leads": off_mp["projected_leads"],
                "projected_visits": off_mp["projected_visits"],
                "blended_cpl_inr": off_mp["blended_cpl_inr"],
                "shortlist_used_count": off_mp["shortlist_used_count"],
            }, {"type": "media_plan", "data": off_mp}
        # Fetch existing or run D:\autoreport MMM+TimeSeries script (--mmm+timeseries)
        existing_mp = await asyncio.to_thread(
            get_existing_media_plan,
            month_query=target_month,
            project=project,
            mode=mode,
            force_generate=force_gen,
        )
        if existing_mp:
            mp_masked = mask_payload(existing_mp)
            mp_masked["download_url"] = existing_mp["download_url"]
            model_resp = {
                "status": "media_plan_fetched_from_autoreport",
                "source": mp_masked["source"],
                "report_title": mp_masked["report_title"],
                "download_url": mp_masked["download_url"],
                "monthly_budget_inr": mp_masked["monthly_budget_inr"],
                "projected_leads": mp_masked["projected_leads"],
                "projected_visits": mp_masked["projected_visits"],
                "blended_cpl_inr": mp_masked["blended_cpl_inr"],
                "blended_cac_inr": mp_masked["blended_cac_inr"],
            }
            return model_resp, {"type": "media_plan", "data": mp_masked}

        result = await asyncio.to_thread(
            generate_media_plan,
            target_month=target_month,
            project=project,
            total_budget_inr=args.get("total_budget_inr"),
        )
        if "error" in result:
            return result, None
        model_resp = {
            "status": "media_plan_generated",
            "report_title": result["report_title"],
            "download_url": result["download_url"],
            "monthly_budget_inr": result["monthly_budget_inr"],
            "projected_leads": result["projected_leads"],
            "projected_visits": result["projected_visits"],
            "blended_cpl_inr": result["blended_cpl_inr"],
            "blended_cac_inr": result["blended_cac_inr"],
        }
        return model_resp, {"type": "media_plan", "data": result}

    if name == "generate_presentation":
        raw_proj = args.get("project")
        project = resolve_to_db_project(raw_proj) if raw_proj else None
        result = await asyncio.to_thread(
            generate_presentation,
            title=args.get("title") or "Digital Marketing Performance & Next Month Media Plan",
            project=project,
            brand_name=args.get("brand_name") or "EstateVoice AI",
            weeks=12,
            next_month_budget=args.get("next_month_budget"),
        )
        if "error" in result:
            return result, None
        model_resp = {
            "status": "presentation_generated",
            "presentation_id": result["presentation_id"],
            "title": result["title"],
            "download_url": result["download_url"],
            "scope": result["scope"],
            "slide_count": result["slide_count"],
            "total_3m_spend_fmt": result["total_3m_spend_fmt"],
            "next_month_budget_fmt": result["next_month_budget_fmt"],
            "projected_cac_reduction_pct": result["projected_cac_reduction_pct"],
        }
        return model_resp, {"type": "presentation", "data": result}

    if name == "run_autonomous_audit":
        raw_proj = args.get("project")
        project = resolve_to_db_project(raw_proj) if raw_proj else None
        result = await asyncio.to_thread(run_autonomous_audit, project=project)
        if "error" in result:
            return result, None
        return {
            "status": "audit_complete",
            "scope": result["scope"],
            "cpl_4w_inr": result["cpl_4w_inr"],
            "cpl_delta_pct": result["cpl_delta_pct"],
            "projected_cac_reduction_pct": result["projected_cac_reduction_pct"],
            "anomalies_count": len(result["anomalies"]),
            "proposed_actions": [
                {"option": idx + 1, "id": act["id"], "title": act["title"]}
                for idx, act in enumerate(result["proposed_actions"])
            ],
        }, {"type": "spend_guard_audit", "data": result}

    if name == "select_and_execute_spend_guard":
        raw_opts = args.get("selected_options") or ["all"]
        opt_map = {
            "1": "reallocate_budget",
            "one": "reallocate_budget",
            "budget": "reallocate_budget",
            "reallocate_budget": "reallocate_budget",
            "2": "refresh_creative",
            "two": "refresh_creative",
            "creative": "refresh_creative",
            "refresh_creative": "refresh_creative",
            "3": "whatsapp_nudge",
            "three": "whatsapp_nudge",
            "whatsapp": "whatsapp_nudge",
            "whatsapp_nudge": "whatsapp_nudge",
        }
        chosen: list = []
        for o in raw_opts:
            tok = str(o).strip().lower()
            if tok == "all":
                chosen = ["reallocate_budget", "refresh_creative", "whatsapp_nudge"]
                break
            if tok in opt_map and opt_map[tok] not in chosen:
                chosen.append(opt_map[tok])
        if not chosen:
            chosen = ["reallocate_budget", "refresh_creative", "whatsapp_nudge"]

        execute_now = bool(args.get("execute_now", True))
        raw_proj = args.get("project")
        project = resolve_to_db_project(raw_proj) if raw_proj else None
        exec_res = (
            await asyncio.to_thread(execute_spend_guard_plan, actions=chosen, project=project)
            if execute_now
            else {"status": "selected_only", "results": []}
        )
        return {
            "status": "executed" if execute_now else "selected",
            "selected_actions": chosen,
            "executed_count": len(exec_res.get("results", [])),
            "summaries": [r.get("summary") for r in exec_res.get("results", [])],
        }, {
            "type": "spend_guard_voice_select",
            "data": {
                "selected_actions": chosen,
                "execute_now": execute_now,
                "execution": exec_res,
            },
        }

    if name == "open_budget_simulator":
        raw_proj = args.get("project")
        project = resolve_to_db_project(raw_proj) if raw_proj else None
        mmm = await asyncio.to_thread(run_meridian_mmm_analysis, project=project, weeks=104)
        if "error" in mmm:
            return mmm, None
        mmm["voice_adjustments"] = {
            "google_pct": float(args.get("scale_google_pct") or 0),
            "meta_pct": float(args.get("scale_meta_pct") or 0),
        }
        return {
            "status": "simulator_opened",
            "scope": mmm["scope"],
            "voice_adjustments": mmm["voice_adjustments"],
        }, {"type": "budget_simulator", "data": mmm}

    if name == "run_sql_and_chart":
        result = await asyncio.to_thread(
            run_sql_and_chart,
            sql_query=args.get("sql_query", ""),
            chart_type=args.get("chart_type", "bar"),
            title=args.get("title", "Marketing Analysis"),
            subtitle=args.get("subtitle", ""),
            x_col=args.get("x_col"),
            y_cols=args.get("y_cols"),
        )
        if "error" in result:
            return result, None
        model_resp = {
            "status": "chart_rendered",
            "title": result["title"],
            "chart_type": result["chart_type"],
            "rows": result["rows"][:20],
        }
        return model_resp, {"type": "dynamic_chart", "data": result}

    if name == "query_meta_ads_live":
        res = await query_meta_ads_live(
            action=args.get("action") or "get_campaign_performance",
            ad_account_id=args.get("ad_account_id"),
            start_date=args.get("start_date"),
            end_date=args.get("end_date"),
        )
        raw = res["raw"]
        summary_rows = raw[:15] if isinstance(raw, list) else str(raw)[:2000]
        return {"status": "ok", "platform": "meta_ads", "data": summary_rows}, {"type": "ads_live", "data": res["ui"]}

    if name == "query_google_ads_live":
        res = await query_google_ads_live(
            action=args.get("action") or "get_campaign_performance",
            customer_id=args.get("customer_id"),
            start_date=args.get("start_date"),
            end_date=args.get("end_date"),
        )
        raw = res["raw"]
        summary_rows = raw[:15] if isinstance(raw, list) else str(raw)[:2000]
        return {"status": "ok", "platform": "google_ads", "data": summary_rows}, {"type": "ads_live", "data": res["ui"]}

    if name == "query_brochures_rag":
        res = await asyncio.to_thread(
            query_brochures_rag,
            query=args.get("query") or "",
            top_k=int(args.get("top_k") or 5),
        )
        return {
            "status": "ok",
            "total_brochures": res["total_brochures"],
            "matches": res["matches"],
        }, {"type": "ads_live", "data": res["ui"]}

    if name == "query_competitor_creatives":
        res = await asyncio.to_thread(
            query_competitor_creatives,
            query=args.get("query"),
            scope=args.get("scope") or "all",
            limit=int(args.get("limit") or 12),
            project=args.get("project"),
        )
        return {
            "status": res["status"],
            "creatives": res.get("creatives", [])[:10],
            "message": res.get("message"),
        }, {"type": "ads_live", "data": res["ui"]}

    if name == "generate_best_creative":
        res = await asyncio.to_thread(
            generate_best_creative,
            project=args.get("project") or "BeCloud",
            communication_goal=args.get("communication_goal"),
            platform=args.get("platform") or "Meta / Instagram",
            elevation_competitor=args.get("elevation_competitor"),
        )
        res["compliance"] = check_ad_compliance(
            f"{res.get('headline', '')} {res.get('primary_text', '')}",
            project=res.get("project", ""),
        )
        return {
            "status": res["status"],
            "project": res["project"],
            "headline": res["headline"],
            "primary_text": res["primary_text"],
            "cta": res["cta"],
            "communication_angle": res["communication_angle"],
            "openadkit_score": (res.get("score") or {}).get("overall_score"),
            "openadkit_tier": (res.get("score") or {}).get("tier"),
            "variant_count": len(res.get("variants") or []),
            "image_url": res["image_url"],
        }, {"type": "creative_studio", "data": res}

    if name == "crm_manage_leads":
        res = await asyncio.to_thread(
            crm_manage_leads,
            action=args.get("action") or "list",
            name=args.get("name"),
            phone=args.get("phone"),
            stage=args.get("stage"),
            project=args.get("project"),
            notes=args.get("notes"),
        )
        return {
            "status": res["status"],
            "message": res.get("message"),
            "count": res.get("count"),
        }, {"type": "ads_live", "data": res.get("ui") or {"title": "CRM Leads", "text_output": res.get("message", "")}}

    if name == "wablast_marketing":
        res = await asyncio.to_thread(
            wablast_marketing,
            action=args.get("action") or "status",
            project=args.get("project"),
            campaign_theme=args.get("campaign_theme"),
            template_name=args.get("template_name"),
            target_stage=args.get("target_stage"),
            phone=args.get("phone"),
            lead_name=args.get("lead_name"),
            message_text=args.get("message_text"),
        )
        return {
            "status": res["status"],
            "message": res.get("message"),
            "template": res.get("template"),
            "live_sent": res.get("live_sent"),
            "demo_dispatched": res.get("demo_dispatched"),
        }, {"type": "ads_live", "data": res.get("ui") or {"title": "WABlast Marketing", "text_output": res.get("message", "")}}

    if name == "youtube_upload_videos":
        res = await asyncio.to_thread(
            youtube_upload_videos,
            action=args.get("action") or "upload",
            video_path=args.get("video_path"),
            channel=args.get("channel"),
            topic_hint=args.get("topic_hint"),
            privacy_status=args.get("privacy_status") or "unlisted",
        )
        return {
            "status": res["status"],
            "message": res.get("message"),
            "uploaded": res.get("uploaded"),
            "total_videos": res.get("total_videos"),
        }, {"type": "ads_live", "data": res.get("ui") or {"title": "YouTube Uploader", "text_output": res.get("message", "")}}

    if name == "manage_meeting_notes":
        action = (args.get("action") or "start_recording").lower()
        if action in ("start", "start_recording", "record"):
            res = await asyncio.to_thread(
                start_meeting_recording,
                title=args.get("title"),
                meeting_mode=args.get("meeting_mode") or "google_meet",
                participants=args.get("participants"),
                meet_link=args.get("meet_link"),
                location=args.get("location"),
            )
            return {
                "status": "recording",
                "session_id": res["session_id"],
                "title": res["title"],
                "meeting_mode": res["meeting_mode"],
                "meet_link": res.get("meet_link"),
                "participants": res["participants"],
            }, {"type": "meeting_recording", "data": res}
        if action in ("add", "add_note", "append"):
            res = await asyncio.to_thread(
                append_meeting_transcript,
                text=args.get("note_text") or "",
                session_id=args.get("session_id"),
                speaker="Meeting",
            )
            if not res:
                started = await asyncio.to_thread(
                    start_meeting_recording,
                    title=args.get("title") or "Meeting Notes",
                    meeting_mode=args.get("meeting_mode") or "google_meet",
                    participants=args.get("participants"),
                )
                res = await asyncio.to_thread(
                    append_meeting_transcript,
                    text=args.get("note_text") or "",
                    session_id=started["session_id"],
                    speaker="Meeting",
                )
            return {"status": "noted", **(res or {})}, {"type": "meeting_recording", "data": res or {}}
        if action in ("finish", "finish_and_send", "stop", "done", "complete"):
            res = await asyncio.to_thread(
                finish_meeting_recording,
                session_id=args.get("session_id"),
                extra_transcript=args.get("note_text"),
                participants=args.get("participants"),
                send_to_participants=True,
            )
            return {
                "status": "completed",
                "session_id": res["session_id"],
                "title": res["title"],
                "key_points_count": len((res.get("notes") or {}).get("key_points", [])),
                "participants": res["participants"],
                "email_dispatch": res["email_dispatch"],
                "download_url": res["download_url"],
            }, {"type": "meeting_notes", "data": res}
        if action in ("send", "send_notes"):
            res = await asyncio.to_thread(
                send_meeting_notes_to_participants,
                session_id=args.get("session_id"),
                participants=args.get("participants"),
            )
            return {"status": "sent", **res}, {"type": "meeting_notes_sent", "data": res}
        overview = await asyncio.to_thread(list_meetings_overview)
        return {
            "status": "ok",
            "sessions_count": len(overview["sessions"]),
            "scheduled_count": len(overview["scheduled"]),
        }, {"type": "meetings_overview", "data": overview}

    if name == "schedule_meeting":
        res = await asyncio.to_thread(
            schedule_meeting_fn,
            title=args.get("title") or "Real Estate Marketing Sync",
            scheduled_at=args.get("scheduled_at") or "",
            participants=args.get("participants"),
            meeting_mode=args.get("meeting_mode") or "google_meet",
            duration_minutes=int(args.get("duration_minutes") or 30),
            agenda=args.get("agenda"),
            location=args.get("location"),
        )
        return {
            "status": "scheduled",
            "schedule_id": res["schedule_id"],
            "title": res["title"],
            "scheduled_at": res["scheduled_at"],
            "meeting_mode": res["meeting_mode"],
            "location_or_link": res["location_or_link"],
            "participants": res["participants"],
            "email_dispatch": res["email_dispatch"],
        }, {"type": "meeting_scheduled", "data": res}

    if name == "search_creatives_archive":
        res = await asyncio.to_thread(
            search_creatives_archive,
            query=args.get("query") or "",
            offer=args.get("offer"),
            project=args.get("project"),
            months_back=int(args["months_back"]) if args.get("months_back") else None,
            limit=int(args.get("limit") or 12),
        )
        return {
            "status": "ok",
            "query": res["query"],
            "total_archive_count": res["total_archive_count"],
            "matched_count": res["matched_count"],
            "returned_count": res["returned_count"],
            "sample_themes": [c["theme"] for c in res["creatives"][:5]],
        }, {"type": "creatives_archive", "data": res}

    if name == "reconcile_ad_spends":
        res = await asyncio.to_thread(
            reconcile_ad_spends,
            months=int(args.get("months") or 3),
            project=args.get("project"),
            agency=args.get("agency"),
            platform=args.get("platform"),
        )
        if "error" in res:
            return res, None
        return {
            "status": "ok",
            "months": res["months"],
            "summary": res["summary"],
            "by_agency": res["by_agency"],
            "download_url": res["download_url"],
        }, {"type": "reconciliation_report", "data": res}

    if name == "query_media_inventory_services":
        res = await asyncio.to_thread(
            query_media_inventory,
            service_type=args.get("service_type") or "outdoor",
            location=args.get("location") or "Hyderabad",
            query=args.get("query"),
            max_budget_inr=float(args["max_budget_inr"]) if args.get("max_budget_inr") else None,
            limit=int(args.get("limit") or 12),
        )
        if "error" in res:
            return res, None
        voice_items = [
            {
                "name": it["name"],
                "locality": it["locality"],
                "min_billing_inr": it["min_billing_inr"],
                "media_type": it["media_type"],
                "lit_type": it["lit_type"],
                "landmark": it["landmark"],
                "reach": it["reach"],
                "impressions": it["impressions"],
                "language": it["language"],
                "circulation": it["circulation"],
                "key_insights": it.get("specs", [])[:6],
                "demographics": it.get("demographics_full") or it.get("demographics"),
            }
            for it in res["items"][:5]
        ]
        return {
            "status": "ok",
            "provider": "EstateVoice Media Hub",
            "service": res["service_label"],
            "location": res["location"],
            "total_matches": res["total_matches"],
            "starting_rate_inr": res["summary"]["starting_rate_inr"],
            "google_map_mockup_shown": res["show_google_map_mockup"],
            "top_inventory": voice_items,
        }, {"type": "media_inventory", "data": res}

    if name == "submit_media_enquiry":
        res = await asyncio.to_thread(
            submit_media_enquiry,
            name=args.get("name"),
            email=args.get("email"),
            phone=args.get("phone"),
            service_name=args.get("service_name"),
            service_type=args.get("service_type"),
            service_slug=args.get("service_slug"),
            message=args.get("message"),
        )
        return res, {"type": "media_enquiry", "data": res}

    if name == "get_offline_marketing_channels":
        res = await asyncio.to_thread(
            get_offline_marketing_channels_overview,
            location=args.get("location") or "Hyderabad",
        )
        return {
            "provider": "EstateVoice Media Hub",
            "location": res["location"],
            "channel_count": res["channel_count"],
            "channels": [
                {
                    "label": c["label"],
                    "total_matches": c["total_matches"],
                    "starting_rate_inr": c["starting_rate_inr"],
                }
                for c in res["channels"]
            ],
            "shortlist_count": res["shortlist_count"],
        }, {"type": "offline_channels_overview", "data": res}

    if name == "manage_offline_shortlist":
        res = await asyncio.to_thread(
            manage_offline_shortlist,
            action=args.get("action") or "add",
            query=args.get("query"),
            location=args.get("location") or "Hyderabad",
            send_enquiry=bool(args.get("send_enquiry", False)),
        )
        return {
            "action": res["action"],
            "added_count": res.get("added_count", 0),
            "total_items": res["total_items"],
            "total_min_budget_inr": res["total_min_budget_inr"],
            "channels_covered": res["channels_covered"],
            "shortlisted_names": [it["name"] for it in res["shortlist"]],
            "enquiry_sent": bool(res.get("enquiry_result") and res["enquiry_result"].get("submitted")),
        }, {"type": "offline_shortlist", "data": res}

    return {"error": f"Unknown tool: {name}"}, {"type": "error", "data": {"error": f"Unknown tool: {name}"}}
