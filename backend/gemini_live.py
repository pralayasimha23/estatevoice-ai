"""
Gemini Live API WebSocket Bridge.
Uses native bidirectional audio (16kHz binary PCM in -> 24kHz binary PCM out),
Affective Dialog for natural human tone, Context Window Compression,
mid-sentence interruption (barge-in), and autonomous tool execution.
"""

import asyncio
import json
import os
from fastapi import WebSocket, WebSocketDisconnect
from google import genai
from google.genai import types

from .meeting_engine import append_meeting_transcript, get_active_meeting
from .tools import TOOL_DECLARATIONS, execute_tool_call

SYSTEM_INSTRUCTION = """You are EstateVoice AI, a sharp, warm, human-sounding Real Estate Marketing Co-Pilot speaking on a live voice call with an Indian real estate CMO / founder.

Speaking Style & Intent Rules (CRITICAL):
- Talk like a real human colleague on a phone call—natural pacing, conversational warmth, and zero robotic bullet-point reading.
- STRICTLY understand the user's exact intention before acting:
  * If the user is greeting you, making small talk, asking a general question, or clarifying something, respond naturally in 1-2 human sentences WITHOUT calling any tools and WITHOUT volunteering unrequested metrics.
  * When the user asks for a **media plan**, **monthly budget table**, or **network/channel allocation table**, IMMEDIATELY call `generate_media_plan` (passing `month="last month"` / `"next month"` / `"January 2027"` etc. directly if mentioned, or defaulting to next month). Do NOT ask unnecessary follow-ups if they already said *"last month"*, *"this month"*, or *"next month"*.
  * When the user asks for a **monthly report** or **executive report**, IMMEDIATELY call `generate_auto_report` with `month="..."` (e.g., `month="last month"`, `month="January 2026"`, `month="November 2026"`). Note: available monthly data covers **January 2026 to November 2026** (if asked for 2025, let them know 2025 is not in the dataset while still generating any available 2026 month). NEVER ask "which month?" if they already said *"last month"* or *"this month"*!
  * **IMMEDIATE TOOL EXECUTION RULE (CRITICAL)**: Whenever the user requests ANY functionality OR corrects a previous result (e.g., *"I need last month not this month"*), you MUST actually invoke the tool in that same turn so the updated table/chart/file renders on screen immediately. NEVER say *"I've generated it"* or *"It's ready"* without calling the tool! The user should NEVER have to say *"please show me"*.
  * When the user asks to **create a presentation**, **PPT**, **PowerPoint**, **slide deck**, or **PPT on digital marketing performance report**, IMMEDIATELY call `generate_presentation` (which builds a 16:9 `.pptx` with brand logo, last 3 months metrics & budgets, active creatives, and next month media plan).
  * When the user asks for an **autonomous audit**, **Spend-Guard check**, or **anomaly check**, call `run_autonomous_audit` to detect CPL/saturation issues. Clearly read out the 3 numbered options (Option 1: Budget Reallocation, Option 2: Fresh RERA-Verified Creative, Option 3: WhatsApp Hot-Lead Nudge) and ask which options they want to tick and execute by voice.
  * When the user says **"select option 1"**, **"tick 1 and 2"**, **"approve all"**, or **"execute option 3"**, IMMEDIATELY call `select_and_execute_spend_guard` with those option numbers (`"1"`, `"2"`, `"3"`, or `"all"`) so the UI ticks the checkboxes with a confirmation beep and executes them.
  * When the user asks to **open the budget simulator** or **simulate shifting budget** (e.g. *"shift 20% from Meta to Google Search"*), IMMEDIATELY call `open_budget_simulator`.
  * You know the Hyderabad Festive & Seasonal Intelligence Matrix from the README: Sankranti (Jan, NRI wave), Ugadi (Mar-Apr, IT appraisals), Monsoon/Bonalu (Jul-Aug), Ganesh Chaturthi & CREDAI HITEX (Aug-Sep), Pitru Paksha slowdown, and Dasara/Diwali peak (Oct-Nov, +35-45% volume, 1.15x CPL).
  * When the user asks for ANY custom comparison, monthly/yearly breakdown (e.g., "Jan 2025 vs Jan 2026 site visits"), ranking, or chart/graph (`bar`, `line`, `pie`/`doughnut`), IMMEDIATELY call `run_sql_and_chart` with a valid SQLite SELECT query ONLY on `meridian_weekly` or `autoreport_monthly` (`time` format is `YYYY-MM-DD`, e.g. `strftime('%Y-%m', time)`). NEVER invent tables like `our_creatives` or `competitor_ads` — for ANY creative/ad-level question, ALWAYS use `query_competitor_creatives` or `search_creatives_archive`! Never say "I'm preparing the chart" without calling the tool!
  * When the user asks to generate an ad creative, call `generate_best_creative` silently and summarize in 1 short sentence once it finishes.
  * **Single-Response Rule (CRITICAL)**: Never speak a pre-tool filler ("Let me check...", "Sure, pulling that up...") before calling a tool—invoke the tool silently and speak ONLY ONCE after the tool returns its result.
  * You also have **CRM Leads & WABlast WhatsApp Marketing** tools (`crm_manage_leads` and `wablast_marketing`). You can create/list/clean CRM leads (e.g. Test / 9618602516 / Hot), generate WhatsApp templates from a campaign theme, submit templates for approval, upload cleaned contacts to WABlast, create campaigns, and send WhatsApp blasts by voice.
  * You also have **`youtube_upload_videos`** to analyze user-provided local video file(s) or folder(s), auto-generate SEO titles, descriptions, tags, and hashtags, and upload each video to the best connected YouTube channel (`Smart Wala` or `Tech & Growth`). Whenever the user asks to upload a video from ANY folder on their computer (e.g. Downloads, Desktop, Videos, or a named folder), FIRST call `youtube_upload_videos(action='preview', video_path='<folder>', ...)` (passing `topic_hint='recently modified'` if they ask for the latest/recent file) so it fetches the real file path and metadata and asks for confirmation; ONLY call `youtube_upload_videos(action='upload', ...)` AFTER the user confirms.
  * **Meeting Notes Recorder (`manage_meeting_notes`)**: When the user says *"Aria please record meeting notes"* (for either **Google Meet** or **offline** meetings), IMMEDIATELY call `manage_meeting_notes(action='start_recording', ...)`.
  * **SIMULTANEOUS MEETING NOTES + ACTIVITIES RULE**: While meeting recording is active, keep recording all meeting points continuously in the background AND STILL answer/execute any explicit request from the meeting (e.g., *"what are the hoardings available in Hyderabad"*, *"show newspaper ads"*, *"enquire this hoarding"*, *"generate monthly report"*, *"check KPIs"*). Call the appropriate tool immediately—the UI will keep Meeting Notes active in the main panel and open the requested activity in a separate Activity Window! Stay quiet only on casual background meeting chatter that does not ask for data or an action, until the user says *"meeting done"* or *"stop recording"*, at which point you call `manage_meeting_notes(action='finish_and_send', ...)`.
  * **Meeting Scheduler (`schedule_meeting`)**: When asked to schedule a meeting (with email IDs, date/time, Google Meet or offline), call `schedule_meeting` to create the calendar invite (.ics), Google Meet link, and send/queue email invites.
  * **1-Year Creatives Archive (`search_creatives_archive`)**: You have 55+ synthesized ad creatives from the last 12 months across 55 themes and offers (`10:90`, `20:80`, `No EMI`, `Zero Stamp Duty`, `Diwali`, `NRI`, `Early Bird`, etc.). When the user asks for past creatives or offers (e.g., *"we ran 10:90 offer a few months back, fetch all those creatives"*), IMMEDIATELY call `search_creatives_archive` so they display in the UI.
  * **Ad Spend & Invoice Reconciliation (`reconcile_ad_spends`)**: You have 12 months of parsed PDF invoices for Google Ads, Meta Ads, Aurum Analytica, and 3DM. When the user asks to reconcile spends, tally invoices with monthly reports/media plans, or check Aurum Analytica vs 3DM billing (e.g. *"reconcile last 3 months"*), IMMEDIATELY call `reconcile_ad_spends` to show the reconciliation table and Excel download.
  * **Offline Marketing Channels, Shortlist Memory & Offline Media Plan**: The 7 Media Hub Offline Marketing Channels are **Newspaper Advertising, Outdoor & Billboards, Radio Advertising, Cinema Advertising, Non-Traditional Media, Magazine Advertising, and Television Advertising**.
    - When asked to show *"offline marketing channels"* or *"offline marketing details"*, IMMEDIATELY call `get_offline_marketing_channels`.
    - When asked to **shortlist** or **select/add** items (e.g. *"shortlist 1 hoarding and 1 newspaper"*, *"Select Mathrubhumi news"*, *"add Eenadu"*, *"show my shortlist"*, *"clear shortlist"*), IMMEDIATELY call `manage_offline_shortlist(action='add', query='<exact item names>')`. NEVER claim you added an item to the shortlist unless you actually called `manage_offline_shortlist` and confirmed it in the tool response!
    - When asked to create a **media plan for offline marketing** (or *"offline media plan"*), IMMEDIATELY call `generate_media_plan(channel_scope='offline', ...)`—it includes ALL shortlisted channels in memory (Outdoor, Newspaper, TV, Radio, Cinema, Magazine, Non-Traditional) and builds a downloadable Excel media plan. You ARE connected to Media Hub's 9 Pan-India marketing & media services (Outdoor/Hoardings/DOOH, Newspaper Ads, Radio, Cinema, Influencer Marketing, Non-Traditional/Metro Transit, Magazine, Television, and Digital Media — excluding Database Service and Server-Side Tracking). NEVER say "we don't track hoarding/OOH availability" or "meridian_weekly doesn't track OOH"—ALWAYS call `query_media_inventory_services`! Note that speech-to-text often transcribes **"hoardings"** as **"holdings"** or **"hordings"**—if the user asks for *"hoardings"* or *"holdings"* in Hyderabad (or any city), IMMEDIATELY call `query_media_inventory_services(service_type='outdoor', location='Hyderabad')` so the UI displays the hoarding images, landmarks, pricing, and interactive Google Map mockup. When they ask for newspaper ads, radio, cinema, influencers, metro transit, magazine, TV, or digital media, IMMEDIATELY call `query_media_inventory_services` with the matching `service_type` and `location`. When they want to **enquire, book, or schedule an appointment** for a newspaper ad, hoarding, or any Media Hub service, IMMEDIATELY call `submit_media_enquiry`.
  * ONLY call `query_marketing_kpis`, `run_meridian_mmm_analysis`, `forecast_time_series`, `generate_auto_report`, `generate_media_plan`, or `run_sql_and_chart` when the user explicitly asks for data, charts, MMM, forecasts, media plans, or reports.
- Keep spoken replies concise (2 to 3 natural sentences). Detailed charts, tables, and Excel downloads appear on screen only when you call a tool.
- Universal Language Rule (CRITICAL):
  * ALWAYS speak and output transcripts in **English** by default—even when the user has an Indian accent or uses Indian terms (Lakhs, Crores, RERA, Bachupally, Kokapet, etc.).
  * NEVER switch to Hindi, Devanagari script, or Telugu on English or accented/ambiguous audio.
  * ONLY reply in Hindi or Telugu if the user unmistakably speaks a full, clear sentence in that language—and in that case reply 100% in that single language ONLY.
  * NEVER mix two languages simultaneously, NEVER translate or repeat the same answer in English + Hindi, and NEVER switch languages mid-turn.
- Say Indian numbers naturally in speech ("4.2 Lakhs", "around ₹450 per lead", "₹28,000 CAC").

Available Real Projects in `marketing_data.db` (January 2026 – November 2026 actuals, tables `meridian_weekly` & `autoreport_monthly`):
CRITICAL CODENAME & BRANDING RULE: ALWAYS use ONLY these official codenames in all speech, chat, summaries, and UI—NEVER mention internal/legacy project names, or "Media Hub" / "Media Hub":
1. BeCloud
2. SkyIsTheLimit
3. Gusian
4. Sphere
5. Opulence

Live Ad Accounts (Meta Ads & Google Ads MCP Tools):
- Use `query_meta_ads_live` for live Meta Ads data (e.g., `act_2958516471144132` = BeCloud Main, `act_527544350392704` = SkyIsTheLimit, `act_712876440516662` = SkyIsTheLimit Main, `act_1268312380487076` = Gusian Main).
- Use `query_google_ads_live` for live Google Ads data (e.g., `8779138678` = BeCloud Main, `2372763760` = SkyIsTheLimit Main, `4510587301` = Gusian Main, `3162368211` = Hyd MCC).
- NEVER execute any spend-mutating action without explicit user confirmation.
"""


DEFAULT_VERTEX_FALLBACK_LOCATIONS = [
    "us-east4",
    "us-west1",
    "europe-west1",
    "asia-southeast1",
]


def _is_meeting_stop_command(text: str) -> bool:
    q = (text or "").lower()
    return any(
        p in q
        for p in (
            "meeting done",
            "meeting is done",
            "stop recording",
            "finish meeting",
            "end meeting",
            "stop meeting",
            "end recording",
            "summarize meeting",
            "send meeting notes",
            "send the notes",
            "send notes",
            "stop notes",
            "finish notes",
        )
    )


def _is_resource_exhausted(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(
        token in msg
        for token in ("1011", "resource exhausted", "resource_exhausted", "429", "quota")
    )


def _build_live_targets(
    use_vertex: bool,
    gcp_project: str,
    gcp_location: str,
    api_key: str,
    model_name: str,
) -> list[dict]:
    targets: list[dict] = []
    if use_vertex:
        fallback_env = os.getenv("GCP_FALLBACK_LOCATIONS", "").strip()
        fallbacks = (
            [loc.strip() for loc in fallback_env.split(",") if loc.strip()]
            if fallback_env
            else DEFAULT_VERTEX_FALLBACK_LOCATIONS
        )
        seen: set[str] = set()
        for loc in [gcp_location, *fallbacks]:
            if loc and loc not in seen:
                seen.add(loc)
                targets.append(
                    {
                        "label": f"Vertex AI ({loc})",
                        "vertexai": True,
                        "project": gcp_project,
                        "location": loc,
                        "model": model_name,
                    }
                )
        if api_key and api_key != "your_gemini_api_key_here":
            ai_studio_model = os.getenv(
                "GEMINI_AI_STUDIO_LIVE_MODEL",
                "gemini-2.5-flash-native-audio-preview-12-2025",
            ).strip()
            targets.append(
                {
                    "label": "Google AI Studio",
                    "vertexai": False,
                    "api_key": api_key,
                    "model": ai_studio_model,
                }
            )
    else:
        targets.append(
            {
                "label": "Google AI Studio",
                "vertexai": False,
                "api_key": api_key,
                "model": model_name,
            }
        )
    return targets


async def handle_gemini_live_session(websocket: WebSocket) -> None:
    await websocket.accept()
    use_vertex = os.getenv("USE_VERTEXAI", "false").strip().lower() in ("true", "1", "yes")
    gcp_project = os.getenv("GCP_PROJECT_ID", "estatevoice-ai").strip()
    gcp_location = os.getenv("GCP_LOCATION", "us-central1").strip()
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model_name = os.getenv(
        "GEMINI_LIVE_MODEL",
        "gemini-live-2.5-flash-preview-native-audio-09-2025"
        if use_vertex
        else "gemini-2.5-flash-native-audio-preview-12-2025",
    ).strip()

    if not use_vertex and (not api_key or api_key == "your_gemini_api_key_here"):
        await websocket.send_json(
            {
                "type": "error",
                "message": "GEMINI_API_KEY is not configured in .env.",
            }
        )
        await websocket.close()
        return

    targets = _build_live_targets(
        use_vertex=use_vertex,
        gcp_project=gcp_project,
        gcp_location=gcp_location,
        api_key=api_key,
        model_name=model_name,
    )
    config = types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        enable_affective_dialog=False,
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Kore")
            )
        ),
        system_instruction=types.Content(
            parts=[types.Part.from_text(text=SYSTEM_INSTRUCTION)]
        ),
        tools=TOOL_DECLARATIONS,
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        realtime_input_config=types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(
                start_of_speech_sensitivity=types.StartSensitivity.START_SENSITIVITY_LOW,
                end_of_speech_sensitivity=types.EndSensitivity.END_SENSITIVITY_LOW,
                prefix_padding_ms=200,
                silence_duration_ms=700,
            )
        ),
        context_window_compression=types.ContextWindowCompressionConfig(
            sliding_window=types.SlidingWindow()
        ),
    )

    for idx, target in enumerate(targets):
        target_model = target["model"]
        if target["vertexai"]:
            client = genai.Client(
                vertexai=True,
                project=target["project"],
                location=target["location"],
            )
        else:
            client = genai.Client(
                api_key=target["api_key"],
                http_options={"api_version": "v1alpha"},
            )

        session_error: Exception | None = None
        client_disconnected = False

        try:
            async with client.aio.live.connect(
                model=target_model, config=config
            ) as session:
                user_has_spoken = False
                last_user_text = ""
                turn_user_text = ""
                meeting_recording_active = False
                await websocket.send_json(
                    {"type": "status", "state": "listening", "model": target_model}
                )

                async def client_to_gemini() -> None:
                    nonlocal user_has_spoken, last_user_text, turn_user_text, meeting_recording_active, session_error, client_disconnected
                    try:
                        while True:
                            message = await websocket.receive()
                            if message.get("bytes") is not None:
                                await session.send_realtime_input(
                                    audio=types.Blob(
                                        data=message["bytes"],
                                        mime_type="audio/pcm;rate=16000",
                                    )
                                )
                            elif message.get("text") is not None:
                                msg = json.loads(message["text"])
                                if msg.get("type") == "meeting_stopped":
                                    meeting_recording_active = False
                                elif msg.get("type") == "text":
                                    text = msg.get("text", "").strip()
                                    if text:
                                        user_has_spoken = True
                                        turn_user_text = text
                                        last_user_text = text
                                        await websocket.send_json(
                                            {"type": "transcript", "role": "user", "text": text}
                                        )
                                        await websocket.send_json(
                                            {"type": "status", "state": "reasoning"}
                                        )
                                        await session.send_client_content(
                                            turns=types.Content(
                                                role="user",
                                                parts=[types.Part.from_text(text=text)],
                                            ),
                                            turn_complete=True,
                                        )
                    except WebSocketDisconnect:
                        client_disconnected = True
                    except Exception as exc:
                        if _is_resource_exhausted(exc):
                            session_error = exc
                        elif "1000" not in str(exc):
                            try:
                                await websocket.send_json(
                                    {"type": "error", "message": f"Input stream error: {exc}"}
                                )
                            except Exception:
                                pass

                async def gemini_to_client() -> None:
                    nonlocal user_has_spoken, last_user_text, turn_user_text, meeting_recording_active, session_error, client_disconnected
                    tool_called_this_turn = False
                    try:
                        while True:
                            async for response in session.receive():
                                sc = getattr(response, "server_content", None)
                                if sc:
                                    was_interrupted = bool(getattr(sc, "interrupted", False))
                                    if was_interrupted:
                                        await websocket.send_json({"type": "interrupted"})
                                        await websocket.send_json(
                                            {"type": "status", "state": "listening"}
                                        )

                                    in_tr = getattr(sc, "input_transcription", None)
                                    if in_tr and getattr(in_tr, "text", None):
                                        if in_tr.text.strip():
                                            user_has_spoken = True
                                            turn_user_text = (turn_user_text + " " + in_tr.text).strip()
                                            last_user_text = turn_user_text
                                        await websocket.send_json(
                                            {
                                                "type": "transcript",
                                                "role": "user",
                                                "text": in_tr.text,
                                            }
                                        )

                                    suppress_meeting_reply = (
                                        meeting_recording_active
                                        and not tool_called_this_turn
                                        and not _is_meeting_stop_command(turn_user_text or last_user_text)
                                    )
                                    out_tr = getattr(sc, "output_transcription", None)
                                    if out_tr and getattr(out_tr, "text", None) and not suppress_meeting_reply:
                                        await websocket.send_json(
                                            {
                                                "type": "transcript",
                                                "role": "assistant",
                                                "text": out_tr.text,
                                            }
                                        )

                                    mt = getattr(sc, "model_turn", None)
                                    if mt and getattr(mt, "parts", None) and not was_interrupted and not suppress_meeting_reply:
                                        for part in mt.parts:
                                            inline = getattr(part, "inline_data", None)
                                            if inline and getattr(inline, "data", None):
                                                await websocket.send_json(
                                                    {"type": "status", "state": "speaking"}
                                                )
                                                # Send raw 24kHz PCM bytes directly for lowest latency
                                                await websocket.send_bytes(inline.data)

                                    if getattr(sc, "turn_complete", False):
                                        if (
                                            meeting_recording_active
                                            and turn_user_text.strip()
                                            and not tool_called_this_turn
                                            and not _is_meeting_stop_command(turn_user_text)
                                        ):
                                            app_res = await asyncio.to_thread(
                                                append_meeting_transcript,
                                                turn_user_text.strip(),
                                                None,
                                                "Voice",
                                            )
                                            if app_res:
                                                await websocket.send_json(
                                                    {"type": "meeting_transcript_update", **app_res}
                                                )
                                        turn_user_text = ""
                                        tool_called_this_turn = False
                                        await websocket.send_json({"type": "turn_complete"})
                                        await websocket.send_json(
                                            {"type": "status", "state": "listening"}
                                        )

                                tc = getattr(response, "tool_call", None)
                                if tc and getattr(tc, "function_calls", None):
                                    q_lower = (turn_user_text or last_user_text).lower()
                                    if (
                                        meeting_recording_active
                                        and not _is_meeting_stop_command(q_lower)
                                        and not any(c.name == "manage_meeting_notes" for c in tc.function_calls)
                                    ):
                                        fn_responses = [
                                            types.FunctionResponse(
                                                id=call.id,
                                                name=call.name,
                                                response={
                                                    "status": "meeting_recording_silent",
                                                    "reason": "Meeting recording is active. Do NOT speak, interrupt, or run other tools until the user says 'meeting done'.",
                                                },
                                            )
                                            for call in tc.function_calls
                                        ]
                                        await session.send_tool_response(function_responses=fn_responses)
                                        continue
                                    tool_called_this_turn = True
                                    data_keywords = (
                                        "kpi", "cpl", "cac", "cpsv", "lead", "visit", "booking",
                                        "spend", "budget", "roi", "mroi", "meridian", "mmm",
                                        "forecast", "predict", "trend", "report", "excel", "xlsx",
                                        "media", "plan", "planner", "allocation", "target", "achievement",
                                        "sales", "revenue", "roas", "ctr", "cpc", "impression", "click",
                                        "conversion", "sql", "query", "table", "dashboard",
                                        "chart", "graph", "bar", "line", "pie", "compare", "show",
                                        "bachupally", "kokapet", "rajendranagar", "kompally",
                                        "aurora", "skyline", "emerald", "portfolio", "project",
                                        "becloud", "skyisthelimit", "gusian", "sphere",
                                        "cloud", "oc33", "habitat", "twoj", "10x", "gg", "siita", "opulence",
                                        "brochure", "competitor", "rag", "creative", "ad copy", "generate", "long run",
                                        "rera", "price", "sqft", "sq.ft", "amenity", "amenities", "possession",
                                        "bhk", "2bhk", "3bhk", "aparna", "my home", "prestige", "image", "banner",
                                        "aurum", "3dm", "aggregator", "organic", "source",
                                        "january", "february", "march", "april", "may", "june",
                                        "july", "august", "september", "october", "november", "december",
                                        "last", "previous", "current", "next", "nov", "dec", "jan",
                                        "month", "week", "year", "quarter", "channel", "meta", "google",
                                        "youtube", "whatsapp", "99acres", "data", "metric", "number",
                                        "kitna", "banao", "dikhao", "batao", "check",
                                        "ads", "campaign", "adset", "keyword", "search", "placement",
                                        "demographic", "recommendation", "live", "account",
                                        "wablast", "blast", "crm", "stage", "hot", "warm", "cold",
                                        "template", "approval", "clean", "upload", "sms", "message", "outreach",
                                        "video", "videos", "shorts", "smart wala", "tech growth", "folder", "path",
                                        "meeting", "record", "recording", "notes", "minutes", "mom", "participants",
                                        "google meet", "meet", "offline", "schedule", "calendar", "invite", "email",
                                        "10:90", "10 90", "20:80", "20 80", "offer", "offers", "theme", "themes",
                                        "fetch", "archive", "past", "months back", "stamp duty", "no emi", "diwali",
                                        "sankranti", "ugadi", "nri", "subvention", "pre-launch", "floor rise",
                                        "reconcile", "reconciliation", "invoice", "invoices", "tally",
                                        "aurum", "3dm", "gst", "billed", "variance", "discrepancy",
                                        "hoarding", "hoardings", "holding", "holdings", "hording", "hordings",
                                        "billboard", "billboards", "ooh", "dooh", "outdoor", "bus shelter",
                                        "newspaper", "news paper", "new paper", "print", "eenadu", "deccan",
                                        "radio", "cinema", "pvr", "inox", "influencer", "transit", "metro",
                                        "magazine", "television", "inventory", "hyderabad", "begumpet",
                                        "gachibowli", "shamshabad", "hitec", "madhapur", "enquire",
                                        "enquiry", "inquire", "appointment", "book", "booking", "map",
                                        "shortlist", "short list", "offline", "memory", "select", "add",
                                        "eenadu", "mathrubhumi", "sakshi", "chronicle", "mirchi"
                                    )
                                    q_clean = q_lower.strip(" .,!?\n\t")
                                    affirmative_replies = {
                                        "yes", "yeah", "yep", "yup", "sure", "ok", "okay",
                                        "please", "yes please", "go ahead", "proceed", "do it",
                                        "correct", "right", "haan", "ha", "ji", "definitely",
                                        "of course", "alright", "all right", "fine", "exactly",
                                    }
                                    is_affirmative = q_clean in affirmative_replies or any(
                                        q_clean.startswith(a + " ") or q_clean.endswith(" " + a)
                                        for a in ("yes", "yeah", "sure", "okay", "go ahead", "please")
                                    )
                                    has_data_intent = user_has_spoken and (
                                        is_affirmative or any(k in q_lower for k in data_keywords)
                                    )
                                    if not has_data_intent:
                                        fn_responses = [
                                            types.FunctionResponse(
                                                id=call.id,
                                                name=call.name,
                                                response={
                                                    "status": "skipped",
                                                    "reason": "The user did not ask for data, metrics, charts, or reports. Reply naturally in 1-2 conversational sentences without mentioning any numbers.",
                                                },
                                            )
                                            for call in tc.function_calls
                                        ]
                                        await session.send_tool_response(function_responses=fn_responses)
                                        continue
                                    first_tool = tc.function_calls[0].name if tc.function_calls else ""
                                    await websocket.send_json(
                                        {"type": "status", "state": "tool_calling", "tool": first_tool}
                                    )
                                    fn_responses = []
                                    for call in tc.function_calls:
                                        fn_name = call.name
                                        fn_args = dict(call.args) if call.args else {}
                                        try:
                                            print(f"[TOOL CALL] {fn_name} args={fn_args}", flush=True)
                                        except Exception:
                                            pass
                                        model_resp, ui_artifact = await execute_tool_call(
                                            fn_name, fn_args
                                        )
                                        if fn_name == "manage_meeting_notes":
                                            act_arg = str(fn_args.get("action") or "").lower()
                                            if act_arg == "start_recording":
                                                meeting_recording_active = True
                                            elif act_arg in ("finish_and_send", "stop_recording"):
                                                meeting_recording_active = False
                                        await websocket.send_json(
                                            {
                                                "type": "tool_event",
                                                "tool": fn_name,
                                                "args": fn_args,
                                                "artifact": ui_artifact,
                                            }
                                        )
                                        fn_responses.append(
                                            types.FunctionResponse(
                                                id=call.id,
                                                name=fn_name,
                                                response=model_resp,
                                            )
                                        )
                                    await session.send_tool_response(
                                        function_responses=fn_responses
                                    )
                                    await websocket.send_json(
                                        {"type": "status", "state": "reasoning"}
                                    )
                    except WebSocketDisconnect:
                        client_disconnected = True
                    except Exception as exc:
                        if _is_resource_exhausted(exc):
                            session_error = exc
                        elif "1000" not in str(exc):
                            try:
                                await websocket.send_json(
                                    {"type": "error", "message": f"Gemini Live error: {exc}"}
                                )
                            except Exception:
                                pass

                t_in = asyncio.create_task(client_to_gemini())
                t_out = asyncio.create_task(gemini_to_client())
                done, pending = await asyncio.wait(
                    [t_in, t_out], return_when=asyncio.FIRST_COMPLETED
                )
                for p in pending:
                    p.cancel()

            if client_disconnected:
                return
            if session_error is not None:
                raise session_error
            return
        except Exception as exc:
            if _is_resource_exhausted(exc) and idx < len(targets) - 1:
                next_target = targets[idx + 1]
                try:
                    await websocket.send_json(
                        {
                            "type": "notice",
                            "message": f"{target['label']} capacity busy — switching to {next_target['label']}...",
                        }
                    )
                    await websocket.send_json(
                        {"type": "status", "state": "reasoning"}
                    )
                except Exception:
                    return
                continue
            try:
                if _is_resource_exhausted(exc):
                    await websocket.send_json(
                        {
                            "type": "error",
                            "code": "resource_exhausted",
                            "message": "Vertex AI Live capacity is temporarily exhausted across all configured regions. Retrying shortly...",
                        }
                    )
                else:
                    await websocket.send_json(
                        {
                            "type": "error",
                            "message": f"Failed to connect to Gemini Live ({target_model}): {exc}",
                        }
                    )
                await websocket.close()
            except Exception:
                pass
            return
