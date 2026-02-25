# OpenSakura Dataset Template

> **This is a TEMPLATE repository.** Copy this structure when creating new datasets for the OpenSakura project.

---

```yaml
---
# === REQUIRED METADATA ===
pretty_name: "OpenSakura [Domain] [Type] Dataset"  # Human-readable name
license: cc-by-nc-sa-4.0  # Or other SPDX identifier
language:
  # Use BCP-47 language tags (e.g., ja, en, zh-Hans, zh-Hant, pt-BR)
  - "TODO: source_lang"
  - "TODO: target_lang"

# === TASK & TYPE ===
task_categories:
  - translation
  - text-generation
multilinguality: translation

# === CREATION INFO ===
annotations_creators:
  - machine-generated      # If LLM-generated
  # - expert-generated     # If human-translated
  # - crowdsourced         # If community-contributed
language_creators:
  - found                  # Source text origin
size_categories:
  - 10K<n<100K            # Adjust: n<1K, 1K<n<10K, 10K<n<100K, 100K<n<1M, n>1M

# === DISCOVERY TAGS ===
tags:
  - opensakura
  - translation
  # - language-pair-[TODO]
  # Domain tags (pick one):
  # - light-novel
  # - galgame
  # - visual-novel
  # Type tags (pick applicable):
  # - sft
  # - preference
  # - pretrain
  # - cot
  # - reasoning
  # Script tags:
  # - zh-hans
  # - zh-hant

# === DATASET CONFIGS (if multiple subsets) ===
# configs:
#   - config_name: default
#     data_files:
#       - split: train
#         path: data/train-*.parquet
#       - split: validation
#         path: data/validation-*.parquet
#       - split: test
#         path: data/test-*.parquet

# === DATASET LINEAGE ===
# parent_datasets:
#   - OpenSakura/OpenSakura-DS-XXXXXX-{Domain}-{SrcLang}-{TgtLang}-{Type}-{Comment}
---
```

---

## DS vs EXP (Responsibilities)

This template defines a **dataset (DS) repo**.

- Use DS repos for **dataset work**: extraction, cleaning, filtering, alignment, format conversion, and transformations into training-ready schemas.
- Put transformation code in **`scripts/`** (CLI runnable, reproducible).
- Use **`data/` as local workspace/storage only**. Do not commit generated artifacts.
- Submit **only code + metadata** (README/SCHEMA/LICENSE/scripts) to GitHub.
- Upload the **actual dataset files** (Parquet or other HF-supported formats) to a Hugging Face *dataset* repo.

The experiment (EXP) template should focus on **training/evaluation only** and reference published datasets via HF pointers.

## Commit Message Convention

Use Conventional Commits (https://www.conventionalcommits.org/) for all changes in this repo.

- Format: `<type>(optional-scope): <summary>`
- Examples: `feat(scripts): add parquet merge utility`, `fix(validate): handle empty target_text`, `docs: clarify DS vs EXP responsibilities`

## Dataset Naming Convention

All OpenSakura datasets follow this naming pattern:

```
OpenSakura-DS-{YYMMDD}-{Domain}-{SrcLang}-{TgtLang}-{Type}-{Comment}
```

| Component | Description | Examples |
|-----------|-------------|----------|
| `OpenSakura-DS` | Fixed prefix | - |
| `{YYMMDD}` | Creation date | `260130` (2026-01-30) |
| `{Domain}` | Content domain | `LN` (Light Novel), `GAL` (Galgame), `VN` (Visual Novel), `MIX` |
| `{SrcLang}` | Source language (BCP-47 slug) | `ja`, `en`, `pt_BR`, `zh_Hans` |
| `{TgtLang}` | Target language (BCP-47 slug) | `zh_Hans`, `zh_Hant`, `en`, `fr` |
| `{Type}` | Training purpose | `ALIGNED`, `SFT`, `COT`, `PREF`, `ARENA`, `PT`, `RAW` |
| `{Comment}` | Short descriptor | `Template`, `glm47`, `r1`, `dedup` |

**Type semantics:**

- `ALIGNED`: translation pairs with strict source/target line alignment.
- `RAW`: translation pairs where strict line alignment is not guaranteed yet.
- `COT`: SFT-style samples with required reasoning traces (`reasoning_content`).
- `SFT` / `PREF` / `ARENA` / `PT`: see `SCHEMA.md` for required fields.

**BCP-47 slug rule (required for dataset IDs):**

- Use a normal BCP-47 tag, but replace `-` with `_`.
- Examples: `zh-Hans` -> `zh_Hans`, `pt-BR` -> `pt_BR`.

---

## Dataset Summary

[TODO: Write 2-4 sentences describing what this dataset contains, how it was created, and primary intended use]

| Metric | Value |
|--------|-------|
| Total samples | [TODO] |
| Source language | [TODO: e.g., ja] |
| Target language | [TODO: e.g., zh-Hans] |
| Domain | [Light Novel / Galgame / Mixed] |
| Training type | [ALIGNED / SFT / COT / PREF / ARENA / PT / RAW] |

---

## Schema

All schema definitions live in `SCHEMA.md` (required fields per dataset type, optional fields, and examples).

Contributors may add dataset-specific fields as needed, but every additional field must be comprehensively documented in the dataset `README.md` (purpose, type, value format, and examples).

Install runtime dependency once:

```bash
python -m pip install -r requirements.txt
```

Validate locally before publishing:

```bash
python scripts/validate.py data/ --warnings
```

If your dataset type is `RAW`, validate with:

```bash
python scripts/validate.py data/ --type raw --warnings
```

If your dataset type is `COT`, validate with:

```bash
python scripts/validate.py data/ --type cot --warnings
```

Typical transformation workflow (edit/extend as needed):

```bash
python scripts/prepare_dataset.py --input data/raw --output data/final/merged.parquet --add-uuid
python scripts/validate.py data/final --warnings
```

---

## Data Format

Published dataset artifacts live in a Hugging Face *dataset* repository.

- Preferred: Apache Parquet (`.parquet`) for speed + streaming.
- Allowed: other HF-supported formats (e.g. `.jsonl`, `.csv`, `.arrow`) when Parquet is not practical.

This template's validator/converter scripts are Parquet-first. If you publish a non-Parquet artifact, either:

- convert to Parquet for validation (recommended), or
- extend the scripts under `scripts/` to validate your chosen format.

Recommended HF repo layout:

```
data/
├── train-00000-of-00001.parquet
├── validation-00000-of-00001.parquet
└── test-00000-of-00001.parquet
```

For large datasets (>1GB), shard files: `train-00000-of-00010.parquet`, etc.

Note: in this DS git repo, `data/` is a local workspace (gitignored by convention). Use it to store raw dumps, intermediate files, and the final shards you will upload to HF.

---

## Dataset Transformation & Reproducibility

When preparing data for training, there are two approaches:

1. **Create a new dataset** - Transform the data offline and publish as a new dataset
   - e.g., Convert an `ALIGNED` dataset to `SFT`/`COT` format with prompts baked in

2. **Transform at load time** - Use dataloader/collator to transform on-the-fly
   - e.g., Inject prompts via data collator during training

**We strongly encourage creating and publishing new datasets** when running experiments. This ensures:
- Full reproducibility without relying on specific code versions
- Clear separation of concerns (data vs. training code)
- Easier comparison across experiments
- Transparent data lineage

Example: Rather than using a custom collator to format `ALIGNED` data into SFT/COT format, create and publish `OpenSakura-DS-XXXXXX-LN-ja-zh_Hans-SFT-*` or `OpenSakura-DS-XXXXXX-LN-ja-zh_Hans-COT-*` as a derived dataset.

Implementation rule: if you do cleaning/transformation, put the code in `scripts/` and document it in this dataset card (lineage + exact commands).

---

## File Structure

```
OpenSakura-DS-{YYMMDD}-{Domain}-{SrcLang}-{TgtLang}-{Type}-{Comment}/
├── README.md              # This file
├── SCHEMA.md              # Detailed schema documentation
├── LICENSE                # Dataset license file
├── data/                   # Local workspace (NOT committed)
│   ├── raw/                # Optional: raw inputs
│   ├── interim/            # Optional: intermediate artifacts
│   └── final/              # Optional: final shards to upload to HF
├── scripts/
│   ├── validate.py        # Schema validation
│   └── convert.py         # Parquet utilities + statistics
└── stats.json             # Auto-generated statistics
```

Hugging Face (dataset artifact repo) typically contains only:

```text
README.md                  # Dataset card (copy from this repo when publishing)
data/                      # Published dataset files (Parquet/JSONL/etc.)
```

---

## Usage

```python
from datasets import load_dataset

# Load full dataset
dataset = load_dataset("OpenSakura/OpenSakura-DS-XXXXXX-{Domain}-{SrcLang}-{TgtLang}-{Type}-{Comment}")

# Load specific split
train_data = load_dataset("OpenSakura/...", split="train")

# Stream large datasets
streamed = load_dataset("OpenSakura/...", split="train", streaming=True)
```

<!--
=====================================================================
DATASET SPLITS
Uncomment if you need to document split strategy.
=====================================================================

## Dataset Splits

| Split | Purpose | Typical Size |
|-------|---------|--------------|
| `train` | Model training | 80-90% |
| `validation` | Hyperparameter tuning | 5-10% |
| `test` | Final evaluation (held-out) | 5-10% |

### Split Strategy

**Document-level splits are REQUIRED** to prevent data leakage:
- Split by `doc_id` (novel/game title), NOT random sentences
- Same document's content must stay in same split

[TODO: Document your split methodology]

-->

<!--
=====================================================================
LEGAL & LICENSING
Uncomment and fill for datasets with licensing considerations.
=====================================================================

## Legal & Licensing

### Source Material Rights

| Aspect | Status |
|--------|--------|
| Source text license | [TODO] |
| Redistribution allowed | [Yes / No / Partial] |
| Rights holder | [TODO] |
| Permission documentation | [Link or N/A] |

### Dataset License

This dataset is released under: **[TODO: SPDX License ID]**

### Generation Terms

| Model Used | Terms Compliance |
|------------|------------------|
| [e.g., GLM-4.7] | [TODO: Confirm output redistribution is allowed] |

### Disclaimer

[TODO: Add appropriate disclaimers]

-->

<!--
=====================================================================
QUALITY & VALIDATION
Uncomment to document validation checks and known issues.
=====================================================================

## Quality & Validation

### Validation Checks Passed

- [ ] All `uuid` values are unique
- [ ] No empty `source_text` or `target_text`
- [ ] `source_lang`/`target_lang` are valid BCP-47 tags
- [ ] Language ID confidence > 0.9 for both languages
- [ ] Length ratio within reasonable bounds (0.3-3.0)
- [ ] No malformed JSON/Parquet rows
- [ ] Preference data: `chosen` ≠ `rejected`

### Known Issues

[TODO: Document known issues]

### Statistics

```
Total samples: [TODO]
Unique documents: [TODO]
Avg source length: [TODO] chars
Avg target length: [TODO] chars
Length ratio mean: [TODO]
Language ID pass rate: [TODO]%
```

-->

<!--
=====================================================================
DATASET CREATION
Uncomment to document how the dataset was created.
=====================================================================

## Dataset Creation

### Source Data

[TODO: Describe where the source text came from]

### Collection Process

[TODO: How was raw data collected/extracted]

### Generation Process

**Model:** [TODO]

**Prompt Template:**
```
[TODO: Include full prompt template used]
```

**Generation Parameters:**
| Parameter | Value |
|-----------|-------|
| Temperature | [TODO] |
| Top-p | [TODO] |
| Max tokens | [TODO] |
| Seed | [TODO or "Not set"] |

### Filtering & Post-processing

[TODO: Describe filtering steps]

-->

<!--
=====================================================================
CONSIDERATIONS
Uncomment to document biases, limitations, and intended use.
=====================================================================

## Considerations

### Biases & Limitations

- This dataset may reflect biases present in the source material.
- Machine-generated translations may contain hallucinations or mistranslations.
- [TODO: Add domain-specific limitations]

### Sensitive Content

- Content warnings are tagged in the `content_warnings` field where applicable.
- [TODO: Describe content filtering approach]

### Intended Use

**Appropriate uses:**
- Fine-tuning translation models for Japanese-Chinese literary translation
- Research on domain-specific machine translation

**Out-of-scope uses:**
- Commercial translation without proper licensing
- [TODO: Add restrictions]

-->

<!--
=====================================================================
DATASET LINEAGE
Uncomment if this dataset is derived from another dataset.
=====================================================================

## Dataset Lineage

**Dataset ID:** `OpenSakura-DS-XXXXXX-{Domain}-{SrcLang}-{TgtLang}-{Type}-{Comment}`

**Created:** YYYY-MM-DD

**Parent Dataset(s):**
- `OpenSakura-DS-XXXXXX-{Domain}-{SrcLang}-{TgtLang}-{Type}-{Comment}` (or "None" if root dataset)

### Transformation Applied

- [ ] Cleaning (deduplication, filtering, normalization)
- [ ] Translation (machine or human translation added)
- [ ] Alignment (sentence/paragraph alignment)
- [ ] Annotation (labels, tags, metadata added)
- [ ] Format conversion (schema transformation)
- [ ] Splitting (train/val/test split created)
- [ ] Merging (multiple datasets combined)
- [ ] Sampling (subset extracted)
- [ ] Augmentation (synthetic data added)
- [ ] Preference labeling (chosen/rejected pairs created)

### Detailed Changes

```
[Describe exactly what was done]
```

### Statistics Delta

| Metric | Parent | This Dataset | Delta |
|--------|--------|--------------|-------|
| Total rows | [X] | [Y] | [+/-Z] |
| Unique documents | [X] | [Y] | [+/-Z] |

-->

<!--
=====================================================================
CITATION
Uncomment when ready to publish.
=====================================================================

## Citation

```bibtex
@dataset{opensakura_[shortname]_2026,
  title     = {OpenSakura [Full Dataset Name]},
  author    = {OpenSakura Community},
  year      = {2026},
  publisher = {Hugging Face},
  url       = {https://huggingface.co/datasets/OpenSakura/[dataset-id]}
}
```

-->

<!--
=====================================================================
CONTRIBUTING & CONTACT
Uncomment if accepting contributions.
=====================================================================

## Contributing

See the main [OpenSakura Contributing Guide](https://github.com/OpenSakura/community/CONTRIBUTING.md).

## Contact

- **Organization:** [OpenSakura](https://huggingface.co/OpenSakura)
- **Issues:** [GitHub Issues](https://github.com/OpenSakura/[repo]/issues)
- **Discussion:** [HF Discussions](https://huggingface.co/datasets/OpenSakura/[dataset]/discussions)

-->
