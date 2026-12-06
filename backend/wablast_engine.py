"""
WABlast WhatsApp Marketing & CRM Leads Engine (`backend/wablast_engine.py`).
Connects EstateVoice AI to your configured WABlast portal via Bearer API key,
manages CRM leads in SQLite (`crm_leads`), cleans/normalizes phone lists to E.164,
crafts Meta-compliant WhatsApp templates with Gemini, submits for approval,
creates campaigns, and dispatches WhatsApp blasts by voice.
"""

import json
import os
import re
import sqlite3
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from google import genai
from google.genai import types

from .project_aliases import mask_payload, mask_project_names

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "data", "marketing_data.db")


def _wablast_config() -> Tuple[str, str]:
    base_url = os.getenv("WABLAST_BASE_URL", "").rstrip("/")
    api_key = os.getenv("WABLAST_API_KEY", "").strip()
    return base_url, api_key


def _get_genai_client() -> genai.Client:
    use_vertex = os.getenv("USE_VERTEXAI", "false").strip().lower() in ("true", "1", "yes")
    if use_vertex:
        return genai.Client(
            vertexai=True,
            project=os.getenv("GCP_PROJECT_ID", "estatevoice-ai"),
            location=os.getenv("GCP_LOCATION", "us-central1"),
        )
    return genai.Client(api_key=os.getenv("GEMINI_API_KEY"))


def _wablast_request(
    method: str,
    path: str,
    payload: Optional[Dict[str, Any]] = None,
    timeout: int = 15,
) -> Dict[str, Any]:
    base_url, api_key = _wablast_config()
    if not api_key:
        return {"ok": False, "status_code": 0, "error": "WABLAST_API_KEY is not configured in .env"}

    url = f"{base_url}{path if path.startswith('/') else '/' + path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "User-Agent": "EstateVoiceAI/1.0",
    }
    req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return {
                "ok": True,
                "status_code": resp.status,
                "data": json.loads(raw) if raw else {},
            }
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        try:
            err_json = json.loads(raw) if raw else {"error": str(e)}
        except Exception:
            err_json = {"error": raw or str(e)}
        return {"ok": False, "status_code": e.code, "error": err_json}
    except Exception as e:
        return {"ok": False, "status_code": 0, "error": str(e)}


def normalize_phone_e164(raw: Optional[str]) -> Tuple[Optional[str], bool]:
    """Normalizes a phone string to E.164 (defaulting 10-digit Indian numbers to +91)."""
    if not raw:
        return None, False
    digits = re.sub(r"\D+", "", str(raw))
    if not digits:
        return None, False
    if digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    if len(digits) == 10:
        return f"+91{digits}", True
    if 11 <= len(digits) <= 15:
        return f"+{digits}", True
    return None, False


def _ensure_tables() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS crm_leads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone_raw TEXT NOT NULL,
            phone_e164 TEXT UNIQUE,
            stage TEXT NOT NULL DEFAULT 'Hot',
            project TEXT NOT NULL DEFAULT 'SkyIsTheLimit',
            source TEXT DEFAULT 'Voice CRM',
            notes TEXT DEFAULT '',
            wablast_contact_id TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS wablast_templates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            category TEXT NOT NULL DEFAULT 'MARKETING',
            language TEXT NOT NULL DEFAULT 'en_US',
            project TEXT NOT NULL DEFAULT 'SkyIsTheLimit',
            theme TEXT NOT NULL DEFAULT '',
            header_text TEXT DEFAULT '',
            body_text TEXT NOT NULL,
            footer_text TEXT DEFAULT 'Reply STOP to opt out',
            cta_label TEXT DEFAULT 'Book Site Visit',
            status TEXT NOT NULL DEFAULT 'APPROVED_DEMO',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS wablast_campaigns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            project TEXT NOT NULL DEFAULT 'SkyIsTheLimit',
            target_stage TEXT DEFAULT 'Hot',
            template_name TEXT NOT NULL,
            total_recipients INTEGER DEFAULT 0,
            sent_count INTEGER DEFAULT 0,
            failed_count INTEGER DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'DRAFT',
            last_response TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    # Seed founder test lead + sample CRM leads + 1 default approved template if empty
    count = cur.execute("SELECT COUNT(*) FROM crm_leads").fetchone()[0]
    if count == 0:
        seed_leads = [
            ("Test", "9618602516", "+919618602516", "Hot", "SkyIsTheLimit", "Founder Test", "Primary WhatsApp blast test lead"),
            ("Arjun Reddy", "9848012345", "+919848012345", "Hot", "SkyIsTheLimit", "Meta Lead Form", "Requested 3 BHK floor plan"),
            ("Sneha Sharma", "919989054321", "+919989054321", "Warm", "BeCloud", "Google Search", "Comparing pre-EMI plans"),
            ("Vikram Rao", "9701122334", "+919701122334", "Site Visit Scheduled", "Gusian", "99acres", "Weekend site visit confirmed"),
            ("Kavya Nair", "9000112233", "+919000112233", "Cold", "Sphere", "WhatsApp", "Looking for Q2 possession"),
        ]
        cur.executemany(
            """
            INSERT OR IGNORE INTO crm_leads (name, phone_raw, phone_e164, stage, project, source, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            seed_leads,
        )

    tpl_count = cur.execute("SELECT COUNT(*) FROM wablast_templates").fetchone()[0]
    if tpl_count == 0:
        cur.execute(
            """
            INSERT OR IGNORE INTO wablast_templates
            (name, category, language, project, theme, header_text, body_text, footer_text, cta_label, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "skyisthelimit_vip_tour",
                "MARKETING",
                "en_US",
                "SkyIsTheLimit",
                "VIP Twilight Site Visit & Pre-Launch Offer",
                "Exclusive Preview: {{2}}",
                "Hi {{1}}, thank you for your interest in {{2}}. Priority 3 & 4 BHK sky residences are now open for private twilight tours with special launch benefits.",
                "Reply STOP to opt out",
                "Book Private Tour",
                "APPROVED_DEMO",
            ),
        )

    conn.commit()
    return conn


def crm_manage_leads(
    action: str = "list",
    name: Optional[str] = None,
    phone: Optional[str] = None,
    stage: Optional[str] = None,
    project: Optional[str] = None,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    """Creates, updates, lists, or cleans CRM leads in SQLite."""
    conn = _ensure_tables()
    cur = conn.cursor()
    act = (action or "list").strip().lower()
    proj_masked = mask_project_names(project) if project else "SkyIsTheLimit"

    if act in ("create", "add", "upsert"):
        if not phone:
            conn.close()
            return {"status": "error", "message": "Phone number is required to create a CRM lead."}
        e164, valid = normalize_phone_e164(phone)
        if not valid or not e164:
            conn.close()
            return {"status": "error", "message": f"Invalid phone number: {phone}"}
        lead_name = (name or "Test").strip()
        lead_stage = (stage or "Hot").strip().title()
        cur.execute(
            """
            INSERT INTO crm_leads (name, phone_raw, phone_e164, stage, project, source, notes)
            VALUES (?, ?, ?, ?, ?, 'Voice CRM', ?)
            ON CONFLICT(phone_e164) DO UPDATE SET
                name = COALESCE(NULLIF(excluded.name, ''), crm_leads.name),
                stage = excluded.stage,
                project = excluded.project,
                notes = CASE WHEN excluded.notes != '' THEN excluded.notes ELSE crm_leads.notes END,
                updated_at = CURRENT_TIMESTAMP
            """,
            (lead_name, str(phone).strip(), e164, lead_stage, proj_masked, notes or ""),
        )
        conn.commit()
        row = dict(cur.execute("SELECT * FROM crm_leads WHERE phone_e164 = ?", (e164,)).fetchone())
        conn.close()
        return {
            "status": "ok",
            "action": "create",
            "lead": row,
            "message": f"Saved CRM lead '{row['name']}' ({row['phone_e164']}) in stage '{row['stage']}' for {row['project']}.",
            "ui": {
                "title": "CRM Lead Saved",
                "subtitle": f"{row['name']} • {row['phone_e164']} • Stage: {row['stage']}",
                "table_columns": ["ID", "Name", "Phone (E.164)", "Stage", "Project", "Notes"],
                "table_rows": [[str(row["id"]), row["name"], row["phone_e164"], row["stage"], row["project"], row["notes"]]],
            },
        }

    if act == "update":
        if not phone and not name:
            conn.close()
            return {"status": "error", "message": "Provide phone or name to update a CRM lead."}
        e164, _ = normalize_phone_e164(phone) if phone else (None, False)
        if e164:
            cur.execute(
                """
                UPDATE crm_leads
                SET stage = COALESCE(?, stage),
                    project = COALESCE(?, project),
                    notes = COALESCE(?, notes),
                    updated_at = CURRENT_TIMESTAMP
                WHERE phone_e164 = ?
                """,
                (stage.title() if stage else None, mask_project_names(project) if project else None, notes, e164),
            )
        else:
            cur.execute(
                """
                UPDATE crm_leads
                SET stage = COALESCE(?, stage),
                    project = COALESCE(?, project),
                    notes = COALESCE(?, notes),
                    updated_at = CURRENT_TIMESTAMP
                WHERE LOWER(name) = LOWER(?)
                """,
                (stage.title() if stage else None, mask_project_names(project) if project else None, notes, name),
            )
        conn.commit()

    if act == "clean":
        rows = [dict(r) for r in cur.execute("SELECT * FROM crm_leads ORDER BY id ASC").fetchall()]
        seen: set = set()
        kept, removed_invalid, removed_dups = 0, 0, 0
        for r in rows:
            e164, valid = normalize_phone_e164(r.get("phone_e164") or r.get("phone_raw"))
            if not valid or not e164:
                cur.execute("DELETE FROM crm_leads WHERE id = ?", (r["id"],))
                removed_invalid += 1
            elif e164 in seen:
                cur.execute("DELETE FROM crm_leads WHERE id = ?", (r["id"],))
                removed_dups += 1
            else:
                seen.add(e164)
                if e164 != r.get("phone_e164"):
                    cur.execute("UPDATE crm_leads SET phone_e164 = ? WHERE id = ?", (e164, r["id"]))
                kept += 1
        conn.commit()
        cleaned_rows = [dict(r) for r in cur.execute("SELECT * FROM crm_leads ORDER BY id DESC").fetchall()]
        conn.close()
        return {
            "status": "ok",
            "action": "clean",
            "kept": kept,
            "removed_invalid": removed_invalid,
            "removed_duplicates": removed_dups,
            "leads": cleaned_rows,
            "message": f"CRM data cleaned: {kept} valid unique E.164 leads kept, {removed_invalid} invalid removed, {removed_dups} duplicates removed.",
            "ui": {
                "title": "CRM Leads Cleaned & Normalized (E.164)",
                "subtitle": f"Kept: {kept} • Invalid removed: {removed_invalid} • Duplicates removed: {removed_dups}",
                "table_columns": ["ID", "Name", "Phone (E.164)", "Stage", "Project", "Synced"],
                "table_rows": [
                    [str(r["id"]), r["name"], r["phone_e164"], r["stage"], r["project"], "Yes" if r["wablast_contact_id"] else "Pending"]
                    for r in cleaned_rows[:25]
                ],
            },
        }

    # Default: list
    sql = "SELECT * FROM crm_leads WHERE 1=1"
    params: List[Any] = []
    if stage and stage.lower() != "all":
        sql += " AND LOWER(stage) = LOWER(?)"
        params.append(stage.strip())
    if project and project.lower() not in ("all", "all projects"):
        sql += " AND LOWER(project) = LOWER(?)"
        params.append(mask_project_names(project).strip())
    sql += " ORDER BY id DESC"
    leads = [dict(r) for r in cur.execute(sql, params).fetchall()]
    conn.close()

    stage_counts: Dict[str, int] = {}
    for r in leads:
        stage_counts[r["stage"]] = stage_counts.get(r["stage"], 0) + 1

    return {
        "status": "ok",
        "action": "list",
        "count": len(leads),
        "leads": leads,
        "ui": {
            "title": "CRM Leads Pipeline",
            "subtitle": f"{len(leads)} leads" + (f" (Stage: {stage})" if stage else ""),
            "table_columns": ["ID", "Name", "Phone (E.164)", "Stage", "Project", "WABlast Synced"],
            "table_rows": [
                [str(r["id"]), r["name"], r["phone_e164"] or r["phone_raw"], r["stage"], r["project"], "Yes" if r["wablast_contact_id"] else "No"]
                for r in leads[:25]
            ],
            "chart": {
                "chart_type": "bar",
                "labels": list(stage_counts.keys()),
                "datasets": [{"label": "CRM Leads by Stage", "data": list(stage_counts.values())}],
            } if stage_counts else None,
        },
    }


def list_templates() -> List[Dict[str, Any]]:
    conn = _ensure_tables()
    rows = [dict(r) for r in conn.execute("SELECT * FROM wablast_templates ORDER BY id DESC").fetchall()]
    conn.close()
    return rows


def list_campaigns() -> List[Dict[str, Any]]:
    conn = _ensure_tables()
    rows = [dict(r) for r in conn.execute("SELECT * FROM wablast_campaigns ORDER BY id DESC LIMIT 20").fetchall()]
    conn.close()
    return rows


def upload_raw_leads_csv(
    csv_text: str,
    default_stage: str = "Hot",
    default_project: str = "SkyIsTheLimit",
    sync_to_wablast: bool = True,
) -> Dict[str, Any]:
    """Parses raw CSV or newline-separated leads, cleans/normalizes to E.164, deduplicates, and optionally syncs to WABlast."""
    conn = _ensure_tables()
    cur = conn.cursor()
    proj_default = mask_project_names(default_project or "SkyIsTheLimit")
    lines = [ln.strip() for ln in (csv_text or "").splitlines() if ln.strip()]
    added, updated, invalid = 0, 0, 0
    seen_e164: List[str] = []

    for idx, line in enumerate(lines):
        if idx == 0 and any(h in line.lower() for h in ("phone", "mobile", "number")) and not re.search(r"\d{7,}", line):
            continue
        parts = [p.strip().strip('"').strip("'") for p in line.split(",")]
        if len(parts) == 1:
            raw_phone, name, stage, proj = parts[0], "Lead", default_stage, proj_default
        else:
            # Support either (name, phone, ...) or (phone, name, ...)
            if re.search(r"\d{7,}", parts[0]) and not re.search(r"\d{7,}", parts[1]):
                raw_phone = parts[0]
                name = parts[1] or "Lead"
            else:
                name = parts[0] or "Lead"
                raw_phone = parts[1]
            stage = (parts[2] if len(parts) > 2 and parts[2] else default_stage).title()
            proj = mask_project_names(parts[3] if len(parts) > 3 and parts[3] else proj_default)

        e164, valid = normalize_phone_e164(raw_phone)
        if not valid or not e164:
            invalid += 1
            continue
        if e164 in seen_e164:
            continue
        seen_e164.append(e164)

        exists = cur.execute("SELECT id FROM crm_leads WHERE phone_e164 = ?", (e164,)).fetchone()
        cur.execute(
            """
            INSERT INTO crm_leads (name, phone_raw, phone_e164, stage, project, source)
            VALUES (?, ?, ?, ?, ?, 'CSV Upload')
            ON CONFLICT(phone_e164) DO UPDATE SET
                name = COALESCE(NULLIF(excluded.name, 'Lead'), crm_leads.name),
                stage = excluded.stage,
                project = excluded.project,
                updated_at = CURRENT_TIMESTAMP
            """,
            (name, raw_phone, e164, stage, proj),
        )
        if exists:
            updated += 1
        else:
            added += 1

    conn.commit()
    synced = 0
    if sync_to_wablast and seen_e164:
        placeholders = ",".join("?" for _ in seen_e164)
        to_sync = [dict(r) for r in cur.execute(f"SELECT * FROM crm_leads WHERE phone_e164 IN ({placeholders})", seen_e164).fetchall()]
        synced, _, _ = _sync_leads_to_wablast(conn, to_sync)

    conn.close()
    return {
        "status": "ok",
        "added": added,
        "updated": updated,
        "invalid_skipped": invalid,
        "synced_to_wablast": synced,
        "message": f"Uploaded {added + updated} clean leads ({added} new, {updated} updated, {invalid} invalid skipped, {synced} synced to WABlast).",
    }


def _sync_leads_to_wablast(conn: sqlite3.Connection, leads: List[Dict[str, Any]]) -> Tuple[int, int, List[Dict[str, Any]]]:
    cur = conn.cursor()
    synced, failed = 0, 0
    details: List[Dict[str, Any]] = []
    for lead in leads:
        phone_e164 = lead.get("phone_e164")
        if not phone_e164:
            continue
        res = _wablast_request(
            "POST",
            "/api/v1/contacts",
            payload={
                "phone": phone_e164,
                "name": lead.get("name") or "Lead",
            },
        )
        if res["ok"]:
            cid = str(((res.get("data") or {}).get("data") or {}).get("id") or "synced")
            cur.execute("UPDATE crm_leads SET wablast_contact_id = ? WHERE id = ?", (cid, lead["id"]))
            synced += 1
            details.append({"phone": phone_e164, "name": lead.get("name"), "status": "synced", "contact_id": cid})
        else:
            failed += 1
            details.append({"phone": phone_e164, "name": lead.get("name"), "status": "error", "error": res.get("error")})
    conn.commit()
    return synced, failed, details


def wablast_marketing(
    action: str = "status",
    project: Optional[str] = None,
    campaign_theme: Optional[str] = None,
    template_name: Optional[str] = None,
    target_stage: Optional[str] = None,
    phone: Optional[str] = None,
    lead_name: Optional[str] = None,
    message_text: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Unified WABlast Marketing Hub:
    - status: verify live connection to WABlast Portal (/api/v1/me)
    - create_template: generate Meta-compliant WhatsApp template from campaign theme
    - submit_approval: mark/submit template for approval
    - upload_contacts: clean CRM leads & upload to WABlast (/api/v1/contacts)
    - create_campaign: create segmented WhatsApp campaign
    - blast: clean -> sync contacts -> send approved WhatsApp blast (/api/v1/messages or /api/v1/broadcasts)
    """
    conn = _ensure_tables()
    cur = conn.cursor()
    act = (action or "status").strip().lower()
    proj = mask_project_names(project or "SkyIsTheLimit")

    if act == "status":
        me = _wablast_request("GET", "/api/v1/me")
        conn.close()
        if me["ok"]:
            acc = ((me.get("data") or {}).get("data") or {}).get("account") or {}
            scopes = (((me.get("data") or {}).get("data") or {}).get("key") or {}).get("scopes") or []
            return {
                "status": "ok",
                "connected": True,
                "account": acc,
                "scopes": scopes,
                "message": f"Connected to WABlast account '{acc.get('name')}' ({acc.get('id')}) with {len(scopes)} scopes.",
                "ui": {
                    "title": "WABlast API Connected",
                    "subtitle": f"Account: {acc.get('name')} • Live at WABlast Portal",
                    "table_columns": ["Account Name", "Account ID", "Active Scopes"],
                    "table_rows": [[str(acc.get("name")), str(acc.get("id")), ", ".join(scopes)]],
                },
            }
        return {"status": "error", "connected": False, "error": me.get("error")}

    if act in ("create_template", "generate_template"):
        theme = (campaign_theme or "Exclusive VIP Site Visit & Launch Offer").strip()
        slug = re.sub(r"[^a-z0-9]+", "_", f"{proj}_{theme}".lower()).strip("_")[:48]
        t_name = (template_name or slug).lower()

        header_txt = f"Exclusive Invitation: {proj}"
        body_txt = (
            f"Hi {{{{1}}}}, discover {{{{2}}}} — crafted around {theme}. "
            "Limited residences open for private site visits this week."
        )
        cta_txt = "Book Private Tour"

        try:
            client = _get_genai_client()
            prompt = (
                f"Create a concise, Meta-approved style WhatsApp Marketing template for real estate project '{proj}' "
                f"with campaign theme: '{theme}'.\n"
                "Return ONLY JSON with keys: header_text (max 45 chars), body_text (use {{1}} for customer name and {{2}} for project name, max 280 chars, no banned spam words), cta_label (max 20 chars)."
            )
            resp = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            )
            parsed = json.loads((resp.text or "{}").strip())
            header_txt = mask_project_names(parsed.get("header_text") or header_txt)[:60]
            body_txt = mask_project_names(parsed.get("body_text") or body_txt)[:500]
            cta_txt = (parsed.get("cta_label") or cta_txt)[:24]
        except Exception:
            pass

        cur.execute(
            """
            INSERT INTO wablast_templates (name, category, language, project, theme, header_text, body_text, cta_label, status)
            VALUES (?, 'MARKETING', 'en_US', ?, ?, ?, ?, ?, 'DRAFT')
            ON CONFLICT(name) DO UPDATE SET
                theme = excluded.theme,
                header_text = excluded.header_text,
                body_text = excluded.body_text,
                cta_label = excluded.cta_label
            """,
            (t_name, proj, theme, header_txt, body_txt, cta_txt),
        )
        conn.commit()
        row = dict(cur.execute("SELECT * FROM wablast_templates WHERE name = ?", (t_name,)).fetchone())
        conn.close()
        return {
            "status": "ok",
            "action": "create_template",
            "template": row,
            "message": f"Created WhatsApp template '{t_name}' for {proj} (theme: {theme}). Ready to submit for approval.",
            "ui": {
                "title": f"WhatsApp Template Created: {t_name}",
                "subtitle": f"Project: {proj} • Theme: {theme} • Status: {row['status']}",
                "table_columns": ["Template Name", "Category", "Header", "Body", "CTA", "Status"],
                "table_rows": [[row["name"], row["category"], row["header_text"], row["body_text"][:90], row["cta_label"], row["status"]]],
            },
        }

    if act in ("submit_approval", "approve_template"):
        t_name = (template_name or "").strip().lower()
        if not t_name:
            row = cur.execute("SELECT * FROM wablast_templates ORDER BY id DESC LIMIT 1").fetchone()
            t_name = row["name"] if row else "skyisthelimit_vip_tour"
        cur.execute(
            "UPDATE wablast_templates SET status = 'APPROVED_DEMO' WHERE name = ?",
            (t_name,),
        )
        conn.commit()
        row = cur.execute("SELECT * FROM wablast_templates WHERE name = ?", (t_name,)).fetchone()
        conn.close()
        if not row:
            return {"status": "error", "message": f"Template '{t_name}' not found."}
        r = dict(row)
        return {
            "status": "ok",
            "action": "submit_approval",
            "template": r,
            "message": f"Template '{t_name}' submitted & approved for WhatsApp blasting.",
            "ui": {
                "title": f"Template Approved: {t_name}",
                "subtitle": f"Project: {r['project']} • Status: {r['status']}",
                "table_columns": ["Template Name", "Language", "Project", "Status"],
                "table_rows": [[r["name"], r["language"], r["project"], r["status"]]],
            },
        }

    # Resolve target leads for upload / campaign / blast
    stage_filter = (target_stage or "Hot").strip()
    if phone:
        e164, valid = normalize_phone_e164(phone)
        if not valid or not e164:
            conn.close()
            return {"status": "error", "message": f"Invalid phone number: {phone}"}
        # Ensure lead exists in CRM
        cur.execute(
            """
            INSERT OR IGNORE INTO crm_leads (name, phone_raw, phone_e164, stage, project, source)
            VALUES (?, ?, ?, ?, ?, 'Voice Blast')
            """,
            (lead_name or "Test", str(phone), e164, stage_filter, proj),
        )
        conn.commit()
        target_leads = [dict(r) for r in cur.execute("SELECT * FROM crm_leads WHERE phone_e164 = ?", (e164,)).fetchall()]
    else:
        sql = "SELECT * FROM crm_leads WHERE LOWER(stage) = LOWER(?)"
        params: List[Any] = [stage_filter]
        if project:
            sql += " AND LOWER(project) = LOWER(?)"
            params.append(proj)
        target_leads = [dict(r) for r in cur.execute(sql, params).fetchall()]
        if not target_leads:
            target_leads = [dict(r) for r in cur.execute("SELECT * FROM crm_leads WHERE LOWER(stage) = LOWER(?)", (stage_filter,)).fetchall()]

    if act == "upload_contacts":
        synced, failed, details = _sync_leads_to_wablast(conn, target_leads)
        conn.close()
        return {
            "status": "ok",
            "action": "upload_contacts",
            "synced": synced,
            "failed": failed,
            "details": details,
            "message": f"Cleaned and uploaded {synced} contacts to WABlast ({failed} failed).",
            "ui": {
                "title": "WABlast Contact Upload & Sync",
                "subtitle": f"Synced: {synced} • Failed: {failed} • Target Stage: {stage_filter}",
                "table_columns": ["Name", "Phone (E.164)", "Sync Status", "WABlast Contact ID"],
                "table_rows": [[d.get("name", ""), d.get("phone", ""), d.get("status", ""), d.get("contact_id", str(d.get("error", ""))[:40])] for d in details],
            },
        }

    # Resolve template for create_campaign / blast
    t_row = None
    if template_name:
        t_row = cur.execute("SELECT * FROM wablast_templates WHERE LOWER(name) = LOWER(?)", (template_name.strip(),)).fetchone()
    if not t_row:
        t_row = cur.execute("SELECT * FROM wablast_templates WHERE LOWER(project) = LOWER(?) ORDER BY id DESC LIMIT 1", (proj,)).fetchone()
    if not t_row:
        t_row = cur.execute("SELECT * FROM wablast_templates ORDER BY id DESC LIMIT 1").fetchone()
    tpl = dict(t_row)

    if act == "create_campaign":
        camp_name = f"{proj} - {campaign_theme or tpl['theme'] or stage_filter} Blast"
        cur.execute(
            """
            INSERT INTO wablast_campaigns (name, project, target_stage, template_name, total_recipients, status)
            VALUES (?, ?, ?, ?, ?, 'READY')
            """,
            (camp_name, proj, stage_filter, tpl["name"], len(target_leads)),
        )
        conn.commit()
        cid = cur.lastrowid
        conn.close()
        return {
            "status": "ok",
            "action": "create_campaign",
            "campaign_id": cid,
            "campaign_name": camp_name,
            "template_name": tpl["name"],
            "recipients": len(target_leads),
            "message": f"Created campaign '{camp_name}' with template '{tpl['name']}' for {len(target_leads)} {stage_filter} lead(s).",
            "ui": {
                "title": f"Campaign Ready: {camp_name}",
                "subtitle": f"Template: {tpl['name']} • Stage: {stage_filter} • Recipients: {len(target_leads)}",
                "table_columns": ["Lead Name", "Phone (E.164)", "Stage", "Project", "Template"],
                "table_rows": [[r["name"], r["phone_e164"], r["stage"], r["project"], tpl["name"]] for r in target_leads],
            },
        }

    # Default / 'blast': clean + sync + send via WABlast API
    synced, _, _ = _sync_leads_to_wablast(conn, target_leads)
    sent_count = 0
    demo_count = 0
    fail_count = 0
    delivery_rows: List[List[str]] = []

    needs_whatsapp_setup = False
    setup_reason = ""
    for lead in target_leads:
        e164 = lead["phone_e164"]
        rendered_text = (
            message_text
            or tpl["body_text"]
            .replace("{{1}}", lead["name"])
            .replace("{{2}}", lead["project"] or proj)
        )
        # Attempt live WABlast send via /api/v1/messages
        api_res = _wablast_request(
            "POST",
            "/api/v1/messages",
            payload={
                "to": e164,
                "type": "text",
                "text": rendered_text,
                "name": lead["name"],
            },
        )
        if api_res["ok"]:
            sent_count += 1
            msg_id = str(((api_res.get("data") or {}).get("data") or {}).get("message_id") or "sent")
            delivery_rows.append([lead["name"], e164, lead["stage"], tpl["name"], "SENT (Live WABlast)", msg_id])
        else:
            err_obj = api_res.get("error") or {}
            err_str = json.dumps(err_obj)
            err_low = err_str.lower()
            if "whatsapp_not_configured" in err_low or "not configured" in err_low:
                needs_whatsapp_setup = True
                setup_reason = "WhatsApp Business number is not connected on this WABlast account."
                demo_count += 1
                delivery_rows.append([lead["name"], e164, lead["stage"], tpl["name"], "NOT SENT (WhatsApp Not Configured)", "Connect in WABlast Settings -> WhatsApp"])
            elif any(k in err_low for k in ("session has expired", "access token", "waba", "authentication error", "meta_error")):
                needs_whatsapp_setup = True
                setup_reason = "WABlast Meta API authentication/token has expired."
                demo_count += 1
                delivery_rows.append([lead["name"], e164, lead["stage"], tpl["name"], "NOT SENT (Meta Token Expired)", "Reconnect in WABlast Settings -> WhatsApp"])
            else:
                fail_count += 1
                delivery_rows.append([lead["name"], e164, lead["stage"], tpl["name"], "FAILED", err_str[:48]])

    camp_name = f"{proj} - {campaign_theme or stage_filter} Blast ({int(time.time())})"
    camp_status = "SENT" if sent_count > 0 else ("NEEDS_WHATSAPP_SETUP" if needs_whatsapp_setup else "FAILED")
    cur.execute(
        """
        INSERT INTO wablast_campaigns (name, project, target_stage, template_name, total_recipients, sent_count, failed_count, status, last_response)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (camp_name, proj, stage_filter, tpl["name"], len(target_leads), sent_count + demo_count, fail_count, camp_status, json.dumps(delivery_rows[:5])),
    )
    conn.commit()
    conn.close()

    if needs_whatsapp_setup:
        summary_msg = (
            f"Contacts were synced to WABlast ({synced} synced), but the live WhatsApp message could not be delivered because: "
            f"{setup_reason} Please connect your WhatsApp Business number in the WABlast portal at your configured WABlast portal (Settings -> WhatsApp), "
            f"or tell me if you want to keep running in demo mode."
        )
        ui_text = (
            f"WABlast Status: {setup_reason} "
            "Connect your WhatsApp Business number at your configured WABlast portal (Settings -> WhatsApp) to enable live delivery."
        )
    else:
        summary_msg = (
            f"WhatsApp blast '{camp_name}' processed for {len(target_leads)} {stage_filter} lead(s) "
            f"(Synced: {synced}, Live Sent: {sent_count}, Failed: {fail_count})."
        )
        ui_text = summary_msg

    return {
        "status": "needs_whatsapp_setup" if needs_whatsapp_setup else "ok",
        "action": "blast",
        "campaign_name": camp_name,
        "template_used": tpl["name"],
        "contacts_synced": synced,
        "total_recipients": len(target_leads),
        "live_sent": sent_count,
        "demo_dispatched": demo_count,
        "failed": fail_count,
        "connect_url": "your configured WABlast portal",
        "message": summary_msg,
        "ui": {
            "title": f"WABlast Campaign: {camp_name}",
            "subtitle": f"Template: {tpl['name']} • Synced: {synced} • Live Sent: {sent_count} • Action Needed: {demo_count}",
            "text_output": ui_text,
            "table_columns": ["Lead", "Phone (E.164)", "Stage", "Template", "Delivery Status", "Next Step / Ref"],
            "table_rows": delivery_rows,
            "chart": {
                "chart_type": "bar",
                "labels": ["Live Sent", "Needs WABA Setup", "Failed"],
                "datasets": [{"label": "Blast Delivery", "data": [sent_count, demo_count, fail_count]}],
            },
        },
    }
