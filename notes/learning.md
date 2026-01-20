# Translation Quality Evaluation - Learnings

---

## Adequacy Evaluation (COMET)

### COMET Score Limitations

- **COMET scores can be misleading**: In my experiments, COMET scores were quite high (>0.8), but the translations felt unnatural and would not be considered high quality from a native speaker's perspective.
- **COMET measures adequacy, not fluency**: The metric primarily measures whether all source information is captured in the translation, but pays less attention to fluency and coherence.
- **Takeaway**: COMET is useful as one signal, but should be complemented with fluency/coherence evaluation to get a complete quality picture.

### COMET Model Variants

- The COMET model can be tuned/selected for different needs.
- I'm using the **light version** (`Unbabel/wmt22-cometkiwi-da`) for speed.
- Larger versions exist that may provide more accurate scores at the cost of computation time.
- Consider benchmarking different model sizes for production use.

### Do-Not-Translate Term Detection

- Used an **LLM call to determine terms that shouldn't be translated** (brand names, technical terms, acronyms, etc.).
- **Application to reflective translation systems**: This approach should be applied during translation, not just evaluation.
- **Architecture suggestion**: 
  1. Have a separate agent to identify what should NOT be translated
  2. Enforce this rule during the translation process
  3. Validate compliance post-translation during evaluation

### Separation of Concerns: Adequacy vs Terminology

- **Decision**: Moved do-not-translate term handling from Adequacy to Terminology evaluation.
- **Rationale**: 
  - Adequacy (COMET) measures semantic preservation — whether meaning is conveyed
  - Terminology measures term handling — whether terms are kept/translated correctly
  - Mixing both in one score makes it harder to diagnose issues
- **Result**: 
  - Adequacy.ipynb now uses only COMETKiwi (no LLM penalty)
  - Terminology.ipynb handles KEEP terms (must stay in English) and TRANSLATE terms (consistency)
- **Takeaway**: Keep evaluation dimensions orthogonal for clearer diagnostics.

### Low COMET Scores on Short/Fragmented Text

- Translations with **low COMET scores** tend to be:
  - Fragmented or short sentences
  - Course titles, section titles
  - Quiz feedback, button labels
  - UI strings without full context
- **Why**: COMET models are trained on full sentences with clear semantic content. Short fragments lack the context needed for accurate scoring.
- **Takeaway**: Consider filtering out or separately handling very short segments (<20 chars) when computing aggregate COMET scores.

### How to Construct Segments for Reliable Evaluation

For the most reliable evaluation, follow these construction rules:

1. **Sentence-Level Alignment**: Align your source, hypothesis (MT), and reference (human) files so that each line contains exactly one sentence.

2. **Avoid Concatenation**: Do not combine multiple sentences into one segment unless the entire document is under 512 tokens and you are using a specific "document-level" model.

3. **Handle Titles Separately**: If you are scoring UI strings or a list of titles, evaluate them as a separate batch. Be aware that a **0.6–0.7 on a title might be equivalent in quality to a 0.8 on a full sentence**.

### COMET Score Interpretation by Segment Type

- **Problem**: COMET scores are not directly comparable across different segment types (titles vs. full sentences).
- **Key insight**: A **0.6–0.7 score on a short segment (title, UI label, button text)** may represent the same quality as a **0.8 score on a full sentence**.
- **Why**: COMET models are trained primarily on full sentences. Short fragments lack the semantic context that helps the model assess quality.
- **Takeaway**: When interpreting COMET scores, consider the segment type. Don't treat all scores equally — normalize or bucket by segment length/type for fair comparison.

---

## Coherence & Fluency Evaluation (LLM-as-Judge)

### Chunk Size

- **Chunk size is critical** for fluency/coherence evaluation:
  - **Too large**: Issues get smoothed out; the LLM may miss problems
  - **Too small**: Trivial issues get over-emphasized; loses cross-sentence context
- **Current setting**: `CHUNK_SIZE_CHARS = 500` (source characters per chunk)
- This value generates good results on test files, but may need tuning for different document types.
- **Chunking strategy**: Chunk by **source character count only** (not combined source + translation), since source lengths are more predictable.


### Prompt Format for Chunks

- **How you format chunks matters significantly.**
- **Wrong approach**:
  ```
  SOURCE: segment 1
  TRANSLATION: segment 1
  SOURCE: segment 2
  TRANSLATION: segment 2
  ...
  ```
  - This interleaved format confuses the LLM and breaks coherence evaluation.

- **Correct approach**:
  ```
  === SOURCE TEXT ===
  [entire source text combined]
  
  === TRANSLATION ===
  [entire translation text combined]
  ```
  - Provide source and translation as **separate blocks** in the prompt.
  - This allows the LLM to evaluate the translation as a coherent whole.

### LLM Grader Strictness

- **Problem**: LLM fluency evaluators tend to be "too nice" — they give high scores even when translations have clear issues.
- **Solution**: Enforce strictness through:
  1. **Explicit rubric**: Define what each score means precisely
     - Score 5 = indistinguishable from native professional writing (rare)
     - Score 4 = at most 1-2 minor issues
  2. **Hard score caps**:
     - ≥3 non-trivial issues → score ≤ 2
     - Cross-sentence coherence issues → score ≤ 3
     - Repeated literal/machine-like patterns → score ≤ 2
  3. **"Native pause" test**: If a native reader would pause or think "this sounds translated," it's a defect
  4. **Skeptical persona**: Instruct the LLM to act as a "skeptical native editor, not a polite reviewer"

### Difficulty Differentiating Score 2 vs 3

- **Problem**: LLM emphasizes **meaning clarity**, not awkwardness or readability. As long as meaning is clear, it tends to give score 3+.
- **Solution**: Focus on **reading effort** not editing burden.
  - Frame as: "Does reading feel mentally tiring despite being understandable?"
  - If tiring → score ≤ 2, regardless of meaning clarity
  - Score 2 = sustained reading effort required
  - Score 3 = some non-native phrasing but readable

### Prompt Iteration is Essential

- **Observation**: 5 prompt versions were tested before finding the best approach
- **V1 (abandoned)**: Editing test + reading effort — editing burden was counterproductive
- **V2 (best)**: Native reading effort test only — focus on reading experience
- **V3**: Added exclusions for terminology and factual accuracy
- **V4**: Added fluency-specific rules
- **V5**: Adjusted for over-tuning
- **Takeaway**: Document prompt versions with clear labels (e.g., `#### THE BEST PROMPT ####`) so you can revert and compare.

### LLM vs Human Evaluation Gap
- **LLM rewards**:
  - Semantic plausibility
  - Grammatical correctness
  - Familiar structures seen in training data
  - "This is something I've seen before"

- **Human rewards**:
  - Low cognitive friction
  - Absence of subtle literalness
  - Appropriate style and register
  - "This feels right / wrong"

### Systematic Bias: LLM "Fluency" ≠ Human Fluency

**What LLMs subconsciously equate with "fluency":**
- Longer, syntactically complete sentences
- Explicit logical connectors ("therefore", "through which", "by means of")
- Formal, academic register
- Redundant clarity
- High token probability patterns seen in textbooks and MT corpora
- **To the LLM**: complex = careful = fluent

**What humans equate with fluency:**
- Ease of reading
- Low cognitive load
- Shorter, direct constructions
- Natural pacing
- Editorial simplicity
- "I didn't have to think"
- **To humans**: simple = fluent

**Takeaway**: This is not noise — it's a **systematic bias**. LLMs are trained on formal text and reward complexity. Humans reward simplicity. When LLMs rate verbose translations higher than concise ones, they're not wrong by their training — they're misaligned with human preferences.

**Experiment**: Added a fluency rule to explicitly penalize unnecessary complexity and reward directness.

### Editing Burden Metric Pitfall

- **Problem**: The "editing burden" approach (asking LLM to identify fixes) doesn't work well for **better translations**.
- **Why**: When a translation is more fluent, the LLM understands it better and paradoxically identifies *more* potential "fixes" — even though the original translation is already good.
- **Takeaway**: Editing burden correlates with LLM comprehension, not translation quality. A fluent text is easier to critique than a broken one.

### LLM Penalizes Domain-Specific Terminology

- **Problem**: LLMs tend to penalize translations that use specific domain terminology, especially when the terms don't match the LLM's general expectations.
- **Potential solutions**:
  1. **Translation Memory**: If we can build a translation memory, provide it to the LLM and instruct it not to penalize approved term translations.
  2. **Scope limitation**: Explicitly instruct the LLM to **not worry about term accuracy** — only evaluate fluency and naturalness.
- **Takeaway**: Separate terminology evaluation from fluency evaluation to avoid conflating the two dimensions.

### Use Percentiles, Not Just Averages

- **Problem**: Average scores can hide a long tail of poor-quality segments.
- **Solution**: Report both:
  - **Average score**: Overall quality indicator — still important for fluency as it reflects the typical reading experience
  - **10th percentile score**: Reveals worst-case segments that may need attention
- **Takeaway**: The 10th percentile tells you "how bad are the bad segments?" — critical for identifying systemic issues that averages would mask. But the average remains essential for understanding the general fluency level.

#### Recommended Thresholds (Coherence/Fluency 1-5 Scale)

| Metric              | Threshold    | Rationale                          |
| ------------------- | ------------ | ---------------------------------- |
| **10th percentile** | **≥ 3**      | Ensures weak tail is still usable  |
| **Median (50th)**   | **≥ 4**      | Typical learner experience is good |
| **Mean**            | **≥ 4.0**    | Overall quality is strong          |
| **% scores ≥ 4**    | **≥ 75–80%** | Most translations are clearly good |

### LLM Suggested Fixes Can Be Wrong

- **Problem**: Sometimes the LLM's suggested changes are actually worse than the original translation, or introduce new errors.
- **Potential solution**: Use a **second LLM as a reflector** to review the first LLM's score and suggested fixes, then adjust the score if the suggestions are invalid.
- **Takeaway**: Single-pass LLM evaluation is prone to false positives; a reflection step can improve reliability.

---

## Terminology Evaluation (LLM-based)

### Batch by Term for Accuracy

- **Problem**: Sending all terms to the LLM in one call leads to confusion and missed translations.
- **Solution**: Process **one term at a time** — make separate LLM calls for each term.
- **Tradeoff**: More LLM calls, but each call is focused and more accurate.
- **Takeaway**: When precision matters more than speed, batch by the unit you're evaluating.

### LLM Extracts Too Much Context

- **Problem**: When asked to find how a term was translated, the LLM often includes surrounding words.
  - Example: "Large Language Model" → "深入了解大型语言模型" (includes "深入了解" = "explore deeply")
- **Solution**: Add explicit examples in the prompt showing correct vs wrong extraction:
  ```
  ✓ CORRECT: "Large Language Model" → "大型语言模型"
  ✗ WRONG: "Large Language Model" → "深入了解大型语言模型" (includes extra words)
  ```
- **Takeaway**: LLMs need explicit negative examples to understand boundaries.

### Normalize Translations for Fair Comparison

- **Problem**: Same translation appears different due to formatting:
  - `大型语言模型（LLM）` (full-width brackets)
  - `大型语言模型 (llm)` (half-width with space)
  - These are semantically identical but counted as different.
- **Solution**: Instruct LLM to normalize output:
  - Use half-width brackets `()`
  - Lowercase English
  - No extra spaces
- **Alternative**: Post-process with normalization function (but LLM normalization is cleaner).
- **Takeaway**: Define a canonical output format in the prompt to avoid false inconsistencies.

### Pre-filter Segments Before LLM Calls

- **Problem**: Sending all segments to LLM wastes tokens and confuses the model.
- **Solution**: Use simple string matching to find segments containing each term, then only send those to the LLM.
- **Implementation**: `src.lower().count(term_lower)` to find occurrences.
- **Benefit**: Reduces token usage by 80-90% and improves accuracy.
- **Takeaway**: Do cheap filtering first; reserve LLM for tasks that need understanding.

### Track Expected vs Found Occurrences

- **Problem**: Hard to know if LLM missed translations or if term genuinely doesn't appear.
- **Solution**: Pre-count occurrences in source, compare to LLM's found count.
- **Output format**:
  ```
  [1/16] ChatGPT: 5 occurrences in 4 segments... found 5 ✓
  [2/16] prompt: 12 occurrences in 8 segments... found 10 ✗ (expected 12)
  ```
- **Takeaway**: Always validate LLM output against ground truth when possible.

### Case-Insensitive Deduplication for Terms

- **Problem**: Same term extracted with different capitalization:
  - "AI Agents" and "AI agents" are the same term
- **Solution**: Deduplicate terms case-insensitively before evaluation.
- **Implementation**: Keep first occurrence, remove duplicates based on `.lower()`.
- **Takeaway**: Normalize early in the pipeline to avoid downstream issues.

### HHI is Sensitive to Minor Variations

- **Problem**: HHI treats "提示词" and "提示" as completely different translations.
- **Observation**: This is actually correct behavior — they ARE different translations.
- **Takeaway**: HHI correctly penalizes inconsistency. If you want to be lenient, adjust the consistency weight in the final score, not the HHI calculation.

---

## Summary

| Area | Learning | Key Insight |
|------|----------|-------------|
| **Adequacy** | COMET scores | High score ≠ good fluency; measures adequacy, not naturalness |
| **Adequacy** | COMET models | Light version for speed; larger versions available |
| **Adequacy** | Do-not-translate terms | Moved to Terminology; keep Adequacy focused on semantic preservation |
| **Adequacy** | Separation of concerns | Keep evaluation dimensions orthogonal (Adequacy=meaning, Terminology=terms) |
| **Adequacy** | Score interpretation | 0.6-0.7 on titles ≈ 0.8 on full sentences; normalize by segment type |
| **Coherence** | Chunk size | ~500 source chars works well; too large or small causes issues |
| **Coherence** | LLM strictness | Must enforce via rubric, score caps, and skeptical persona |
| **Coherence** | Prompt format | Separate source and translation blocks; don't interleave |
| **Coherence** | Editing burden metric | Doesn't work for good translations; LLM finds more "fixes" in fluent text |
| **Coherence** | Reading effort test | Focus on "does reading feel tiring?" not "what needs fixing" |
| **Coherence** | Prompt iteration | 5 versions tested; document with clear labels to compare and revert |
| **Coherence** | Terminology penalty | LLM penalizes domain terms; separate terminology from fluency evaluation |
| **Reporting** | Percentiles | Use both average and 10th percentile to reveal worst-case segments |
| **Coherence** | LLM fix quality | Suggested fixes can be wrong; use a second LLM to reflect and adjust |
| **Coherence** | Fluency bias | LLMs reward complexity; humans reward simplicity — systematic misalignment |
| **Terminology** | Batch by term | Process one term at a time for accuracy; more calls but better results |
| **Terminology** | Context extraction | LLM extracts too much; use explicit ✓/✗ examples in prompt |
| **Terminology** | Normalization | Instruct LLM to use canonical format (half-width brackets, lowercase) |
| **Terminology** | Pre-filtering | Use string matching before LLM calls to reduce tokens and improve accuracy |
| **Terminology** | Validation | Track expected vs found occurrences to catch LLM misses |
| **Terminology** | Deduplication | Case-insensitive dedupe of terms before evaluation |

---

## How to Work with Cursor (Vibe Coding)

This section documents how I used Cursor to build this evaluation system through "vibe coding" — a collaborative approach where you guide the AI with clear intent while letting it handle implementation details.

### Step 1: Think First, Code Later

**Cursor is a coding tool, not a brainstorming tool.**

Before opening Cursor, I needed to think carefully about:

- **Requirements**: What problem am I solving? What are the success criteria?
- **High-level strategy**: What dimensions to evaluate? (Adequacy, Coherence, Terminology)
- **Evaluation framework**: What tools/methods for each dimension?
  - Adequacy → COMETKiwi (reference-free quality estimation)
  - Coherence → LLM-as-judge (native reading effort test)
  - Terminology → LLM extraction + HHI consistency scoring
- **Thresholds**: What scores indicate "good enough"?
- **Scoring system**: How to aggregate and report results?

**Takeaway**: Cursor accelerates implementation, but you still need to own the architecture. Garbage requirements in → garbage code out.

### Step 2: Provide PRD and Implementation Strategy

Once I had clarity, I gave Cursor:

1. **PRD (Product Requirements Document)**: Clear description of what I wanted to build
2. **Implementation strategy**: High-level approach for each component
3. **Sample data**: Real examples to test against
4. **Basic file structure**: Starting point for organization

This gave Cursor enough context to make intelligent decisions while implementing.

**Takeaway**: The more context you provide upfront, the less back-and-forth correction you'll need later.

### Step 3: Set Ground Rules for Cursor

After providing context, I asked Cursor to read everything and established these rules:

**Build incrementally, not all at once**
- Follow my instructions step by step
- Don't build the entire system in one go
- Wait for my feedback before moving to the next component

**Start with Jupyter notebooks, not Python files**
- Notebooks are better for debugging and experimenting
- Can see intermediate outputs at each step
- Easy to iterate on prompts and parameters
- Convert to `.py` files only after the logic is validated

**Be verbose — print everything**
- Print as many messages and logs as possible during development
- Show intermediate results, API responses, scores at each step
- Makes it easier to understand what's happening and catch issues early
- Can always remove verbose output later for production

**Keep code flat and testable**
- Avoid functions inside functions (nested functions)
- Every piece of logic should be testable independently
- Results should be visible at each step
- Makes debugging much easier when something goes wrong

**Takeaway**: These rules optimize for **learning and iteration**, not for production code. The goal is to understand what works before refactoring into clean modules.

### Step 4: Implement Critically, Not Passively

My goal wasn't just a quick prototype — I wanted to experiment with frameworks and methods, understand feasibility, and learn what works. This requires active engagement:

**Understand each function at a high level**
- Don't just accept code that "works"
- Ask: What is this function doing? Why this approach?
- Make sure you can explain the logic before moving on

**Test everything with visible output**
- Run each function and inspect the output
- Verify the output is **exactly** what you need, not just "something that looks right"
- Edge cases and unexpected output reveal the real behavior

**Ask "why" and challenge the implementation**
- When results aren't what you expected, ask Cursor to explain
- Don't assume the code is correct just because it runs
- Question design decisions: "Why did you do it this way?"

**⚠️ Critical: Cursor tends to build on top of existing code**

This is the most important lesson:

- Cursor defaults to **fixing** what's broken, not **rethinking** the approach
- It adds patches on top of patches instead of stepping back
- The original implementation might have been wrong from the start
- Cursor won't spontaneously say "actually, let's try a different approach"

**Your job as the human**:
- Be skeptical: "Why don't we do it this way instead?"
- Challenge complexity: "Does this really need to be this complicated?"
- Force a reset when needed: "Let's ignore what we built and think fresh"
- Remember: You're the architect, Cursor is the builder

**Takeaway**: Cursor optimizes locally (fix this error, add this feature). You need to optimize globally (is the overall approach correct?). The longer you go without questioning the foundation, the harder it becomes to change direction.

### Step 5: Own Your Prompt Engineering

Prompt engineering is where the magic happens — and where Cursor's help has limits.

**Don't outsource prompt iteration to Cursor**
- Cursor can write prompts, but it doesn't know what "good output" looks like for your use case
- It will make generic changes that seem reasonable but miss the nuance
- The difference between a score of 2 vs 3 requires domain understanding

**Do your own research**
- Read papers, blog posts, and examples of similar evaluation prompts
- Understand *why* certain prompt patterns work (chain-of-thought, persona, rubrics)
- Test variations manually and compare outputs side by side

**Manually iterate on prompts**
- Write the prompt yourself, run it, inspect the output
- Make small targeted changes and observe the effect
- Document what works and what doesn't (see the prompt version notes in this doc)

**Takeaway**: Prompt engineering is a creative, experimental process. Cursor can help with boilerplate, but the craft of getting the right output requires your judgment and iteration.

### Step 6: End-to-End Testing with Real Data

Before refactoring, validate the system works correctly across different scenarios.

**Test with multiple data files**
- Don't just test with one "happy path" file
- Use files with different quality levels (good translations, bad translations)
- Include edge cases: short segments, long documents, missing data

**Verify results match expectations**
- Manually review a sample of outputs
- Check: Do the scores make sense? Are the right issues flagged?
- Compare automated results to your human judgment

**Catch integration issues early**
- Components that work in isolation may fail together
- Data format mismatches, missing fields, unexpected nulls
- Better to find these now than after refactoring

**Takeaway**: End-to-end testing builds confidence that the system works. It's also your last chance to catch fundamental issues before investing time in clean code.

### Step 7: Refactor from Notebooks to Python Files

Once the logic is validated and tested, convert notebooks to production-ready code.

**What changes during refactoring**
- Remove verbose debug output (or make it optional via `verbose` flag)
- Wrap code in proper functions with docstrings
- Add type hints for clarity
- Extract configuration to variables at the top
- Add error handling for edge cases

**What to preserve**
- The core logic that you validated in notebooks
- Comments explaining non-obvious decisions
- The structure that made testing easy

**Organize into logical modules**
- `evaluators/` — Core evaluation logic (adequacy, coherence, terminology)
- `data_utils.py` — Data loading and normalization
- `evaluate.py` — Main entry point with configuration
- `report.py` — Result formatting and saving
- `plot.py` — Visualization

**Takeaway**: Refactoring is about packaging validated logic, not rewriting it. If you find yourself changing the logic significantly, go back to the notebook and validate first.

### Step 8: (To be continued...)

<!-- Add more steps as the process evolves -->
