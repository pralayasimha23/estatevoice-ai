"""
OpenAdKit-aligned Creative Optimization Stack (`backend/openadkit_stack.py`).
Ports the core prompt-engineering, character-limit enforcement, banned-word linting,
structured Pydantic validation, and 5-lever media-buyer scoring from:
https://github.com/IamRamgarhia/OpenAdKit-Open-Source-AI-Marketing-Tool
"""

import re
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

META_LIMITS: Dict[str, int] = {
    "primary_above_fold": 125,
    "primary_max": 500,
    "headline_mobile": 27,
    "headline_desktop": 40,
    "description": 27,
}

BANNED_WORDS: Dict[str, List[str]] = {
    "vague_verbs": [
        "streamline", "optimize", "innovative", "utilize",
        "facilitate", "leverage", "synergy", "transform",
    ],
    "hedge_words": ["almost", "very", "really", "quite", "somewhat", "pretty", "fairly"],
    "weak_ctas": ["Submit", "Sign Up", "Learn More", "Click Here", "Get Started", "Continue"],
    "superlatives_without_proof": [
        "best", "#1", "leading", "world-class", "cutting-edge", "revolutionary",
    ],
}


class CreativeVariant(BaseModel):
    label: str = "A"
    angle: str = "desire"
    headline: str
    sub_hook: str = ""
    description: str = ""
    primary_text: str
    cta: str = "Book Site Visit"
    usp_pills: List[str] = Field(default_factory=list)
    offer_badge: str = "LIMITED UNITS"
    communication_angle: str = ""


class CreativeBundle(BaseModel):
    variants: List[CreativeVariant] = Field(default_factory=list)
    visual_prompt: str = ""
    negative_prompt: str = "logos, watermarks, distorted architecture, busy text overlays, blurry faces"
    audience_hint: str = ""


class LeverScore(BaseModel):
    score: float = 7.5
    reason: str = ""


class CreativeScoreResult(BaseModel):
    overall_score: float = 7.5
    tier: Literal["scale", "iterate", "rewrite", "kill"] = "iterate"
    scores: Dict[str, LeverScore] = Field(default_factory=dict)
    top_3_fixes: List[Dict[str, str]] = Field(default_factory=list)
    predicted_ctr_band: str = "directional: 1.1-1.8% on Meta Feed"
    honest_verdict: str = ""


def lint_ad_copy(variant: Dict[str, Any]) -> Dict[str, Any]:
    """
    Deterministic OpenAdKit char-count & banned-word validator.
    Checks Meta placement limits and flags vague verbs, hedge words, weak CTAs,
    and unsupported superlatives.
    """
    primary = (variant.get("primary_text") or "").strip()
    headline = (variant.get("headline") or "").strip()
    description = (variant.get("description") or "").strip()
    cta = (variant.get("cta") or "").strip()

    char_counts = {
        "primary": len(primary),
        "headline": len(headline),
        "description": len(description),
    }
    char_status = {
        "primary_above_fold": "ok" if char_counts["primary"] <= META_LIMITS["primary_above_fold"] else "over_fold",
        "primary_max": "ok" if char_counts["primary"] <= META_LIMITS["primary_max"] else "over",
        "headline": "ok" if char_counts["headline"] <= META_LIMITS["headline_desktop"] else "over",
        "headline_mobile": "ok" if char_counts["headline"] <= META_LIMITS["headline_mobile"] else "over_mobile",
        "description": "ok" if char_counts["description"] <= META_LIMITS["description"] else "over",
    }

    combined = f"{headline} {primary} {description}".lower()
    warnings: List[str] = []
    for category, words in BANNED_WORDS.items():
        if category == "weak_ctas":
            if any(cta.lower() == w.lower() for w in words):
                warnings.append(f"weak_cta: '{cta}'")
            continue
        for w in words:
            if re.search(rf"\b{re.escape(w.lower())}\b", combined):
                warnings.append(f"{category}: '{w}'")

    return {
        "char_counts": char_counts,
        "char_status": char_status,
        "limits": META_LIMITS,
        "banned_word_hits": warnings,
        "clean": len(warnings) == 0 and char_status["headline"] == "ok" and char_status["primary_max"] == "ok",
    }


def build_openadkit_creative_prompt(
    target_project: str,
    platform: str,
    communication_goal: Optional[str],
    inspiration_summary: str,
) -> str:
    """
    Builds an OpenAdKit-style multi-variant creative generation prompt with
    char-limit enforcement, anti-fabrication, and banned-word guardrails.
    """
    banned_list = (
        f"Vague verbs: {', '.join(BANNED_WORDS['vague_verbs'])}\n"
        f"Hedge words: {', '.join(BANNED_WORDS['hedge_words'])}\n"
        f"Generic weak CTAs: {', '.join(BANNED_WORDS['weak_ctas'])}\n"
        f"Unverified superlatives: {', '.join(BANNED_WORDS['superlatives_without_proof'])}"
    )
    return f"""You are an elite Indian real estate performance creative director using the OpenAdKit optimization stack.
Target Project Codename: {target_project} (NEVER use any legacy/official name; ONLY use {target_project}).
Platform: {platform}
User Communication Direction: {communication_goal or "High-converting luxury lifestyle + ROI investment hook"}

Top Competitor Long-Run Creative / Market Benchmark:
{inspiration_summary}

PLATFORM SPECS (strictly enforce):
- headline: <= {META_LIMITS['headline_mobile']} chars ideal (max {META_LIMITS['headline_desktop']} chars)
- primary_text: front-load the scroll-stopping hook in the first {META_LIMITS['primary_above_fold']} chars (max {META_LIMITS['primary_max']} chars)
- description: <= {META_LIMITS['description']} chars

ANTI-FABRICATION & HONESTY RULES:
- Never fabricate customer quotes, awards, fake countdowns, or unverified stats.
- Every number/claim must come from the benchmark/brief or be framed concretely.

WORDS TO AVOID (banned):
{banned_list}

GENERATE 3 angle-distinct variants for {target_project}:
- Variant A ("pain"): Pain-point lead (commute, cramped living, rent trap, delayed possession)
- Variant B ("desire"): Desire / aspiration lead (skyline views, open greens, clubhouse lifestyle)
- Variant C ("proof"): Concrete specificity lead (exact connectivity, open-space %, floorplan / investment logic)

Also generate:
- "visual_prompt": OpenAdKit image-enhancement direction specifying camera/shot (35mm architectural wide, eye-level), lighting (golden hour), style (editorial luxury real estate), and clean negative space at bottom for typography.
- "negative_prompt": what to exclude (existing text, logos, watermarks, busy foreground).
- "audience_hint": 1-sentence targeting recommendation for {platform}.

Return ONLY valid JSON:
{{
  "variants": [
    {{
      "label": "A",
      "angle": "pain",
      "headline": "punchy <=40 char banner headline",
      "sub_hook": "1 crisp line with offer/location hook",
      "description": "<=27 char link description",
      "primary_text": "2-3 line ad copy (hook in first 125 chars)",
      "cta": "action-oriented CTA (e.g. Book Private Tour)",
      "usp_pills": ["badge 1", "badge 2", "badge 3"],
      "offer_badge": "2-3 word top-right badge",
      "communication_angle": "1 sentence explaining the psychological hook"
    }}
  ],
  "visual_prompt": "string",
  "negative_prompt": "string",
  "audience_hint": "string"
}}"""


def build_openadkit_score_prompt(
    platform: str,
    target_project: str,
    variant: Dict[str, Any],
) -> str:
    """
    OpenAdKit Creative Scorer prompt (`creative-score.ts`):
    5 weighted levers -> overall_score + tier (scale/iterate/rewrite/kill) + top_3_fixes.
    """
    ad_copy = (
        f"Headline: {variant.get('headline', '')}\n"
        f"Sub-hook: {variant.get('sub_hook', '')}\n"
        f"Primary Text: {variant.get('primary_text', '')}\n"
        f"CTA: {variant.get('cta', '')}"
    )
    return f"""Score this Indian real estate ad creative as a senior performance media buyer would. No flattery — score honestly.

PLATFORM: {platform}
PROJECT: {target_project}

AD COPY:
\"\"\"
{ad_copy}
\"\"\"

Score 0-10 on each lever with a concise 1-sentence reason:
1. hook_strength (weight 30%): Does the first line stop the scroll?
2. specificity (weight 20%): Concrete numbers, locations, or verifiable details vs vague adjectives?
3. urgency (weight 15%): Real scarcity/timing without fake countdown energy?
4. brand_fit (weight 15%): Sounds like a premium real estate developer vs generic AI copy?
5. conversion_potential (weight 20%): Clear action-oriented CTA & next step?

Compute overall_score = 0.30*hook + 0.20*specificity + 0.15*urgency + 0.15*brand_fit + 0.20*conversion.
Classify tier:
- >= 8.5 -> "scale"
- 7.0 - 8.4 -> "iterate"
- 5.5 - 6.9 -> "rewrite"
- < 5.5 -> "kill"

Return ONLY valid JSON:
{{
  "overall_score": 0.0,
  "tier": "scale|iterate|rewrite|kill",
  "scores": {{
    "hook_strength": {{"score": 0.0, "reason": "string"}},
    "specificity": {{"score": 0.0, "reason": "string"}},
    "urgency": {{"score": 0.0, "reason": "string"}},
    "brand_fit": {{"score": 0.0, "reason": "string"}},
    "conversion_potential": {{"score": 0.0, "reason": "string"}}
  }},
  "top_3_fixes": [
    {{"lever": "string", "exact_phrase_to_change": "string", "replacement": "string", "expected_lift": "string"}}
  ],
  "predicted_ctr_band": "directional: X.X-Y.Y% on {platform}",
  "honest_verdict": "2-sentence verdict"
}}"""
