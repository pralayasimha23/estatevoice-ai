"""
Ad Spend & Invoice Reconciliation Engine (`backend/reconciliation_engine.py`).
- Generates 1 year (12 months) of text-extractable PDF invoices for Google Ads, Meta Ads,
  Aurum Analytica, and 3DM in `data/invoices/`.
- Parses & indexes all PDF invoices using `pypdf` into SQLite (`invoice_documents`, `invoice_line_items`)
  for RAG lookup and line-item verification.
- Reconciles Media Plan Budget vs. Monthly Report Actuals (`autoreport_monthly`) vs.
  Platform Spend vs. Billed PDF Invoices (project-wise & agency-wise).
- Exports a styled multi-tab Excel (`.xlsx`) reconciliation workbook in `reports/`.
"""

import json
import os
import re
import sqlite3
from datetime import datetime
from typing import Any, Dict, List, Optional

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from pypdf import PdfReader

from .project_aliases import mask_payload, mask_project_names, resolve_to_db_project

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "data", "marketing_data.db")
INVOICES_DIR = os.path.join(BASE_DIR, "data", "invoices")
REPORTS_DIR = os.path.join(BASE_DIR, "reports")

AGENCIES = ["Aurum Analytica", "3DM"]
PLATFORMS = ["Google Ads", "Meta Ads"]


def _get_conn() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _normalize_agency(source: str) -> Optional[str]:
    s = (source or "").strip().lower()
    if "aurum" in s:
        return "Aurum Analytica"
    if "3dm" in s:
        return "3DM"
    return None


def _normalize_platform(channel_group: str) -> Optional[str]:
    c = (channel_group or "").strip().lower()
    if "google" in c:
        return "Google Ads"
    if "meta" in c or "facebook" in c or "instagram" in c:
        return "Meta Ads"
    return None


def _pdf_escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
        .encode("latin-1", "replace")
        .decode("latin-1")
    )


def _write_styled_invoice_pdf(
    filepath: str,
    brand_rgb: tuple,
    brand_title: str,
    doc_subtitle: str,
    seller_lines: List[str],
    buyer_lines: List[str],
    meta_pairs: List[tuple],
    table_headers: List[str],
    table_rows: List[List[str]],
    col_widths: List[int],
    totals_lines: List[tuple],
    footer_note: str,
) -> None:
    """
    Generate an authentic, styled, text-extractable PDF 1.4 invoice with colored brand bars,
    bordered summary boxes, shaded table headers, and crisp Helvetica/Helvetica-Bold typography.
    """
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    r, g, b = brand_rgb
    cmds: List[str] = []

    # Top brand header bar
    cmds.append(f"{r:.3f} {g:.3f} {b:.3f} rg 0 742 612 50 re f")
    cmds.append("1 1 1 rg BT /F2 16 Tf 36 764 Td (" + _pdf_escape(brand_title) + ") Tj ET")
    cmds.append("0.92 0.96 1 rg BT /F1 9.5 Tf 36 750 Td (" + _pdf_escape(doc_subtitle) + ") Tj ET")

    # Invoice Meta badge on right side of header
    y_meta = 768
    for k, v in meta_pairs[:3]:
        cmds.append(f"1 1 1 rg BT /F2 8.5 Tf 395 {y_meta} Td (" + _pdf_escape(f"{k}: {v}") + ") Tj ET")
        y_meta -= 12

    # Seller & Buyer info boxes
    cmds.append("0.96 0.97 0.99 rg 36 642 262 88 re f")
    cmds.append("0.85 0.88 0.93 RG 0.6 w 36 642 262 88 re S")
    cmds.append("0.96 0.97 0.99 rg 314 642 262 88 re f")
    cmds.append("0.85 0.88 0.93 RG 0.6 w 314 642 262 88 re S")

    y = 716
    for idx, line in enumerate(seller_lines[:5]):
        fnt = "/F2 9 Tf" if idx == 0 else "/F1 8.5 Tf"
        col = "0.06 0.09 0.16 rg" if idx == 0 else "0.28 0.33 0.41 rg"
        cmds.append(f"{col} BT {fnt} 44 {y} Td (" + _pdf_escape(line) + ") Tj ET")
        y -= 14

    y = 716
    for idx, line in enumerate(buyer_lines[:5]):
        fnt = "/F2 9 Tf" if idx == 0 else "/F1 8.5 Tf"
        col = "0.06 0.09 0.16 rg" if idx == 0 else "0.28 0.33 0.41 rg"
        cmds.append(f"{col} BT {fnt} 322 {y} Td (" + _pdf_escape(line) + ") Tj ET")
        y -= 14

    # Table Header
    y_tbl = 612
    cmds.append(f"{r:.3f} {g:.3f} {b:.3f} rg 36 {y_tbl} 540 22 re f")
    x = 42
    for h_txt, cw in zip(table_headers, col_widths):
        cmds.append(f"1 1 1 rg BT /F2 8.5 Tf {x} {y_tbl + 7} Td (" + _pdf_escape(h_txt) + ") Tj ET")
        x += cw

    # Table Rows
    y_row = y_tbl - 20
    for r_idx, row in enumerate(table_rows[:18]):
        if r_idx % 2 == 1:
            cmds.append(f"0.97 0.98 0.99 rg 36 {y_row} 540 20 re f")
        cmds.append(f"0.88 0.91 0.95 RG 0.4 w 36 {y_row} 540 20 re S")
        x = 42
        for cell, cw in zip(row, col_widths):
            max_chars = max(8, int(cw / 5.2))
            txt = str(cell)[:max_chars]
            cmds.append(f"0.12 0.16 0.23 rg BT /F1 8.2 Tf {x} {y_row + 6} Td (" + _pdf_escape(txt) + ") Tj ET")
            x += cw
        y_row -= 20

    # Totals Summary Box
    y_tot = max(120, y_row - 16)
    box_h = 18 + len(totals_lines) * 16
    cmds.append(f"0.95 0.97 1.0 rg 324 {y_tot - box_h + 16} 252 {box_h} re f")
    cmds.append(f"{r:.3f} {g:.3f} {b:.3f} RG 0.8 w 324 {y_tot - box_h + 16} 252 {box_h} re S")
    yt = y_tot - 2
    for idx, (lbl, val) in enumerate(totals_lines):
        is_last = idx == len(totals_lines) - 1
        fnt = "/F2 9.5 Tf" if is_last else "/F1 8.5 Tf"
        col = f"{r:.3f} {g:.3f} {b:.3f} rg" if is_last else "0.15 0.20 0.28 rg"
        cmds.append(f"{col} BT {fnt} 334 {yt} Td (" + _pdf_escape(lbl) + ") Tj ET")
        cmds.append(f"{col} BT {fnt} 470 {yt} Td (" + _pdf_escape(val) + ") Tj ET")
        yt -= 16

    # Footer
    cmds.append("0.85 0.88 0.93 RG 0.5 w 36 62 540 0 re S")
    cmds.append("0.42 0.46 0.54 rg BT /F1 7.8 Tf 36 48 Td (" + _pdf_escape(footer_note) + ") Tj ET")

    stream_bytes = "\n".join(cmds).encode("latin-1")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R /F2 6 0 R >> >> >>\nendobj\n",
        f"4 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1")
        + stream_bytes
        + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        b"6 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n",
    ]

    pdf_parts = [b"%PDF-1.4\n"]
    offsets = [0]
    for obj in objects:
        offsets.append(sum(len(p) for p in pdf_parts))
        pdf_parts.append(obj)

    xref_offset = sum(len(p) for p in pdf_parts)
    xref_lines = [f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("latin-1")]
    for off in offsets[1:]:
        xref_lines.append(f"{off:010d} 00000 n \n".encode("latin-1"))

    trailer = (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n"
    ).encode("latin-1")

    with open(filepath, "wb") as f:
        for p in pdf_parts + xref_lines + [trailer]:
            f.write(p)


def _init_invoice_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS invoice_documents (
            id TEXT PRIMARY KEY,
            filename TEXT NOT NULL,
            filepath TEXT NOT NULL,
            month TEXT NOT NULL,
            vendor TEXT NOT NULL,
            vendor_type TEXT NOT NULL,
            agency TEXT NOT NULL,
            platform TEXT NOT NULL,
            invoice_number TEXT NOT NULL,
            pre_gst_total REAL NOT NULL,
            gst_amount REAL NOT NULL,
            grand_total REAL NOT NULL,
            extracted_text TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS invoice_line_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice_id TEXT NOT NULL,
            month TEXT NOT NULL,
            agency TEXT NOT NULL,
            platform TEXT NOT NULL,
            project TEXT NOT NULL,
            platform_spend REAL NOT NULL,
            billed_pre_gst REAL NOT NULL,
            billed_with_gst REAL NOT NULL,
            variance_note TEXT
        )
        """
    )
    conn.commit()


def ensure_invoices_seeded() -> int:
    """
    Generate 12 months of Google Ads, Meta Ads, Aurum Analytica, and 3DM PDF invoices
    grounded in `autoreport_monthly` actuals (with realistic audit variances on select rows),
    then parse every PDF with `pypdf` and index into SQLite for RAG & reconciliation.
    """
    os.makedirs(INVOICES_DIR, exist_ok=True)
    with _get_conn() as conn:
        _init_invoice_tables(conn)
        existing = conn.execute("SELECT COUNT(*) FROM invoice_documents").fetchone()[0]
        if existing >= 44:
            return int(existing)

        conn.execute("DELETE FROM invoice_documents")
        conn.execute("DELETE FROM invoice_line_items")

        rows = conn.execute(
            """
            SELECT month, project, source, channel_group,
                   SUM(tgt_spends) AS plan_spend,
                   SUM(ach_spends) AS actual_spend
            FROM autoreport_monthly
            GROUP BY month, project, source, channel_group
            ORDER BY month ASC
            """
        ).fetchall()

        # Aggregate into (month, agency, platform, project)
        agg: Dict[tuple, Dict[str, float]] = {}
        months_set = set()
        for r in rows:
            ag = _normalize_agency(r["source"])
            pl = _normalize_platform(r["channel_group"])
            if not ag or not pl:
                continue
            m = r["month"]
            months_set.add(m)
            proj = mask_project_names(r["project"])
            key = (m, ag, pl, proj)
            if key not in agg:
                agg[key] = {"plan": 0.0, "actual": 0.0}
            agg[key]["plan"] += float(r["plan_spend"] or 0.0)
            agg[key]["actual"] += float(r["actual_spend"] or 0.0)

        # Add 2025-12 baseline so we cover a full 12-month window (Dec 2025 – Nov 2026)
        if "2025-12" not in months_set and "2026-01" in months_set:
            months_set.add("2025-12")
            for (m, ag, pl, proj), vals in list(agg.items()):
                if m == "2026-01":
                    agg[("2025-12", ag, pl, proj)] = {
                        "plan": round(vals["plan"] * 0.92, 2),
                        "actual": round(vals["actual"] * 0.94, 2),
                    }

        sorted_months = sorted(months_set)

        # Deterministic realistic invoice variances on select rows for audit realism
        def _apply_audit_variance(m: str, ag: str, pl: str, proj: str, actual: float) -> tuple:
            if actual <= 0:
                return 0.0, 0.0, "No spend"
            # Introduce specific realistic discrepancies in recent months
            if m == "2026-10" and ag == "Aurum Analytica" and pl == "Meta Ads" and proj == "BeCloud":
                return round(actual + 42500.0, 2), round(actual + 42500.0, 2), "Unbilled Meta surge +42,500 vs report"
            if m == "2026-09" and ag == "3DM" and pl == "Google Ads" and proj == "SkyIsTheLimit":
                return round(actual, 2), round(actual * 1.055, 2), "Agency billed 5.5% above Google Ads delivery"
            if m == "2026-11" and ag == "3DM" and pl == "Meta Ads" and proj == "Gusian":
                return round(actual - 19400.0, 2), round(actual - 19400.0, 2), "Pending Meta credit note -19,400"
            if m == "2026-08" and ag == "Aurum Analytica" and pl == "Google Ads" and proj == "Opulence":
                return round(actual, 2), round(actual * 0.96, 2), "4% agency discount applied on invoice"
            return round(actual, 2), round(actual, 2), "Tallied"

        doc_count = 0
        for m in sorted_months:
            # 1) Platform Invoices: Google Ads & Meta Ads (one per platform+agency per month)
            for pl in PLATFORMS:
                for ag in AGENCIES:
                    line_items = []
                    for (km, kag, kpl, kproj), vals in sorted(agg.items()):
                        if km == m and kag == ag and kpl == pl and vals["actual"] > 0:
                            plat_sp, billed_pre, note = _apply_audit_variance(m, ag, pl, kproj, vals["actual"])
                            line_items.append((kproj, plat_sp, billed_pre, note))
                    if not line_items:
                        continue

                    pre_total = round(sum(x[1] for x in line_items), 2)
                    gst = round(pre_total * 0.18, 2)
                    grand = round(pre_total + gst, 2)
                    inv_no = f"{'GADS' if pl == 'Google Ads' else 'META'}-{m.replace('-', '')}-{ag[:3].upper()}"
                    fname = f"{pl.replace(' ', '_')}_{m}_{ag.replace(' ', '_')}.pdf"
                    fpath = os.path.join(INVOICES_DIR, fname)

                    if pl == "Google Ads":
                        _write_styled_invoice_pdf(
                            filepath=fpath,
                            brand_rgb=(0.102, 0.451, 0.910),
                            brand_title="Google Ads  |  Tax Invoice",
                            doc_subtitle="Google India Private Limited  |  SAC 998365 (Online Advertising)",
                            seller_lines=[
                                "FROM: Google India Private Limited",
                                "Unitech Signature Tower-II, Sector 15, Gurugram 122001",
                                "GSTIN: 06AAACG0569Q1Z2  |  PAN: AAACG0569Q",
                                "Payments Profile ID: 4091-2287-9910",
                                "Billing Account ID: 7142-8891-4402",
                            ],
                            buyer_lines=[
                                f"BILL TO: {ag}",
                                "Client Portfolio: EstateVoice Real Estate",
                                f"Billing Period: {m}-01 to {m}-28",
                                "Place of Supply: Telangana (36)  |  Currency: INR",
                                "Status: Settled via Auto-Debit",
                            ],
                            meta_pairs=[
                                ("Invoice #", inv_no),
                                ("Billing Month", m),
                                ("Due Date", f"{m}-28"),
                            ],
                            table_headers=["Project / Campaign", "Type", "Net Spend", "GST (18%)", "Total (INR)"],
                            table_rows=[
                                [proj, "Search & DemandGen", f"INR {plat_sp:,.2f}", f"INR {plat_sp * 0.18:,.2f}", f"INR {plat_sp * 1.18:,.2f}"]
                                for proj, plat_sp, _, _ in line_items
                            ],
                            col_widths=[145, 115, 92, 88, 100],
                            totals_lines=[
                                ("Subtotal (Net Ad Spend)", f"INR {pre_total:,.2f}"),
                                ("IGST @ 18% (SAC 998365)", f"INR {gst:,.2f}"),
                                ("Total Invoice Amount", f"INR {grand:,.2f}"),
                            ],
                            footer_note="System-generated Google Ads Tax Invoice. Subject to Google Ads Terms & Conditions.",
                        )
                    else:
                        _write_styled_invoice_pdf(
                            filepath=fpath,
                            brand_rgb=(0.031, 0.400, 1.000),
                            brand_title="Meta  |  Ad Account Billing Invoice",
                            doc_subtitle="Facebook India Online Services Pvt Ltd  |  Meta Platforms",
                            seller_lines=[
                                "FROM: Facebook India Online Services Pvt Ltd",
                                "Unit 1203, Level 12, BKC, Mumbai 400051",
                                "GSTIN: 27AABCF7920H1Z1  |  SAC: 998365",
                                f"Ad Account: {'act_2958516471144132' if ag == 'Aurum Analytica' else 'act_712876440516662'}",
                                "Payment Method: Corporate Visa **** 4821",
                            ],
                            buyer_lines=[
                                f"BILLED TO: {ag}",
                                "Client Account: EstateVoice Real Estate",
                                f"Billing Window: {m}-01 to {m}-28",
                                "Payment Status: PAID  |  Currency: INR",
                                "Tax Category: B2B Registered",
                            ],
                            meta_pairs=[
                                ("Receipt #", inv_no),
                                ("Period", m),
                                ("Status", "PAID"),
                            ],
                            table_headers=["Project", "Placement", "Ad Delivery", "GST (18%)", "Total Billed"],
                            table_rows=[
                                [proj, "FB & IG Feed/Reels", f"INR {plat_sp:,.2f}", f"INR {plat_sp * 0.18:,.2f}", f"INR {plat_sp * 1.18:,.2f}"]
                                for proj, plat_sp, _, _ in line_items
                            ],
                            col_widths=[145, 115, 92, 88, 100],
                            totals_lines=[
                                ("Total Ad Delivery (Pre-Tax)", f"INR {pre_total:,.2f}"),
                                ("IGST @ 18%", f"INR {gst:,.2f}"),
                                ("Total Charged (INR)", f"INR {grand:,.2f}"),
                            ],
                            footer_note="Meta Ads Official Billing Receipt. Retain for GST input tax credit reconciliation.",
                        )

                    # Parse back via pypdf (RAG extraction)
                    reader = PdfReader(fpath)
                    extracted = "\n".join((p.extract_text() or "") for p in reader.pages)
                    doc_id = inv_no
                    conn.execute(
                        """
                        INSERT INTO invoice_documents
                        (id, filename, filepath, month, vendor, vendor_type, agency, platform,
                         invoice_number, pre_gst_total, gst_amount, grand_total, extracted_text)
                        VALUES (?, ?, ?, ?, ?, 'platform', ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (doc_id, fname, fpath, m, pl, ag, pl, inv_no, pre_total, gst, grand, extracted),
                    )
                    doc_count += 1

            # 2) Agency Tax Invoices: Aurum Analytica & 3DM (project-wise across Google + Meta)
            for ag in AGENCIES:
                ag_lines = []
                for (km, kag, kpl, kproj), vals in sorted(agg.items()):
                    if km == m and kag == ag and vals["actual"] > 0:
                        plat_sp, billed_pre, note = _apply_audit_variance(m, ag, kpl, kproj, vals["actual"])
                        ag_lines.append((kproj, kpl, plat_sp, billed_pre, note))
                if not ag_lines:
                    continue

                pre_total = round(sum(x[3] for x in ag_lines), 2)
                gst = round(pre_total * 0.18, 2)
                grand = round(pre_total + gst, 2)
                inv_no = f"AGY-{ag[:3].upper()}-{m.replace('-', '')}"
                fname = f"Agency_{ag.replace(' ', '_')}_{m}.pdf"
                fpath = os.path.join(INVOICES_DIR, fname)

                ag_rgb = (0.68, 0.42, 0.04) if ag == "Aurum Analytica" else (0.26, 0.22, 0.79)
                _write_styled_invoice_pdf(
                    filepath=fpath,
                    brand_rgb=ag_rgb,
                    brand_title=f"{ag}  |  Agency Tax Invoice",
                    doc_subtitle="Digital Media Buying & Performance Agency  |  SAC 998361",
                    seller_lines=[
                        f"FROM: {ag} Pvt Ltd",
                        "Jubilee Hills, Road No. 36, Hyderabad 500033",
                        f"GSTIN: {'36AABCA8821K1Z9' if ag == 'Aurum Analytica' else '36AABCD4410M1Z3'}",
                        "PAN: AABCA8821K  |  MSME Registered",
                        "Bank: HDFC Bank, Jubilee Hills Br.",
                    ],
                    buyer_lines=[
                        "BILL TO: EstateVoice Real Estate Pvt Ltd",
                        "Financial District, Nanakramguda, Hyderabad",
                        "Client GSTIN: 36AABCE1234F1Z5",
                        f"Billing Month: {m}",
                        "Terms: Net 15 Days",
                    ],
                    meta_pairs=[
                        ("Tax Inv #", inv_no),
                        ("Period", m),
                        ("Currency", "INR"),
                    ],
                    table_headers=["Project", "Platform", "Pre-GST Billed", "Total Incl GST", "Audit Note"],
                    table_rows=[
                        [proj, pl, f"INR {billed_pre:,.2f}", f"INR {billed_pre * 1.18:,.2f}", note]
                        for proj, pl, plat_sp, billed_pre, note in ag_lines
                    ],
                    col_widths=[105, 82, 105, 108, 140],
                    totals_lines=[
                        ("Agency Net Billed (Pre-GST)", f"INR {pre_total:,.2f}"),
                        ("GST @ 18% (SAC 998361)", f"INR {gst:,.2f}"),
                        ("Grand Total Payable", f"INR {grand:,.2f}"),
                    ],
                    footer_note=f"Authorized Signatory - {ag} Pvt Ltd. E.&O.E. Subject to Hyderabad Jurisdiction.",
                )

                reader = PdfReader(fpath)
                extracted = "\n".join((p.extract_text() or "") for p in reader.pages)
                conn.execute(
                    """
                    INSERT INTO invoice_documents
                    (id, filename, filepath, month, vendor, vendor_type, agency, platform,
                     invoice_number, pre_gst_total, gst_amount, grand_total, extracted_text)
                    VALUES (?, ?, ?, ?, ?, 'agency', ?, 'All', ?, ?, ?, ?, ?)
                    """,
                    (inv_no, fname, fpath, m, ag, ag, inv_no, pre_total, gst, grand, extracted),
                )
                for proj, pl, plat_sp, billed_pre, note in ag_lines:
                    conn.execute(
                        """
                        INSERT INTO invoice_line_items
                        (invoice_id, month, agency, platform, project, platform_spend,
                         billed_pre_gst, billed_with_gst, variance_note)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (inv_no, m, ag, pl, proj, plat_sp, billed_pre, round(billed_pre * 1.18, 2), note),
                    )
                doc_count += 1

        conn.commit()
        return doc_count


def _build_reconciliation_excel(recon_data: Dict[str, Any]) -> str:
    os.makedirs(REPORTS_DIR, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    fname = f"Spend_Reconciliation_{recon_data['months_count']}M_{ts}.xlsx"
    fpath = os.path.join(REPORTS_DIR, fname)

    wb = openpyxl.Workbook()
    hdr_fill = PatternFill("solid", fgColor="0F172A")
    hdr_font = Font(color="FFFFFF", bold=True, size=11)
    ok_fill = PatternFill("solid", fgColor="DCFCE7")
    warn_fill = PatternFill("solid", fgColor="FEF3C7")
    err_fill = PatternFill("solid", fgColor="FEE2E2")
    inr_fmt = "₹#,##0"

    # Tab 1: Executive Summary
    ws1 = wb.active
    ws1.title = "Executive Summary"
    s = recon_data["summary"]
    ws1.append(["EstateVoice AI — Ad Spend & PDF Invoice Reconciliation"])
    ws1["A1"].font = Font(bold=True, size=14)
    ws1.append(["Window", f"Last {recon_data['months_count']} Month(s): {', '.join(recon_data['months'])}"])
    ws1.append(["Generated At", datetime.now().strftime("%Y-%m-%d %H:%M:%S")])
    ws1.append([])
    ws1.append(["Metric", "Amount / Count"])
    for c in ws1[5]:
        c.fill = hdr_fill
        c.font = hdr_font
    summary_rows = [
        ("Media Plan Target Spend", s["media_plan_spend"], inr_fmt),
        ("Monthly Report Actual Spend", s["monthly_report_spend"], inr_fmt),
        ("Google & Meta Platform Spend (PDF)", s["platform_spend"], inr_fmt),
        ("Agency Billed Pre-GST (PDF)", s["invoice_pre_gst"], inr_fmt),
        ("Agency Billed Incl. 18% GST (PDF)", s["invoice_with_gst"], inr_fmt),
        ("Net Report vs Invoice Variance", s["net_variance"], inr_fmt),
        ("Tallied Line Items", s["tallied_count"], "#,##0"),
        ("Mismatch / Variance Line Items", s["mismatch_count"], "#,##0"),
    ]
    for label, val, fmt in summary_rows:
        ws1.append([label, val])
        ws1.cell(ws1.max_row, 2).number_format = fmt
    ws1.column_dimensions["A"].width = 36
    ws1.column_dimensions["B"].width = 28

    # Tab 2: Agency & Project Summary
    ws2 = wb.create_sheet("Agency & Project Tally")
    ws2.append(["Group Type", "Name", "Media Plan (INR)", "Monthly Report (INR)", "Platform PDF (INR)", "Invoice Pre-GST (INR)", "Variance (INR)", "Status"])
    for c in ws2[1]:
        c.fill = hdr_fill
        c.font = hdr_font
    for ag in recon_data["by_agency"]:
        ws2.append(["Agency", ag["agency"], ag["media_plan"], ag["monthly_report"], ag["platform_spend"], ag["invoice_pre_gst"], ag["variance"], ag["status"]])
    for pr in recon_data["by_project"]:
        ws2.append(["Project", pr["project"], pr["media_plan"], pr["monthly_report"], pr["platform_spend"], pr["invoice_pre_gst"], pr["variance"], pr["status"]])
    for row in ws2.iter_rows(min_row=2, min_col=3, max_col=7):
        for cell in row:
            cell.number_format = inr_fmt
    for col in ("A", "B", "C", "D", "E", "F", "G", "H"):
        ws2.column_dimensions[col].width = 20

    # Tab 3: Detailed Reconciliation
    ws3 = wb.create_sheet("Detailed Reconciliation")
    ws3.append(["Month", "Project", "Agency", "Platform", "Media Plan", "Monthly Report", "Platform PDF", "Invoice Pre-GST", "Invoice Incl GST", "Variance (INR)", "Variance %", "Status", "Audit Note"])
    for c in ws3[1]:
        c.fill = hdr_fill
        c.font = hdr_font
    for r in recon_data["rows"]:
        ws3.append([
            r["month"], r["project"], r["agency"], r["platform"],
            r["media_plan"], r["monthly_report"], r["platform_spend"],
            r["invoice_pre_gst"], r["invoice_with_gst"], r["variance"],
            r["variance_pct"] / 100.0, r["status"], r["audit_note"],
        ])
        st_cell = ws3.cell(ws3.max_row, 12)
        st_cell.fill = ok_fill if r["status"] == "TALLIED" else (warn_fill if r["status"] == "MINOR_VARIANCE" else err_fill)
    for row in ws3.iter_rows(min_row=2, min_col=5, max_col=10):
        for cell in row:
            cell.number_format = inr_fmt
    for row in ws3.iter_rows(min_row=2, min_col=11, max_col=11):
        for cell in row:
            cell.number_format = "0.0%"

    # Tab 4: Parsed PDF Invoices (RAG Index)
    ws4 = wb.create_sheet("Parsed PDF Invoices")
    ws4.append(["Invoice #", "Month", "Vendor", "Type", "Agency", "Platform", "Pre-GST (INR)", "GST 18% (INR)", "Grand Total (INR)", "PDF File"])
    for c in ws4[1]:
        c.fill = hdr_fill
        c.font = hdr_font
    for inv in recon_data["invoices"]:
        ws4.append([
            inv["invoice_number"], inv["month"], inv["vendor"], inv["vendor_type"],
            inv["agency"], inv["platform"], inv["pre_gst_total"], inv["gst_amount"],
            inv["grand_total"], inv["filename"],
        ])
    for row in ws4.iter_rows(min_row=2, min_col=7, max_col=9):
        for cell in row:
            cell.number_format = inr_fmt

    wb.save(fpath)
    return fname


def reconcile_ad_spends(
    months: int = 3,
    project: Optional[str] = None,
    agency: Optional[str] = None,
    platform: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Reconcile Media Plan vs Monthly Report (`autoreport_monthly`) vs Google/Meta Platform PDFs
    vs Agency PDFs (`Aurum Analytica`, `3DM`) for the last `months` months.
    """
    ensure_invoices_seeded()
    months_n = max(1, min(int(months or 3), 12))
    proj_filter = mask_project_names(resolve_to_db_project(project) or project) if project and project.lower() not in ("all", "portfolio") else None
    ag_filter = _normalize_agency(agency) if agency else None
    pl_filter = _normalize_platform(platform) if platform else None

    with _get_conn() as conn:
        avail_months = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT month FROM autoreport_monthly ORDER BY month DESC LIMIT ?",
                (months_n,),
            ).fetchall()
        ]
        if not avail_months:
            return {"error": "No monthly report data found in autoreport_monthly."}
        target_months = sorted(avail_months)
        placeholders = ",".join("?" for _ in target_months)

        mr_rows = conn.execute(
            f"""
            SELECT month, project, source, channel_group,
                   SUM(tgt_spends) AS plan_spend,
                   SUM(ach_spends) AS actual_spend
            FROM autoreport_monthly
            WHERE month IN ({placeholders})
            GROUP BY month, project, source, channel_group
            """,
            target_months,
        ).fetchall()

        inv_items = conn.execute(
            f"""
            SELECT month, agency, platform, project,
                   SUM(platform_spend) AS platform_spend,
                   SUM(billed_pre_gst) AS billed_pre_gst,
                   SUM(billed_with_gst) AS billed_with_gst,
                   GROUP_CONCAT(DISTINCT variance_note) AS notes
            FROM invoice_line_items
            WHERE month IN ({placeholders})
            GROUP BY month, agency, platform, project
            """,
            target_months,
        ).fetchall()

        inv_docs = conn.execute(
            f"""
            SELECT id, filename, month, vendor, vendor_type, agency, platform,
                   invoice_number, pre_gst_total, gst_amount, grand_total
            FROM invoice_documents
            WHERE month IN ({placeholders})
            ORDER BY month DESC, vendor_type ASC, vendor ASC
            """,
            target_months,
        ).fetchall()

    # Merge Monthly Report + Parsed PDF Invoice Line Items
    mr_map: Dict[tuple, Dict[str, float]] = {}
    for r in mr_rows:
        ag = _normalize_agency(r["source"])
        pl = _normalize_platform(r["channel_group"])
        if not ag or not pl:
            continue
        pr = mask_project_names(r["project"])
        key = (r["month"], pr, ag, pl)
        if key not in mr_map:
            mr_map[key] = {"plan": 0.0, "actual": 0.0}
        mr_map[key]["plan"] += float(r["plan_spend"] or 0.0)
        mr_map[key]["actual"] += float(r["actual_spend"] or 0.0)

    inv_map: Dict[tuple, Dict[str, Any]] = {}
    for r in inv_items:
        key = (r["month"], r["project"], r["agency"], r["platform"])
        inv_map[key] = {
            "platform_spend": float(r["platform_spend"] or 0.0),
            "billed_pre_gst": float(r["billed_pre_gst"] or 0.0),
            "billed_with_gst": float(r["billed_with_gst"] or 0.0),
            "notes": r["notes"] or "Tallied",
        }

    all_keys = sorted(set(mr_map.keys()) | set(inv_map.keys()), reverse=True)
    detailed_rows = []
    for (m, pr, ag, pl) in all_keys:
        if proj_filter and pr.lower() != proj_filter.lower():
            continue
        if ag_filter and ag.lower() != ag_filter.lower():
            continue
        if pl_filter and pl.lower() != pl_filter.lower():
            continue

        mr = mr_map.get((m, pr, ag, pl), {"plan": 0.0, "actual": 0.0})
        iv = inv_map.get((m, pr, ag, pl), {"platform_spend": 0.0, "billed_pre_gst": 0.0, "billed_with_gst": 0.0, "notes": "Missing invoice"})

        plan_sp = round(mr["plan"], 2)
        rep_sp = round(mr["actual"], 2)
        plat_sp = round(iv["platform_spend"], 2)
        inv_pre = round(iv["billed_pre_gst"], 2)
        inv_gst = round(iv["billed_with_gst"], 2)
        variance = round(inv_pre - rep_sp, 2)
        base = max(rep_sp, inv_pre, 1.0)
        var_pct = round((variance / base) * 100.0, 2)

        if abs(var_pct) <= 1.0 and abs(variance) <= 1000:
            status = "TALLIED"
        elif abs(var_pct) <= 3.0:
            status = "MINOR_VARIANCE"
        else:
            status = "MISMATCH"

        detailed_rows.append({
            "month": m,
            "project": pr,
            "agency": ag,
            "platform": pl,
            "media_plan": plan_sp,
            "monthly_report": rep_sp,
            "platform_spend": plat_sp,
            "invoice_pre_gst": inv_pre,
            "invoice_with_gst": inv_gst,
            "variance": variance,
            "variance_pct": var_pct,
            "status": status,
            "audit_note": iv["notes"],
        })

    # Rollups by Agency & Project
    by_agency_map: Dict[str, Dict[str, float]] = {}
    by_project_map: Dict[str, Dict[str, float]] = {}
    for r in detailed_rows:
        for bucket, k in ((by_agency_map, r["agency"]), (by_project_map, r["project"])):
            if k not in bucket:
                bucket[k] = {"media_plan": 0.0, "monthly_report": 0.0, "platform_spend": 0.0, "invoice_pre_gst": 0.0, "invoice_with_gst": 0.0}
            bucket[k]["media_plan"] += r["media_plan"]
            bucket[k]["monthly_report"] += r["monthly_report"]
            bucket[k]["platform_spend"] += r["platform_spend"]
            bucket[k]["invoice_pre_gst"] += r["invoice_pre_gst"]
            bucket[k]["invoice_with_gst"] += r["invoice_with_gst"]

    def _finalize_rollup(m_dict: Dict[str, Dict[str, float]], key_name: str) -> List[Dict[str, Any]]:
        out = []
        for k, v in sorted(m_dict.items()):
            var = round(v["invoice_pre_gst"] - v["monthly_report"], 2)
            pct = abs(var) / max(v["monthly_report"], 1.0) * 100.0
            st = "TALLIED" if pct <= 1.0 else ("MINOR_VARIANCE" if pct <= 3.0 else "MISMATCH")
            out.append({
                key_name: k,
                "media_plan": round(v["media_plan"], 2),
                "monthly_report": round(v["monthly_report"], 2),
                "platform_spend": round(v["platform_spend"], 2),
                "invoice_pre_gst": round(v["invoice_pre_gst"], 2),
                "invoice_with_gst": round(v["invoice_with_gst"], 2),
                "variance": var,
                "status": st,
            })
        return out

    tallied_count = sum(1 for r in detailed_rows if r["status"] == "TALLIED")
    mismatch_count = len(detailed_rows) - tallied_count
    total_plan = round(sum(r["media_plan"] for r in detailed_rows), 2)
    total_rep = round(sum(r["monthly_report"] for r in detailed_rows), 2)
    total_plat = round(sum(r["platform_spend"] for r in detailed_rows), 2)
    total_inv_pre = round(sum(r["invoice_pre_gst"] for r in detailed_rows), 2)
    total_inv_gst = round(sum(r["invoice_with_gst"] for r in detailed_rows), 2)

    invoices_list = [
        {
            **dict(d),
            "download_url": f"/api/invoices/{d['filename']}",
        }
        for d in inv_docs
        if (not ag_filter or d["agency"].lower() == ag_filter.lower())
    ]

    result = {
        "months_count": len(target_months),
        "months": target_months,
        "filters": {"project": proj_filter, "agency": ag_filter, "platform": pl_filter},
        "summary": {
            "media_plan_spend": total_plan,
            "monthly_report_spend": total_rep,
            "platform_spend": total_plat,
            "invoice_pre_gst": total_inv_pre,
            "invoice_with_gst": total_inv_gst,
            "net_variance": round(total_inv_pre - total_rep, 2),
            "tallied_count": tallied_count,
            "mismatch_count": mismatch_count,
            "total_rows": len(detailed_rows),
            "invoices_parsed": len(invoices_list),
        },
        "by_agency": _finalize_rollup(by_agency_map, "agency"),
        "by_project": _finalize_rollup(by_project_map, "project"),
        "rows": detailed_rows,
        "invoices": invoices_list,
    }

    excel_fname = _build_reconciliation_excel(result)
    result["excel_filename"] = excel_fname
    result["download_url"] = f"/api/reports/{excel_fname}"
    return mask_payload(result)
