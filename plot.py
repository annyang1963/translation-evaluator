"""
Visualization Module for Translation Quality Evaluation.

This module provides visual plots and charts to help understand evaluation results:
- Score distributions (histograms) when raw scores available
- Percentile breakdowns with thresholds
- Term-level analysis

Usage:
    # From Python
    from plot import plot_results
    from report import load_results
    
    results = load_results("reports/evaluation.json")
    plot_results(results)
    
    # From command line
    python plot.py reports/evaluation.json
    python plot.py reports/evaluation.json --save  # Save plot to file
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, Optional

import matplotlib.pyplot as plt
import numpy as np

from report import load_results


# =============================================================================
# COLOR SCHEME
# =============================================================================

COLORS = {
    "pass": "#27ae60",      # Green
    "fail": "#c0392b",      # Red
    "neutral": "#3498db",   # Blue
    "warning": "#f39c12",   # Orange
    "threshold": "#e74c3c", # Bright red for threshold line
    "bar": "#5dade2",       # Light blue
    "p10": "#e67e22",       # Orange for 10th percentile
    "histogram": "#85c1e9", # Light blue for histogram
}


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

def _get_color_for_score(score: float, threshold: float) -> str:
    """Return color based on whether score passes threshold."""
    if score is None:
        return COLORS["neutral"]
    return COLORS["pass"] if score >= threshold else COLORS["fail"]


# =============================================================================
# SECTION 1: ADEQUACY SUBPLOT
# =============================================================================

def _plot_adequacy(
    ax_hist: plt.Axes,
    ax_pctl: plt.Axes,
    adequacy: Dict[str, Any],
    threshold: float,
) -> None:
    """
    Plot adequacy section: histogram of raw scores + percentile breakdown.
    
    Args:
        ax_hist: Axes for histogram (left)
        ax_pctl: Axes for percentiles (right)
        adequacy: Adequacy results with 'scores' and 'percentiles'
        threshold: Pass/fail threshold
    """
    scores = adequacy.get("scores", [])
    percentiles = adequacy.get("percentiles", {})
    segments = adequacy.get("segments_evaluated", len(scores) if scores else 0)
    
    # --- LEFT: Histogram of raw scores ---
    if scores:
        # Create histogram
        n, bins, patches = ax_hist.hist(
            scores, bins=25, edgecolor='black', alpha=0.8, color=COLORS["histogram"]
        )
        
        # Color bars based on threshold
        for patch, left_edge in zip(patches, bins[:-1]):
            if left_edge < threshold:
                patch.set_facecolor(COLORS["fail"])
                patch.set_alpha(0.7)
            else:
                patch.set_facecolor(COLORS["pass"])
                patch.set_alpha(0.8)
        
        # Add threshold line
        ax_hist.axvline(x=threshold, color=COLORS["threshold"], linestyle='--', 
                       linewidth=2.5, label=f'10th %ile Threshold: {threshold}')
        
        # Add 10th percentile line
        p10 = percentiles.get("p10", 0)
        if p10:
            ax_hist.axvline(x=p10, color=COLORS["p10"], linestyle=':', 
                           linewidth=2.5, label=f'10th %ile: {p10:.3f}')
        
        ax_hist.set_xlabel('COMETKiwi Score', fontsize=10)
        ax_hist.set_ylabel('Number of Segments', fontsize=10)
        ax_hist.set_title('Score Distribution', fontsize=11, fontweight='bold')
        ax_hist.legend(loc='upper left', fontsize=9)
        ax_hist.set_xlim(0, 1)
        ax_hist.grid(axis='y', alpha=0.3)
    else:
        ax_hist.text(0.5, 0.5, 'No raw scores\navailable', ha='center', va='center',
                    fontsize=12, transform=ax_hist.transAxes, color='gray')
        ax_hist.set_title('Score Distribution', fontsize=11, fontweight='bold')
    
    # --- RIGHT: Percentile breakdown ---
    if percentiles:
        labels = ['Min', '10th', '25th', 'Median', 'Mean', 'Max']
        values = [
            percentiles.get("min", 0),
            percentiles.get("p10", 0),
            percentiles.get("p25", 0),
            percentiles.get("p50", 0),
            percentiles.get("mean", 0),
            percentiles.get("max", 0),
        ]
        
        # Colors: highlight 10th percentile
        colors = []
        for i, v in enumerate(values):
            if v is None:
                colors.append(COLORS["neutral"])
            elif i == 1:  # 10th percentile
                colors.append(COLORS["p10"])
            elif v < threshold:
                colors.append(COLORS["fail"])
            else:
                colors.append(COLORS["pass"])
        
        values = [v if v is not None else 0 for v in values]
        
        x_pos = np.arange(len(labels))
        bars = ax_pctl.bar(x_pos, values, color=colors, edgecolor='black', alpha=0.85, width=0.6)
        
        # Threshold line
        ax_pctl.axhline(y=threshold, color=COLORS["threshold"], linestyle='--', linewidth=2)
        
        # Value labels
        for bar, val in zip(bars, values):
            ax_pctl.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.02,
                        f'{val:.3f}', ha='center', va='bottom', fontsize=9, fontweight='bold')
        
        ax_pctl.set_xticks(x_pos)
        ax_pctl.set_xticklabels(labels, fontsize=9)
        ax_pctl.set_ylabel('Score', fontsize=10)
        ax_pctl.set_title('Statistics', fontsize=11, fontweight='bold')
        ax_pctl.set_ylim(0, 1.15)
        ax_pctl.grid(axis='y', alpha=0.3)
        
        # Pass/fail status
        p10 = percentiles.get("p10", 0)
        passed = p10 is not None and p10 >= threshold
        status = "✓ PASS" if passed else "✗ FAIL"
        status_color = COLORS["pass"] if passed else COLORS["fail"]
        info = f'{status} | 10th %ile: {p10:.3f} | Threshold: {threshold}'
        ax_pctl.text(0.5, -0.15, info, transform=ax_pctl.transAxes, fontsize=10,
                    ha='center', fontweight='bold', color=status_color)
    else:
        ax_pctl.text(0.5, 0.5, 'No percentiles\navailable', ha='center', va='center',
                    fontsize=12, transform=ax_pctl.transAxes, color='gray')
        ax_pctl.set_title('Statistics', fontsize=11, fontweight='bold')


# =============================================================================
# SECTION 2: COHERENCE SUBPLOT
# =============================================================================

def _plot_coherence(
    ax_hist: plt.Axes,
    ax_pctl: plt.Axes,
    coherence: Dict[str, Any],
    threshold: float,
) -> None:
    """
    Plot coherence section: histogram of chunk scores + percentile breakdown.
    
    Args:
        ax_hist: Axes for histogram (left)
        ax_pctl: Axes for percentiles (right)
        coherence: Coherence results with 'chunk_results' and 'percentiles'
        threshold: Pass/fail threshold
    """
    chunk_results = coherence.get("chunk_results", [])
    percentiles = coherence.get("percentiles", {})
    chunks_evaluated = coherence.get("chunks_evaluated", len(chunk_results))
    
    # Extract scores from chunk results
    scores = [cr.get("score") for cr in chunk_results if cr.get("score") is not None]
    
    # --- LEFT: Histogram of chunk scores ---
    if scores:
        # Discrete bins for 1-5 scale
        bins = [0.5, 1.5, 2.5, 3.5, 4.5, 5.5]
        n, _, patches = ax_hist.hist(scores, bins=bins, edgecolor='black', alpha=0.85)
        
        # Color bars based on score value
        score_colors = {
            0: COLORS["fail"],
            1: COLORS["fail"],
            2: COLORS["warning"],
            3: COLORS["pass"],
            4: COLORS["pass"],
        }
        for i, patch in enumerate(patches):
            score_val = i + 1
            if score_val < threshold:
                patch.set_facecolor(COLORS["fail"])
            else:
                patch.set_facecolor(COLORS["pass"])
        
        # Threshold line
        ax_hist.axvline(x=threshold, color=COLORS["threshold"], linestyle='--',
                       linewidth=2.5, label=f'10th %ile Threshold: {threshold}')
        # Add 10th percentile line
        p10 = percentiles.get("p10", 0)
        if p10:
            ax_hist.axvline(x=p10, color=COLORS["p10"], linestyle=':', 
                           linewidth=2.5, label=f'10th %ile: {p10:.3f}')
        
        ax_hist.set_xlabel('Coherence Score', fontsize=10)
        ax_hist.set_ylabel('Number of Chunks', fontsize=10)
        ax_hist.set_title('Chunk Score Distribution', fontsize=11, fontweight='bold')
        ax_hist.set_xticks([1, 2, 3, 4, 5])
        ax_hist.legend(loc='upper left', fontsize=9)
        ax_hist.grid(axis='y', alpha=0.3)
    else:
        ax_hist.text(0.5, 0.5, 'No chunk scores\navailable', ha='center', va='center',
                    fontsize=12, transform=ax_hist.transAxes, color='gray')
        ax_hist.set_title('Chunk Score Distribution', fontsize=11, fontweight='bold')
    
    # --- RIGHT: Percentile breakdown ---
    if percentiles:
        labels = ['Min', '10th', '25th', 'Median', 'Mean', 'Max']
        values = [
            percentiles.get("min", 0),
            percentiles.get("p10", 0),
            percentiles.get("p25", 0),
            percentiles.get("median", percentiles.get("p50", 0)),
            percentiles.get("mean", 0),
            percentiles.get("max", 0),
        ]
        
        # Colors
        colors = []
        for i, v in enumerate(values):
            if v is None:
                colors.append(COLORS["neutral"])
            elif i == 1:  # 10th percentile
                colors.append(COLORS["p10"])
            elif v < threshold:
                colors.append(COLORS["fail"])
            else:
                colors.append(COLORS["pass"])
        
        values = [v if v is not None else 0 for v in values]
        
        x_pos = np.arange(len(labels))
        bars = ax_pctl.bar(x_pos, values, color=colors, edgecolor='black', alpha=0.85, width=0.6)
        
        # Threshold line
        ax_pctl.axhline(y=threshold, color=COLORS["threshold"], linestyle='--', linewidth=2)
        
        # Value labels
        for bar, val in zip(bars, values):
            ax_pctl.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.1,
                        f'{val:.2f}', ha='center', va='bottom', fontsize=9, fontweight='bold')
        
        ax_pctl.set_xticks(x_pos)
        ax_pctl.set_xticklabels(labels, fontsize=9)
        ax_pctl.set_ylabel('Score (1-5)', fontsize=10)
        ax_pctl.set_title('Statistics', fontsize=11, fontweight='bold')
        ax_pctl.set_ylim(0, 5.8)
        ax_pctl.grid(axis='y', alpha=0.3)
        
        # Pass/fail status
        p10 = percentiles.get("p10", 0)
        label = coherence.get("label", "")
        passed = p10 is not None and p10 >= threshold
        status = "✓ PASS" if passed else "✗ FAIL"
        status_color = COLORS["pass"] if passed else COLORS["fail"]
        info = f'{status} | 10th %ile: {p10:.2f} | Threshold: {threshold} | {label}'
        ax_pctl.text(0.5, -0.15, info, transform=ax_pctl.transAxes, fontsize=10,
                    ha='center', fontweight='bold', color=status_color)
    else:
        ax_pctl.text(0.5, 0.5, 'No percentiles\navailable', ha='center', va='center',
                    fontsize=12, transform=ax_pctl.transAxes, color='gray')
        ax_pctl.set_title('Statistics', fontsize=11, fontweight='bold')


# =============================================================================
# SECTION 3: TERMINOLOGY SUBPLOT
# =============================================================================

def _plot_terminology(
    ax_terms: plt.Axes,
    ax_scores: plt.Axes,
    terminology: Dict[str, Any],
    threshold: float,
    top_n: int = 5,
) -> None:
    """
    Plot terminology section: lowest 5 terms + overall scores.
    
    Args:
        ax_terms: Axes for term bar chart (left)
        ax_scores: Axes for overall scores (right)
        terminology: Terminology results with 'term_results'
        threshold: Pass/fail threshold
        top_n: Number of lowest-scoring terms to show
    """
    term_results = terminology.get("term_results", [])
    final_score = terminology.get("terminology_score", 0)
    consistency = terminology.get("consistency_score", 0)
    compliance = terminology.get("compliance_score", 0)
    keep_count = terminology.get("keep_terms_count", 0)
    translate_count = terminology.get("translate_terms_count", 0)
    
    # --- LEFT: Lowest 5 terms ---
    if term_results:
        # Sort by score (ascending) and take lowest N
        sorted_terms = sorted(term_results, key=lambda x: x.get("score", 0))[:top_n]
        sorted_terms = sorted_terms[::-1]  # Reverse for display
        
        terms = [t.get("term", "")[:30] for t in sorted_terms]
        scores = [t.get("score", 0) for t in sorted_terms]
        policies = [t.get("policy", "?") for t in sorted_terms]
        
        # Colors based on score
        colors = [COLORS["fail"] if s < 0.5 else COLORS["warning"] if s < 0.8 else COLORS["pass"]
                  for s in scores]
        
        y_pos = np.arange(len(terms))
        bars = ax_terms.barh(y_pos, scores, color=colors, edgecolor='black', alpha=0.85, height=0.6)
        
        # Labels with policy
        for i, (score, policy) in enumerate(zip(scores, policies)):
            label = f'{score:.2f} [{policy}]'
            if score > 0.25:
                ax_terms.text(score - 0.02, i, label, va='center', ha='right',
                             fontsize=9, fontweight='bold', color='white')
            else:
                ax_terms.text(score + 0.02, i, label, va='center', ha='left',
                             fontsize=9, fontweight='bold')
        
        ax_terms.set_yticks(y_pos)
        ax_terms.set_yticklabels(terms, fontsize=9)
        ax_terms.set_xlabel('Score', fontsize=10)
        ax_terms.set_title(f'Lowest {top_n} Terms', fontsize=11, fontweight='bold')
        ax_terms.set_xlim(0, 1.1)
        ax_terms.axvline(x=0.5, color=COLORS["threshold"], linestyle=':', linewidth=2, alpha=0.7)
        ax_terms.grid(axis='x', alpha=0.3)
    else:
        ax_terms.text(0.5, 0.5, 'No term results\navailable', ha='center', va='center',
                     fontsize=12, transform=ax_terms.transAxes, color='gray')
        ax_terms.set_title(f'Lowest {top_n} Terms', fontsize=11, fontweight='bold')
    
    # --- RIGHT: Overall scores ---
    categories = ['Consistency\n(TRANSLATE)', 'Compliance\n(KEEP)', 'Final\nScore']
    values = [consistency, compliance, final_score]
    
    # Colors based on threshold
    colors = [_get_color_for_score(v, threshold) for v in values]
    colors[2] = COLORS["p10"] if final_score >= threshold else COLORS["fail"]  # Highlight final
    
    x_pos = np.arange(len(categories))
    bars = ax_scores.bar(x_pos, values, color=colors, edgecolor='black', alpha=0.85, width=0.5)
    
    # Threshold line
    ax_scores.axhline(y=threshold, color=COLORS["threshold"], linestyle='--', linewidth=2)
    
    # Value labels
    for bar, val in zip(bars, values):
        ax_scores.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.02,
                      f'{val:.2f}', ha='center', va='bottom', fontsize=11, fontweight='bold')
    
    ax_scores.set_xticks(x_pos)
    ax_scores.set_xticklabels(categories, fontsize=9)
    ax_scores.set_ylabel('Score', fontsize=10)
    ax_scores.set_title('Terminology Scores', fontsize=11, fontweight='bold')
    ax_scores.set_ylim(0, 1.15)
    ax_scores.grid(axis='y', alpha=0.3)
    
    # Pass/fail status
    passed = final_score >= threshold
    status = "✓ PASS" if passed else "✗ FAIL"
    status_color = COLORS["pass"] if passed else COLORS["fail"]
    info = f'{status} | Score: {final_score:.2f} | Threshold: {threshold}'
    ax_scores.text(0.5, -0.15, info, transform=ax_scores.transAxes, fontsize=10,
                  ha='center', fontweight='bold', color=status_color)


# =============================================================================
# MAIN PLOT FUNCTION
# =============================================================================

def plot_results(
    results: Dict[str, Any],
    save_path: Optional[str] = None,
    show: bool = True,
) -> plt.Figure:
    """
    Generate a combined visualization with all three evaluation dimensions.
    
    Creates a 3-row, 2-column layout:
    - Row 1: Adequacy (histogram + percentiles)
    - Row 2: Coherence (histogram + percentiles)
    - Row 3: Terminology (lowest terms + scores)
    
    Args:
        results: Full evaluation results dictionary
        save_path: Path to save the figure (optional)
        show: Whether to display the plot
    
    Returns:
        The matplotlib Figure object
    """
    # Get thresholds from metadata
    metadata = results.get("metadata", {})
    thresholds = metadata.get("thresholds", {
        "adequacy": 0.7,
        "coherence": 3.0,
        "terminology": 0.8,
    })
    
    source_file = metadata.get("source_file", "evaluation")
    file_name = Path(source_file).name if source_file else "Evaluation Results"
    
    # Create figure with 3 rows, 2 columns
    fig, axes = plt.subplots(3, 2, figsize=(14, 12))
    
    # Title
    fig.suptitle(f'Translation Quality Evaluation\n{file_name}',
                 fontsize=14, fontweight='bold', y=0.98)
    
    # Row labels
    row_labels = ['ADEQUACY', 'COHERENCE', 'TERMINOLOGY']
    for i, label in enumerate(row_labels):
        fig.text(0.02, 0.88 - i*0.31, label, fontsize=12, fontweight='bold',
                rotation=90, va='center', ha='center',
                bbox=dict(boxstyle='round', facecolor='lightgray', alpha=0.3))
    
    # --- Row 1: Adequacy ---
    if results.get("adequacy"):
        _plot_adequacy(
            axes[0, 0], axes[0, 1],
            results["adequacy"],
            thresholds.get("adequacy", 0.7)
        )
    else:
        axes[0, 0].text(0.5, 0.5, 'Adequacy not evaluated', ha='center', va='center',
                       fontsize=14, transform=axes[0, 0].transAxes)
        axes[0, 1].text(0.5, 0.5, 'Adequacy not evaluated', ha='center', va='center',
                       fontsize=14, transform=axes[0, 1].transAxes)
    
    # --- Row 2: Coherence ---
    if results.get("coherence"):
        _plot_coherence(
            axes[1, 0], axes[1, 1],
            results["coherence"],
            thresholds.get("coherence", 3.0)
        )
    else:
        axes[1, 0].text(0.5, 0.5, 'Coherence not evaluated', ha='center', va='center',
                       fontsize=14, transform=axes[1, 0].transAxes)
        axes[1, 1].text(0.5, 0.5, 'Coherence not evaluated', ha='center', va='center',
                       fontsize=14, transform=axes[1, 1].transAxes)
    
    # --- Row 3: Terminology ---
    if results.get("terminology"):
        _plot_terminology(
            axes[2, 0], axes[2, 1],
            results["terminology"],
            thresholds.get("terminology", 0.8)
        )
    else:
        axes[2, 0].text(0.5, 0.5, 'Terminology not evaluated', ha='center', va='center',
                       fontsize=14, transform=axes[2, 0].transAxes)
        axes[2, 1].text(0.5, 0.5, 'Terminology not evaluated', ha='center', va='center',
                       fontsize=14, transform=axes[2, 1].transAxes)
    
    plt.tight_layout()
    plt.subplots_adjust(top=0.93, left=0.08, hspace=0.35)
    
    if save_path:
        plt.savefig(save_path, dpi=150, bbox_inches='tight')
        print(f"📊 Plot saved to: {save_path}")
    
    if show:
        plt.show()
    else:
        plt.close()
    
    return fig


# =============================================================================
# CLI ENTRY POINT
# =============================================================================

def main():
    """
    CLI entry point for generating plots.
    
    Usage:
        python plot.py <results.json> [--save] [--no-show]
    """
    if len(sys.argv) < 2:
        print("Usage: python plot.py <results.json> [--save] [--no-show]")
        print("\nGenerate visualization from evaluation results.")
        print("\nOptions:")
        print("  --save     Save plot to PNG file in reports/ directory")
        print("  --no-show  Don't display plot (useful with --save)")
        print("\nExample:")
        print("  python plot.py reports/evaluation.json")
        print("  python plot.py reports/evaluation.json --save")
        
        # Show available reports
        reports_dir = Path("reports")
        if reports_dir.exists():
            json_files = list(reports_dir.glob("*_eval_*.json"))
            if json_files:
                print("\nAvailable reports:")
                for f in sorted(json_files)[-5:]:
                    print(f"  python plot.py {f}")
        
        sys.exit(1)
    
    file_path = sys.argv[1]
    save_plot = "--save" in sys.argv
    show_plot = "--no-show" not in sys.argv
    
    try:
        results = load_results(file_path)
        
        # Generate save path if needed
        save_path = None
        if save_plot:
            base_name = Path(file_path).stem
            save_path = f"reports/{base_name}_plot.png"
        
        # Create combined plot
        plot_results(results, save_path=save_path, show=show_plot)
        
    except FileNotFoundError as e:
        print(f"Error: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"Error generating plot: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
