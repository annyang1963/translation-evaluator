"""
Translation Quality Evaluation Script.

This script evaluates a translation file using three dimensions:
1. Adequacy (meaning preservation) - COMETKiwi model
2. Coherence & Fluency (native reading flow) - LLM-as-judge
3. Terminology Consistency - LLM-based term analysis

Usage:
    python evaluate.py

Configuration:
    Edit the variables below to specify your file and settings.

Requirements:
    - OPENAI_API_KEY environment variable (for coherence & terminology)
    - HF_TOKEN environment variable (for adequacy/COMETKiwi)
"""

from pathlib import Path

from load_dotenv import load_dotenv
load_dotenv(override=True)

from evaluators import (
    load_excel,
    normalize_for_scoring,
    evaluate_adequacy,
    evaluate_coherence,
    evaluate_terminology,
    get_chunk_score_statistics,
)
from report import (
    print_header,
    print_adequacy_results,
    print_coherence_results,
    print_terminology_results,
    print_summary,
    save_results,
)


# =============================================================================
# CONFIGURATION - Edit these values
# =============================================================================

# Path to your translation file (Excel with 'source' and 'translation' columns)
TRANSLATION_FILE = "data/test_CN_segmented_v2.xlsx"

# Target language of the translation
TARGET_LANGUAGE = "Chinese-simplified"

# Which evaluations to run (set to False to skip)
RUN_ADEQUACY = True
RUN_COHERENCE = True
RUN_TERMINOLOGY = True

# =============================================================================
# MODEL CONFIGURATION
# =============================================================================

# Adequacy model (COMETKiwi from Hugging Face)
# Options: "Unbabel/wmt22-cometkiwi-da", "Unbabel/wmt23-cometkiwi-da-xl"
ADEQUACY_MODEL = "Unbabel/wmt22-cometkiwi-da"

# OpenAI model for Coherence & Terminology evaluations
# Options: "gpt-4o", "gpt-4o-mini", "gpt-4-turbo", "gpt-5.2", etc.
LLM_MODEL = "gpt-5.2"

# Coherence chunking settings (characters per chunk)
COHERENCE_CHUNK_SIZE = 500

# =============================================================================
# LAUNCH READINESS THRESHOLDS
# =============================================================================
# All dimensions must pass for translation to be considered launch-ready

# Adequacy threshold (based on 10th percentile of segment scores)
# Typical range: 0.5-0.7. Higher = stricter quality requirement.
ADEQUACY_THRESHOLD = 0.7

# Coherence threshold (based on 10th percentile of chunk scores)
# Score range: 1-5. Higher = stricter quality requirement.
COHERENCE_THRESHOLD = 3.0

# Terminology threshold (based on weighted average score)
# Score range: 0-1. Higher = stricter consistency requirement.
TERMINOLOGY_THRESHOLD = 0.8

# =============================================================================
# OUTPUT CONFIGURATION
# =============================================================================

# Directory to save detailed results (will be created if doesn't exist)
OUTPUT_DIR = "reports"

# Save detailed results to JSON file
SAVE_RESULTS = True


# =============================================================================
# MAIN EVALUATION
# =============================================================================

def run_evaluation(
    translation_file: str,
    target_language: str,
    run_adequacy: bool = True,
    run_coherence: bool = True,
    run_terminology: bool = True,
    adequacy_model: str = ADEQUACY_MODEL,
    llm_model: str = LLM_MODEL,
    coherence_chunk_size: int = COHERENCE_CHUNK_SIZE,
    verbose: bool = True,
) -> dict:
    """
    Run translation quality evaluation.
    
    Args:
        translation_file: Path to Excel file with 'source' and 'translation' columns
        target_language: Target language name
        run_adequacy: Run adequacy evaluation
        run_coherence: Run coherence evaluation
        run_terminology: Run terminology evaluation
        adequacy_model: COMET model for adequacy
        llm_model: OpenAI model for coherence/terminology
        coherence_chunk_size: Characters per chunk for coherence
        verbose: Print progress during evaluation
    
    Returns:
        Results dictionary with all evaluation data
    """
    file_path = Path(translation_file)
    
    if verbose:
        print_header("TRANSLATION QUALITY EVALUATION")
        print(f"\nLoading: {file_path}")
    
    # Load and normalize data
    df = load_excel(file_path)
    norm_df = normalize_for_scoring(df, default_language=target_language)
    
    if verbose:
        print(f"Segments: {len(norm_df)}")
        print(f"Target language: {target_language}")
        print("=" * 70)
    
    results = {
        "segments": len(norm_df),
        "file_path": str(file_path),
        "target_language": target_language,
    }
    
    # --- ADEQUACY ---
    if run_adequacy:
        if verbose:
            print("\n" + "=" * 70)
            print("1. ADEQUACY EVALUATION (COMETKiwi)")
            print(f"   Model: {adequacy_model}")
            print("=" * 70)
        
        adequacy_results = evaluate_adequacy(norm_df, model=adequacy_model)
        results["adequacy"] = adequacy_results
        
        if verbose:
            print_adequacy_results(adequacy_results)
    
    # --- COHERENCE ---
    if run_coherence:
        if verbose:
            print("\n" + "=" * 70)
            print("2. COHERENCE & FLUENCY EVALUATION (LLM-as-Judge)")
            print(f"   Model: {llm_model}")
            print("=" * 70)
        
        coherence_results = evaluate_coherence(
            translations=norm_df["mt"].tolist(),
            sources=norm_df["src"].tolist(),
            target_language=target_language,
            model=llm_model,
            chunk_size_chars=coherence_chunk_size,
        )
        
        # Calculate percentile statistics
        chunk_results = coherence_results.get("chunk_results", [])
        if chunk_results:
            coherence_stats = get_chunk_score_statistics(chunk_results)
            coherence_results["percentiles"] = coherence_stats
        
        results["coherence"] = coherence_results
        
        if verbose:
            print_coherence_results(coherence_results)
    
    # --- TERMINOLOGY ---
    if run_terminology:
        if verbose:
            print("\n" + "=" * 70)
            print("3. TERMINOLOGY CONSISTENCY EVALUATION")
            print(f"   Model: {llm_model}")
            print("=" * 70)
        
        terminology_results = evaluate_terminology(
            source_segments=norm_df["src"].tolist(),
            target_segments=norm_df["mt"].tolist(),
            target_language=target_language,
            model=llm_model,
        )
        results["terminology"] = terminology_results
        
        if verbose:
            print_terminology_results(terminology_results)
    
    return results


def main():
    """Main entry point - run evaluation with configured settings."""
    
    # Thresholds for pass/fail
    thresholds = {
        "adequacy": ADEQUACY_THRESHOLD,
        "coherence": COHERENCE_THRESHOLD,
        "terminology": TERMINOLOGY_THRESHOLD,
    }
    
    # Run evaluation
    results = run_evaluation(
        translation_file=TRANSLATION_FILE,
        target_language=TARGET_LANGUAGE,
        run_adequacy=RUN_ADEQUACY,
        run_coherence=RUN_COHERENCE,
        run_terminology=RUN_TERMINOLOGY,
        adequacy_model=ADEQUACY_MODEL,
        llm_model=LLM_MODEL,
        coherence_chunk_size=COHERENCE_CHUNK_SIZE,
        verbose=True,
    )
    
    # Print summary with pass/fail status
    pass_status, launch_ready = print_summary(
        results,
        thresholds=thresholds,
        file_name=Path(TRANSLATION_FILE).name,
        target_language=TARGET_LANGUAGE,
        segments=results.get("segments"),
    )
    
    # Add pass/fail to results
    results["pass_status"] = pass_status
    results["launch_ready"] = launch_ready
    
    # Save results
    if SAVE_RESULTS:
        output_file = save_results(
            results,
            output_path=OUTPUT_DIR,
            source_file=TRANSLATION_FILE,
            target_language=TARGET_LANGUAGE,
            thresholds=thresholds,
            models={"adequacy": ADEQUACY_MODEL, "llm": LLM_MODEL},
        )
        print(f"\n📁 Detailed results saved to: {output_file}")
    
    return results


if __name__ == "__main__":
    main()
