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
- Method: Use **COMETKiwi** from Hugging Face (`Unbabel/wmt22-cometkiwi-da`) via the **COMET library** (`unbabel-comet`) to score adequacy, complemented by an **LLM-as-Judge literal translation penalty** system.
- Metric: Quantifiable score (0-1), with adjusted score after penalty
- Implementation strategy:
  1. Run `comet_model.predict([{src, mt}, ...])` in batches (GPU/CPU) to get base COMET score.
  2. **Pass 1 (Terminology LLM)**: Extract a glossary of do-not-translate terms (brands, product names, acronyms, code identifiers) from the source text.
  3. **Pass 2 (Adjustment LLM)**: For each segment, detect violations where do-not-translate terms were unnecessarily translated.
  4. Compute penalty: `p_i = w × (severity_i / 5)`, total `P = min(P_max, Σp_i)` where `w=0.06`, `P_max=0.30`.
  5. Final adjusted score: `comet_adjusted = comet_score - penalty` (clamped to [0,1]).
- Status: ✅ Implemented in `evaluators/overall.ipynb`

#### Coherence & Fluency
- Method: Use an **LLM-as-a-Judge** (Qualitative) via OpenAI API (`gpt-5-nano`) to evaluate coherence and fluency using **chunked evaluation**.
- Metric: Qualitative score (1-5, with labels: Excellent/Good/Acceptable/Poor/Very Poor)
- Implementation strategy:
  1. Split document into chunks of ~30 segments to handle long documents within token limits.
  2. LLM evaluates each chunk as a native speaker would: assessing logical flow, natural phrasing, and readability.
  3. Aggregate results: weighted-average scores by segment count, combine all issues with original segment indices.
  4. Returns structured JSON with score, label, rationale, and specific issues (with segment indices and severity).
  5. Issue types tracked: literal_translation, terminology_error, unnatural_fluency, awkward_phrasing, word_choice_error, grammar_error, sentence_structure_error, register_mismatch, punctuation_error, other.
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
