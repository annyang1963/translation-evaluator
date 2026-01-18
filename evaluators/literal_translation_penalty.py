from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Literal, Optional, Sequence, Tuple

from evaluators.openai_json import call_json_schema


DoNotTranslateCategory = Literal[
    "brand",
    "product",
    "organization",
    "technical_term",
    "acronym",
    "code_identifier",
    "other",
]


@dataclass(frozen=True)
class PenaltyConfig:
    # Weight per violation, multiplied by (severity/5)
    w: float = 0.06
    # Hard cap for the total penalty so it doesn't dominate COMET
    p_max: float = 0.30


TERMS_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "do_not_translate": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "term": {"type": "string"},
                    "category": {
                        "type": "string",
                        "enum": [
                            "brand",
                            "product",
                            "organization",
                            "technical_term",
                            "acronym",
                            "code_identifier",
                            "other",
                        ],
                    },
                    "reason": {"type": "string"},
                },
                "required": ["term", "category", "reason"],
            },
        }
    },
    "required": ["do_not_translate"],
}


ADJUSTMENT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "results": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "index": {"type": "integer", "minimum": 0},
                    "violations": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "source_term": {"type": "string"},
                                "found_in_target": {"type": "string"},
                                "severity": {"type": "integer", "minimum": 1, "maximum": 5},
                                "reason": {"type": "string"},
                            },
                            "required": ["source_term", "found_in_target", "severity", "reason"],
                        },
                    },
                },
                "required": ["index", "violations"],
            },
        }
    },
    "required": ["results"],
}


def extract_do_not_translate_terms(
    *,
    sources: Sequence[str],
    target_language: str,
    model: str = "gpt-4.1-mini",
    max_terms: int = 60,
) -> List[Dict[str, str]]:
    """
    Pass 1: read the (whole) dataset content and propose a glossary of source terms
    that should remain in the source language (do-not-translate).

    Returns: list of {term, category, reason}
    """
    # Keep prompt size bounded: sample + dedupe.
    uniq: List[str] = []
    seen = set()
    for s in sources:
        s2 = (s or "").strip()
        if not s2:
            continue
        if s2 in seen:
            continue
        seen.add(s2)
        uniq.append(s2)
        if len(uniq) >= 200:
            break

    joined = "\n".join(f"- {x}" for x in uniq)

    system_prompt = f"""You are a terminology specialist for translation QA.
Your job is to extract a glossary of source terms that MUST NOT be translated into the target language.
Focus on brand names, product names, organization names, acronyms, code identifiers, and technical terms that should stay in English.
Do NOT include common words. Prefer multi-word proper nouns / distinctive terms.
Return ONLY the JSON that matches the schema."""
    user_prompt = f"""Target language: {target_language}

From the following source segments, extract up to {max_terms} terms that should stay in English (do-not-translate).
If unsure about a term, omit it.

SOURCE SEGMENTS:
{joined}"""

    out = call_json_schema(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        json_schema=TERMS_SCHEMA,
        model=model,
        max_output_tokens=2500,
        temperature=0.0,
    )

    terms = out.get("do_not_translate", [])
    # Enforce max_terms client-side too.
    return terms[:max_terms]


def compute_penalty(
    violations: Sequence[Dict[str, Any]],
    cfg: PenaltyConfig = PenaltyConfig(),
) -> float:
    total = 0.0
    for v in violations:
        sev = int(v.get("severity", 0))
        sev = max(1, min(5, sev))
        total += cfg.w * (sev / 5.0)
    return min(cfg.p_max, total)


def _chunk_indices(n: int, chunk_size: int) -> Iterable[Tuple[int, int]]:
    i = 0
    while i < n:
        j = min(n, i + chunk_size)
        yield i, j
        i = j


def judge_literal_translation_violations(
    *,
    sources: Sequence[str],
    translations: Sequence[str],
    target_language: str,
    do_not_translate_terms: Sequence[Dict[str, str]],
    model: str = "gpt-4.1-mini",
    batch_size: int = 25,
    cfg: PenaltyConfig = PenaltyConfig(),
) -> List[Dict[str, Any]]:
    """
    Pass 2: inspect each (source, translation) and detect:
    - do-not-translate terms that were translated anyway
    - other unnecessary literal/proper-noun translations (brands/products/etc.)

    Returns a list aligned with inputs:
      [{ "violations": [...], "penalty": float }, ...]
    """
    if len(sources) != len(translations):
        raise ValueError("sources and translations must have the same length")

    # Small glossary payload; keep the prompt short.
    glossary_terms = [t.get("term", "").strip() for t in do_not_translate_terms if t.get("term")]
    glossary_terms = [t for t in glossary_terms if t]
    glossary_json = json.dumps(glossary_terms[:200], ensure_ascii=False)

    system_prompt = f"""You are a strict translation QA judge.
Detect unnecessary literal translations, especially when proper nouns / brands / product terms should remain in English.
Use the provided do-not-translate glossary as high priority.
Only flag when you are confident the translation should have kept the source term in English.
Severity is 1-5 (5=critical). Return ONLY JSON that matches the schema."""

    results: List[Dict[str, Any]] = [{"violations": [], "penalty": 0.0} for _ in range(len(sources))]

    for start, end in _chunk_indices(len(sources), batch_size):
        items = []
        for i in range(start, end):
            items.append(
                {
                    "index": i,
                    "source": (sources[i] or "").strip(),
                    "translation": (translations[i] or "").strip(),
                }
            )

        user_prompt = f"""Target language: {target_language}
Do-not-translate glossary terms (keep in English): {glossary_json}

For each item, list violations where a source term that should stay in English was translated, or where other proper nouns/brands were unnecessarily translated literally.
If no issues, return an empty violations list.

ITEMS:
{json.dumps(items, ensure_ascii=False)}"""

        out = call_json_schema(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            json_schema=ADJUSTMENT_SCHEMA,
            model=model,
            max_output_tokens=3500,
            temperature=0.0,
        )

        for r in out.get("results", []):
            idx = int(r["index"])
            viols = r.get("violations", []) or []
            penalty = compute_penalty(viols, cfg=cfg)
            results[idx] = {"violations": viols, "penalty": penalty}

    return results


