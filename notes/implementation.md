## Implementation notes (living doc)

This document tracks decisions and the concrete implementation plan as we build.

### Current state (2026-01-18)
- `evaluators/overall.ipynb` is **complete** with:
  - COMETKiwi scoring via COMET library
  - LLM-as-judge literal translation penalty (Pass 1 + Pass 2)
  - Adjusted COMET score computation
- `evaluators/Coherence.ipynb` is **complete** with:
  - LLM-as-judge coherence & fluency evaluation (1-5 scale)
  - Chunked evaluation for long documents
- `evaluators/Terminology.ipynb` is **complete** with:
  - LLM-based terminology extraction (KEEP/TRANSLATE policies)
  - LLM-based translation finding (batch by term)
  - HHI consistency scoring for TRANSLATE terms
  - Binary compliance scoring for KEEP terms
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

### Completed implementation (Terminology.ipynb → Terminology Consistency)
The `evaluators/Terminology.ipynb` notebook implements the **Terminology Consistency** dimension:

#### Overview
1. **Data loading**: Load `.xlsx` files, normalize to `src`/`mt`/`language` schema
2. **Term extraction**: LLM extracts terminology with policy classification (KEEP/TRANSLATE)
3. **Translation finding**: LLM finds how each term was translated (batch by term)
4. **Scoring**: HHI for TRANSLATE terms, binary compliance for KEEP terms
5. **Export**: Results with per-term scores and violations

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

#### Extraction (LLM-based, source-side)
- **Input**: Combined source text (numbered segments)
- **Output**: list of `{term, policy}`
- **Rules**:
  - Exclude common nouns and generic technical concepts
  - Prefer multi-word proper nouns
  - If uncertain, omit the term
- **Deduplication**: Case-insensitive deduplication of extracted terms
- Extraction is **high-precision, low-recall** by design

#### Translation Finding (LLM-based, target-side)
- **Batch by term**: One LLM call per term for accuracy
- **Pre-filtering**: Only send segments containing the term (case-insensitive match)
- **Occurrence tracking**: Count expected occurrences in source, validate against found translations
- **Normalization rules in prompt**:
  - Minimal extraction (no surrounding context)
  - Use half-width brackets `()`
  - Lowercase English
  - No extra spaces

#### Scoring Logic

**1. TRANSLATE terms → Consistency via HHI**
- Collect all target realizations across segments
- Normalize: lowercase, strip whitespace
- Compute HHI: `HHI = Σ(p_i²)` where p_i is proportion of each distinct translation
- `TermConsistencyScore = HHI` (1.0 = perfectly consistent, lower = inconsistent)
- Aggregate across terms: simple mean

**2. KEEP terms → Compliance check (binary)**
- Compare translation to source term (case-insensitive)
- Preserved → PASS (score = 1.0)
- Translated / partially translated / transliterated → FAIL (score = 0)
- `TerminologyComplianceScore = mean(KEEP_term_scores)`

#### Final Terminology Score (0–1)
```
TerminologyScore = 0.6 × TerminologyConsistencyScore + 0.4 × TerminologyComplianceScore
```
Weights configurable:
- Marketing / branding → increase compliance weight
- Technical docs → increase consistency weight

#### Key Outputs
- `terminology_score`: Final weighted score (0-1)
- `compliance_score`: KEEP terms compliance (0-1)
- `consistency_score`: TRANSLATE terms HHI average (0-1)
- `results`: Per-term details (policy, expected/found counts, score, violations)
- `translations_by_term`: Raw LLM output for debugging

#### Reporting Format
```
📌 ChatGPT [KEEP]: PASS ✓ (Score: 1.00)
   Expected: 5, Found: 5
   Preserved: 5, Translated: 0, Omitted: 0

📌 prompt [TRANSLATE]: HHI=0.720 → Score: 0.72 (varied)
   Expected: 12, Found: 12
   Unique translations: 2
   Variants: ['提示词', '提示']

KEEP terms (Compliance):       3 terms, Score: 0.85
TRANSLATE terms (Consistency): 13 terms, Score: 0.91

🎯 FINAL TERMINOLOGY SCORE: 0.89
```
