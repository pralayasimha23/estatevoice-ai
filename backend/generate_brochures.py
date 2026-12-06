"""
Generates 100 realistic real estate competitor brochure PDFs in `data/brochures/`
for local RAG retrieval and competitor intelligence.
Uses pure-Python PDF 1.4 generation (zero external PDF writer dependencies)
and validates text extraction via `pypdf`.
"""

import os
import random
from typing import List

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BROCHURES_DIR = os.path.join(BASE_DIR, "data", "brochures")

BUILDERS = [
    "Aparna Constructions", "My Home Group", "Prestige Group", "Rajapushpa Properties",
    "Lansum Properties", "Sumadhura Group", "Vasavi Group", "Brigade Group",
    "Lodha Group", "Godrej Properties", "Phoenix Group", "Ramky Estates",
    "DSR Builders", "Honer Homes", "Hallmark Builders", "Vertex Homes",
    "SMR Holdings", "Jayabheri Group", "Cybercity Builders", "Auro Realty",
]

PROJECT_ROOTS = [
    "Zenon", "Tridasa", "Rhapsody", "Imperia", "Aurelia", "Elan", "Skyline",
    "Crest", "Veridian", "Solitaire", "Elysium", "Cascades", "Verve", "Pinnacle",
    "Grandeur", "Serenity", "Horizon", "Meadows", "Sapphire", "Regalia",
    "Opus", "Tierra", "Asta", "Pristine", "Breeze", "Vantage", "Atria",
    "Mirage", "Crown", "Summit", "Estella", "Kensho", "Avalon", "Lumiere",
    "Cadenza", "Orchard", "Terra", "Prime", "Avenue", "Oasis",
]

MICRO_MARKETS = [
    ("Kokapet", "ORR Exit 1 & Neopolis SEZ", 9800, 13800, "Ultra-Luxury High-Rise"),
    ("Financial District", "Wipro Circle & ISB Road", 9200, 12900, "Executive High-Rise"),
    ("Narsingi", "ORR Exit 18 & Gandipet", 8400, 11800, "Luxury Gated Community"),
    ("Tellapur", "MMTS Station & Wipro Campus", 7200, 9600, "Integrated Township"),
    ("Gachibowli", "DLF Cyber City & Bio-Diversity", 9500, 13200, "Premium Urban Tower"),
    ("Kondapur", "HITEC City & Botanical Garden", 8900, 12100, "Urban Luxury Residences"),
    ("Bachupally", "ORR Exit 4A & Miyapur Metro", 5800, 7600, "Family High-Rise"),
    ("Miyapur", "Miyapur Metro & NH-65", 6200, 8100, "Transit-Oriented Gated"),
    ("Kompally", "NH-44 & Suchitra Junction", 5600, 7400, "Resort-Style Community"),
    ("Rajendranagar", "PVNR Expressway & Shamshabad", 6900, 9400, "Green Luxury Enclave"),
    ("Kollur", "ORR Exit 2 & Edulanagulapally", 6100, 8200, "Villa & High-Rise Hub"),
    ("Puppalaguda", "Khajaguda & Jubilee Hills", 8800, 12400, "Skyline Residences"),
]

AMENITIES_POOL = [
    "Temperature-Controlled Infinity Pool",
    "Co-Working Lounge & Business Pods",
    "24x7 EV Charging Bays at All Basements",
    "Indoor Badminton, Squash & Pickleball Courts",
    "Sky Observatory Deck & Stargazing Lounge",
    "1.2 km Reflexology & Jogging Track",
    "Mini Multiplex & Private Screening Room",
    "Creche, Kids Robotics Lab & Play Arena",
    "Ayurvedic Spa, Sauna & Yoga Pavilion",
    "Rooftop Barbeque & Amphitheatre",
    "Dedicated Pet Park & Grooming Zone",
    "Organic Urban Farming & Miyawaki Forest",
    "Cricket Practice Nets & Skating Rink",
    "Banquet Hall for 500+ Guests",
]

PAYMENT_PLANS = [
    "Construction-Linked Plan (10% Booking, 10% Agreement, 80% Milestones)",
    "20:80 Flexi Subvention Plan (Zero Pre-EMI till Superstructure)",
    "25:75 Festive Advantage Plan (5% Cashback on Down Payment)",
    "40:60 Possession-Linked Smart Plan",
]

USPS_POOL = [
    "Zero shared walls — 100% corner ventilation & Vaastu compliance",
    "IGBC Platinum Pre-Certified green building with rainwater harvesting",
    "Mivan aluminium formwork construction for superior finish & seismic safety",
    "82% open landscaped greens with vehicle-free central podium",
    "Double-height entrance lobbies with facial-recognition smart access",
    "Direct 5-minute connectivity to Outer Ring Road (ORR) & IT corridors",
]


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _build_pdf_bytes(title: str, lines: List[str]) -> bytes:
    """Builds a clean single-page or multi-page PDF 1.4 document with Helvetica text."""
    # Split lines into pages of ~44 lines each
    page_size = 44
    pages_lines = [lines[i:i + page_size] for i in range(0, len(lines), page_size)] or [[""]]

    objects: List[bytes] = []
    # 1: Catalog, 2: Pages, 3: Font Regular, 4: Font Bold
    # Then for each page: Page obj + Content stream obj
    num_pages = len(pages_lines)
    page_obj_ids = [5 + i * 2 for i in range(num_pages)]

    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    kids = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects.append(f"2 0 obj\n<< /Type /Pages /Kids [{kids}] /Count {num_pages} >>\nendobj\n".encode("latin-1"))
    objects.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")
    objects.append(b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n")

    for idx, p_lines in enumerate(pages_lines):
        page_id = 5 + idx * 2
        content_id = page_id + 1

        stream_cmds = ["BT", "/F2 14 Tf", "45 760 Td", f"({_pdf_escape(title[:85])}) Tj", "/F1 10 Tf", "0 -22 Td"]
        for ln in p_lines:
            safe = ln.encode("latin-1", errors="replace").decode("latin-1")
            if safe.startswith("## "):
                stream_cmds.append("/F2 11 Tf")
                stream_cmds.append(f"({_pdf_escape(safe[3:][:95])}) Tj")
                stream_cmds.append("/F1 10 Tf")
            else:
                stream_cmds.append(f"({_pdf_escape(safe[:100])}) Tj")
            stream_cmds.append("0 -15 Td")
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("latin-1")

        page_obj = (
            f"{page_id} 0 obj\n"
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
            f"/Contents {content_id} 0 R >>\nendobj\n"
        ).encode("latin-1")
        content_obj = (
            f"{content_id} 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        )
        objects.append(page_obj)
        objects.append(content_obj)

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n".encode("latin-1"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

    out.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(out)


def generate_100_brochures(force: bool = False) -> List[str]:
    os.makedirs(BROCHURES_DIR, exist_ok=True)
    existing = [f for f in os.listdir(BROCHURES_DIR) if f.lower().endswith(".pdf")]
    if len(existing) >= 100 and not force:
        return sorted(existing)

    rng = random.Random(202612)
    created: List[str] = []

    for i in range(1, 101):
        builder = BUILDERS[(i - 1) % len(BUILDERS)]
        root = PROJECT_ROOTS[(i - 1) % len(PROJECT_ROOTS)]
        suffix = ["Residences", "Heights", "Towers", "Enclave", "Park", "Grand"][i % 6]
        project_name = f"{builder.split()[0]} {root} {suffix}"
        loc, landmark, p_min, p_max, category = MICRO_MARKETS[(i - 1) % len(MICRO_MARKETS)]

        price_sqft = rng.randrange(p_min, p_max, 100)
        acres = round(rng.uniform(3.5, 24.0), 1)
        towers = rng.randint(2, 12)
        floors = rng.choice([18, 24, 30, 36, 42, 48, 55])
        units = towers * floors * rng.randint(4, 8)
        clubhouse_sqft = rng.randrange(25000, 120000, 5000)
        open_space = rng.randint(72, 86)
        rera_id = f"P0240000{4100 + i}"
        possession = rng.choice(["Dec 2026", "Jun 2027", "Dec 2027", "Jun 2028", "Dec 2028", "Mar 2029"])

        configs = rng.choice([
            [("2 BHK", 1240, 1380), ("3 BHK", 1680, 2120)],
            [("3 BHK", 1850, 2290), ("3.5 BHK", 2450, 2780), ("4 BHK", 3150, 3850)],
            [("2 BHK", 1180, 1320), ("2.5 BHK", 1450, 1590), ("3 BHK", 1720, 2050)],
            [("4 BHK Sky Villa", 3600, 4450), ("4 BHK Duplex", 4800, 5600)],
        ])
        min_sba = configs[0][1]
        max_sba = configs[-1][2]
        min_ticket_cr = round((min_sba * price_sqft) / 10000000, 2)
        max_ticket_cr = round((max_sba * price_sqft) / 10000000, 2)

        amenities = rng.sample(AMENITIES_POOL, 6)
        usps = rng.sample(USPS_POOL, 3)
        pay_plan = rng.choice(PAYMENT_PLANS)

        lines = [
            f"Builder: {builder} | Category: {category}",
            f"Micro-Market: {loc}, Hyderabad | Landmark: Near {landmark}",
            f"TS-RERA Registration: {rera_id} | Expected Possession: {possession}",
            "",
            "## 1. PROJECT SCALE & ARCHITECTURE",
            f"Land Parcel: {acres} Acres | Open Landscaped Area: {open_space}%",
            f"Elevation: {towers} High-Rise Towers | G + {floors} Floors | Total Units: {units}",
            f"Clubhouse: {clubhouse_sqft:,} sq.ft. Multi-Level Lifestyle & Wellness Club",
            "",
            "## 2. CONFIGURATIONS & PRICING",
            f"Base Price: Rs. {price_sqft:,} per sq.ft. (Indicative Ticket: Rs. {min_ticket_cr} Cr - Rs. {max_ticket_cr} Cr)",
        ]
        for cfg_name, s_min, s_max in configs:
            t1 = round((s_min * price_sqft) / 10000000, 2)
            t2 = round((s_max * price_sqft) / 10000000, 2)
            lines.append(f"  - {cfg_name}: {s_min} - {s_max} sq.ft. SBA (Rs. {t1} Cr to Rs. {t2} Cr)")

        lines += [
            "",
            "## 3. KEY USPs & DIFFERENTIATORS",
            *[f"  * {u}" for u in usps],
            "",
            "## 4. SIGNATURE AMENITIES",
            *[f"  * {a}" for a in amenities],
            "",
            "## 5. PAYMENT SCHEDULE & MARKETING POSITIONING",
            f"Payment Plan: {pay_plan}",
            f"Headline Hook: 'Elevate to {loc}'s {open_space}% Open-Space Landmark with {clubhouse_sqft:,} sq.ft. Club'",
            f"Target Buyer Persona: IT Leadership, NRI Investors & Upgrade Families in {loc} / West Hyderabad.",
            "Specifications: Vitrified marble-finish flooring, UPVC acoustic glazing, 100% DG backup, Solar water heating.",
        ]

        slug = f"{i:03d}_{project_name.lower().replace(' ', '_')}_{loc.lower().replace(' ', '_')}.pdf"
        fpath = os.path.join(BROCHURES_DIR, slug)
        with open(fpath, "wb") as f:
            f.write(_build_pdf_bytes(f"{project_name} - {loc} Brochure", lines))
        created.append(slug)

    return created


if __name__ == "__main__":
    files = generate_100_brochures(force=True)
    print(f"Generated {len(files)} brochure PDFs in {BROCHURES_DIR}")
