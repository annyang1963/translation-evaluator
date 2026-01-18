"""
Translation Quality Evaluators.

This package provides three evaluation dimensions for machine translation quality:

1. **Adequacy** (adequacy.py):
   - Evaluates meaning preservation using COMETKiwi
   - Score: 0-1 (higher = better)
   - Requires: Hugging Face access to Unbabel/wmt22-cometkiwi-da

2. **Coherence & Fluency** (coherence.py):
   - Evaluates native reading flow using LLM-as-judge
   - Score: 1-5 (higher = better)
   - Requires: OpenAI API key

3. **Terminology Consistency** (terminology.py):
   - Evaluates term consistency (TRANSLATE) and compliance (KEEP)
   - Score: 0-1 (higher = better)
   - Requires: OpenAI API key

Quick Start:
    >>> from evaluators import (
    ...     load_excel,
    ...     normalize_for_scoring,
    ...     evaluate_adequacy,
    ...     evaluate_coherence,
    ...     evaluate_terminology
    ... )
    >>> 
    >>> # Load and normalize data
    >>> df = load_excel("translations.xlsx")
    >>> norm_df = normalize_for_scoring(df, default_language="Chinese-simplified")
    >>> 
    >>> # Run evaluations
    >>> adequacy = evaluate_adequacy(norm_df)
    >>> coherence = evaluate_coherence(
    ...     translations=norm_df["mt"].tolist(),
    ...     sources=norm_df["src"].tolist(),
    ...     target_language="Chinese-simplified"
    ... )
    >>> terminology = evaluate_terminology(
    ...     source_segments=norm_df["src"].tolist(),
    ...     target_segments=norm_df["mt"].tolist(),
    ...     target_language="Chinese-simplified"
    ... )
"""

# Data utilities
from evaluators.data_utils import (
    load_excel,
    normalize_for_scoring,
    combine_texts,
)

# Adequacy evaluator (COMETKiwi)
from evaluators.adequacy import (
    evaluate_adequacy,
    get_lowest_scoring_segments,
)

# Coherence evaluator (LLM-as-judge)
from evaluators.coherence import (
    evaluate_coherence,
    get_chunk_score_statistics,
)

# Terminology evaluator (LLM-based)
from evaluators.terminology import (
    evaluate_terminology,
    extract_terminology,
    find_term_translations,
    score_terminology,
    compute_hhi,
)

__all__ = [
    # Data utilities
    "load_excel",
    "normalize_for_scoring",
    "combine_texts",
    # Adequacy
    "evaluate_adequacy",
    "get_lowest_scoring_segments",
    # Coherence
    "evaluate_coherence",
    "get_chunk_score_statistics",
    # Terminology
    "evaluate_terminology",
    "extract_terminology",
    "find_term_translations",
    "score_terminology",
    "compute_hhi",
]
