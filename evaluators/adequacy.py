"""
Adequacy Evaluator using COMETKiwi.

This module evaluates translation adequacy (meaning preservation) using the
COMETKiwi model from Unbabel. COMETKiwi is a reference-free quality estimation
model that scores how well the translation conveys the source meaning.

Model: Unbabel/wmt22-cometkiwi-da
Output: Per-segment scores from 0 to 1 (higher = better adequacy)

Requirements:
    - unbabel-comet>=2.0.0
    - Hugging Face account with access to the model (requires license acceptance)
    - HF_TOKEN environment variable for authentication

Usage:
    >>> from evaluators.adequacy import evaluate_adequacy
    >>> from evaluators.data_utils import load_excel, normalize_for_scoring
    >>> 
    >>> df = load_excel("translations.xlsx")
    >>> norm_df = normalize_for_scoring(df, default_language="Chinese-simplified")
    >>> results = evaluate_adequacy(norm_df)
    >>> print(f"Average score: {results['system_score']:.3f}")
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

# Model identifier on Hugging Face
COMET_MODEL = "Unbabel/wmt22-cometkiwi-da"


def _authenticate_huggingface() -> None:
    """
    Authenticate with Hugging Face using token from environment.
    
    The token should be set in the HF_TOKEN or hf_token environment variable.
    Required for accessing gated models like COMETKiwi.
    """
    from huggingface_hub import login
    
    hf_token = os.getenv("HF_TOKEN") or os.getenv("hf_token")
    if hf_token:
        login(hf_token)
    else:
        print("Warning: No Hugging Face token found. Model access may fail.")


def _load_comet_model(model_name: str = COMET_MODEL):
    """
    Download and load a COMET model.
    
    Args:
        model_name: Hugging Face model identifier
    
    Returns:
        Loaded COMET model ready for prediction
    
    Note:
        First run will download the model (~1GB). Subsequent runs use cache.
    """
    from comet import download_model, load_from_checkpoint
    
    model_path = download_model(model_name)
    model = load_from_checkpoint(model_path)
    return model


def evaluate_adequacy(
    df: pd.DataFrame,
    model: str = COMET_MODEL,
    batch_size: int = 8,
    gpus: int = 1,
    verbose: bool = True
) -> Dict[str, Any]:
    """
    Evaluate translation adequacy using COMETKiwi.
    
    COMETKiwi provides reference-free quality estimation, scoring how well
    the translation preserves the meaning of the source text.
    
    Args:
        df: DataFrame with 'src' and 'mt' columns (from normalize_for_scoring)
        model: COMET model to use (default: Unbabel/wmt22-cometkiwi-da)
        batch_size: Batch size for model inference
        gpus: Number of GPUs to use (0 for CPU-only)
        verbose: Print progress and statistics
    
    Returns:
        Dictionary containing:
            - scores: List of per-segment scores (0-1)
            - system_score: Average score across all segments
            - percentiles: Dict with 10th, 25th, 50th percentiles
            - scored_df: DataFrame with added 'cometkiwi_da_score' column
    
    Example:
        >>> results = evaluate_adequacy(norm_df)
        >>> print(f"System score: {results['system_score']:.3f}")
        >>> print(f"10th percentile: {results['percentiles']['p10']:.3f}")
    
    Note:
        Scores around 0.7-0.8 typically indicate good translations.
        Scores below 0.4 often indicate significant meaning loss.
    """
    if verbose:
        print(f"Evaluating {len(df)} segments for adequacy...")
        print(f"Model: {model}")
        print("-" * 50)
    
    # Authenticate and load model
    _authenticate_huggingface()
    comet_model = _load_comet_model(model)
    
    # Prepare data for COMET (requires 'src' and 'mt' keys)
    data = df[["src", "mt"]].to_dict(orient="records")
    
    # Run prediction
    if verbose:
        print(f"Running inference (batch_size={batch_size}, gpus={gpus})...")
    
    output = comet_model.predict(data, batch_size=batch_size, gpus=gpus)
    
    scores = output["scores"]
    system_score = output["system_score"]
    
    # Calculate percentiles for quality distribution analysis
    scores_array = np.array(scores)
    percentiles = {
        "min": float(np.min(scores_array)),
        "p10": float(np.percentile(scores_array, 10)),
        "p20": float(np.percentile(scores_array, 20)),
        "p25": float(np.percentile(scores_array, 25)),
        "p50": float(np.percentile(scores_array, 50)),
        "mean": float(np.mean(scores_array)),
        "max": float(np.max(scores_array)),
    }
    
    # Create scored DataFrame
    scored_df = df.copy()
    scored_df["cometkiwi_da_score"] = scores
    
    if verbose:
        print("\n" + "=" * 50)
        print("ADEQUACY EVALUATION RESULTS")
        print("=" * 50)
        print(f"Segments evaluated: {len(scores)}")
        print(f"\nScore Statistics:")
        print(f"  Min:          {percentiles['min']:.4f}")
        print(f"  10th %ile:    {percentiles['p10']:.4f}")
        print(f"  25th %ile:    {percentiles['p25']:.4f}")
        print(f"  Median (50%): {percentiles['p50']:.4f}")
        print(f"  Average:      {percentiles['mean']:.4f}")
        print(f"  Max:          {percentiles['max']:.4f}")
        print("-" * 50)
        print(f"System Score:   {system_score:.4f}")
    
    return {
        "scores": scores,
        "system_score": system_score,
        "percentiles": percentiles,
        "scored_df": scored_df,
    }


def get_lowest_scoring_segments(
    scored_df: pd.DataFrame,
    n: int = 20,
    score_column: str = "cometkiwi_da_score"
) -> pd.DataFrame:
    """
    Get the N lowest-scoring segments for review.
    
    Useful for identifying problematic translations that may need
    human review or correction.
    
    Args:
        scored_df: DataFrame with score column (from evaluate_adequacy)
        n: Number of segments to return
        score_column: Name of the score column
    
    Returns:
        DataFrame with the N lowest-scoring segments, sorted by score ascending
    
    Example:
        >>> results = evaluate_adequacy(norm_df)
        >>> worst = get_lowest_scoring_segments(results['scored_df'], n=10)
        >>> for _, row in worst.iterrows():
        ...     print(f"Score: {row['cometkiwi_da_score']:.3f}")
        ...     print(f"  SRC: {row['src'][:100]}...")
    """
    return scored_df.nsmallest(n, score_column)[["src", "mt", score_column]]

