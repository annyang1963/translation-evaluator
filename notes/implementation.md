## Implementation notes (living doc)

This document tracks decisions and the concrete implementation plan as we build.

### Current state (2026-01-15)
- `evaluators/overall.ipynb` is **complete** with:
  - COMETKiwi scoring via COMET library
  - LLM-as-judge literal translation penalty (Pass 1 + Pass 2)
  - Adjusted COMET score computation
- `evaluators/*.py` are stubs (logic kept inline in notebook for experimentation).
- Datasets exist in `data/*.xlsx` with two main schemas:
  - Fluency: `component_id`, `progress_key`, `source`, `translation` (+ optional `language`)
  - Assessment: `assessment_id`, `field_key`, `source`, `translation`

### Normalized data model (decision)
We will normalize all rows into a common internal schema:
- `dataset`: `<file>::<sheet>`
- `segment_id`: stable id:
  - `component_id:progress_key` for fluency files
  - `assessment_id:field_key` for assessment files
- `source`, `translation`: strings
- `language` optional
- `metadata`: dict for any extra columns we want to preserve

Rationale: keeps evaluator interfaces consistent across file types and sheets.

Planned future simplification (decision):
- The dataset will be cleaned later to only include: `source`, `translation`, `language` (and optionally a stable id).

### Evaluator interface (decision)
Each evaluator will implement a consistent function signature, returning a per-segment result table:
- Input: a list/df of normalized records
- Output: per-record:
  - `score` (float or int) and `label` (optional)
  - `rationale` (optional, for LLM judge)
  - `errors`/`warnings` (optional)

### Backend decisions (v0)
- **Adequacy (implemented)**: Hugging Face **COMETKiwi** model `Unbabel/wmt22-cometkiwi-da` via the **COMET library** (`unbabel-comet`) (GPU/CPU).
- **Literal translation penalty (implemented)**: OpenAI API with structured outputs for:
  - Pass 1: Do-not-translate terminology extraction (brands, products, acronyms, code identifiers)
  - Pass 2: Per-segment violation detection + severity scoring
  - Penalty formula: `p_i = w × (severity_i / 5)`, `P = min(P_max, Σp_i)` with `w=0.06`, `P_max=0.30`
- **Coherence & Fluency (implemented)**: OpenAI API with `gpt-5-nano` model:
  - Chunked evaluation (~30 segments per chunk) to handle long documents
  - Weighted-average aggregation of chunk scores; combined issues with original indices
  - Structured JSON output with score (1-5), label, rationale, and issues list
  - Issues include segment indices, types, severity for targeted review
- **LLM-as-judge**: use OpenAI models (credentials provided) for:
  - coherence & fluency (✅ implemented in Coherence.ipynb with gpt-5-nano)
  - factual accuracy (planned)
  - terminology extraction (implemented in overall.ipynb)

### Environment caveat (Python 3.14)
`unbabel-comet==2.2.x` currently imports internal `functools` symbols removed in Python 3.14 (`_HashedSeq`). In `evaluators/overall.ipynb` we add a small compatibility shim before importing `comet` so the COMET library can load on Python 3.14.

### Document-level definition (decision)
For coherence & fluency, "document-level" means the **whole document**:
- Default grouping: **one document per `(file, sheet)`** in the current `.xlsx` inputs
- If the cleaned dataset introduces a better document identifier, we will switch grouping accordingly.

### Planned modules (proposed)
- `io/` (to be created)
  - `excel_reader.py`: load `.xlsx`, enumerate sheets, normalize rows
- `evaluators/`
  - `adequacy.py`: COMETKiwi adequacy score (0–1) + literal translation penalty
  - `coherence.py`: LLM-as-judge coherence & fluency (1–5) on grouped text
  - `terminology.py`: term extraction + consistency scoring via HHI (0–10)
  - `factual.py`: LLM-as-judge factual consistency (Pass/Fail)
- `reports/` (to be created)
  - write per-segment + summary aggregates to `.xlsx`/`.csv`

### Dependencies (local dev)
Installed locally to inspect Excel files:
- `pandas==2.2.3`
- `openpyxl==3.1.5`

We will decide later whether to add heavyweight COMET/torch deps locally or use a hosted API.

### Completed implementation (overall.ipynb → Adequacy)
The `evaluators/overall.ipynb` notebook implements the **Adequacy** dimension:
1. **Data loading**: Load `.xlsx` files, normalize to `src`/`mt`/`language` schema
2. **COMETKiwi scoring**: Per-segment quality scores (0-1) using `Unbabel/wmt22-cometkiwi-da`
3. **Pass 1 - Terminology extraction**: LLM extracts do-not-translate terms with structured JSON output
4. **Pass 2 - Violation detection**: LLM judges each segment for literal translation violations, returns severity (1-5)
5. **Penalty computation**: Bounded penalty capped at 0.30 to avoid dominating COMET score
6. **Adjusted score**: `comet_adjusted = cometkiwi_da_score - literal_penalty`
7. **Export**: Summary statistics and CSV output with violations

Key outputs per segment:
- `cometkiwi_da_score`: Raw COMET score
- `literal_violations`: JSON array of detected violations
- `literal_penalty`: Computed penalty (0-0.30)
- `comet_adjusted`: Final adjusted score

### Completed implementation (Coherence.ipynb → Coherence & Fluency)
The `evaluators/Coherence.ipynb` notebook implements the **Coherence & Fluency** dimension:
1. **Data loading**: Load `.xlsx` files, normalize to `src`/`mt`/`language` schema
2. **Chunked evaluation**: Documents split into chunks of ~30 segments to handle long files
3. **LLM-as-Judge**: OpenAI API with `gpt-5-nano` model evaluates each chunk
4. **Aggregation**: Weighted-average scores by segment count; all issues combined with original indices
5. **Structured output**: JSON schema enforcing score (1-5), label, rationale, and issues list
6. **Issue tracking**: Each issue includes segment_index, issue_type, problematic_text, explanation, severity
7. **Export**: Results saved to CSV with full issue details and per-chunk results

Key outputs per document:
- `coherence_score`: Final score 1-5 (rounded weighted average)
- `coherence_score_avg`: Precise weighted average across chunks
- `coherence_label`: Excellent/Good/Acceptable/Poor/Very Poor
- `rationale`: Combined rationale from all chunks
- `issues`: JSON array of specific coherence/fluency issues with segment indices
- `chunks_evaluated`: Number of chunks processed
- `chunk_results`: Per-chunk scores and details (for debugging)

Issue types:
- literal_translation, terminology_error, unnatural_fluency, awkward_phrasing
- word_choice_error, grammar_error, sentence_structure_error
- register_mismatch, punctuation_error, other

Severity levels: minor, moderate, major

### Segment Construction Guidelines

For the most reliable evaluation, follow these construction rules:

1. **Sentence-Level Alignment**: Align your source, hypothesis (MT), and reference (human) files so that each line contains exactly one sentence.

2. **Avoid Concatenation**: Do not combine multiple sentences into one segment unless the entire document is under 512 tokens and you are using a specific "document-level" model.

3. **Handle Titles Separately**: If you are scoring UI strings or a list of titles, evaluate them as a separate batch. Be aware that a **0.6–0.7 on a title might be equivalent in quality to a 0.8 on a full sentence**.

### Terminology Consistency (Planned Implementation)

**Goal**: Extend terminology evaluation beyond consistency to also penalize cases where terms should not be translated but were translated, while keeping metrics interpretable and robust.

#### Terminology Types
Each extracted source term is classified into exactly one policy:
```json
{
  "term": "Agentic AI",
  "policy": "KEEP" | "TRANSLATE"
}
```
- **KEEP**: Must remain in English in the target (brand names, product names, coined terms, model names, APIs, UI labels)
- **TRANSLATE**: Expected to be translated; consistency matters

No probabilistic confidence. All decisions are binary.

#### Extraction (LLM-based, source-side)
- **Input**: source text segments
- **Output**: list of `{term, policy}`
- **Rules**:
  - Exclude common nouns and generic technical concepts
  - Prefer multi-word proper nouns
  - If uncertain, omit the term
- Extraction is **high-precision, low-recall** by design

#### Evaluation Logic (target-side)

**1. TRANSLATE terms → Consistency via HHI**
- For each TRANSLATE term:
  - Collect all target realizations across segments
  - Compute Herfindahl–Hirschman Index: `HHI = Σ(p_i²)` where p_i is proportion of each distinct translation
  - `TermConsistencyScore = 10 × HHI` (10 = perfectly consistent, lower = inconsistent)
- Aggregate across terms: simple mean (default) or frequency-weighted mean

**2. KEEP terms → Compliance check (binary)**
- For each KEEP term:
  - Exact match preserved → PASS (score = 10)
  - Translated / partially translated / transliterated → FAIL (score = 0)
- `TerminologyComplianceScore = mean(KEEP_term_scores)`

#### Final Terminology Score (0–10)
```
TerminologyScore = 0.6 × TerminologyConsistencyScore + 0.4 × TerminologyComplianceScore
```
Weights configurable:
- Marketing / branding → increase compliance weight
- Technical docs → increase consistency weight

#### Reporting & Debuggability (Required)
Always log sub-scores and violations:
```json
{
  "terminology": {
    "overall": 7.8,
    "consistency_hhi": 8.9,
    "compliance_keep": 6.0,
    "violations": [
      {
        "term": "Agentic AI",
        "policy": "KEEP",
        "found": "智能体AI"
      }
    ]
  }
}
```

#### Design Principles (Non-negotiable)
- Do not overload HHI with correctness logic
- Consistency ≠ correctness
- Binary decisions > fuzzy penalties
- Missing a term is better than hallucinating one
- All penalties must be bounded and explainable

### Next implementation steps
- Define a small "runner" script (CLI) that:
  - loads one or more `.xlsx` files
  - normalizes records
  - runs selected evaluators
  - writes outputs to `reports/`
- Implement remaining evaluators:
  - `factual.py`: LLM-as-judge factual accuracy
  - `terminology.py`: Term consistency via HHI + KEEP compliance
- Add prompt templates under `prompts/` for the LLM-as-judge evaluators (factual accuracy).
