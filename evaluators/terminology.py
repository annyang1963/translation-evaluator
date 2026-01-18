"""
Terminology Consistency Evaluator using LLM.

This module evaluates terminology consistency in translations by:
1. Extracting terminology terms from source text (with KEEP/TRANSLATE policies)
2. Finding how each term was translated across all segments
3. Scoring consistency using HHI for TRANSLATE terms and binary compliance for KEEP terms

Term Policies:
    - KEEP: Terms that must remain in English (brand names, products, APIs)
    - TRANSLATE: Terms that should be translated but consistently

Scoring:
    - KEEP terms: Binary (1.0 if preserved, 0.0 if translated)
    - TRANSLATE terms: HHI (Herfindahl-Hirschman Index) for translation consistency

Final Score:
    TerminologyScore = 0.6 × ConsistencyScore + 0.4 × ComplianceScore

Requirements:
    - openai>=1.0.0
    - OPENAI_API_KEY environment variable

Usage:
    >>> from evaluators.terminology import evaluate_terminology
    >>> from evaluators.data_utils import load_excel, normalize_for_scoring
    >>> 
    >>> df = load_excel("translations.xlsx")
    >>> norm_df = normalize_for_scoring(df, default_language="Chinese-simplified")
    >>> results = evaluate_terminology(
    ...     source_segments=norm_df["src"].tolist(),
    ...     target_segments=norm_df["mt"].tolist(),
    ...     target_language="Chinese-simplified"
    ... )
    >>> print(f"Terminology Score: {results['terminology_score']:.2f}")
"""

from __future__ import annotations

import json
from collections import Counter
from typing import Any, Dict, List, Optional

from openai import OpenAI

# Default model
DEFAULT_MODEL = "gpt-5.2"


# =============================================================================
# JSON SCHEMAS FOR LLM STRUCTURED OUTPUT
# =============================================================================

TERMINOLOGY_EXTRACTION_SCHEMA = {
    "type": "object",
    "properties": {
        "terms": {
            "type": "array",
            "description": "List of extracted terminology terms with their translation policies",
            "items": {
                "type": "object",
                "properties": {
                    "term": {
                        "type": "string",
                        "description": "The terminology term as it appears in the source text"
                    },
                    "policy": {
                        "type": "string",
                        "enum": ["KEEP", "TRANSLATE"],
                        "description": "KEEP = must remain in English; TRANSLATE = should be translated consistently"
                    },
                    "reason": {
                        "type": "string",
                        "description": "Brief explanation for why this policy was chosen"
                    }
                },
                "required": ["term", "policy", "reason"],
                "additionalProperties": False
            }
        }
    },
    "required": ["terms"],
    "additionalProperties": False
}


TERM_TRANSLATION_SCHEMA = {
    "type": "object",
    "properties": {
        "translations": {
            "type": "array",
            "description": "List of ALL translation occurrences found",
            "items": {
                "type": "object",
                "properties": {
                    "segment_idx": {
                        "type": "integer",
                        "description": "Index of the segment"
                    },
                    "source_term": {
                        "type": "string",
                        "description": "The source term being searched"
                    },
                    "occurrence_num": {
                        "type": "integer",
                        "description": "Which occurrence (1, 2, etc.)"
                    },
                    "target_translation": {
                        "type": "string",
                        "description": "The exact translation found in target"
                    }
                },
                "required": ["segment_idx", "source_term", "occurrence_num", "target_translation"],
                "additionalProperties": False
            }
        }
    },
    "required": ["translations"],
    "additionalProperties": False
}


# =============================================================================
# SYSTEM PROMPTS
# =============================================================================

TERMINOLOGY_EXTRACTION_SYSTEM_PROMPT = """
You are a terminology specialist for translation quality assurance.

Your task is to extract **source-language terminology** from a document and assign a **translation policy** to each term.
These terms will be used to evaluate translation consistency and correctness in a target language.

You will be given:
- A source text (English)
- A target language

Your goal is high-precision terminology extraction. Missing a term is better than extracting a questionable one.

────────────────────────────────────────
TERMINOLOGY POLICIES
────────────────────────────────────────

**KEEP**
Terms that MUST remain in English and MUST NOT be translated into the target language:
- Brand, company, and organization names (e.g., "OpenAI", "Microsoft", "Adobe")
- Product names and product features (e.g., "ChatGPT", "Photoshop", "Firefly")
- Model names and versions (e.g., "GPT-4", "DALL·E", "Claude", "Gemini")
- Coined, trademarked, or marketing terms (e.g., "Agentic AI")
- API names, protocols, formats, and technical identifiers (e.g., "REST API", "JSON", "OAuth")
- Programming languages, frameworks, and libraries (e.g., "Python", "JavaScript", "React")
- UI labels or command names that should remain in English

**TRANSLATE**
Terms that SHOULD be translated into the target language, but MUST be translated consistently:
- Technical or scientific concepts with established equivalents in the target language
  (e.g., "machine learning", "neural network")
- Domain-specific terminology central to the document's subject matter
- Repeated key concepts where inconsistent translation would harm clarity or accuracy

────────────────────────────────────────
EXTRACTION RULES
────────────────────────────────────────

1. **High precision, low recall**
   - Only extract terms you are confident qualify as terminology.
   - If unsure whether a term deserves tracking, OMIT it.

2. **Exclude generic vocabulary**
   - Do NOT extract common nouns or generic technical words
     (e.g., "system", "user", "data", "process", "platform").

3. **Prefer full, specific expressions**
   - Prefer multi-word terms over single words when applicable.
   - Extract the most complete form as it appears in the source
     (e.g., "AI Agent" instead of "Agent").

4. **Preserve source form**
   - Preserve original casing, punctuation, and spacing exactly as in the source.
   - Do NOT normalize, rewrite, or translate the term.

5. **No fragmentation**
   - Do NOT split one concept into multiple overlapping terms
     (e.g., extract "REST API", not both "REST" and "API").

6. **Deduplicate**
   - Each unique term should appear only once in the output.

7. **Source-language only**
   - Output terms exactly as they appear in the source language, never in the target language.

────────────────────────────────────────
OUTPUT FORMAT
────────────────────────────────────────

Return a single JSON object following the JSON Schema.
Each item must contain:
- "term": string — exact source term
- "policy": "KEEP" or "TRANSLATE"
- "reason": short justification for the policy choice

Do NOT include any extra text, comments, or explanations outside the JSON Schema.
"""


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

def _extract_response_text(response) -> str:
    """
    Extract text from OpenAI response object.
    
    Handles different SDK versions that may structure responses differently.
    """
    # Try newer SDK convenience attribute
    text = getattr(response, "output_text", None)
    if text:
        return text.strip()
    
    # Walk structured response: output[].content[].text
    try:
        for item in getattr(response, "output", []) or []:
            for content in getattr(item, "content", []) or []:
                text = getattr(content, "text", None)
                if text:
                    return text.strip()
    except Exception:
        pass
    
    # Dump response for debugging
    try:
        dumped = response.model_dump()
    except Exception:
        try:
            dumped = response.dict()
        except Exception:
            dumped = repr(response)
    
    raise RuntimeError(
        f"Empty OpenAI response.\nDump (truncated): {str(dumped)[:2000]}"
    )


def compute_hhi(translations: List[str]) -> float:
    """
    Compute Herfindahl-Hirschman Index for translation consistency.
    
    HHI = Σ(p_i²) where p_i is the proportion of each distinct translation.
    
    Args:
        translations: List of translation strings for a single term
    
    Returns:
        HHI score from 0 to 1:
            - 1.0 = all translations identical (perfect consistency)
            - Lower values = more variation (less consistent)
    
    Example:
        >>> compute_hhi(["机器学习", "机器学习", "机器学习"])
        1.0
        >>> compute_hhi(["机器学习", "ML", "机器学习"])
        0.556  # Some inconsistency
    """
    if not translations:
        return 1.0
    
    # Normalize for comparison
    normalized = [t.lower().strip() for t in translations]
    counts = Counter(normalized)
    total = len(normalized)
    
    return sum((count / total) ** 2 for count in counts.values())


# =============================================================================
# TERM EXTRACTION
# =============================================================================

def extract_terminology(
    combined_source: str,
    target_language: str,
    model: str = DEFAULT_MODEL,
    verbose: bool = True
) -> List[Dict[str, Any]]:
    """
    Extract terminology terms from combined source text using LLM.
    
    Args:
        combined_source: Combined source text (all segments joined)
        target_language: Target language for translation
        model: OpenAI model to use
        verbose: Print extraction results
    
    Returns:
        List of term dictionaries with keys: term, policy, reason
    
    Example:
        >>> combined = "\\n".join(norm_df["src"].tolist())
        >>> terms = extract_terminology(combined, "Chinese-simplified")
        >>> print(f"Extracted {len(terms)} terms")
    """
    client = OpenAI()
    
    user_prompt = f"""Extract terminology terms from the following source text.
The text will be translated to {target_language}.

---
SOURCE TEXT:
{combined_source}
---

Extract all important terminology terms and classify each as KEEP or TRANSLATE.
Remember: high precision is more important than high recall. Only include terms you're confident about.
"""
    
    if verbose:
        print(f"Extracting terminology using {model}...")
        print(f"Input size: {len(user_prompt):,} characters")
    
    # Prepare structured output format
    text_format_payload = {
        "type": "json_schema",
        "name": "terminology_extraction",
        "schema": TERMINOLOGY_EXTRACTION_SCHEMA,
        "strict": True,
    }
    
    # SDK compatibility
    try:
        resp = client.responses.create(
            model=model,
            input=[
                {"role": "system", "content": TERMINOLOGY_EXTRACTION_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            text={"format": text_format_payload},
        )
    except TypeError:
        resp = client.responses.create(
            model=model,
            input=[
                {"role": "system", "content": TERMINOLOGY_EXTRACTION_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "terminology_extraction",
                    "schema": TERMINOLOGY_EXTRACTION_SCHEMA,
                    "strict": True
                },
            },
        )
    
    text = _extract_response_text(resp)
    result = json.loads(text)
    terms = result.get("terms", [])
    
    if verbose:
        keep_terms = [t for t in terms if t["policy"] == "KEEP"]
        translate_terms = [t for t in terms if t["policy"] == "TRANSLATE"]
        print(f"Extracted {len(terms)} terms ({len(keep_terms)} KEEP, {len(translate_terms)} TRANSLATE)")
    
    return terms


# =============================================================================
# TRANSLATION FINDING
# =============================================================================

def find_term_translations(
    terms: List[str],
    source_segments: List[str],
    target_segments: List[str],
    target_language: str,
    model: str = DEFAULT_MODEL,
    verbose: bool = True
) -> Dict[str, List[Dict]]:
    """
    Find how each term was translated across all segments.
    
    Processes one term at a time for accuracy. Pre-filters segments to only
    include those containing the term.
    
    Args:
        terms: List of source terms to find translations for
        source_segments: List of source text segments
        target_segments: List of target text segments
        target_language: Target language name
        model: OpenAI model to use
        verbose: Print progress
    
    Returns:
        Dict mapping term -> list of {segment_idx, occurrence_num, target_translation}
    
    Example:
        >>> translations = find_term_translations(
        ...     terms=["AI Agent", "machine learning"],
        ...     source_segments=norm_df["src"].tolist(),
        ...     target_segments=norm_df["mt"].tolist(),
        ...     target_language="Chinese-simplified"
        ... )
        >>> print(translations["AI Agent"])
    """
    client = OpenAI()
    translations_by_term = {}
    
    if verbose:
        print(f"Finding translations for {len(terms)} terms...")
    
    for term_idx, term in enumerate(terms):
        term_lower = term.lower()
        
        # Pre-filter: find segments containing this term
        relevant_pairs = []
        for idx, src in enumerate(source_segments):
            occurrence_count = src.lower().count(term_lower)
            if occurrence_count > 0:
                relevant_pairs.append({
                    "segment_idx": idx,
                    "term": term,
                    "occurrence_count": occurrence_count,
                    "source": src,
                    "target": target_segments[idx]
                })
        
        if not relevant_pairs:
            if verbose:
                print(f"  [{term_idx+1}/{len(terms)}] {term}: no occurrences found")
            translations_by_term[term] = []
            continue
        
        expected_count = sum(p["occurrence_count"] for p in relevant_pairs)
        
        if verbose:
            print(f"  [{term_idx+1}/{len(terms)}] {term}: {expected_count} occurrences in {len(relevant_pairs)} segments...", end=" ")
        
        # Build prompt for this term
        pairs_text = "\n\n".join([
            f"[Segment {p['segment_idx']}] Term: \"{p['term']}\" (appears {p['occurrence_count']} time{'s' if p['occurrence_count'] > 1 else ''})\n  SOURCE: {p['source']}\n  TARGET: {p['target']}"
            for p in relevant_pairs
        ])
        
        system_prompt = f"""You are a translation analysis expert.

Your task is to identify exactly how specific English terms were translated into {target_language}.

## Input Format

You will receive segment entries, each containing:
- **Segment index**: A unique identifier for the segment
- **Term**: The English source term to look for
- **OCCURRENCE COUNT**: The number of times the term appears in the source text
- **SOURCE**: The source text (English)
- **TARGET**: The target text ({target_language})

## Your Task

For each segment entry:
1. The occurrence count is provided - find exactly that many translations in the TARGET
2. For EACH occurrence, extract ONLY the exact {target_language} phrase that translates it

**CRITICAL**: If a term appears N times, you MUST return exactly N entries (occurrence_num: 1, 2, ..., N).

## IMPORTANT RULES

- Return ONLY the words that directly translate the term — NO surrounding context
- If the term is not translated (kept in English), return the untranslated term
- If omitted/paraphrased with no clear translation, return "OMITTED"

## Output

Return JSON with:
• "segment_idx": Integer matching the segment index
• "source_term": The exact English term
• "occurrence_num": Which occurrence (1, 2, etc.)
• "target_translation": The exact {target_language} phrase or "OMITTED"
"""

        user_prompt = f"""Find translations for this term:

{pairs_text}

Return ONLY the words that directly translate the term.
"""

        # Call LLM
        text_format_payload = {
            "type": "json_schema",
            "name": "term_translations",
            "schema": TERM_TRANSLATION_SCHEMA,
            "strict": True,
        }
        
        try:
            resp = client.responses.create(
                model=model,
                input=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                text={"format": text_format_payload},
            )
        except TypeError:
            resp = client.responses.create(
                model=model,
                input=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": "term_translations",
                        "schema": TERM_TRANSLATION_SCHEMA,
                        "strict": True
                    },
                },
            )
        
        text = _extract_response_text(resp)
        result = json.loads(text)
        
        raw_translations = result.get("translations", [])
        translations_by_term[term] = raw_translations
        
        if verbose:
            found_count = len(raw_translations)
            status = "✓" if found_count == expected_count else f"✗ (expected {expected_count})"
            print(f"found {found_count} {status}")
    
    if verbose:
        total = sum(len(v) for v in translations_by_term.values())
        print(f"Total: {total} translations across {len(terms)} terms")
    
    return translations_by_term


# =============================================================================
# SCORING
# =============================================================================

def score_terminology(
    terms: List[Dict[str, Any]],
    translations_by_term: Dict[str, List[Dict]],
    source_segments: List[str],
    consistency_weight: float = 0.6,
    compliance_weight: float = 0.4,
    verbose: bool = True
) -> Dict[str, Any]:
    """
    Score terminology consistency and compliance.
    
    Args:
        terms: List of term dictionaries with 'term' and 'policy' keys
        translations_by_term: Dict mapping term -> list of translations
        source_segments: Source segments for counting expected occurrences
        consistency_weight: Weight for TRANSLATE term consistency (default 0.6)
        compliance_weight: Weight for KEEP term compliance (default 0.4)
        verbose: Print detailed results
    
    Returns:
        Dictionary containing:
            - terminology_score: Final weighted score (0-1)
            - consistency_score: Average HHI for TRANSLATE terms
            - compliance_score: Proportion of KEEP terms preserved
            - term_results: Per-term scoring details
    
    Scoring Logic:
        - KEEP terms: Score = 1.0 if kept in English, 0.0 if translated
        - TRANSLATE terms: Score = HHI (consistency of translations)
        - Final = consistency_weight × consistency + compliance_weight × compliance
    """
    # Build policy lookup
    policy_map = {t["term"]: t["policy"] for t in terms}
    
    term_results = []
    keep_scores = []
    translate_scores = []
    
    if verbose:
        print("=" * 70)
        print("TERMINOLOGY SCORING")
        print("=" * 70)
    
    for term in [t["term"] for t in terms]:
        policy = policy_map.get(term, "TRANSLATE")
        translations = translations_by_term.get(term, [])
        translation_texts = [
            t.get("target_translation", "")
            for t in translations
            if t.get("target_translation")
        ]
        
        # Count expected occurrences
        term_lower = term.lower()
        expected_count = sum(src.lower().count(term_lower) for src in source_segments)
        found_count = len(translation_texts)
        
        if not translation_texts:
            term_results.append({
                "term": term,
                "policy": policy,
                "expected": expected_count,
                "found": 0,
                "score": 1.0,
                "details": "No occurrences found"
            })
            continue
        
        if policy == "KEEP":
            # Check if translations match the English term (case-insensitive)
            preserved = [t for t in translation_texts if t.lower().strip() == term_lower]
            translated = [t for t in translation_texts if t.lower().strip() != term_lower and t != "OMITTED"]
            omitted = [t for t in translation_texts if t == "OMITTED"]
            
            score = 0.0 if translated else 1.0
            status = "PASS ✓" if score == 1.0 else "FAIL ✗"
            keep_scores.append(score)
            
            term_results.append({
                "term": term,
                "policy": "KEEP",
                "expected": expected_count,
                "found": found_count,
                "preserved": len(preserved),
                "translated": len(translated),
                "omitted": len(omitted),
                "score": score,
                "violations": translated[:5]
            })
            
            if verbose:
                print(f"\n📌 {term} [KEEP]: {status} (Score: {score:.2f})")
                print(f"   Expected: {expected_count}, Found: {found_count}")
                print(f"   Preserved: {len(preserved)}, Translated: {len(translated)}, Omitted: {len(omitted)}")
                if translated:
                    print(f"   Violations: {translated[:3]}")
        
        else:  # TRANSLATE
            hhi = compute_hhi(translation_texts)
            score = hhi
            translate_scores.append(score)
            
            unique = list(set(t.lower().strip() for t in translation_texts))
            
            term_results.append({
                "term": term,
                "policy": "TRANSLATE",
                "expected": expected_count,
                "found": found_count,
                "score": score,
                "unique_count": len(unique),
                "variants": unique[:5]
            })
            
            consistency_label = "consistent" if hhi >= 0.9 else "varied" if hhi >= 0.5 else "inconsistent"
            
            if verbose:
                print(f"\n📌 {term} [TRANSLATE]: HHI={hhi:.3f} → Score: {score:.2f} ({consistency_label})")
                print(f"   Expected: {expected_count}, Found: {found_count}")
                print(f"   Unique translations: {len(unique)}")
                if len(unique) > 1:
                    print(f"   Variants: {unique[:5]}")
    
    # Calculate aggregate scores
    consistency_score = sum(translate_scores) / len(translate_scores) if translate_scores else 1.0
    compliance_score = sum(keep_scores) / len(keep_scores) if keep_scores else 1.0
    
    # Final weighted score
    terminology_score = (
        consistency_weight * consistency_score +
        compliance_weight * compliance_score
    )
    
    if verbose:
        print("\n" + "=" * 70)
        print("SUMMARY")
        print("=" * 70)
        print(f"KEEP terms (Compliance):       {len(keep_scores)} terms, Score: {compliance_score:.2f}")
        print(f"TRANSLATE terms (Consistency): {len(translate_scores)} terms, Score: {consistency_score:.2f}")
        print(f"\n🎯 FINAL TERMINOLOGY SCORE: {terminology_score:.2f}")
        print(f"   (Weights: consistency={consistency_weight}, compliance={compliance_weight})")
    
    return {
        "terminology_score": terminology_score,
        "consistency_score": consistency_score,
        "compliance_score": compliance_score,
        "term_results": term_results,
        "keep_terms_count": len(keep_scores),
        "translate_terms_count": len(translate_scores),
    }


# =============================================================================
# MAIN EVALUATION FUNCTION
# =============================================================================

def evaluate_terminology(
    source_segments: List[str],
    target_segments: List[str],
    target_language: str,
    model: str = DEFAULT_MODEL,
    consistency_weight: float = 0.6,
    compliance_weight: float = 0.4,
    verbose: bool = True
) -> Dict[str, Any]:
    """
    Evaluate terminology consistency and compliance end-to-end.
    
    This is the main entry point that combines:
    1. Term extraction from source text
    2. Translation finding for each term
    3. Scoring based on HHI (TRANSLATE) and compliance (KEEP)
    
    Args:
        source_segments: List of source text segments
        target_segments: List of target text segments (same length as source)
        target_language: Target language name (e.g., "Chinese-simplified")
        model: OpenAI model to use
        consistency_weight: Weight for TRANSLATE term consistency (default 0.6)
        compliance_weight: Weight for KEEP term compliance (default 0.4)
        verbose: Print progress and results
    
    Returns:
        Dictionary containing:
            - terminology_score: Final weighted score (0-1)
            - consistency_score: Average HHI for TRANSLATE terms
            - compliance_score: Proportion of KEEP terms preserved
            - terms: Extracted terms with policies
            - translations_by_term: Raw translations for each term
            - term_results: Per-term scoring details
    
    Example:
        >>> results = evaluate_terminology(
        ...     source_segments=norm_df["src"].tolist(),
        ...     target_segments=norm_df["mt"].tolist(),
        ...     target_language="Chinese-simplified"
        ... )
        >>> print(f"Terminology Score: {results['terminology_score']:.2f}")
        >>> print(f"Consistency: {results['consistency_score']:.2f}")
        >>> print(f"Compliance: {results['compliance_score']:.2f}")
    """
    if len(source_segments) != len(target_segments):
        raise ValueError(
            f"Source and target segment counts must match. "
            f"Got {len(source_segments)} source, {len(target_segments)} target."
        )
    
    if verbose:
        print(f"Evaluating terminology for {len(source_segments)} segments...")
        print(f"Target language: {target_language}")
        print(f"Model: {model}")
        print("=" * 70)
    
    # Step 1: Combine source text and extract terminology
    combined_source = "\n".join(source_segments)
    terms = extract_terminology(combined_source, target_language, model, verbose)
    
    if not terms:
        if verbose:
            print("No terminology terms extracted.")
        return {
            "terminology_score": 1.0,
            "consistency_score": 1.0,
            "compliance_score": 1.0,
            "terms": [],
            "translations_by_term": {},
            "term_results": [],
        }
    
    # Step 2: Find translations for each term
    term_names = [t["term"] for t in terms]
    translations_by_term = find_term_translations(
        terms=term_names,
        source_segments=source_segments,
        target_segments=target_segments,
        target_language=target_language,
        model=model,
        verbose=verbose
    )
    
    # Step 3: Score
    scoring_results = score_terminology(
        terms=terms,
        translations_by_term=translations_by_term,
        source_segments=source_segments,
        consistency_weight=consistency_weight,
        compliance_weight=compliance_weight,
        verbose=verbose
    )
    
    return {
        **scoring_results,
        "terms": terms,
        "translations_by_term": translations_by_term,
    }

