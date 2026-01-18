"""
Coherence & Fluency Evaluator using LLM-as-Judge.

This module evaluates translation coherence and fluency using an LLM that acts
as a skeptical native editor. The evaluation focuses on reading effort and
naturalness rather than just understandability.

Method:
    - Character-based chunking (~500 source chars per chunk)
    - Each chunk evaluated holistically for native reading flow
    - Scores aggregated across chunks

Output: Scores from 1 to 5 (higher = better fluency)
    5 = Excellent: Indistinguishable from professional native writing
    4 = Good: Native-quality, at most 1-2 minor issues
    3 = Acceptable: Clearly translated, some non-native phrasing
    2 = Poor: Heavily machine-translated, sustained reading effort
    1 = Very Poor: Severe disfluency or coherence breakdowns

Requirements:
    - openai>=1.0.0
    - OPENAI_API_KEY environment variable

Usage:
    >>> from evaluators.coherence import evaluate_coherence
    >>> from evaluators.data_utils import load_excel, normalize_for_scoring
    >>> 
    >>> df = load_excel("translations.xlsx")
    >>> norm_df = normalize_for_scoring(df, default_language="Chinese-simplified")
    >>> results = evaluate_coherence(
    ...     translations=norm_df["mt"].tolist(),
    ...     sources=norm_df["src"].tolist(),
    ...     target_language="Chinese-simplified"
    ... )
    >>> print(f"Score: {results['score']}/5 ({results['label']})")
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from openai import OpenAI

# Default model and chunk size
DEFAULT_MODEL = "gpt-5.2"
DEFAULT_CHUNK_SIZE_CHARS = 500  # Source characters per chunk


# JSON Schema for structured LLM output
COHERENCE_FLUENCY_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "score": {
            "type": "integer",
            "minimum": 1,
            "maximum": 5,
            "description": "Overall coherence and fluency score from 1 (very poor) to 5 (excellent)"
        },
        "label": {
            "type": "string",
            "enum": ["Very Poor", "Poor", "Acceptable", "Good", "Excellent"],
            "description": "Descriptive label for the score"
        },
        "rationale": {
            "type": "string",
            "description": "Detailed explanation with specific examples using 'original → fix' format"
        }
    },
    "required": ["score", "label", "rationale"]
}


def _score_to_label(score: float) -> str:
    """Convert numeric score to descriptive label."""
    if score >= 4.5:
        return "Excellent"
    elif score >= 3.5:
        return "Good"
    elif score >= 2.5:
        return "Acceptable"
    elif score >= 1.5:
        return "Poor"
    else:
        return "Very Poor"


def _extract_response_text(response) -> str:
    """
    Extract text from OpenAI response object.
    
    Handles different SDK versions that may structure responses differently.
    
    Args:
        response: OpenAI API response object
    
    Returns:
        Extracted text content
    
    Raises:
        RuntimeError: If no text content can be extracted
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
    
    raise RuntimeError(f"Empty response.\nDump: {str(dumped)[:2000]}")


def _build_system_prompt(target_language: str) -> str:
    """
    Build the system prompt for the coherence evaluator.
    
    The prompt instructs the LLM to act as a skeptical native editor,
    focusing on reading effort rather than mere understandability.
    """
    return f"""You are a SKEPTICAL NATIVE EDITOR evaluating machine-translated text.

Your task: Find translation defects. Be critical, not polite.

TARGET LANGUAGE: {target_language}

You will receive:
• SOURCE TEXT: Original English text (for context only)
• TRANSLATION: The {target_language} translation to evaluate

Focus your evaluation ONLY on the translation's fluency and coherence as native {target_language} text.

═══════════════════════════════════════════════════════════════
THE NATIVE READING EFFORT TEST (MANDATORY)
═══════════════════════════════════════════════════════════════
Read the translation CONTINUOUSLY as a native speaker.

• Occasional pause or momentary awkwardness:
  → Minor fluency defect (compatible with score 3-4)
• Repeated pauses across the text, or noticeable stiffness:
  → Clearly non-native (score ≤ 3)
• Frequent pauses in MOST sentences, need to re-read, or mental re-parsing
  to confirm meaning:
  → High reader effort, heavy MT artifacts (score ≤ 2)

If reading feels mentally tiring or frustrating despite being understandable,
the score MUST be 2 or lower.

Do NOT reward "understandable" — reward ONLY "native-sounding."

═══════════════════════════════════════════════════════════════
EVALUATE HOLISTICALLY (ACROSS SENTENCES)
═══════════════════════════════════════════════════════════════
Assess the text as a continuous piece, not sentence by sentence:
• Logical flow between sentences
• Pronoun and reference consistency
• Natural connectives and transitions
• Instructional or narrative progression

Breakdowns in these areas are MAJOR fluency defects.
If they cause reader pause or re-reading, this supports score ≤ 2.

═══════════════════════════════════════════════════════════════
LITERAL MEANING DRIFT (MAJOR DEFECT)
═══════════════════════════════════════════════════════════════
Literal or calque-based phrasing that subtly alters, weakens,
or distorts the intended meaning — even if still understandable —
is a MAJOR fluency defect.

Multiple instances of such meaning drift MUST result in score ≤ 2.

═══════════════════════════════════════════════════════════════
HARD SCORE CAPS (mandatory)
═══════════════════════════════════════════════════════════════
• If many sentences require substantive rewriting → score ≤ 2
• If reading requires frequent re-reading or mental re-parsing → score ≤ 2
• Any cross-sentence coherence or reference problem → score ≤ 3
• Repeated literal / machine-like patterns → score ≤ 2
• If you can identify concrete sentence-level fixes, you CANNOT give score 5

═══════════════════════════════════════════════════════════════
SCORING RUBRIC (high scores are RARE)
═══════════════════════════════════════════════════════════════
5 = INDISTINGUISHABLE from professional native writing.
    No noticeable MT artifacts. No fixes needed. (Rare)

4 = Native-quality overall.
    At most 1–2 MINOR, localized issues.

3 = Acceptable but clearly translated.
    Some non-native phrasing or stiffness.

2 = Poor, heavily machine-translated.
    Reading requires sustained effort or re-reading.

1 = Very Poor.
    Severe disfluency or coherence breakdowns.

═══════════════════════════════════════════════════════════════
OUTPUT FORMAT
═══════════════════════════════════════════════════════════════
• "score": Integer 1-5
• "label": Matching label (Very Poor/Poor/Acceptable/Good/Excellent)
• "rationale": DETAILED explanation in ENGLISH. You MUST include:
  - Specific fluency or coherence defects
  - Concrete examples with 'original → suggested fix'
  - Evidence supporting the chosen score
• Return ONLY valid JSON matching the schema
  - DO NOT include any other text or comments
"""


def _build_user_prompt(source_text: str, translation_text: str, target_language: str) -> str:
    """Build the user prompt with the texts to evaluate."""
    return f"""Evaluate this {target_language} translation for coherence and fluency.

═══════════════════════════════════════════════════════════════
IMPORTANT REMINDERS
═══════════════════════════════════════════════════════════════
• Do NOT reward "understandable." 
    - Reward ONLY text that reads naturally to a native speaker. 

• If reading requires frequent re-reading, mental re-parsing, or feels tiring despite being understandable, the score MUST be 2 or lower. 

• Literal or calque-based phrasing that subtly alters or weakens meaning counts as a MAJOR fluency defect. 
Multiple instances MUST result in score ≤ 2.

SCORE RUBRIC:
5 = INDISTINGUISHABLE from professional native writing.
    No noticeable MT artifacts. No fixes needed. (Rare)

4 = Native-quality overall.
    At most 1–2 MINOR, localized issues.

3 = Acceptable but clearly translated.
    Some non-native phrasing or stiffness.

2 = Poor, heavily machine-translated.
    Reading requires sustained effort or re-reading.

1 = Very Poor.
    Severe disfluency or coherence breakdowns.

═══════════════════════════════════════════════════════════════
SOURCE TEXT (for context only — do not evaluate)
═══════════════════════════════════════════════════════════════
{source_text}

═══════════════════════════════════════════════════════════════
TRANSLATION TO EVALUATE
═══════════════════════════════════════════════════════════════
{translation_text}

REQUIRED OUTPUT:
• "score": Integer 1-5
• "label": Matching label (Very Poor/Poor/Acceptable/Good/Excellent)
• "rationale": DETAILED explanation in ENGLISH. Include:
  - Specific fluency issues found
  - Concrete examples with 'original → suggested fix' format
  - Evidence supporting the chosen score
• Return ONLY valid JSON matching the schema
  - DO NOT include any other text or comments
"""


def _evaluate_chunk(
    source_text: str,
    translation_text: str,
    target_language: str,
    model: str,
) -> Dict[str, Any]:
    """
    Evaluate a single chunk of text for coherence and fluency.
    
    Args:
        source_text: Source text for context
        translation_text: Translation text to evaluate
        target_language: Target language name
        model: OpenAI model to use
    
    Returns:
        Dict with score, label, and rationale
    """
    client = OpenAI()
    
    system_prompt = _build_system_prompt(target_language)
    user_prompt = _build_user_prompt(source_text, translation_text, target_language)
    
    # Prepare structured output format
    text_format_payload = {
        "type": "json_schema",
        "name": "coherence_fluency",
        "schema": COHERENCE_FLUENCY_SCHEMA,
        "strict": True,
    }
    
    # SDK compatibility: try newer format first, fall back to older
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
                    "name": "coherence_fluency",
                    "schema": COHERENCE_FLUENCY_SCHEMA,
                    "strict": True
                },
            },
        )
    
    text = _extract_response_text(resp)
    return json.loads(text)


def evaluate_coherence(
    translations: List[str],
    target_language: str,
    sources: Optional[List[str]] = None,
    model: str = DEFAULT_MODEL,
    chunk_size_chars: int = DEFAULT_CHUNK_SIZE_CHARS,
    verbose: bool = True,
) -> Dict[str, Any]:
    """
    Evaluate coherence and fluency of a document using LLM-as-judge.
    
    The document is split into chunks by source character count. Each chunk
    is evaluated holistically, and scores are averaged across chunks.
    
    Args:
        translations: List of translated text segments
        target_language: Target language name (e.g., "Chinese-simplified")
        sources: Optional list of source segments for context
        model: OpenAI model to use
        chunk_size_chars: Maximum source characters per chunk
        verbose: Print progress information
    
    Returns:
        Dictionary containing:
            - score: Final score 1-5 (rounded average)
            - score_avg: Precise average across chunks
            - label: Descriptive label (Excellent/Good/Acceptable/Poor/Very Poor)
            - rationale: Combined rationale from all chunks
            - chunks_evaluated: Number of chunks processed
            - chunk_results: Per-chunk details for debugging
    
    Example:
        >>> results = evaluate_coherence(
        ...     translations=norm_df["mt"].tolist(),
        ...     sources=norm_df["src"].tolist(),
        ...     target_language="Chinese-simplified"
        ... )
        >>> print(f"Score: {results['score']}/5 ({results['label']})")
        >>> print(f"Chunks evaluated: {results['chunks_evaluated']}")
    """
    # Build text pairs (source + translation)
    pairs = []
    for i, mt in enumerate(translations):
        mt_clean = (mt or "").strip()
        if not mt_clean:
            continue
        src_clean = ""
        if sources and i < len(sources):
            src_clean = (sources[i] or "").strip()
        pairs.append({"src": src_clean, "mt": mt_clean})
    
    if not pairs:
        return {
            "score": 0,
            "label": "N/A",
            "rationale": "No translation segments provided",
            "chunk_results": []
        }
    
    # Split into chunks by source character count
    chunks = []
    current_chunk = []
    current_char_count = 0
    
    for pair in pairs:
        src_len = len(pair["src"])
        
        # Start new chunk if adding this pair would exceed limit
        if current_char_count + src_len > chunk_size_chars and current_chunk:
            chunks.append(current_chunk)
            current_chunk = []
            current_char_count = 0
        
        current_chunk.append(pair)
        current_char_count += src_len
    
    # Don't forget the last chunk
    if current_chunk:
        chunks.append(current_chunk)
    
    if verbose:
        total_src_chars = sum(len(p["src"]) for p in pairs)
        print(f"Evaluating {len(pairs)} segments (~{total_src_chars} source chars) in {len(chunks)} chunk(s)...")
        print(f"Model: {model}")
        print("-" * 50)
    
    # Evaluate each chunk
    chunk_results = []
    for chunk_idx, chunk_pairs in enumerate(chunks):
        # Combine source and translation texts for this chunk
        source_text = "\n\n".join([p["src"] for p in chunk_pairs])
        translation_text = "\n\n".join([p["mt"] for p in chunk_pairs])
        
        src_chars = len(source_text)
        mt_chars = len(translation_text)
        
        if verbose:
            print(f"  Chunk {chunk_idx + 1}/{len(chunks)} ({len(chunk_pairs)} segments, ~{src_chars} src / ~{mt_chars} mt chars)...")
        
        result = _evaluate_chunk(source_text, translation_text, target_language, model)
        
        chunk_results.append({
            "chunk_index": chunk_idx,
            "segment_count": len(chunk_pairs),
            "src_chars": src_chars,
            "mt_chars": mt_chars,
            "score": result["score"],
            "label": result["label"],
            "rationale": result["rationale"],
        })
    
    # Aggregate results
    scores = [cr["score"] for cr in chunk_results]
    avg_score = sum(scores) / len(scores)
    final_score = round(avg_score)
    final_label = _score_to_label(avg_score)
    
    # Combine rationales
    if len(chunk_results) == 1:
        combined_rationale = chunk_results[0]["rationale"]
    else:
        rationale_parts = [
            f"[Chunk {cr['chunk_index'] + 1}] (Score: {cr['score']}/5) {cr['rationale']}"
            for cr in chunk_results
        ]
        combined_rationale = " | ".join(rationale_parts)
    
    if verbose:
        print("-" * 50)
        print(f"✅ Evaluation complete!")
        print(f"Score: {final_score}/5 ({final_label})")
        print(f"Average: {avg_score:.2f}")
    
    return {
        "score": final_score,
        "score_avg": round(avg_score, 2),
        "label": final_label,
        "rationale": combined_rationale,
        "chunks_evaluated": len(chunks),
        "chunk_results": chunk_results,
    }


def get_chunk_score_statistics(chunk_results: List[Dict]) -> Dict[str, float]:
    """
    Calculate statistics across chunk scores.
    
    Useful for understanding score distribution and identifying
    problematic sections of a document.
    
    Args:
        chunk_results: List of chunk results from evaluate_coherence
    
    Returns:
        Dictionary with min, max, mean, median, p10, p25 statistics
    
    Example:
        >>> results = evaluate_coherence(...)
        >>> stats = get_chunk_score_statistics(results['chunk_results'])
        >>> print(f"10th percentile: {stats['p10']:.2f}")
    """
    import numpy as np
    
    scores = [cr["score"] for cr in chunk_results]
    
    return {
        "min": float(min(scores)),
        "max": float(max(scores)),
        "mean": float(np.mean(scores)),
        "median": float(np.median(scores)),
        "p10": float(np.percentile(scores, 10)),
        "p25": float(np.percentile(scores, 25)),
        "std": float(np.std(scores)),
    }

