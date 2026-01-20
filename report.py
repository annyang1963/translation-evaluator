"""
Report and Display Module for Translation Quality Evaluation.

This module handles all display, formatting, and file I/O for evaluation results.
It can be used to:
- Display results to console
- Save results to JSON
- Load and re-display past results

Usage:
    # Display results from evaluation
    from report import print_summary, save_results
    print_summary(results)
    save_results(results, "output.json")
    
    # Load and display past results
    python report.py reports/past_evaluation.json
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional


# =============================================================================
# DEFAULT THRESHOLDS (used when not specified in results metadata)
# =============================================================================

# Adequacy threshold (based on 10th percentile of segment scores)
DEFAULT_ADEQUACY_THRESHOLD = 0.7

# Coherence threshold (based on 10th percentile of chunk scores)
DEFAULT_COHERENCE_THRESHOLD = 3.0

# Terminology threshold (based on weighted average score)
DEFAULT_TERMINOLOGY_THRESHOLD = 0.8


# =============================================================================
# DISPLAY FUNCTIONS
# =============================================================================

def print_header(title: str, char: str = "=", width: int = 70) -> None:
    """Print a formatted header."""
    print(char * width)
    print(title)
    print(char * width)


def print_adequacy_results(adequacy: Dict[str, Any], verbose: bool = True) -> None:
    """
    Display adequacy evaluation results.
    
    Args:
        adequacy: Adequacy results dictionary
        verbose: If True, show detailed percentile statistics
    """
    if not adequacy:
        return
    
    system_score = adequacy.get("system_score", 0)
    percentiles = adequacy.get("percentiles", {})
    
    if verbose and percentiles:
        print("-" * 50)
        print("ADEQUACY SCORE PERCENTILES")
        print("-" * 50)
        print(f"  Min:          {percentiles.get('min', 0):.4f}")
        print(f"  10th %ile:    {percentiles.get('p10', 0):.4f}")
        print(f"  25th %ile:    {percentiles.get('p25', 0):.4f}")
        print(f"  Median (50%): {percentiles.get('p50', 0):.4f}")
        print(f"  Average:      {percentiles.get('mean', 0):.4f}")
        print(f"  Max:          {percentiles.get('max', 0):.4f}")
    
    print(f"\n🎯 Adequacy Score: {system_score:.3f}")


def print_coherence_results(coherence: Dict[str, Any], verbose: bool = True) -> None:
    """
    Display coherence evaluation results.
    
    Args:
        coherence: Coherence results dictionary
        verbose: If True, show detailed percentile statistics
    """
    if not coherence:
        return
    
    score = coherence.get("score", 0)
    score_avg = coherence.get("score_avg", 0)
    label = coherence.get("label", "N/A")
    percentiles = coherence.get("percentiles", {})
    chunks_evaluated = coherence.get("chunks_evaluated", 0)
    
    if verbose and percentiles:
        print("-" * 50)
        print("COHERENCE SCORE PERCENTILES")
        print("-" * 50)
        print(f"  Min:          {percentiles.get('min', 0):.1f}")
        print(f"  10th %ile:    {percentiles.get('p10', 0):.2f}")
        print(f"  25th %ile:    {percentiles.get('p25', 0):.2f}")
        print(f"  Median (50%): {percentiles.get('median', 0):.2f}")
        print(f"  Average:      {percentiles.get('mean', 0):.2f}")
        print(f"  Max:          {percentiles.get('max', 0):.1f}")
        print(f"  Std Dev:      {percentiles.get('std', 0):.2f}")
        print(f"  Chunks:       {chunks_evaluated}")
    
    print(f"\n🎯 Coherence Score: {score}/5 ({label})")


def print_terminology_results(terminology: Dict[str, Any], verbose: bool = True) -> None:
    """
    Display terminology evaluation results.
    
    Args:
        terminology: Terminology results dictionary
        verbose: If True, show per-term details
    """
    if not terminology:
        return
    
    score = terminology.get("terminology_score", 0)
    consistency = terminology.get("consistency_score", 0)
    compliance = terminology.get("compliance_score", 0)
    keep_count = terminology.get("keep_terms_count", 0)
    translate_count = terminology.get("translate_terms_count", 0)
    
    if verbose:
        print("-" * 50)
        print("TERMINOLOGY BREAKDOWN")
        print("-" * 50)
        print(f"  KEEP terms (Compliance):       {keep_count} terms, Score: {compliance:.2f}")
        print(f"  TRANSLATE terms (Consistency): {translate_count} terms, Score: {consistency:.2f}")
    
    print(f"\n🎯 Terminology Score: {score:.2f}")


def print_summary(
    results: Dict[str, Any],
    thresholds: Optional[Dict[str, float]] = None,
    file_name: Optional[str] = None,
    target_language: Optional[str] = None,
    segments: Optional[int] = None,
) -> None:
    """
    Print evaluation summary with pass/fail status and launch readiness.
    
    Args:
        results: Full evaluation results dictionary
        thresholds: Dict with adequacy, coherence, terminology thresholds
        file_name: Name of the evaluated file
        target_language: Target language
        segments: Number of segments evaluated
    """
    # Try to get metadata from results if not provided
    metadata = results.get("metadata", {})
    if not file_name:
        file_name = Path(metadata.get("source_file", "unknown")).name
    if not target_language:
        target_language = metadata.get("target_language", "unknown")
    if not thresholds:
        # Use thresholds from metadata if available, otherwise use defaults
        thresholds = metadata.get("thresholds", {
            "adequacy": DEFAULT_ADEQUACY_THRESHOLD,
            "coherence": DEFAULT_COHERENCE_THRESHOLD,
            "terminology": DEFAULT_TERMINOLOGY_THRESHOLD,
        })
    
    # Get results (handle both direct results and loaded JSON structure)
    adequacy = results.get("adequacy", {})
    coherence = results.get("coherence", {})
    terminology = results.get("terminology", {})
    
    print("\n" + "=" * 70)
    print("EVALUATION SUMMARY")
    print("=" * 70)
    print(f"File: {file_name}")
    if segments:
        print(f"Segments: {segments}")
    print(f"Language: {target_language}")
    print("-" * 40)
    
    # Track pass/fail
    pass_status = {}
    
    # Adequacy
    if adequacy:
        percentiles = adequacy.get("percentiles", {})
        p10 = percentiles.get("p10", 0)
        avg_score = adequacy.get("system_score", 0)
        threshold = thresholds.get("adequacy", DEFAULT_ADEQUACY_THRESHOLD)
        passed = p10 >= threshold
        pass_status["adequacy"] = passed
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"Adequacy:      10th %ile = {p10:.3f} (avg: {avg_score:.3f}) | Threshold: {threshold} | {status}")
    
    # Coherence
    if coherence:
        percentiles = coherence.get("percentiles", {})
        p10 = percentiles.get("p10", coherence.get("score", 0))
        avg_score = coherence.get("score_avg", 0)
        label = coherence.get("label", "N/A")
        threshold = thresholds.get("coherence", DEFAULT_COHERENCE_THRESHOLD)
        passed = p10 >= threshold
        pass_status["coherence"] = passed
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"Coherence:     10th %ile = {p10:.2f} (avg: {avg_score:.2f}, {label}) | Threshold: {threshold} | {status}")
    
    # Terminology
    if terminology:
        score = terminology.get("terminology_score", 0)
        threshold = thresholds.get("terminology", DEFAULT_TERMINOLOGY_THRESHOLD)
        passed = score >= threshold
        pass_status["terminology"] = passed
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"Terminology:   Score = {score:.2f} | Threshold: {threshold} | {status}")
    
    # Launch readiness
    print("\n" + "=" * 70)
    print("LAUNCH READINESS")
    print("=" * 70)
    
    all_passed = all(pass_status.values()) if pass_status else False
    dimensions_evaluated = len(pass_status)
    dimensions_passed = sum(pass_status.values())
    
    if all_passed:
        print(f"🚀 LAUNCH READY - All {dimensions_evaluated} dimensions passed!")
    else:
        failed = [dim for dim, passed in pass_status.items() if not passed]
        print(f"🛑 NOT LAUNCH READY - {dimensions_passed}/{dimensions_evaluated} dimensions passed")
        print(f"   Failed: {', '.join(failed)}")
    
    print("=" * 70)
    
    return pass_status, all_passed


def print_full_report(
    results: Dict[str, Any],
    thresholds: Optional[Dict[str, float]] = None,
    verbose: bool = True,
) -> None:
    """
    Print complete evaluation report with all details.
    
    Args:
        results: Full evaluation results dictionary
        thresholds: Dict with thresholds for pass/fail
        verbose: If True, show detailed statistics
    """
    metadata = results.get("metadata", {})
    
    print("=" * 70)
    print("TRANSLATION QUALITY EVALUATION REPORT")
    print("=" * 70)
    
    # Metadata
    if metadata:
        print(f"\nFile: {metadata.get('source_file', 'unknown')}")
        print(f"Language: {metadata.get('target_language', 'unknown')}")
        print(f"Timestamp: {metadata.get('timestamp', 'unknown')}")
        print(f"Models: Adequacy={metadata.get('models', {}).get('adequacy', 'N/A')}, LLM={metadata.get('models', {}).get('llm', 'N/A')}")
    
    # Adequacy
    if results.get("adequacy"):
        print("\n" + "=" * 70)
        print("1. ADEQUACY EVALUATION")
        print("=" * 70)
        print_adequacy_results(results["adequacy"], verbose)
    
    # Coherence
    if results.get("coherence"):
        print("\n" + "=" * 70)
        print("2. COHERENCE & FLUENCY EVALUATION")
        print("=" * 70)
        print_coherence_results(results["coherence"], verbose)
    
    # Terminology
    if results.get("terminology"):
        print("\n" + "=" * 70)
        print("3. TERMINOLOGY CONSISTENCY EVALUATION")
        print("=" * 70)
        print_terminology_results(results["terminology"], verbose)
    
    # Summary
    print_summary(results, thresholds)


# =============================================================================
# FILE I/O FUNCTIONS
# =============================================================================

def save_results(
    results: Dict[str, Any],
    output_path: str | Path,
    source_file: Optional[str] = None,
    target_language: Optional[str] = None,
    thresholds: Optional[Dict[str, float]] = None,
    models: Optional[Dict[str, str]] = None,
) -> Path:
    """
    Save evaluation results to JSON file.
    
    Args:
        results: Evaluation results dictionary
        output_path: Path to save JSON file (file or directory)
        source_file: Original translation file path
        target_language: Target language
        thresholds: Threshold values used
        models: Models used for evaluation
    
    Returns:
        Path to the saved JSON file
    """
    output_path = Path(output_path)
    
    # If directory, generate filename
    if output_path.is_dir() or not output_path.suffix:
        output_path.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base_name = Path(source_file).stem if source_file else "evaluation"
        output_path = output_path / f"{base_name}_eval_{timestamp}.json"
    else:
        output_path.parent.mkdir(parents=True, exist_ok=True)
    
    # Build JSON structure
    json_results = {
        "metadata": {
            "source_file": str(source_file) if source_file else None,
            "timestamp": datetime.now().isoformat(),
            "target_language": target_language,
            "thresholds": thresholds or {},
            "models": models or {},
        },
        "summary": {
            "launch_ready": results.get("launch_ready", False),
            "pass_status": results.get("pass_status", {}),
        },
        "adequacy": None,
        "coherence": None,
        "terminology": None,
    }
    
    # Add adequacy results (including raw scores for plotting)
    if "adequacy" in results:
        adequacy = results["adequacy"]
        scores = adequacy.get("scores", [])
        json_results["adequacy"] = {
            "system_score": adequacy.get("system_score"),
            "percentiles": adequacy.get("percentiles"),
            "scores": scores,  # Raw per-segment scores
            "segments_evaluated": len(scores) if scores else adequacy.get("segments_evaluated", 0),
        }
    
    # Add coherence results
    if "coherence" in results:
        coherence = results["coherence"]
        json_results["coherence"] = {
            "score": coherence.get("score"),
            "score_avg": coherence.get("score_avg"),
            "label": coherence.get("label"),
            "rationale": coherence.get("rationale"),
            "chunks_evaluated": coherence.get("chunks_evaluated"),
            "chunk_results": coherence.get("chunk_results"),
            "percentiles": coherence.get("percentiles"),
        }
    
    # Add terminology results
    if "terminology" in results:
        terminology = results["terminology"]
        json_results["terminology"] = {
            "terminology_score": terminology.get("terminology_score"),
            "consistency_score": terminology.get("consistency_score"),
            "compliance_score": terminology.get("compliance_score"),
            "keep_terms_count": terminology.get("keep_terms_count"),
            "translate_terms_count": terminology.get("translate_terms_count"),
            "terms": terminology.get("terms"),
            "term_results": terminology.get("term_results"),
        }
    
    # Save to JSON
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(json_results, f, indent=2, ensure_ascii=False)
    
    return output_path


def load_results(file_path: str | Path) -> Dict[str, Any]:
    """
    Load evaluation results from JSON file.
    
    Args:
        file_path: Path to JSON results file
    
    Returns:
        Loaded results dictionary
    
    Raises:
        FileNotFoundError: If file doesn't exist
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Results file not found: {path}")
    
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# =============================================================================
# CLI ENTRY POINT
# =============================================================================

def main():
    """
    CLI entry point for viewing saved results.
    
    Usage:
        python report.py <results.json> [--verbose]
    """
    if len(sys.argv) < 2:
        print("Usage: python report.py <results.json> [--verbose]")
        print("\nDisplay saved evaluation results from a JSON file.")
        print("\nExample:")
        print("  python report.py reports/test_CN_segmented_4o_eval_20260118.json")
        sys.exit(1)
    
    file_path = sys.argv[1]
    verbose = "--verbose" in sys.argv or "-v" in sys.argv
    
    try:
        results = load_results(file_path)
        print_full_report(results, verbose=verbose)
    except FileNotFoundError as e:
        print(f"Error: {e}")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON file - {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()

