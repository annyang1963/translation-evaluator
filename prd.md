## PRD - Translation Quality Evaluator

### Goal
Build a translation evaluation system that scores machine translations across these dimensions:
- Adequacy
- Coherence & Fluency
- Terminology Consistency
- Factual Accuracy

### Users / Use-cases
- Produce a report that is easy to share (CSV) + optional qualitative notes from an LLM-as-judge

### Inputs (current datasets)
The current workspace uses Excel (`.xlsx`) files under `data/`.


### Normalized record contract (internal)
All rows will be normalized into a common “segment record”:
- `source`: string
- `translation`: string
- `language` (optional): string

### Outputs
- **Per-segment scoring table**: one row per segment with scores for each dimension + optional rationale/error tags
- **Aggregates**: per dataset/sheet and overall summary (mean/median, percentiles, pass rate for factual, etc.)
- **Artifacts**: write back to `reports/` (to be created) as `.xlsx` and/or `.csv`

### Method
#### Adequacy
- **Method**: Use **COMETKiwi** from Hugging Face (`Unbabel/wmt22-cometkiwi-da`) via the **COMET library** (`unbabel-comet`) to score adequacy.
- **Metric**: Quantifiable score (0-1)
- **Implementation**:
  1. Load and normalize data to `src`/`mt`/`language` schema
  2. Run `comet_model.predict([{src, mt}, ...])` in batches (GPU/MPS/CPU)
  3. Report per-segment scores and percentile statistics
- **Note**: Do-not-translate term handling moved to Terminology Consistency evaluation
- Status: ✅ Implemented in `evaluators/Adequacy.ipynb`

#### Coherence & Fluency
- **Method**: Use an **LLM-as-a-Judge** via OpenAI API (`gpt-5-nano`) with **character-based chunking** and **holistic evaluation**.
- **Metric**: Qualitative score (1-5, with labels: Excellent/Good/Acceptable/Poor/Very Poor)

**Chunking Strategy**:
- Chunk by **source character count** (~500 chars per chunk by default)
- Each chunk evaluated holistically as continuous text (not sentence-by-sentence)
- Source and translation provided as separate blocks (not interleaved)

**Evaluation Approach ("Native Reading Effort Test")**:
- LLM acts as "skeptical native editor" — critical, not polite
- Focus on reading effort: pauses, re-reading, mental re-parsing
- Reward "native-sounding" only, NOT just "understandable"
- Holistic assessment: logical flow, pronoun consistency, natural connectives

**Hard Score Caps (enforced in prompt)**:
- Frequent re-reading required → score ≤ 2
- Cross-sentence coherence problems → score ≤ 3
- Repeated literal/machine-like patterns → score ≤ 2
- If concrete fixes can be identified → score ≤ 4 (not 5)

**Scoring Rubric**:
| Score | Label | Description |
|-------|-------|-------------|
| 5 | Excellent | Indistinguishable from professional native writing. Rare. |
| 4 | Good | Native-quality, at most 1-2 minor issues |
| 3 | Acceptable | Clearly translated, some non-native phrasing |
| 2 | Poor | Heavily machine-translated, sustained reading effort |
| 1 | Very Poor | Severe disfluency or coherence breakdowns |

**Aggregation**:
- Average scores across chunks
- Also report 10th percentile to reveal worst-case chunks
- Combined rationale from all chunks

- Status: ✅ Implemented in `evaluators/Coherence.ipynb`

#### Terminology Consistency
- **Goal**: Evaluate terminology handling: penalize untranslated terms that should be translated, and translated terms that should remain in English.
- **Metric**: Quantifiable score (0-1)

**Terminology Types** — Each extracted source term is classified into exactly one policy:
- `KEEP`: Must remain in English in the target (brand names, product names, coined terms, model names, APIs, UI labels)
- `TRANSLATE`: Expected to be translated; consistency matters

**Extraction (LLM-based, source-side)**:
- Input: source text segments (combined)
- Output: list of `{term, policy}`
- Rules: Exclude common nouns; prefer multi-word proper nouns; if uncertain, omit
- High-precision, low-recall by design
- Deduplicate terms with variant capitalization (case-insensitive)

**Evaluation Logic (target-side)**:

1. **Find translations**: For each term, use LLM to extract exact translations from target segments
   - Process one term at a time (batch by term) for accuracy
   - Pre-filter segments containing the term before calling LLM
   - Track expected vs found occurrences for validation

2. **TRANSLATE terms → Consistency via HHI**
   - Collect all target realizations across segments
   - Compute HHI: `HHI = Σ(p_i²)` where p_i is proportion of each distinct translation
   - `TermConsistencyScore = HHI` (1.0 = perfectly consistent)
   - Normalize translations: lowercase, half-width brackets, collapse spaces

3. **KEEP terms → Compliance check (binary)**
   - Exact match preserved (case-insensitive) → PASS (score = 1.0)
   - Translated/transliterated → FAIL (score = 0)
   - `TerminologyComplianceScore = mean(KEEP_term_scores)`

**Final Terminology Score**:
```
TerminologyScore = 0.6 × TerminologyConsistencyScore + 0.4 × TerminologyComplianceScore
```
Weights configurable: Marketing → increase compliance; Technical → increase consistency

- Status: ✅ Implemented in `evaluators/Terminology.ipynb`

#### Factual Accuracy
- Method: Use an LLM-as-a-Judge to verify factual accuracy and detect any content distortions or hallucinations in the translation.
- Metric: Binary (Pass/Fail)
- Implementation strategy: The LLM will be prompted with the source and its translation and asked to identify any factual discrepancies. It can compare statements in both versions to ensure all facts (technical descriptions, numeric values, program outputs, etc.) are consistent. We can even allow the LLM to use tools or RAG if needed. In most cases, however, the source text serves as the ground truth – the LLM just needs to confirm the target hasn’t deviated.
