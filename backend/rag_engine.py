"""
Local RAG Engine over Real Estate Competitor Brochures (`data/brochures/*.pdf`).
Uses `pypdf` for text extraction and scikit-learn TF-IDF + cosine similarity
for sub-second semantic/keyword retrieval across 100+ brochure PDFs.
"""

import os
import re
from typing import Any, Dict, List, Optional
import pypdf
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .project_aliases import mask_project_names

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BROCHURES_DIR = os.path.join(BASE_DIR, "data", "brochures")

_INDEX_CACHE: Dict[str, Any] = {
    "file_count": 0,
    "docs": [],
    "vectorizer": None,
    "matrix": None,
}


def _extract_pdf_text(path: str) -> str:
    try:
        reader = pypdf.PdfReader(path)
        parts = []
        for page in reader.pages:
            txt = page.extract_text() or ""
            if txt.strip():
                parts.append(txt)
        return "\n".join(parts)
    except Exception:
        return ""


def _parse_metadata(filename: str, text: str) -> Dict[str, str]:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    title = lines[0] if lines else filename
    builder = ""
    location = ""
    price = ""
    rera = ""
    possession = ""

    for ln in lines[:12]:
        if "Builder:" in ln:
            builder = ln.split("Builder:", 1)[1].split("|")[0].strip()
        if "Micro-Market:" in ln:
            location = ln.split("Micro-Market:", 1)[1].split("|")[0].strip()
        if "TS-RERA Registration:" in ln:
            rera = ln.split("TS-RERA Registration:", 1)[1].split("|")[0].strip()
        if "Expected Possession:" in ln:
            possession = ln.split("Expected Possession:", 1)[1].strip()
        if "Base Price:" in ln and not price:
            price = ln.split("Base Price:", 1)[1].split("(")[0].strip()

    if not price:
        m = re.search(r"Rs\.\s*[\d,]+\s*per\s*sq\.ft\.", text, re.I)
        if m:
            price = m.group(0)

    return {
        "title": mask_project_names(title.replace(" Brochure", "")),
        "builder": builder or "Competitor Developer",
        "location": location or "Hyderabad",
        "price_sqft": price or "On Request",
        "rera_id": rera or "N/A",
        "possession": possession or "N/A",
    }


def _ensure_index(force: bool = False) -> None:
    os.makedirs(BROCHURES_DIR, exist_ok=True)
    files = sorted(
        f for f in os.listdir(BROCHURES_DIR)
        if f.lower().endswith((".pdf", ".txt", ".md"))
    )
    if not force and _INDEX_CACHE["vectorizer"] is not None and _INDEX_CACHE["file_count"] == len(files):
        return

    docs: List[Dict[str, Any]] = []
    corpus: List[str] = []
    for fname in files:
        fpath = os.path.join(BROCHURES_DIR, fname)
        if fname.lower().endswith(".pdf"):
            raw_text = _extract_pdf_text(fpath)
        else:
            with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                raw_text = f.read()
        if not raw_text.strip():
            continue
        meta = _parse_metadata(fname, raw_text)
        docs.append({
            "filename": fname,
            "text": mask_project_names(raw_text),
            **meta,
        })
        corpus.append(raw_text)

    if not corpus:
        _INDEX_CACHE.update({"file_count": 0, "docs": [], "vectorizer": None, "matrix": None})
        return

    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), max_features=12000)
    matrix = vectorizer.fit_transform(corpus)
    _INDEX_CACHE.update({
        "file_count": len(files),
        "docs": docs,
        "vectorizer": vectorizer,
        "matrix": matrix,
    })


def query_brochures_rag(query: str, top_k: int = 5) -> Dict[str, Any]:
    """Retrieves top matching competitor brochures from `data/brochures/` for any RAG question."""
    _ensure_index()
    docs = _INDEX_CACHE["docs"]
    if not docs:
        return {
            "query": query,
            "total_brochures": 0,
            "matches": [],
            "ui": {
                "title": "Competitor Brochure RAG",
                "subtitle": "No brochures found in data/brochures/",
                "table_columns": [],
                "table_rows": [],
                "text_output": "No brochure PDFs found in data/brochures/.",
            },
        }

    q_vec = _INDEX_CACHE["vectorizer"].transform([query])
    sims = cosine_similarity(q_vec, _INDEX_CACHE["matrix"]).flatten()

    # Boost exact substring matches on location/builder/bhk
    q_tokens = [t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) >= 2]
    scored = []
    for idx, base_sim in enumerate(sims):
        doc_low = docs[idx]["text"].lower()
        bonus = sum(0.06 for t in q_tokens if t in doc_low)
        scored.append((idx, float(base_sim) + bonus))

    scored.sort(key=lambda x: x[1], reverse=True)
    top_k = max(1, min(int(top_k or 5), 15))

    matches = []
    table_rows = []
    for idx, score in scored[:top_k]:
        d = docs[idx]
        # Extract relevant lines matching query tokens
        lines = [ln.strip() for ln in d["text"].splitlines() if ln.strip()]
        rel_lines = [
            ln for ln in lines
            if any(t in ln.lower() for t in q_tokens)
        ][:6]
        if not rel_lines:
            rel_lines = lines[:6]
        matches.append({
            "filename": d["filename"],
            "download_url": f"/api/brochures/{d['filename']}",
            "project": d["title"],
            "builder": d["builder"],
            "location": d["location"],
            "price_sqft": d["price_sqft"],
            "rera_id": d["rera_id"],
            "possession": d["possession"],
            "relevance_score": round(score, 3),
            "excerpts": rel_lines,
        })
        table_rows.append([
            d["title"][:34],
            d["builder"][:24],
            d["location"][:20],
            d["price_sqft"][:20],
            d["possession"][:14],
            d["rera_id"][:16],
        ])

    return {
        "query": query,
        "total_brochures": len(docs),
        "matches": matches,
        "ui": {
            "title": f"Competitor Brochure RAG ({len(docs)} PDFs Indexed)",
            "subtitle": f"Query: \"{query}\" • Top {len(matches)} matching brochures",
            "table_columns": ["Project", "Builder", "Location", "Price / Sq.Ft.", "Possession", "RERA ID"],
            "table_rows": table_rows,
            "downloads": [
                {"label": m["project"], "filename": m["filename"], "url": m["download_url"]}
                for m in matches
            ],
            "chart": None,
            "raw_count": len(docs),
        },
    }
