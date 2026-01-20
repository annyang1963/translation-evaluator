# Translation Quality Evaluator

A comprehensive translation evaluation system that scores machine translations across three dimensions: **Adequacy**, **Coherence & Fluency**, and **Terminology Consistency**.

## Quick Summary

| Dimension | Method | Score Range | Threshold |
|-----------|--------|-------------|-----------|
| **Adequacy** | COMETKiwi (reference-free) | 0-1 | 10th %ile ≥ 0.7 |
| **Coherence & Fluency** | LLM-as-Judge | 1-5 | 10th %ile ≥ 3.0 |
| **Terminology** | LLM + HHI consistency | 0-1 | Avg ≥ 0.8 |

All dimensions must pass for a translation to be considered **launch-ready**.

## Installation

### 1. Clone and install dependencies

```bash
cd "Translation quality eval"
pip install -r requirements.txt
```

### 2. Set up API keys

Create a `.env` file in the project root:

```bash
# Required for Adequacy (COMETKiwi model access)
HF_TOKEN=your_huggingface_token

# Required for Coherence & Terminology (OpenAI API)
OPENAI_API_KEY=your_openai_api_key
```

**Getting tokens:**
- **HF_TOKEN**: Create at [huggingface.co/settings/tokens](https://huggingface.co/settings/tokens). You must also accept the model license at [Unbabel/wmt22-cometkiwi-da](https://huggingface.co/Unbabel/wmt22-cometkiwi-da).
- **OPENAI_API_KEY**: Create at [platform.openai.com/api-keys](https://platform.openai.com/api-keys)

## Data Requirements

### Input Format

Your translation file should be an **Excel file (.xlsx)** with at minimum these columns:

| Column Name | Description | Required |
|-------------|-------------|----------|
| `source` | Original English text | ✅ Yes |
| `translation` | Translated text | ✅ Yes |

**Alternative column names supported:**
- Source: `source`, `src`, `english`, `en`
- Translation: `translation`, `mt`, `target`, `translated`

### Example Data Structure

| source | translation |
|--------|-------------|
| Welcome to the course | 欢迎来到本课程 |
| Click the button to continue | 点击按钮继续 |
| ... | ... |

### Sample Files

Place your Excel files in the `data/` directory:
```
data/
├── your_translations.xlsx
├── another_file.xlsx
```

## Usage

### Running Evaluation

1. **Edit configuration** in `evaluate.py`:

```python
# Path to your translation file
TRANSLATION_FILE = "data/your_translations.xlsx"

# Target language
TARGET_LANGUAGE = "Chinese-simplified"

# Which evaluations to run
RUN_ADEQUACY = True
RUN_COHERENCE = True
RUN_TERMINOLOGY = True

# Thresholds (adjust as needed)
ADEQUACY_THRESHOLD = 0.7
COHERENCE_THRESHOLD = 3.0
TERMINOLOGY_THRESHOLD = 0.8
```

2. **Run the evaluation**:

```bash
python evaluate.py
```

3. **Results** are saved to `reports/` as JSON files.

### Viewing Results

**Display saved results:**
```bash
python report.py reports/your_file_eval_YYYYMMDD_HHMMSS.json
```

**Generate visualizations:**
```bash
# Display plots
python plot.py reports/your_file_eval_YYYYMMDD_HHMMSS.json

# Save plot to PNG
python plot.py reports/your_file_eval_YYYYMMDD_HHMMSS.json --save
```

## Output

### Console Output

```
======================================================================
EVALUATION SUMMARY
======================================================================
File: your_translations.xlsx
Segments: 96
Language: Chinese-simplified
----------------------------------------
Adequacy:      10th %ile = 0.321 (avg: 0.462) | Threshold: 0.7 | ❌ FAIL
Coherence:     10th %ile = 1.00 (avg: 2.33, Poor) | Threshold: 3.0 | ❌ FAIL
Terminology:   Score = 0.91 | Threshold: 0.8 | ✅ PASS

======================================================================
LAUNCH READINESS
======================================================================
🛑 NOT LAUNCH READY - 1/3 dimensions passed
   Failed: adequacy, coherence
======================================================================
```

### JSON Output

Results are saved to `reports/` with full details:
- Per-segment adequacy scores
- Per-chunk coherence scores with rationales
- Per-term terminology analysis

### Visualization

The plot shows:
- **Row 1**: Adequacy score distribution + percentile breakdown
- **Row 2**: Coherence chunk scores + percentile breakdown  
- **Row 3**: Lowest-scoring terms + terminology scores

## Configuration Options

### Models

```python
# Adequacy model (COMETKiwi)
ADEQUACY_MODEL = "Unbabel/wmt22-cometkiwi-da"  # or "Unbabel/wmt23-cometkiwi-da-xl"

# LLM for Coherence & Terminology
LLM_MODEL = "gpt-5.2"  # or "gpt-4o", "gpt-4o-mini"

# Coherence chunk size (source characters per chunk)
COHERENCE_CHUNK_SIZE = 500
```

### Thresholds

```python
# Adequacy: based on 10th percentile of segment scores
ADEQUACY_THRESHOLD = 0.7

# Coherence: based on 10th percentile of chunk scores (1-5 scale)
COHERENCE_THRESHOLD = 3.0

# Terminology: based on weighted average score
TERMINOLOGY_THRESHOLD = 0.8
```

## Project Structure

```
Translation quality eval/
├── evaluate.py          # Main entry point - run evaluations
├── report.py            # Display and save results
├── plot.py              # Generate visualizations
├── requirements.txt     # Python dependencies
├── prd.md               # Product requirements document
│
├── evaluators/          # Core evaluation logic
│   ├── adequacy.py      # COMETKiwi-based adequacy
│   ├── coherence.py     # LLM-based coherence/fluency
│   ├── terminology.py   # LLM-based terminology consistency
│   ├── data_utils.py    # Data loading and normalization
│   └── *.ipynb          # Jupyter notebooks (development)
│
├── data/                # Input translation files
├── reports/             # Output results (JSON, PNG)
└── notes/               # Documentation and learnings
```

## Evaluation Dimensions

### 1. Adequacy
Measures whether the translation preserves the meaning of the source text. Uses COMETKiwi, a reference-free quality estimation model.

### 2. Coherence & Fluency
Measures how naturally the translation reads to a native speaker. Uses an LLM acting as a "skeptical native editor" to evaluate reading effort.

### 3. Terminology Consistency
Measures whether technical terms are handled correctly:
- **KEEP terms**: Brand names, product names that must stay in English
- **TRANSLATE terms**: Terms that should be translated consistently throughout

## Troubleshooting

### "No module named 'comet'"
```bash
pip install unbabel-comet
```

### "Model access denied" for COMETKiwi
1. Go to [Unbabel/wmt22-cometkiwi-da](https://huggingface.co/Unbabel/wmt22-cometkiwi-da)
2. Accept the license agreement
3. Ensure your `HF_TOKEN` is set correctly

### OpenAI API errors
- Check your `OPENAI_API_KEY` is valid
- Ensure you have API credits available
- Check the model name is correct (e.g., `gpt-5.2`, `gpt-4o`)

## License

Internal use only.

