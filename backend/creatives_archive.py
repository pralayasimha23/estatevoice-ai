"""
1-Year Synthesized Creatives Archive (`backend/creatives_archive.py`).
Generates and stores 55+ synthesized real-estate ad creatives spanning the last 12 months,
covering 55 distinct creative themes and diverse offers (10:90 Payment Plan, 20:80 Subvention,
No EMI Till Possession, Zero Stamp Duty, Early Bird Pre-Launch, Festive Offers, NRI Special, etc.).
Supports fast semantic/keyword search by offer, theme, project, channel, or time window.
"""

import json
import os
import random
import sqlite3
import textwrap
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "data", "marketing_data.db")
ARCHIVE_DIR = os.path.join(BASE_DIR, "data", "creatives_archive")

PROJECTS = ["BeCloud", "SkyIsTheLimit", "Gusian", "Sphere", "Opulence"]
CHANNELS = [
    "Meta Ads",
    "Instagram Reels",
    "Google Display",
    "YouTube Bumper",
    "WhatsApp Carousel",
    "99acres Spotlight",
]
FORMATS = ["1080x1080 Static", "1080x1350 Portrait", "1200x628 Banner", "9:16 Story"]

# 55 distinct themes & offers across the last 12 months
THEMES_CATALOG: List[Dict[str, Any]] = [
    # --- 10:90 Payment Plan Offer Creatives (7 variations across recent months) ---
    {"theme": "10:90 Smart Ownership Launch", "offer_tag": "10:90 Payment Plan", "offer_code": "10:90 10-90 payment plan subvention", "headline": "Pay Just 10% Now, 90% on Possession", "cta": "Lock 10:90 Offer", "months_ago": 2, "palette": ("#0f172a", "#0284c7", "#38bdf8")},
    {"theme": "10:90 Monsoon Investor Special", "offer_tag": "10:90 Payment Plan", "offer_code": "10:90 10-90 monsoon investor", "headline": "Book With 10% Today — Zero Burden Till Handover", "cta": "Claim 10:90 Plan", "months_ago": 4, "palette": ("#1e1b4b", "#4f46e5", "#a5b4fc")},
    {"theme": "10:90 NRI Wealth Builder", "offer_tag": "10:90 Payment Plan", "offer_code": "10:90 10-90 nri global investor", "headline": "NRIs: Reserve Luxury Homes at 10% Down", "cta": "Get 10:90 Brochure", "months_ago": 3, "palette": ("#064e3b", "#059669", "#34d399")},
    {"theme": "10:90 IT Corridor Fast-Track", "offer_tag": "10:90 Payment Plan", "offer_code": "10:90 10-90 techies kokapet bachupally", "headline": "Upgrade to 3BHK With Just 10% Booking", "cta": "Book Site Visit", "months_ago": 5, "palette": ("#172554", "#2563eb", "#60a5fa")},
    {"theme": "10:90 Festive Pre-Booking", "offer_tag": "10:90 Payment Plan", "offer_code": "10:90 10-90 festive ganesh", "headline": "Festive 10:90 Plan — Pay 90% Only at Keys", "cta": "Unlock Festive 10:90", "months_ago": 3, "palette": ("#451a03", "#d97706", "#fbbf24")},
    {"theme": "10:90 Limited Tower Release", "offer_tag": "10:90 Payment Plan", "offer_code": "10:90 10-90 tower skyvilla", "headline": "Sky Tower 10:90 Scheme Closing Soon", "cta": "Reserve Unit", "months_ago": 6, "palette": ("#31102f", "#db2777", "#f472b6")},
    {"theme": "10:90 First-Time Homebuyer", "offer_tag": "10:90 Payment Plan", "offer_code": "10:90 10-90 family starter", "headline": "Keep Your Savings Liquid — 10:90 Plan", "cta": "Check Eligibility", "months_ago": 7, "palette": ("#0f292e", "#0d9488", "#2dd4bf")},

    # --- 20:80 & Subvention Offers ---
    {"theme": "20:80 Subvention Zero Stress", "offer_tag": "20:80 Subvention", "offer_code": "20:80 20-80 subvention", "headline": "Pay 20% Now, Zero Pre-EMI Till 2027", "cta": "Apply 20:80", "months_ago": 2, "palette": ("#1e293b", "#0ea5e9", "#7dd3fc")},
    {"theme": "20:80 Dual-Income Couple", "offer_tag": "20:80 Subvention", "offer_code": "20:80 20-80 couple", "headline": "Dual-Income Comfort: 20:80 Payment Plan", "cta": "Calculate EMI", "months_ago": 8, "palette": ("#2e1065", "#7c3aed", "#c4b5fd")},
    {"theme": "No EMI Till Possession", "offer_tag": "No EMI Till Possession", "offer_code": "no emi zero emi possession", "headline": "Live Rent-Free Stress: Zero EMI Till Keys", "cta": "Lock Zero EMI", "months_ago": 1, "palette": ("#052e16", "#16a34a", "#4ade80")},
    {"theme": "Pre-EMI Holiday 24 Months", "offer_tag": "No EMI Till Possession", "offer_code": "no emi 24 months holiday", "headline": "24-Month Pre-EMI Holiday on Select 3BHKs", "cta": "Claim Holiday", "months_ago": 9, "palette": ("#1e1b4b", "#6366f1", "#818cf8")},

    # --- Stamp Duty, Registration & Fee Waivers ---
    {"theme": "Zero Stamp Duty Carnival", "offer_tag": "Zero Stamp Duty", "offer_code": "zero stamp duty registration waiver", "headline": "Save Up to ₹6.5L — Zero Stamp Duty", "cta": "Claim Waiver", "months_ago": 1, "palette": ("#422006", "#ca8a04", "#facc15")},
    {"theme": "Free Registration Weekend", "offer_tag": "Zero Stamp Duty", "offer_code": "free registration stamp duty", "headline": "This Weekend Only: 100% Registration Off", "cta": "Book Weekend Slot", "months_ago": 4, "palette": ("#3b0764", "#9333ea", "#d8b4fe")},
    {"theme": "Zero Floor Rise Advantage", "offer_tag": "Floor Rise Waiver", "offer_code": "floor rise waiver high floor", "headline": "Pick Any High Floor With Zero Floor Rise", "cta": "Choose Your Floor", "months_ago": 5, "palette": ("#0c4a6e", "#0284c7", "#38bdf8")},
    {"theme": "Zero GST Ready-to-Move", "offer_tag": "Zero GST", "offer_code": "zero gst ready to move rtm", "headline": "Ready Homes, Zero GST — Move In Now", "cta": "Tour Ready Flat", "months_ago": 6, "palette": ("#14532d", "#15803d", "#86efac")},

    # --- Festive & Seasonal Themes (12 months) ---
    {"theme": "Diwali Gold Coin Bonanza", "offer_tag": "Festive Gold Coin", "offer_code": "diwali gold coin festive", "headline": "Diwali Special: Assured 50g Gold on Booking", "cta": "Claim Diwali Gift", "months_ago": 1, "palette": ("#450a0a", "#dc2626", "#fbbf24")},
    {"theme": "Dasara Grand Launch", "offer_tag": "Festive Cashback", "offer_code": "dasara dussehra cashback", "headline": "Dasara Auspicious Booking — ₹3L Instant Off", "cta": "Book Dasara Slot", "months_ago": 2, "palette": ("#431407", "#ea580c", "#fdba74")},
    {"theme": "Ganesh Chaturthi Blessings", "offer_tag": "Festive Waiver", "offer_code": "ganesh chaturthi credai", "headline": "Ganeshotsav Special: Zero Clubhouse Fee", "cta": "Visit Expo", "months_ago": 3, "palette": ("#500724", "#be185d", "#f9a8d4")},
    {"theme": "Ugadi New Beginnings", "offer_tag": "Ugadi Price Lock", "offer_code": "ugadi appraisal price lock", "headline": "Ugadi Price Lock Before April Revision", "cta": "Lock Price Now", "months_ago": 8, "palette": ("#365314", "#65a30d", "#bef264")},
    {"theme": "Sankranti NRI Homecoming", "offer_tag": "NRI Special", "offer_code": "sankranti nri pongal", "headline": "Sankranti NRI Showcase — Guaranteed Rental", "cta": "Book NRI Tour", "months_ago": 11, "palette": ("#172554", "#1d4ed8", "#93c5fd")},
    {"theme": "New Year Price Freeze", "offer_tag": "Price Lock", "offer_code": "new year price freeze", "headline": "Beat 2026 Price Hike — Lock Today's Rate", "cta": "Freeze Rate", "months_ago": 12, "palette": ("#09090b", "#3f3f46", "#eab308")},
    {"theme": "Valentine Couple Upgrade", "offer_tag": "Couple Upgrade", "offer_code": "valentine couple upgrade", "headline": "Gift Your Family a Sky-Deck 3BHK", "cta": "Schedule Couple Tour", "months_ago": 10, "palette": ("#4c0519", "#e11d48", "#fda4af")},
    {"theme": "Akshaya Tritiya Gold Offer", "offer_tag": "Festive Gold Coin", "offer_code": "akshaya tritiya gold", "headline": "Akshaya Tritiya: Assured Gold + Modular Kitchen", "cta": "Book Auspiciously", "months_ago": 7, "palette": ("#422006", "#b45309", "#fde047")},
    {"theme": "Independence Freedom Plan", "offer_tag": "Spot Booking Cashback", "offer_code": "independence august cashback", "headline": "Freedom From Rent — ₹4L Spot Discount", "cta": "Claim Spot Off", "months_ago": 4, "palette": ("#0f172a", "#059669", "#f97316")},
    {"theme": "Bonalu Hyderabad Pride", "offer_tag": "Local Pride Offer", "offer_code": "bonalu hyderabad local", "headline": "Hyderabad's Fastest-Growing Corridor Homes", "cta": "Explore Project", "months_ago": 5, "palette": ("#3b0764", "#7e22ce", "#e879f9")},

    # --- Lifestyle, Amenities & Architecture Themes (30+ more = 55 total) ---
    {"theme": "Skyline Infinity Pool Living", "offer_tag": "Clubhouse Free Membership", "offer_code": "clubhouse free infinity pool", "headline": "50,000 Sq.Ft Clubhouse Included Free", "cta": "View Amenities", "months_ago": 2, "palette": ("#082f49", "#0369a1", "#38bdf8")},
    {"theme": "Biophilic 80% Open Greens", "offer_tag": "Early Bird Pre-Launch", "offer_code": "biophilic green open space", "headline": "80% Open Landscapes • Breathe Pure", "cta": "Walk The Greens", "months_ago": 3, "palette": ("#052e16", "#15803d", "#86efac")},
    {"theme": "EV-Ready Smart Homes", "offer_tag": "Smart Home Upgrade", "offer_code": "ev smart home automation", "headline": "Free Home Automation + EV Charging Bay", "cta": "See Smart Demo", "months_ago": 4, "palette": ("#0f172a", "#0891b2", "#22d3ee")},
    {"theme": "ORR 5-Min Commute Advantage", "offer_tag": "Spot Booking Cashback", "offer_code": "orr commute financial district", "headline": "5 Mins to ORR • 15 Mins to Financial District", "cta": "Check Route Map", "months_ago": 1, "palette": ("#1e293b", "#334155", "#38bdf8")},
    {"theme": "Corner Vastu-Compliant 3BHK", "offer_tag": "Free Modular Kitchen", "offer_code": "vastu corner 3bhk modular kitchen", "headline": "100% Vastu Corner Units + Modular Kitchen", "cta": "View Floor Plan", "months_ago": 6, "palette": ("#3f2305", "#a16207", "#fde047")},
    {"theme": "Private Sky-Deck Residences", "offer_tag": "Early Bird Pre-Launch", "offer_code": "sky deck balcony luxury", "headline": "Wrap-Around Sky Decks Overlooking Lake", "cta": "Book Sky View", "months_ago": 5, "palette": ("#172554", "#1e40af", "#60a5fa")},
    {"theme": "Kids-First Car-Free Podium", "offer_tag": "Zero Maintenance 2 Yrs", "offer_code": "kids car free podium maintenance", "headline": "100% Vehicle-Free Podium + 2 Yrs Free Maint.", "cta": "Explore Campus", "months_ago": 7, "palette": ("#064e3b", "#0d9488", "#5eead4")},
    {"theme": "Co-Working Lounge & Pod", "offer_tag": "Furnished Upgrade", "offer_code": "coworking wfh furnished", "headline": "Work From Clubhouse Pods — Zero Commute", "cta": "Tour Co-Work Hub", "months_ago": 8, "palette": ("#1e1b4b", "#4338ca", "#818cf8")},
    {"theme": "Senior-Friendly Wellness Park", "offer_tag": "Zero Stamp Duty", "offer_code": "senior wellness park", "headline": "Reflexology Trails & 24x7 Care On-Site", "cta": "Book Family Visit", "months_ago": 9, "palette": ("#14532d", "#22c55e", "#bbf7d0")},
    {"theme": "Pet-Friendly Bark Park", "offer_tag": "Weekend Site Visit Bonus", "offer_code": "pet friendly park weekend", "headline": "Dedicated Pet Park & Grooming Zone", "cta": "Visit This Sunday", "months_ago": 10, "palette": ("#451a03", "#d97706", "#fcd34d")},
    {"theme": "High-Rental-Yield Studio & 2BHK", "offer_tag": "Rental Yield Guarantee", "offer_code": "rental yield investor 2bhk", "headline": "6.5% Expected Rental Yield Near IT Hub", "cta": "Get ROI Sheet", "months_ago": 3, "palette": ("#0f172a", "#0284c7", "#34d399")},
    {"theme": "Pre-Launch VIP Access", "offer_tag": "Early Bird Pre-Launch", "offer_code": "pre-launch vip early bird", "headline": "VIP Pre-Launch: Save ₹800/Sq.Ft Today", "cta": "Get VIP Pass", "months_ago": 11, "palette": ("#18181b", "#ca8a04", "#fef08a")},
    {"theme": "EOI Priority Allotment", "offer_tag": "Early Bird Pre-Launch", "offer_code": "eoi priority allotment", "headline": "Submit ₹1L Refundable EOI for Best Views", "cta": "Submit EOI", "months_ago": 4, "palette": ("#1e1b4b", "#7c3aed", "#c084fc")},
    {"theme": "Low-Density 4 Units Per Floor", "offer_tag": "Free Car Parking", "offer_code": "low density privacy parking", "headline": "Only 4 Residences Per Floor + 2 Free Parkings", "cta": "See Floor Matrix", "months_ago": 6, "palette": ("#0c4a6e", "#0369a1", "#7dd3fc")},
    {"theme": "IGBC Platinum Green Certified", "offer_tag": "Solar Savings Bonus", "offer_code": "igbc green certified solar", "headline": "30% Lower Power Bills With Solar Integration", "cta": "Download Green Spec", "months_ago": 9, "palette": ("#052e16", "#16a34a", "#86efac")},
    {"theme": "Lakefront Sunrise Towers", "offer_tag": "Floor Rise Waiver", "offer_code": "lakefront sunrise view", "headline": "Uninterrupted Lake Views From Every Living Room", "cta": "Book Sunrise Tour", "months_ago": 2, "palette": ("#0f172a", "#0ea5e9", "#fbbf24")},
    {"theme": "Villa-Sized 4BHK Simplex", "offer_tag": "Furnished Upgrade", "offer_code": "4bhk simplex villa sized", "headline": "3,200 Sq.Ft Simplexes — Luxury Without Stairs", "cta": "Request Private Tour", "months_ago": 5, "palette": ("#27272a", "#a16207", "#fde047")},
    {"theme": "Plotted Villa Community", "offer_tag": "Plot + Villa Combo", "offer_code": "plot villa gated community", "headline": "HMDA Approved Plots With Clubhouse Access", "cta": "Inspect Plot Map", "months_ago": 8, "palette": ("#14532d", "#15803d", "#4ade80")},
    {"theme": "School & Hospital 5-Min Zone", "offer_tag": "Family Relocation Bonus", "offer_code": "school hospital family", "headline": "Top International Schools Within 5 Minutes", "cta": "See Neighborhood", "months_ago": 10, "palette": ("#172554", "#2563eb", "#93c5fd")},
    {"theme": "Zero-Brokerage Direct Builder", "offer_tag": "Zero Brokerage", "offer_code": "zero brokerage direct builder", "headline": "Buy Direct From Builder — 0% Brokerage", "cta": "Talk to Advisor", "months_ago": 7, "palette": ("#0f172a", "#059669", "#6ee7b7")},
    {"theme": "Bank-Approved SBI & HDFC", "offer_tag": "Lowest Home Loan 8.35%", "offer_code": "sbi hdfc home loan", "headline": "Instant Loan Sanction at 8.35% Interest", "cta": "Check Loan Quote", "months_ago": 6, "palette": ("#1e293b", "#1d4ed8", "#60a5fa")},
    {"theme": "Referral Rewards ₹1 Lakh", "offer_tag": "Referral Bonus", "offer_code": "referral bonus 1 lakh", "headline": "Refer a Friend, Earn ₹1L Cashback Both Ways", "cta": "Refer Now", "months_ago": 4, "palette": ("#4c0519", "#be123c", "#fda4af")},
    {"theme": "Weekend Chauffeur Site Tour", "offer_tag": "Weekend Site Visit Bonus", "offer_code": "weekend chauffeur pickup", "headline": "Complimentary Cab Pickup for Weekend Site Visit", "cta": "Schedule Pickup", "months_ago": 3, "palette": ("#09090b", "#0284c7", "#38bdf8")},
    {"theme": "RERA Transparency First", "offer_tag": "Price Lock", "offer_code": "rera approved transparency", "headline": "100% RERA Approved • Construction On Schedule", "cta": "Verify RERA ID", "months_ago": 11, "palette": ("#064e3b", "#047857", "#34d399")},
    {"theme": "Rooftop Astronomy & Lounge", "offer_tag": "Clubhouse Free Membership", "offer_code": "rooftop lounge astronomy", "headline": "40th Floor Rooftop Lounge & Stargazing Deck", "cta": "Preview Skydeck", "months_ago": 5, "palette": ("#0f172a", "#4f46e5", "#c084fc")},
    {"theme": "Olympic Lap Pool & Spa", "offer_tag": "Clubhouse Free Membership", "offer_code": "olympic pool spa fitness", "headline": "Temperature-Controlled Pool & Holistic Spa", "cta": "Tour Wellness Club", "months_ago": 8, "palette": ("#083344", "#0891b2", "#67e8f9")},
    {"theme": "Upgrade From 2BHK to 3BHK", "offer_tag": "Spot Booking Cashback", "offer_code": "upgrade 2bhk 3bhk", "headline": "Pay 2BHK EMI, Live in a Spacious 3BHK", "cta": "Compare Plans", "months_ago": 2, "palette": ("#1e1b4b", "#6366f1", "#a5b4fc")},
    {"theme": "Zero Hidden Charges Promise", "offer_tag": "Zero Hidden Charges", "offer_code": "zero hidden charges all inclusive", "headline": "All-Inclusive Pricing — Zero Surprise Add-Ons", "cta": "Get Cost Sheet", "months_ago": 1, "palette": ("#052e16", "#16a34a", "#4ade80")},
    {"theme": "Cricket Net & Pickleball Arena", "offer_tag": "Sports Arena Free", "offer_code": "cricket pickleball sports", "headline": "Pro Pickleball Courts & Floodlit Cricket Nets", "cta": "Book Campus Tour", "months_ago": 7, "palette": ("#172554", "#0284c7", "#fbbf24")},
    {"theme": "Year-End Inventory Clearance", "offer_tag": "Spot Booking Cashback", "offer_code": "year end clearance final units", "headline": "Final 12 Units — Year-End Privileged Pricing", "cta": "Lock Final Unit", "months_ago": 12, "palette": ("#450a0a", "#b91c1c", "#fca5a5")},
]


def _get_conn() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = (
        [
            r"C:\Windows\Fonts\segoeuib.ttf",
            r"C:\Windows\Fonts\arialbd.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            r"C:\Windows\Fonts\segoeui.ttf",
            r"C:\Windows\Fonts\arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for path in candidates:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _render_creative_card(
    filepath: str,
    project: str,
    theme: str,
    offer_tag: str,
    headline: str,
    cta: str,
    launch_date: str,
    cpl: float,
    ctr: float,
    palette: Tuple[str, str, str],
) -> None:
    """Synthesize a crisp 640x640 visual ad creative card PNG."""
    bg_hex, accent_hex, hi_hex = palette
    w, h = 640, 640
    img = Image.new("RGB", (w, h), bg_hex)
    draw = ImageDraw.Draw(img)

    # Subtle geometric architectural backdrop
    draw.rectangle([0, 0, w, 12], fill=hi_hex)
    draw.ellipse([360, -80, 720, 280], outline=accent_hex, width=3)
    draw.ellipse([410, -30, 670, 230], outline=hi_hex, width=1)
    draw.rectangle([36, 460, w - 36, 462], fill=accent_hex)

    f_brand = _load_font(20, bold=True)
    f_badge = _load_font(22, bold=True)
    f_head = _load_font(40, bold=True)
    f_theme = _load_font(20, bold=False)
    f_meta = _load_font(17, bold=False)
    f_cta = _load_font(22, bold=True)

    # Top row: Project & Date
    draw.text((36, 36), f"{project.upper()}  •  RERA APPROVED", fill=hi_hex, font=f_brand)
    draw.text((36, 66), f"Campaign Launch: {launch_date}", fill="#cbd5e1", font=f_meta)

    # Offer Pill
    badge_text = offer_tag.upper()
    bw = min(568, max(220, len(badge_text) * 14 + 42))
    draw.rounded_rectangle([36, 118, 36 + bw, 166], radius=24, fill=accent_hex)
    draw.text((56, 129), badge_text, fill="#ffffff", font=f_badge)

    # Main Headline wrapped
    wrapped = textwrap.wrap(headline, width=24)[:3]
    y = 205
    for line in wrapped:
        draw.text((36, y), line, fill="#ffffff", font=f_head)
        y += 52

    # Theme subtitle
    draw.text((36, y + 16), f"Theme: {theme}", fill=hi_hex, font=f_theme)

    # Metrics strip
    draw.text(
        (36, 482),
        f"Avg CTR: {ctr:.2f}%   |   CPL: ₹{int(cpl):,}   |   EstateVoice Archive",
        fill="#e2e8f0",
        font=f_meta,
    )

    # CTA Button
    draw.rounded_rectangle([36, 535, 320, 595], radius=12, fill=hi_hex)
    draw.text((58, 551), f"{cta} →", fill="#0f172a", font=f_cta)

    img.save(filepath, format="PNG", optimize=True)


def ensure_creatives_archive_seeded() -> int:
    """Ensure at least 55 synthesized creatives spanning the last 12 months exist in DB & disk."""
    os.makedirs(ARCHIVE_DIR, exist_ok=True)
    with _get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS synthesized_creatives_archive (
                id TEXT PRIMARY KEY,
                project TEXT NOT NULL,
                theme TEXT NOT NULL,
                offer_tag TEXT NOT NULL,
                offer_code TEXT NOT NULL,
                headline TEXT NOT NULL,
                primary_text TEXT NOT NULL,
                cta TEXT NOT NULL,
                channel TEXT NOT NULL,
                format TEXT NOT NULL,
                launch_date TEXT NOT NULL,
                months_ago INTEGER NOT NULL,
                spend_inr REAL NOT NULL,
                leads INTEGER NOT NULL,
                cpl_inr REAL NOT NULL,
                ctr_pct REAL NOT NULL,
                roas REAL NOT NULL,
                image_filename TEXT NOT NULL,
                image_url TEXT NOT NULL,
                palette_json TEXT NOT NULL
            )
            """
        )
        count = conn.execute("SELECT COUNT(*) FROM synthesized_creatives_archive").fetchone()[0]
        if count >= len(THEMES_CATALOG):
            return int(count)

        rng = random.Random(2026)
        now = datetime(2026, 12, 4)

        for idx, item in enumerate(THEMES_CATALOG, start=1):
            cr_id = f"CR-2026-{idx:03d}"
            project = PROJECTS[(idx - 1) % len(PROJECTS)]
            channel = CHANNELS[(idx - 1) % len(CHANNELS)]
            fmt = FORMATS[(idx - 1) % len(FORMATS)]
            months_ago = int(item["months_ago"])
            launch_dt = now - timedelta(days=months_ago * 30 + rng.randint(0, 18))
            launch_date = launch_dt.strftime("%Y-%m-%d")

            spend = round(rng.uniform(85000, 460000), 0)
            cpl = round(rng.uniform(340, 890), 0)
            leads = max(45, int(spend / cpl))
            ctr = round(rng.uniform(1.35, 3.85), 2)
            roas = round(rng.uniform(3.2, 7.8), 1)
            filename = f"{cr_id.lower()}.png"
            filepath = os.path.join(ARCHIVE_DIR, filename)

            if not os.path.isfile(filepath):
                _render_creative_card(
                    filepath=filepath,
                    project=project,
                    theme=item["theme"],
                    offer_tag=item["offer_tag"],
                    headline=item["headline"],
                    cta=item["cta"],
                    launch_date=launch_date,
                    cpl=cpl,
                    ctr=ctr,
                    palette=item["palette"],
                )

            primary_text = (
                f"{item['headline']} at {project}. Limited-period {item['offer_tag']} campaign "
                f"launched {months_ago} month(s) ago ({launch_date}) on {channel}. "
                f"Delivered {leads} leads at ₹{int(cpl)} CPL and {ctr}% CTR."
            )

            conn.execute(
                """
                INSERT OR REPLACE INTO synthesized_creatives_archive
                (id, project, theme, offer_tag, offer_code, headline, primary_text, cta,
                 channel, format, launch_date, months_ago, spend_inr, leads, cpl_inr,
                 ctr_pct, roas, image_filename, image_url, palette_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cr_id,
                    project,
                    item["theme"],
                    item["offer_tag"],
                    item["offer_code"],
                    item["headline"],
                    primary_text,
                    item["cta"],
                    channel,
                    fmt,
                    launch_date,
                    months_ago,
                    spend,
                    leads,
                    cpl,
                    ctr,
                    roas,
                    filename,
                    f"/api/creatives/archive/{filename}",
                    json.dumps(item["palette"]),
                ),
            )
        conn.commit()
        return len(THEMES_CATALOG)


def search_creatives_archive(
    query: str = "",
    offer: Optional[str] = None,
    project: Optional[str] = None,
    months_back: Optional[int] = None,
    limit: int = 12,
) -> Dict[str, Any]:
    """Search the 1-year synthesized creatives archive by offer (e.g. 10:90), theme, project, or timeframe."""
    total_seeded = ensure_creatives_archive_seeded()
    with _get_conn() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM synthesized_creatives_archive ORDER BY months_ago ASC, ctr_pct DESC"
            ).fetchall()
        ]

    q_text = " ".join(x for x in [query or "", offer or ""] if x).strip().lower()
    # Normalize common phrasing like "10 90" -> "10:90"
    q_norm = q_text.replace("10 90", "10:90").replace("10-90", "10:90").replace("20 80", "20:80").replace("20-80", "20:80")

    # Stopwords that shouldn't filter out results
    stopwords = {
        "we", "ran", "offer", "offers", "in", "few", "months", "back", "ago", "fetch",
        "all", "those", "creative", "creatives", "give", "me", "here", "show", "find",
        "the", "a", "an", "of", "for", "from", "last", "year", "past", "please", "can", "you",
    }
    tokens = [t for t in q_norm.replace(",", " ").split() if t and t not in stopwords]

    filtered = []
    for r in rows:
        if project and project.lower() not in ("all", "portfolio", ""):
            if r["project"].lower() != project.lower():
                continue
        if months_back is not None and months_back > 0:
            if int(r["months_ago"]) > int(months_back):
                continue

        if tokens:
            haystack = " ".join(
                [
                    r["theme"],
                    r["offer_tag"],
                    r["offer_code"],
                    r["headline"],
                    r["primary_text"],
                    r["project"],
                    r["channel"],
                ]
            ).lower()
            score = sum(1 for t in tokens if t in haystack)
            if score == 0:
                continue
            r["_match_score"] = score
        else:
            r["_match_score"] = 1
        filtered.append(r)

    if tokens:
        filtered.sort(key=lambda x: (x["_match_score"], -x["months_ago"], x["ctr_pct"]), reverse=True)

    results = filtered[: max(1, min(limit, 55))]
    distinct_offers = sorted({r["offer_tag"] for r in rows})
    return {
        "query": q_text or "All Creatives (Last 12 Months)",
        "total_archive_count": total_seeded,
        "total_themes": total_seeded,
        "matched_count": len(filtered),
        "returned_count": len(results),
        "distinct_offers": distinct_offers,
        "creatives": results,
    }
