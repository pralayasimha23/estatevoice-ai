"""
RERA & Meta Special Ad Category (Housing) Compliance Guardrail.
Audits ad copy, WhatsApp templates, and creative messaging for regulatory
and platform-policy risks before publishing.
"""

import re
from typing import Any, Dict, List


RERA_PROHIBITED_TERMS = [
    ("assured return", "Avoid 'assured return' — prohibited under RERA & SEBI guidelines."),
    ("guaranteed return", "Avoid 'guaranteed return' — prohibited under RERA Section 12."),
    ("100% appreciation", "Avoid absolute appreciation guarantees under RERA."),
    ("zero risk", "Avoid 'zero risk' investment claims."),
    ("risk-free", "Avoid 'risk-free' investment claims."),
]

META_HOUSING_PROHIBITED_TERMS = [
    ("bachelors only", "Meta Housing Policy prohibits marital/family-status exclusion."),
    ("married couples only", "Meta Housing Policy prohibits family-status targeting."),
    ("only for hindus", "Meta Housing Policy prohibits religious exclusion."),
    ("only for christians", "Meta Housing Policy prohibits religious exclusion."),
    ("only for muslims", "Meta Housing Policy prohibits religious exclusion."),
    ("young professionals only", "Meta Housing Policy prohibits age-based housing exclusion."),
]


def check_ad_compliance(text: str, project: str = "") -> Dict[str, Any]:
    """
    Runs deterministic RERA + Meta Housing Policy checks on marketing copy.
    Returns compliance status, score (0-100), badge label, and any warnings.
    """
    raw = (text or "").strip()
    low = raw.lower()
    warnings: List[str] = []

    for term, reason in RERA_PROHIBITED_TERMS:
        if term in low:
            warnings.append(f"RERA Risk ({term}): {reason}")

    for term, reason in META_HOUSING_PROHIBITED_TERMS:
        if term in low:
            warnings.append(f"Meta Housing Policy ({term}): {reason}")

    has_rera_mention = bool(re.search(r"\brera\b", low))
    if not has_rera_mention and len(raw) > 25:
        warnings.append("Missing explicit RERA registration / T&C disclaimer (recommended for Indian real estate ads).")

    score = max(40, 100 - len(warnings) * 18)
    compliant = len([w for w in warnings if "Risk" in w or "Policy" in w]) == 0

    return {
        "compliant": compliant,
        "score": score,
        "badge": "RERA & Meta Housing Verified" if compliant else "Needs Compliance Review",
        "warnings": warnings,
        "recommended_disclaimer": f"RERA Registered Project ({project or 'Portfolio'}) • T&C Apply.",
    }
