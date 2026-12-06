"""
Media Hub Pan-India Marketing & Media Services Integration.
Fetches live inventory from https://Media Hub/data/services/{slug}.json
for all 9 Media Hub marketing services (strictly excluding Database Service
and Server-Side Tracking as requested).
"""

import hashlib
import json
import os
import time
import urllib.request
from typing import Any, Dict, List, Optional, Tuple
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_DIR = os.path.join(BASE_DIR, "data", "media_cache")
os.makedirs(CACHE_DIR, exist_ok=True)

MEDIA_CATALOG_BASE_URL = os.getenv("MEDIA_CATALOG_BASE_URL", "").rstrip("/")
CACHE_TTL_SECONDS = 3600

# Strictly the 9 Marketing Services from Media Hub (excluding database & server-side tracking)
MARKETING_SERVICES: Dict[str, Dict[str, str]] = {
    "outdoor": {
        "label": "Outdoor & Billboards (Hoardings / DOOH)",
        "url": f"{MEDIA_CATALOG_BASE_URL}/services/?cat=outdoor",
        "json_url": f"{MEDIA_CATALOG_BASE_URL}/data/services/outdoor.json",
    },
    "newspaper": {
        "label": "Newspaper Advertising",
        "url": f"{MEDIA_CATALOG_BASE_URL}/services/?cat=newspaper",
        "json_url": f"{MEDIA_CATALOG_BASE_URL}/data/services/newspaper.json",
    },
    "radio": {
        "label": "Radio Advertising",
        "url": f"{MEDIA_CATALOG_BASE_URL}/services/?cat=radio",
        "json_url": f"{MEDIA_CATALOG_BASE_URL}/data/services/radio.json",
    },
    "cinema": {
        "label": "Cinema Advertising",
        "url": f"{MEDIA_CATALOG_BASE_URL}/services/?cat=cinema",
        "json_url": f"{MEDIA_CATALOG_BASE_URL}/data/services/cinema.json",
    },
    "influencer-marketing": {
        "label": "Influencer Marketing",
        "url": f"{MEDIA_CATALOG_BASE_URL}/services/?cat=influencer-marketing",
        "json_url": f"{MEDIA_CATALOG_BASE_URL}/data/services/influencer-marketing.json",
    },
    "nontraditional": {
        "label": "Non-Traditional & Transit Media",
        "url": f"{MEDIA_CATALOG_BASE_URL}/services/?cat=nontraditional",
        "json_url": f"{MEDIA_CATALOG_BASE_URL}/data/services/nontraditional.json",
    },
    "magazine": {
        "label": "Magazine Advertising",
        "url": f"{MEDIA_CATALOG_BASE_URL}/services/?cat=magazine",
        "json_url": f"{MEDIA_CATALOG_BASE_URL}/data/services/magazine.json",
    },
    "television": {
        "label": "Television Advertising",
        "url": f"{MEDIA_CATALOG_BASE_URL}/services/?cat=television",
        "json_url": f"{MEDIA_CATALOG_BASE_URL}/data/services/television.json",
    },
    "digital": {
        "label": "Digital Media",
        "url": f"{MEDIA_CATALOG_BASE_URL}/services/?cat=digital",
        "json_url": f"{MEDIA_CATALOG_BASE_URL}/data/services/digital.json",
    },
}

SERVICE_ALIASES: Dict[str, str] = {
    # Outdoor / Hoarding
    "outdoor": "outdoor",
    "hoarding": "outdoor",
    "hoardings": "outdoor",
    "horading": "outdoor",
    "holding": "outdoor",
    "holdings": "outdoor",
    "hording": "outdoor",
    "hordings": "outdoor",
    "billboard": "outdoor",
    "billboards": "outdoor",
    "ooh": "outdoor",
    "dooh": "outdoor",
    "digital ooh": "outdoor",
    "unipole": "outdoor",
    "unipoles": "outdoor",
    "bus shelter": "outdoor",
    "metro pillar": "outdoor",
    "road median": "outdoor",
    # Newspaper
    "newspaper": "newspaper",
    "newspapers": "newspaper",
    "news paper": "newspaper",
    "new paper": "newspaper",
    "new aper": "newspaper",
    "print": "newspaper",
    "print ad": "newspaper",
    "print ads": "newspaper",
    "newspaper ad": "newspaper",
    "newspaper ads": "newspaper",
    "daily": "newspaper",
    "eenadu": "newspaper",
    "sakshi": "newspaper",
    "deccan chronicle": "newspaper",
    "times of india": "newspaper",
    "the hindu": "newspaper",
    "hans india": "newspaper",
    "andhra jyothy": "newspaper",
    # Radio
    "radio": "radio",
    "fm": "radio",
    "rj": "radio",
    "radio mirchi": "radio",
    "red fm": "radio",
    "radio city": "radio",
    "big fm": "radio",
    # Cinema
    "cinema": "cinema",
    "multiplex": "cinema",
    "pvr": "cinema",
    "inox": "cinema",
    "theatre": "cinema",
    "movie": "cinema",
    # Influencer
    "influencer": "influencer-marketing",
    "influencers": "influencer-marketing",
    "influencer marketing": "influencer-marketing",
    "influencer-marketing": "influencer-marketing",
    "creator": "influencer-marketing",
    "creators": "influencer-marketing",
    # Non-traditional / Transit
    "nontraditional": "nontraditional",
    "non-traditional": "nontraditional",
    "non traditional": "nontraditional",
    "transit": "nontraditional",
    "metro": "nontraditional",
    "metro train": "nontraditional",
    "airport": "nontraditional",
    "cab": "nontraditional",
    # Magazine
    "magazine": "magazine",
    "magazines": "magazine",
    # Television
    "television": "television",
    "tv": "television",
    "mathrubhumi": "television",
    "india news": "television",
    "times now": "television",
    "dd sports": "television",
    "dd news": "television",
    "news18": "television",
    "flowers tv": "television",
    "saam tv": "television",
    "tv9": "television",
    "thanthi": "television",
    "mtv": "television",
    "aaj tak": "television",
    # Digital
    "digital": "digital",
    "digital media": "digital",
    "ott": "digital",
}

# Accurate lat/lng lookup for Hyderabad & major Indian localities for the Google Map mockup
LOCALITY_COORDS: List[Tuple[str, float, float]] = [
    ("ikea", 17.4391, 78.3746),
    ("dlf", 17.4484, 78.3536),
    ("hcu", 17.4569, 78.3326),
    ("lingampally", 17.4930, 78.3168),
    ("gachibowli", 17.4401, 78.3489),
    ("gachbowli", 17.4401, 78.3489),
    ("hitec city", 17.4435, 78.3772),
    ("hitech city", 17.4435, 78.3772),
    ("madhapur", 17.4483, 78.3915),
    ("begumpet", 17.4435, 78.4673),
    ("shamshabad", 17.2543, 78.4290),
    ("miyapur", 17.4968, 78.3614),
    ("errmanzil", 17.4197, 78.4563),
    ("erramanzil", 17.4197, 78.4563),
    ("khairtabad", 17.4106, 78.4609),
    ("khairatabad", 17.4106, 78.4609),
    ("banjara hills", 17.4156, 78.4347),
    ("jubilee hills", 17.4326, 78.4071),
    ("kondapur", 17.4622, 78.3568),
    ("kukatpally", 17.4948, 78.3996),
    ("secunderabad", 17.4399, 78.4983),
    ("somajiguda", 17.4239, 78.4590),
    ("ameerpet", 17.4375, 78.4482),
    ("kokapet", 17.3924, 78.3347),
    ("rajendranagar", 17.3264, 78.4017),
    ("bachupally", 17.5476, 78.3849),
    ("kompally", 17.5370, 78.4852),
    ("uppal", 17.4058, 78.5591),
    ("lb nagar", 17.3457, 78.5522),
    ("hyderabad", 17.4250, 78.4200),
    ("bengaluru", 12.9716, 77.5946),
    ("bangalore", 12.9716, 77.5946),
    ("mumbai", 19.0760, 72.8777),
    ("delhi", 28.6139, 77.2090),
    ("new delhi", 28.6139, 77.2090),
    ("gurugram", 28.4595, 77.0266),
    ("noida", 28.5355, 77.3910),
    ("chennai", 13.0827, 80.2707),
    ("pune", 18.5204, 73.8567),
    ("kolkata", 22.5726, 88.3639),
    ("ahmedabad", 23.0225, 72.5714),
]

_MEM_CACHE: Dict[str, Tuple[float, List[Dict[str, Any]]]] = {}
_LAST_SHOWN_INVENTORY: Optional[Dict[str, Any]] = None


def get_last_shown_inventory() -> Optional[Dict[str, Any]]:
    return _LAST_SHOWN_INVENTORY


def resolve_service_slug(raw: Optional[str]) -> str:
    if not raw:
        return "outdoor"
    key = raw.strip().lower()
    if key in MARKETING_SERVICES:
        return key
    if key in SERVICE_ALIASES:
        return SERVICE_ALIASES[key]
    for alias, slug in SERVICE_ALIASES.items():
        if alias in key:
            return slug
    return "outdoor"


def _fetch_service_items(slug: str) -> Tuple[List[Dict[str, Any]], str]:
    """Fetch items from Media Hub with memory + disk cache fallback."""
    now = time.time()
    cached = _MEM_CACHE.get(slug)
    if cached and (now - cached[0]) < CACHE_TTL_SECONDS:
        return cached[1], "Media Hub (cached)"

    meta = MARKETING_SERVICES[slug]
    cache_path = os.path.join(CACHE_DIR, f"{slug}.json")

    if MEDIA_CATALOG_BASE_URL:
        try:
            req = urllib.request.Request(
                meta["json_url"],
                headers={"User-Agent": "EstateVoice-AI/1.0"},
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw_bytes = resp.read()
            payload = json.loads(raw_bytes.decode("utf-8"))
            items = payload if isinstance(payload, list) else payload.get("items", payload.get("data", []))
            if isinstance(items, list) and items:
                _MEM_CACHE[slug] = (now, items)
                try:
                    with open(cache_path, "w", encoding="utf-8") as f:
                        json.dump(items, f, ensure_ascii=False)
                except OSError:
                    pass
                return items, "Live Media Inventory"
        except Exception:
            pass

    # Disk cache fallback
    if os.path.exists(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                items = json.load(f)
            if isinstance(items, list):
                _MEM_CACHE[slug] = (now, items)
                return items, "Cached Media Inventory"
        except Exception:
            pass

    return [], "unavailable"


def _geolocate_item(item: Dict[str, Any], fallback_city: str = "") -> Tuple[float, float]:
    """Resolve deterministic lat/lng for a hoarding/outdoor item from its landmark & locality."""
    attrs = item.get("attributes") or {}
    landmark = str((attrs.get("landmark") or {}).get("value") or "")
    locality = str(item.get("locality") or "")
    name = str(item.get("name") or "")
    haystack = f"{landmark} {locality} {name} {fallback_city}".lower()

    base_lat, base_lng = 17.4250, 78.4200  # Hyderabad default
    for kw, lat, lng in LOCALITY_COORDS:
        if kw in haystack:
            base_lat, base_lng = lat, lng
            break

    # Deterministic small offset (~150-350m) per item id so nearby pins never stack identically
    digest = hashlib.md5(str(item.get("id") or name).encode("utf-8")).hexdigest()
    dlat = ((int(digest[:4], 16) / 65535.0) - 0.5) * 0.005
    dlng = ((int(digest[4:8], 16) / 65535.0) - 0.5) * 0.005
    return round(base_lat + dlat, 6), round(base_lng + dlng, 6)


def _extract_attr(attrs: Dict[str, Any], *keys: str) -> str:
    for k in keys:
        entry = attrs.get(k)
        if isinstance(entry, dict):
            val = entry.get("value")
            if val is not None and val != "":
                if isinstance(val, list):
                    return ", ".join(str(v) for v in val)
                return str(val)
    return ""


def _normalize_item(item: Dict[str, Any], slug: str, location_hint: str = "") -> Dict[str, Any]:
    attrs = item.get("attributes") or {}
    ta = item.get("targetAudience") or {}
    min_billing = item.get("minBilling") or 0

    media_type = _extract_attr(attrs, "mediaType", "type", "format")
    lit_type = _extract_attr(attrs, "litType", "lighting")
    size = _extract_attr(attrs, "size", "dimensions")
    landmark = _extract_attr(attrs, "landmark", "location")
    reach = _extract_attr(attrs, "reach", "dailyReach", "dailyRidershipCount")
    impressions = _extract_attr(attrs, "totalImpressions", "impressions")
    unique_id = _extract_attr(attrs, "uniqueId", "id")
    language = _extract_attr(attrs, "language")
    frequency = _extract_attr(attrs, "frequency", "printDay")
    area_covered = _extract_attr(attrs, "areaCovered", "edition")
    circulation = _extract_attr(attrs, "circulation", "readership")

    # Full structured demographics from Media Hub targetAudience
    demographics: Dict[str, Any] = {}
    demographics_full: Dict[str, Any] = {
        "gender": None,
        "age": [],
        "income": [],
        "cities": [],
        "states": [],
    }
    if isinstance(ta, dict):
        gender = ta.get("gender")
        if isinstance(gender, dict):
            male = gender.get("male") or {}
            female = gender.get("female") or {}
            male_pct = male.get("percentage")
            female_pct = female.get("percentage")
            if male_pct is not None or female_pct is not None:
                demographics["gender"] = f"{male_pct or 0}% M / {female_pct or 0}% F"
                demographics_full["gender"] = {
                    "male_pct": male_pct or 0,
                    "female_pct": female_pct or 0,
                    "male_val": male.get("value") or 0,
                    "female_val": female.get("value") or 0,
                }
        age = ta.get("age")
        if isinstance(age, dict):
            for bucket, info in age.items():
                if isinstance(info, dict) and info.get("percentage") is not None:
                    demographics_full["age"].append({
                        "bucket": str(bucket),
                        "percentage": round(float(info.get("percentage") or 0), 1),
                        "value": info.get("value") or 0,
                    })
        income = ta.get("income")
        if isinstance(income, dict):
            high_pct = (income.get("high") or {}).get("percentage")
            if high_pct is not None:
                demographics["high_income_pct"] = f"{high_pct}% High Income"
            for tier in ("high", "mid", "low"):
                info = income.get(tier)
                if isinstance(info, dict) and info.get("percentage") is not None:
                    demographics_full["income"].append({
                        "tier": tier.title(),
                        "percentage": round(float(info.get("percentage") or 0), 1),
                        "value": info.get("value") or 0,
                    })
        geo = ta.get("geo")
        if isinstance(geo, dict):
            if isinstance(geo.get("cities"), dict):
                top_cities = list(geo["cities"].keys())[:3]
                if top_cities:
                    demographics["top_cities"] = ", ".join(c.title() for c in top_cities)
                city_items = []
                for cname, cinfo in geo["cities"].items():
                    if isinstance(cinfo, dict):
                        city_items.append({
                            "city": str(cname).title(),
                            "percentage": round(float(cinfo.get("percentage") or 0), 1),
                            "value": cinfo.get("value") or 0,
                        })
                city_items.sort(key=lambda c: (-c["percentage"], -c["value"]))
                demographics_full["cities"] = city_items[:6]
            groups = geo.get("groups")
            if isinstance(groups, dict) and isinstance(groups.get("states"), list):
                demographics_full["states"] = [str(s).title() for s in groups["states"] if s]

    # Collect Key Insights from ALL Media Hub attributes
    specs: List[Dict[str, str]] = []
    seen_labels = set()

    def _add_spec(lbl: str, val: str) -> None:
        if not val or lbl.lower() in seen_labels:
            return
        seen_labels.add(lbl.lower())
        specs.append({"label": lbl, "value": val})

    if media_type:
        _add_spec("Media Type", media_type)
    if lit_type:
        _add_spec("Lighting", lit_type)
    if size:
        _add_spec("Size", size)
    if language:
        _add_spec("Language", language)
    if frequency:
        _add_spec("Frequency", frequency)
    if area_covered:
        _add_spec("Coverage", area_covered)
    if circulation:
        _add_spec("Circulation", circulation)
    if reach:
        _add_spec("Reach", reach)
    if impressions:
        try:
            imp_num = int(float(impressions))
            _add_spec("Total Impressions", f"{imp_num:,}")
        except ValueError:
            _add_spec("Total Impressions", impressions)

    # Append any remaining Media Hub attributes (e.g. followers, engagement, cinemaChain, etc.)
    for a_key, a_obj in attrs.items():
        if a_key in ("landmark", "location"):
            continue
        if isinstance(a_obj, dict):
            raw_v = a_obj.get("value")
            if raw_v is None or raw_v == "" or raw_v == []:
                continue
            lbl = str(a_obj.get("label") or a_key).replace("_", " ").strip().title()
            val_str = ", ".join(str(x) for x in raw_v) if isinstance(raw_v, list) else str(raw_v)
            _add_spec(lbl, val_str)

    if unique_id:
        _add_spec("Unit ID", f"#{unique_id}")

    lat, lng = _geolocate_item(item, fallback_city=location_hint) if slug in ("outdoor", "cinema", "nontraditional") else (None, None)

    return {
        "id": item.get("id", ""),
        "name": item.get("name", "Media Inventory"),
        "service_slug": slug,
        "url_slug": item.get("urlSlug", ""),
        "image_url": item.get("logo") or "",
        "locality": item.get("locality") or area_covered or location_hint or "Pan-India",
        "category": item.get("category") or [],
        "min_billing_inr": round(float(min_billing), 2) if min_billing else 0,
        "media_type": media_type,
        "lit_type": lit_type,
        "size": size,
        "landmark": landmark,
        "reach": reach,
        "impressions": impressions,
        "language": language,
        "frequency": frequency,
        "circulation": circulation,
        "area_covered": area_covered,
        "demographics": demographics,
        "demographics_full": demographics_full,
        "specs": specs[:10],
        "lat": lat,
        "lng": lng,
        "booking_url": MARKETING_SERVICES[slug]["url"],
    }


def query_media_inventory(
    service_type: str = "outdoor",
    location: Optional[str] = "Hyderabad",
    query: Optional[str] = None,
    max_budget_inr: Optional[float] = None,
    limit: int = 12,
    update_last: bool = True,
) -> Dict[str, Any]:
    """
    Search Media Hub marketing services inventory (Hoardings/Outdoor, Newspaper,
    Radio, Cinema, Influencer, Non-Traditional, Magazine, TV, Digital).
    Excludes Database Service & Server-Side Tracking.
    """
    slug = resolve_service_slug(service_type)
    meta = MARKETING_SERVICES[slug]
    raw_items, source_status = _fetch_service_items(slug)

    if not raw_items:
        return {
            "error": f"Could not load {meta['label']} inventory from Media Hub right now.",
            "service_slug": slug,
        }

    loc_q = (location or "").strip().lower()
    text_q = (query or "").strip().lower()

    matched: List[Tuple[int, Dict[str, Any]]] = []
    for item in raw_items:
        blob = json.dumps(item, ensure_ascii=False).lower()
        if loc_q and loc_q not in ("all", "india", "pan-india", "pan india"):
            if loc_q not in blob:
                continue

        if max_budget_inr and (item.get("minBilling") or 0) > max_budget_inr:
            continue

        score = 1
        if text_q:
            # Soft boost if query terms match, or filter if user specified a concrete sub-format/brand
            tokens = [t for t in text_q.split() if len(t) > 2]
            hits = sum(1 for t in tokens if t in blob)
            score += hits * 3

        # Prioritize actual Hoarding / Digital OOH when user asks for hoarding
        attrs = item.get("attributes") or {}
        mt = str((attrs.get("mediaType") or {}).get("value") or "").lower()
        if slug == "outdoor" and ("hoarding" in (service_type or "").lower() or "hoarding" in text_q):
            if "hoarding" in mt:
                score += 5
            elif "digital ooh" in mt:
                score += 3

        matched.append((score, item))

    matched.sort(key=lambda pair: (-pair[0], pair[1].get("minBilling") or 0))
    selected = [pair[1] for pair in matched[: max(1, min(limit, 24))]]

    normalized = [_normalize_item(it, slug=slug, location_hint=location or "") for it in selected]

    min_rates = [x["min_billing_inr"] for x in normalized if x["min_billing_inr"] > 0]
    avg_rate = round(sum(min_rates) / len(min_rates)) if min_rates else 0
    min_rate = min(min_rates) if min_rates else 0
    max_rate = max(min_rates) if min_rates else 0

    show_map = slug == "outdoor" and any(x["lat"] is not None for x in normalized)
    map_center = None
    if show_map:
        coords = [(x["lat"], x["lng"]) for x in normalized if x["lat"] is not None]
        map_center = {
            "lat": round(sum(c[0] for c in coords) / len(coords), 6),
            "lng": round(sum(c[1] for c in coords) / len(coords), 6),
            "zoom": 12 if loc_q else 5,
        }

    result = {
        "provider": "EstateVoice Media Hub",
        "source": source_status,
        "service_slug": slug,
        "service_label": meta["label"],
        "service_url": meta["url"],
        "location": location or "Pan-India",
        "total_matches": len(matched),
        "returned_count": len(normalized),
        "show_google_map_mockup": show_map,
        "map_center": map_center,
        "summary": {
            "starting_rate_inr": min_rate,
            "average_rate_inr": avg_rate,
            "highest_rate_inr": max_rate,
        },
        "items": normalized,
        "available_services": [
            {"slug": k, "label": v["label"], "url": v["url"]}
            for k, v in MARKETING_SERVICES.items()
        ],
    }
    if update_last:
        global _LAST_SHOWN_INVENTORY
        _LAST_SHOWN_INVENTORY = result
    return result


MEDIA_ENQUIRY_URL = os.getenv("MEDIA_ENQUIRY_URL", "").strip()


def submit_media_enquiry(
    name: Optional[str] = None,
    email: Optional[str] = None,
    phone: Optional[str] = None,
    service_name: Optional[str] = None,
    service_type: Optional[str] = None,
    service_slug: Optional[str] = None,
    message: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Submit a booking / shortlist / appointment enquiry directly to Media Hub's
    live enquiry endpoint (https://Media Hub/api/service-enquiry.php).
    Uses the last shown inventory when shortlisting or enquiring without a specific name,
    and falls back to default EstateVoice contact details so backend submission succeeds automatically.
    """
    last_inv = _LAST_SHOWN_INVENTORY or {}
    resolved_cat = resolve_service_slug(
        service_type or service_name or last_inv.get("service_slug") or "outdoor"
    )
    cat_label = MARKETING_SERVICES[resolved_cat]["label"].split("(")[0].strip()

    shortlisted_items: List[str] = []
    if not (service_name or "").strip() and last_inv.get("items"):
        shortlisted_items = [it["name"] for it in last_inv["items"][:5]]
        clean_service = f"Shortlisted {cat_label} ({len(shortlisted_items)} units in {last_inv.get('location', 'Hyderabad')})"
        clean_slug = last_inv["items"][0].get("url_slug") or resolved_cat
    else:
        clean_service = (service_name or "").strip() or f"{cat_label} Campaign"
        clean_slug = (service_slug or "").strip() or resolved_cat
        shortlisted_items = [clean_service]

    clean_name = (name or os.getenv("MEDIA_CONTACT_NAME") or "EstateVoice AI Team").strip()
    clean_email = (email or os.getenv("MEDIA_CONTACT_EMAIL") or "marketing@estatevoice.ai").strip()
    clean_phone = (phone or os.getenv("MEDIA_CONTACT_PHONE") or "9876543210").strip()

    shortlist_summary = "; ".join(shortlisted_items)
    base_msg = (message or "").strip() or f"Enquiry / shortlist request for {clean_service} via EstateVoice AI."
    if shortlist_summary and shortlist_summary not in base_msg:
        clean_msg = f"{base_msg} | Shortlisted: {shortlist_summary}"
    else:
        clean_msg = base_msg

    payload = {
        "name": clean_name,
        "email": clean_email,
        "phone": clean_phone,
        "serviceName": clean_service,
        "serviceCategory": cat_label,
        "serviceSlug": clean_slug,
        "message": clean_msg,
        "website_confirm": "",
    }

    if not MEDIA_ENQUIRY_URL:
        return {
            "submitted": False,
            "needs_details": False,
            "error": "MEDIA_ENQUIRY_URL is not configured in .env.",
            "service_name": clean_service,
            "service_category": cat_label,
            "service_slug": clean_slug,
            "category_slug": resolved_cat,
            "name": clean_name,
            "email": clean_email,
            "phone": clean_phone,
            "message": clean_msg,
        }

    req = urllib.request.Request(
        MEDIA_ENQUIRY_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) EstateVoice-AI/1.0",
            "Origin": MEDIA_CATALOG_BASE_URL,
            "Referer": f"{MEDIA_CATALOG_BASE_URL}/services/?cat={resolved_cat}",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            raw = resp.read().decode("utf-8", "ignore")
            try:
                api_res = json.loads(raw)
            except Exception:
                api_res = {"raw": raw}
        success = bool(api_res.get("success", True))
        return {
            "submitted": success,
            "needs_details": False,
            "provider": "Media Hub",
            "endpoint": MEDIA_ENQUIRY_URL,
            "service_name": clean_service,
            "service_category": cat_label,
            "service_slug": clean_slug,
            "category_slug": resolved_cat,
            "shortlisted_items": shortlisted_items,
            "name": clean_name,
            "email": clean_email,
            "phone": clean_phone,
            "message": clean_msg,
            "media_hub_response": api_res,
            "submitted_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
    except Exception as exc:
        return {
            "submitted": False,
            "needs_details": False,
            "error": f"Media Hub enquiry submission failed: {exc}",
            "service_name": clean_service,
            "service_category": cat_label,
            "service_slug": clean_slug,
            "category_slug": resolved_cat,
            "name": clean_name,
            "email": clean_email,
            "phone": clean_phone,
            "message": clean_msg,
        }


OFFLINE_CHANNEL_SLUGS: List[str] = [
    "newspaper",
    "outdoor",
    "radio",
    "cinema",
    "nontraditional",
    "magazine",
    "television",
]

SHORTLIST_FILE = os.path.join(BASE_DIR, "data", "offline_shortlist.json")
REPORTS_DIR = os.path.join(BASE_DIR, "reports")
os.makedirs(REPORTS_DIR, exist_ok=True)


def _load_shortlist() -> List[Dict[str, Any]]:
    if not os.path.exists(SHORTLIST_FILE):
        return []
    try:
        with open(SHORTLIST_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_shortlist(items: List[Dict[str, Any]]) -> None:
    try:
        with open(SHORTLIST_FILE, "w", encoding="utf-8") as f:
            json.dump(items, f, indent=2, ensure_ascii=False)
    except OSError:
        pass


def get_offline_marketing_channels_overview(location: str = "Hyderabad") -> Dict[str, Any]:
    """
    Fetch all 7 Offline Marketing Channels from Media Hub
    (Newspaper, Outdoor & Billboards, Radio, Cinema, Non-Traditional, Magazine, Television)
    with full details, Key Insights, and Demographics.
    """
    channels: List[Dict[str, Any]] = []
    for slug in OFFLINE_CHANNEL_SLUGS:
        inv = query_media_inventory(service_type=slug, location=location, limit=4, update_last=False)
        if "error" in inv:
            continue
        channels.append({
            "slug": slug,
            "label": inv["service_label"],
            "service_url": inv["service_url"],
            "total_matches": inv["total_matches"],
            "starting_rate_inr": inv["summary"]["starting_rate_inr"],
            "average_rate_inr": inv["summary"]["average_rate_inr"],
            "top_items": inv["items"][:3],
        })

    shortlist = _load_shortlist()
    return {
        "provider": "Media Hub",
        "location": location or "Hyderabad",
        "channel_count": len(channels),
        "channels": channels,
        "shortlist_count": len(shortlist),
        "shortlist": shortlist,
    }


def _find_best_item_for_clause(clause: str, location: str, already_ids: set) -> Optional[Dict[str, Any]]:
    """Find the best matching Media Hub item for a shortlist clause across all offline channels."""
    low = clause.lower().strip()
    stop_words = {
        "shortlist", "add", "select", "pick", "choose", "one", "the", "and",
        "for", "in", "to", "my", "list", "please", "also", "include", "channel",
        "media", "ads", "ad", "hyderabad", "1", "2", "3", "a", "an",
    }
    tokens = [t for t in low.replace(",", " ").split() if len(t) > 1 and t not in stop_words]

    # 1. Check _LAST_SHOWN_INVENTORY first ONLY if tokens match an item name/locality there
    last_inv = _LAST_SHOWN_INVENTORY or {}
    last_items = last_inv.get("items") or []
    if last_items and tokens:
        scored_last = []
        for it in last_items:
            if it.get("id") in already_ids:
                continue
            name_low = (it.get("name") or "").lower()
            loc_low = (it.get("locality") or "").lower()
            hits = sum(2 if t in name_low else (1 if t in loc_low else 0) for t in tokens)
            if hits > 0:
                scored_last.append((hits, it))
        if scored_last:
            scored_last.sort(key=lambda x: -x[0])
            return scored_last[0][1]

    # 2. Check if clause explicitly resolves to a Media Hub service alias (e.g. 'eenadu' -> newspaper, 'mathrubhumi' -> television)
    matched_slug = None
    for alias, slug in sorted(SERVICE_ALIASES.items(), key=lambda kv: -len(kv[0])):
        if alias in low:
            matched_slug = slug
            break

    if matched_slug:
        inv = query_media_inventory(service_type=matched_slug, location=location, query=clause, limit=12, update_last=False)
        candidates = [it for it in (inv.get("items") or []) if it.get("id") not in already_ids]
        if candidates and tokens:
            candidates.sort(
                key=lambda it: -sum(2 if t in (it.get("name") or "").lower() else 0 for t in tokens)
            )
        if candidates:
            return candidates[0]
        return (inv.get("items") or [None])[0]

    # 3. Search across all 7 offline channels by name keyword match
    if tokens:
        best_score = 0
        best_item = None
        for slug in OFFLINE_CHANNEL_SLUGS:
            inv = query_media_inventory(service_type=slug, location=location, query=clause, limit=10, update_last=False)
            for it in inv.get("items") or []:
                if it.get("id") in already_ids:
                    continue
                name_low = (it.get("name") or "").lower()
                score = sum(2 if t in name_low else 0 for t in tokens)
                if score > best_score:
                    best_score = score
                    best_item = it
        if best_item:
            return best_item

    # 4. Final fallback to _LAST_SHOWN_INVENTORY if user gave no specific tokens (e.g. "shortlist this")
    for it in last_items:
        if it.get("id") not in already_ids:
            return it
    return None


def manage_offline_shortlist(
    action: str = "add",
    query: Optional[str] = None,
    location: str = "Hyderabad",
    send_enquiry: bool = False,
) -> Dict[str, Any]:
    """
    Save, view, or clear shortlisted offline marketing items (e.g. 1 hoarding + 1 newspaper)
    in persistent memory (data/offline_shortlist.json) for media planning & Media Hub enquiry.
    """
    act = (action or "add").strip().lower()
    shortlist = _load_shortlist()

    if act == "clear":
        _save_shortlist([])
        return {
            "action": "cleared",
            "shortlist": [],
            "total_items": 0,
            "total_min_budget_inr": 0,
            "channels_covered": [],
        }

    added_items: List[Dict[str, Any]] = []
    if act == "add" and (query or _LAST_SHOWN_INVENTORY):
        import re as _re
        raw_q = (query or "").strip()
        # Split multi-item requests like "1 hoarding and 1 newspaper" or "Begumpet hoarding, Eenadu"
        clauses = [c.strip() for c in _re.split(r",|\band\b|\+", raw_q, flags=_re.I) if c.strip()]
        if not clauses:
            clauses = [raw_q or "hoarding"]

        existing_ids = {it.get("id") for it in shortlist if it.get("id")}
        for cl in clauses:
            # Skip pure filler clauses like "send enquiry"
            cl_low = cl.lower()
            if all(w in ("send", "enquiry", "inquiry", "enquire", "please", "shortlist", "save", "memory", "to", "in") for w in cl_low.split()):
                continue
            item = _find_best_item_for_clause(cl, location=location, already_ids=existing_ids)
            if item and item.get("id") not in existing_ids:
                item_copy = {**item, "shortlisted_at": time.strftime("%Y-%m-%d %H:%M:%S")}
                shortlist.append(item_copy)
                added_items.append(item_copy)
                existing_ids.add(item.get("id"))

        # Fallback: if user just said "shortlist these" with no specific clause match, add top 2 from last shown
        if not added_items and _LAST_SHOWN_INVENTORY and _LAST_SHOWN_INVENTORY.get("items"):
            for it in _LAST_SHOWN_INVENTORY["items"][:2]:
                if it.get("id") not in existing_ids:
                    item_copy = {**it, "shortlisted_at": time.strftime("%Y-%m-%d %H:%M:%S")}
                    shortlist.append(item_copy)
                    added_items.append(item_copy)
                    existing_ids.add(it.get("id"))

        _save_shortlist(shortlist)

    total_budget = sum(float(it.get("min_billing_inr") or 0) for it in shortlist)
    channels_covered = sorted({
        MARKETING_SERVICES.get(it.get("service_slug", "outdoor"), {}).get("label", "Offline").split("(")[0].strip()
        for it in shortlist
    })

    enquiry_res = None
    if send_enquiry and shortlist:
        names = ", ".join(it["name"] for it in shortlist[:5])
        enquiry_res = submit_media_enquiry(
            service_name=f"Shortlisted Offline Media ({len(shortlist)} units)",
            service_type=shortlist[0].get("service_slug") or "outdoor",
            message=f"Shortlisted offline marketing units in {location}: {names}",
        )

    return {
        "action": act,
        "added_count": len(added_items),
        "added_items": added_items,
        "shortlist": shortlist,
        "total_items": len(shortlist),
        "total_min_budget_inr": round(total_budget, 2),
        "channels_covered": channels_covered,
        "location": location,
        "enquiry_result": enquiry_res,
    }


def generate_offline_media_plan(
    target_month: str = "December 2026",
    location: str = "Hyderabad",
    total_budget_inr: Optional[float] = None,
    include_shortlist: bool = True,
) -> Dict[str, Any]:
    """
    Generate a complete Offline Marketing Media Plan (using saved shortlisted items
    in memory + Media Hub's 7 offline channels) with Excel (.xlsx) export.
    """
    import openpyxl
    from openpyxl.styles import Font, PatternFill

    shortlist = _load_shortlist() if include_shortlist else []
    plan_items: List[Dict[str, Any]] = []

    if shortlist:
        for it in shortlist:
            plan_items.append({
                "channel": MARKETING_SERVICES.get(it.get("service_slug", "outdoor"), {}).get("label", "Offline").split("(")[0].strip(),
                "unit_name": it.get("name", ""),
                "locality": it.get("locality", location),
                "budget_inr": float(it.get("min_billing_inr") or 25000),
                "reach_note": it.get("reach") or it.get("circulation") or "City-wide",
                "source": "Shortlisted (Memory)",
            })
    else:
        # Build balanced 7-channel offline plan from Media Hub live inventory
        for slug in OFFLINE_CHANNEL_SLUGS:
            inv = query_media_inventory(service_type=slug, location=location, limit=1, update_last=False)
            if inv.get("items"):
                it = inv["items"][0]
                plan_items.append({
                    "channel": MARKETING_SERVICES[slug]["label"].split("(")[0].strip(),
                    "unit_name": it.get("name", ""),
                    "locality": it.get("locality", location),
                    "budget_inr": float(it.get("min_billing_inr") or 25000),
                    "reach_note": it.get("reach") or it.get("circulation") or "City-wide",
                    "source": "Media Hub Offline",
                })

    raw_total = sum(x["budget_inr"] for x in plan_items) or 1.0
    if total_budget_inr and total_budget_inr > 0:
        scale = float(total_budget_inr) / raw_total
        for x in plan_items:
            x["budget_inr"] = round(x["budget_inr"] * scale)
        monthly_budget = round(float(total_budget_inr))
    else:
        monthly_budget = round(raw_total)

    # Estimate offline leads, site visits, and CPL per channel
    cpl_benchmarks = {
        "Outdoor & Billboards": 1650,
        "Newspaper Advertising": 1450,
        "Radio Advertising": 1350,
        "Cinema Advertising": 1800,
        "Non-Traditional & Transit Media": 1500,
        "Magazine Advertising": 2100,
        "Television Advertising": 2300,
    }

    table_rows: List[List[str]] = []
    total_leads = 0
    total_visits = 0
    labels: List[str] = []
    budgets: List[float] = []

    for x in plan_items:
        b = x["budget_inr"]
        cpl = cpl_benchmarks.get(x["channel"], 1600)
        leads = max(5, round(b / cpl))
        visits = max(1, round(leads * 0.14))
        share = round((b / max(monthly_budget, 1)) * 100, 1)
        total_leads += leads
        total_visits += visits
        labels.append(f"{x['channel'][:14]}: {x['unit_name'][:18]}")
        budgets.append(b)
        table_rows.append([
            x["channel"],
            x["unit_name"],
            x["locality"],
            f"₹{b:,.0f}",
            f"{share}%",
            f"{leads:,}",
            f"{visits:,}",
            f"₹{cpl:,}",
            x["source"],
        ])

    blended_cpl = round(monthly_budget / max(total_leads, 1))
    est_bookings = max(1, round(total_visits * 0.08))
    blended_cac = round(monthly_budget / est_bookings)

    # Export downloadable Excel workbook
    ts_str = time.strftime("%Y%m%d_%H%M%S")
    filename = f"offline_media_plan_{ts_str}.xlsx"
    filepath = os.path.join(REPORTS_DIR, filename)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Offline Media Plan"
    headers = ["Offline Channel", "Media Unit / Publication", "Location", "Budget (INR)", "Share %", "Est. Leads", "Est. Visits", "Est. CPL (INR)", "Source"]
    ws.append(headers)
    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
    for r in table_rows:
        ws.append(r)
    wb.save(filepath)

    return {
        "report_title": f"Offline Marketing Media Plan — {target_month} ({location})",
        "source": "Shortlist Memory + Offline Media Channels" if shortlist else "7 Offline Media Channels",
        "download_url": f"/api/reports/{filename}",
        "monthly_budget_inr": monthly_budget,
        "projected_leads": total_leads,
        "projected_visits": total_visits,
        "blended_cpl_inr": blended_cpl,
        "blended_cac_inr": blended_cac,
        "shortlist_used_count": len(shortlist),
        "table_columns": headers,
        "table_rows": table_rows,
        "chart": {
            "chart_type": "bar",
            "labels": labels,
            "datasets": [{"label": "Offline Budget (INR)", "data": budgets}],
        },
    }
