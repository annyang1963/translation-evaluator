## PRD - Translation Quality Evaluator

### Goal
Build a translation evaluation system that scores machine translations across these dimensions:
### Dimension Definitions

**1. Adequacy**

This dimension assesses the extent to which the translation successfully conveys the meaning of the source text. The goal is to ensure that no information is lost, distorted, or added during the translation process. A high adequacy score means the translation faithfully represents the original content.

**2. Fluency (Coherence & Fluency)**

This measures the linguistic quality of the translated text. A fluent translation reads naturally and is grammatically correct and well-formed in the target language. While adequacy is about conveying the right information, fluency is about doing so in a way that is clear, accessible, and easily understandable for the target audience. The evaluation focuses on reading effort — does the text feel native, or does it read like a translation?

**3. Terminology Consistency**

This is perhaps the most critical dimension for technical content. It refers to the uniform translation of technical terms and concepts across the entire corpus of content. For example, if the term "object-oriented programming" appears in a course, it must be translated the same way every time it appears, regardless of the document or context. Inconsistent terminology creates confusion and undermines the learner's ability to build mental models.

### Summary

| Dimension | Method | Model | Score Range | Threshold Metric | Default Threshold |
|-----------|--------|-------|-------------|------------------|-------------------|
| **Adequacy** | COMETKiwi (reference-free QE) | `Unbabel/wmt22-cometkiwi-da` | 0-1 | 10th percentile | ≥ 0.7 |
| **Coherence & Fluency** | LLM-as-Judge (native reading effort test) | `gpt-5.2` | 1-5 | 10th percentile | ≥ 3.0 |
| **Terminology** | LLM glossary extraction + HHI consistency | `gpt-5.2` | 0-1 | Weighted average | ≥ 0.8 |

**Launch Readiness**: All dimensions must pass their thresholds for a translation to be considered launch-ready.

### Why 10th Percentile for Thresholds?

For Adequacy and Coherence, we use the **10th percentile** instead of the average because:

1. **Averages hide problems**: A translation with 90 good segments and 10 terrible segments might have a "good" average, but it is the 10 terrible segments that block learners.

2. **Quality floor, not ceiling**: The 10th percentile answers "how bad are the worst segments?" — it sets a minimum quality bar that even the weakest translations must meet.

### Normalized record contract (internal)
All rows will be normalized into a common “segment record”:
- `source`: string
- `translation`: string
- `language` (optional): string


### Method
#### Adequacy
- **Method**: Use **COMETKiwi** from Hugging Face (`Unbabel/wmt22-cometkiwi-da`) via the **COMET library** (`unbabel-comet`) to score adequacy.
- **Metric**: Quantifiable score (0-1)
- **Implementation**:
  1. Load and normalize data to `src`/`mt`/`language` schema
  2. Run `comet_model.predict([{src, mt}, ...])` in batches (GPU/MPS/CPU)
  3. Report per-segment scores and percentile statistics
- **Note**: It doesn't handle terminology consistency or accuracy, which is evaludated in Terminology Consistency evaluation

**Output**:
- Segment average
- 10th percentile to reveal worst-case chunks

#### Coherence & Fluency
- **Method**: Use an **LLM-as-a-Judge** via OpenAI API (`gpt-5.2`) with **character-based chunking** and **holistic evaluation**.
- **Metric**: Qualitative score (1-5, with labels: Excellent/Good/Acceptable/Poor/Very Poor)

**Chunking Strategy**:
- Chunk by **source character count** (~500 chars per chunk by default)
- Each chunk evaluated holistically as continuous text (not sentence-by-sentence)
- Source and translation provided as separate blocks (not interleaved)

**LLM Evaluation Approach ("Native Reading Effort Test")**:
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

**Output**:
- Average scores across chunks
- Also report 10th percentile to reveal worst-case chunks
- Rationale for the score

#### Terminology Consistency
- **Method**: Evaluate terminology handling: penalize untranslated terms that should be translated, and translated terms that should remain in English. Use **LLM-based glossary extraction** to extract termnilogy from source text, then evaluate term handling in translations using **HHI (Herfindahl-Hirschman Index)** for consistency measurement.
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
