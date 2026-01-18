"""
Data utilities for translation quality evaluation.

This module provides shared functions for loading and normalizing translation data
from Excel files into a consistent format used by all evaluators.

Common data schema after normalization:
    - src: Source text (English)
    - mt: Machine translation (target language)
    - language: Target language name (optional)
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import pandas as pd


def load_excel(file_path: str | Path, sheet_name: Optional[str | int] = 0) -> pd.DataFrame:
    """
    Load data from an Excel file.
    
    Args:
        file_path: Path to the Excel file
        sheet_name: Sheet to load - name (str), index (int), or 0 for first sheet
    
    Returns:
        DataFrame with raw data from the Excel file
    
    Raises:
        FileNotFoundError: If the file doesn't exist
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")
    
    df = pd.read_excel(path, sheet_name=sheet_name)
    print(f"Loaded {len(df)} rows from {path.name}")
    return df


def normalize_for_scoring(
    df: pd.DataFrame,
    default_language: Optional[str] = None
) -> pd.DataFrame:
    """
    Normalize DataFrame columns to standard schema for evaluation.
    
    This function converts various column naming conventions to the
    standardized schema used by all evaluators:
        - 'src': source text
        - 'mt': machine translation  
        - 'language': target language (optional)
    
    Args:
        df: DataFrame with 'source' and 'translation' columns
        default_language: Fallback language if not in DataFrame
    
    Returns:
        Normalized DataFrame with 'src', 'mt', and optionally 'language' columns
    
    Raises:
        ValueError: If required columns are missing
    
    Example:
        >>> raw_df = pd.read_excel("translations.xlsx")
        >>> norm_df = normalize_for_scoring(raw_df, default_language="Chinese-simplified")
        >>> print(norm_df.columns)
        Index(['src', 'mt', 'language'], dtype='object')
    """
    # Check for required columns
    source_col = "source" if "source" in df.columns else None
    mt_col = "translation" if "translation" in df.columns else None

    if source_col is None or mt_col is None:
        raise ValueError(
            f"Expected columns 'source' and 'translation'. "
            f"Found: {list(df.columns)}"
        )

    # Build normalized DataFrame
    out = pd.DataFrame({
        "src": df[source_col].astype(str),
        "mt": df[mt_col].astype(str),
    })

    # Add language column if available or provided as default
    if "language" in df.columns:
        out["language"] = df["language"].astype(str)
    elif default_language is not None:
        out["language"] = default_language

    # Clean up string representations of NaN
    out = out.replace({"nan": ""})
    
    return out


def combine_texts(
    df: pd.DataFrame,
    column: str = "src",
    numbered: bool = True,
    separator: str = "\n"
) -> str:
    """
    Combine text segments into a single string.
    
    Useful for providing context to LLM evaluators that need to see
    the full document at once.
    
    Args:
        df: DataFrame containing text segments
        column: Column name to combine
        numbered: If True, prefix each segment with its index (e.g., "[0] text...")
        separator: String to use between segments
    
    Returns:
        Combined text as a single string
    
    Example:
        >>> combined = combine_texts(norm_df, column="src", numbered=True)
        >>> print(combined[:100])
        [0] First segment text...
        [1] Second segment text...
    """
    texts = df[column].tolist()
    
    if numbered:
        lines = [f"[{i}] {text}" for i, text in enumerate(texts)]
    else:
        lines = texts
    
    return separator.join(lines)

