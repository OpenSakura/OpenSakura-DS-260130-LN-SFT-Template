# OpenSakura Dataset Schema v1.0

This document defines the official schema for OpenSakura translation datasets.

## Schema Versioning

All datasets must include a `schema_version` field or note in metadata.
Current version: **v1.2**

---

## Core Fields (Required for `ALIGNED` and `RAW` translation-pair datasets)

The `uuid` field is required for all dataset types **except** `PT` (pretrain).

The remaining core translation fields are **mandatory** for datasets that publish translation pairs:

- `ALIGNED` - training-ready, strict line alignment required (see below)
- `RAW` - extracted/noisy pairs where strict line alignment is not yet available

Other dataset types (`SFT`, `COT`, `PREF`, `ARENA`, `PT`) have their own required fields and may omit `source_text`/`target_text`.

### `uuid`
- **Type:** `string` (UUIDv7 format)
- **Required:** Yes
- **Description:** Globally unique identifier for the record.
- **Generation:** Generate UUIDv7 at data creation time.
  - UUIDv7 encodes a millisecond timestamp, so an additional per-row `created_at` field is not required.
  - If you need content-based deduplication, add an optional hash field (e.g. `dedup_hash`) rather than trying to make `uuid` deterministic.
- **Validation:** Must match RFC4122 variant and UUID version 7.
  - Regex form (lowercase): `^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$`

### `source_text`
- **Type:** `string`
- **Required:** Yes
- **Description:** Source text in `source_lang`.
- **Constraints:**
  - Non-empty (length >= 1)
  - UTF-8 encoded
  - Preserve original formatting (full-width punctuation, etc.)
- **Example:** `「おはようございます、先輩。」`

### `target_text`
- **Type:** `string`
- **Required:** Yes
- **Description:** Target/translated text in `target_lang`.
- **Constraints:**
  - Non-empty (length >= 1)
  - UTF-8 encoded
- **Example:** `「早上好，前辈。」`

### Chunk Line Alignment (Required for `ALIGNED` only)

OpenSakura translation datasets use chunk-based alignment (e.g. LN chapter chunks, galgame dialogue-bubble chunks) with a strict line-alignment invariant:

- For `ALIGNED` datasets, the number of lines in `source_text` MUST equal the number of lines in `target_text`.
- Line counting follows Python `str.splitlines()` semantics.
- Intended meaning: `source_text` line *i* aligns to `target_text` line *i*.

For `RAW` datasets, line counts may differ. If your data is already line-aligned, publish as `ALIGNED`.

### `source_lang`
- **Type:** `string`
- **Required:** Yes
- **Allowed Values:** BCP-47 language tag (e.g., `ja`, `en`, `pt-BR`, `sr-Latn`).
- **Description:** Language tag for `source_text`.

### `target_lang`
- **Type:** `string`
- **Required:** Yes
- **Allowed Values:** BCP-47 language tag (e.g., `zh-Hans`, `zh-Hant`, `fr`, `de`, `pt-BR`).
- **Description:** Language tag for `target_text`.
- **Recommendation:** If your target language has multiple scripts (e.g., `zh-Hans` vs `zh-Hant`, `sr-Latn` vs `sr-Cyrl`), publish separate datasets per script.

---

## Type-Specific Fields

### RAW (Unaligned Translation-Pair) Datasets

For extracted or noisy translation pairs that are not yet chunk/line aligned.
This format is intended as an intermediate artifact before producing `ALIGNED` (or `SFT` / `COT`) training-ready data.

**Required fields:** same as the core translation-pair fields (`uuid`, `source_text`, `target_text`, `source_lang`, `target_lang`).

**Constraints:**
- Do not assume `len(source_text.splitlines()) == len(target_text.splitlines())`.
- If you need strict per-line alignment, use `ALIGNED`.

**Recommendation:** include `doc_id` and `position` (or another stable segment locator) so downstream alignment and doc-level splitting are reproducible.

### SFT (Supervised Fine-Tuning) Datasets

For instruction-following training.

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `instruction` | `string` | Yes | The task instruction/prompt |
| `instruction_as_system`| `bool` | No | If true, treat `instruction` as system prompt rather than user prompt |
| `input` | `string` | Yes | Source text with optional context |
| `output` | `string` | Yes | Expected response (translation) |
| `system_prompt` | `string` | No | System prompt if used |

When using `instruction`, you can choose to format it as a system prompt or user prompt. If `instruction_as_system` is true, the instruction should be treated as a system prompt that sets the overall task context. If false or not set, the instruction is treated as part of the user input. `system_prompt` must be empty if `instruction_as_system` is true.
**Standard Instruction Templates:**

```
# Basic
Translate the following Japanese text to Simplified Chinese.

# With context
Translate the following Japanese light novel dialogue to Simplified Chinese.
Preserve the character's tone and personality.

# With constraints
Translate the following text to Simplified Chinese.
Use the following terminology: {glossary}
```

### COT (Chain-of-Thought SFT) Datasets

For supervised fine-tuning where each sample includes an explicit reasoning trace.

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `input` | `string` | Yes | Source text/question with optional context |
| `output` | `string` | Yes | Final answer/translation |
| `reasoning_content` | `string` | Yes | Reasoning trace used for supervision |
| `instruction` | `string` | No | Optional task instruction/prompt |

**Constraints:**
- `reasoning_content` must be non-empty.
- If you do not provide reasoning traces, publish as `SFT` instead of `COT`.

### Preference Datasets (DPO/RLHF)

For alignment training via human or model preferences.

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `prompt` | `string` | Yes | The input prompt |
| `chosen` | `string` | Yes | Preferred response |
| `rejected` | `string` | Yes | Less preferred response |
| `judge_type` | `string` | Yes | `human`, `model`, or `hybrid` |
| `judge_model` | `string` | If model | Model used for judging |
| `score_margin` | `float` | No | Confidence/magnitude of preference |
| `rubric_version` | `string` | No | Evaluation rubric identifier |

**Constraints:**
- `chosen` must not equal `rejected` (after whitespace normalization)
- If `judge_type` is `model`, `judge_model` is required

### Arena Datasets (Pairwise Judgments)

For raw arena-style comparisons (the input prompt plus two candidate outputs and a vote result).
This format is intended to be **derived into** `PREF` rows for training.

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `prompt` | `string` | Yes | The input prompt shown to judges |
| `candidate_a` | `string` | Yes | Candidate output A |
| `candidate_b` | `string` | Yes | Candidate output B |
| `winner` | `string` | Yes | `a`, `b`, or `tie` |
| `judge_type` | `string` | Yes | `human`, `model`, or `hybrid` |
| `judge_model` | `string` | If model | Model used for judging |
| `score_margin` | `float` | No | Confidence/magnitude of the vote |
| `rubric_version` | `string` | No | Evaluation rubric identifier |
| `model_a` | `string` | No | Model identifier that produced `candidate_a` |
| `model_b` | `string` | No | Model identifier that produced `candidate_b` |

**Constraints:**
- `candidate_a` must not equal `candidate_b` (after whitespace normalization)
- If `judge_type` is `model`, `judge_model` is required

### Pretrain Datasets

For continued pretraining / language modeling.

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `text` | `string` | Yes | Raw text for LM training |
| `lang` | `string` | Yes | BCP-47 language tag (e.g., `ja`, `zh`, `en`) |

**Note:** Core fields (`uuid`, `source_text`, etc.) are NOT required for Pretrain datasets.

---

## Optional Fields

Contributors may add dataset-specific fields beyond this list, but each additional field must be comprehensively documented in the dataset `README.md` (purpose, type, value format, and examples).

### Document Fields

Stable identifiers for grouping/splitting and for locating a segment within a document.

| Field | Type | Description |
|-------|------|-------------|
| `doc_id` | `string` | Stable document identifier (can be anonymized). Recommended for doc-level train/val/test splits. |
| `seg_id` | `string` | Segment/chunk identifier within document (e.g., `ch01_p003_s012`, `bubble_001`). |
| `position` | `int` | Position index within `doc_id` (define whether it is 0-based or 1-based in the dataset card). |
| `segment_type` | `string` | Recommended: `paragraph`, `dialogue_bubble`, `choice`, `narration`, `system`, `chapter_chunk`. |

### Provenance Fields

Track source/work metadata and licensing information (optional).

| Field | Type | Description |
|-------|------|-------------|
| `source_title` | `string` | Title of source work |
| `source_author` | `string` | Author name |
| `source_publisher` | `string` | Publisher or game studio |
| `source_url` | `string` | URL or reference |
| `license` | `string` | SPDX license identifier for this entry's source (if applicable) |
| `rights_note` | `string` | Additional rights information |
| `retrieved_at` | `string` | ISO 8601 timestamp |

### Context Fields

Critical for resolving Japanese ambiguity (pro-drop, honorifics).

| Field | Type | Description |
|-------|------|-------------|
| `speaker_id` | `string` | Standardized speaker ID (e.g., `char_001`) |
| `speaker_name` | `string` | Display name (e.g., `桐谷和人`) |
| `listener_id` | `string` | Who is being addressed |
| `listener_name` | `string` | Listener display name |
| `prev_context` | `list[string]` | 1-5 preceding sentences |
| `next_context` | `list[string]` | Following sentences |
| `scene_tags` | `list[string]` | Scene descriptors |
| `chapter` | `string` | Chapter identifier |
| `volume` | `string` | Volume number/name |

**Scene Tag Vocabulary (Recommended):**
- Settings: `school`, `home`, `street`, `fantasy`, `battle`, `cafe`
- Mood: `romantic`, `comedic`, `tense`, `sad`, `action`
- Relationship: `friends`, `lovers`, `rivals`, `family`, `strangers`

### Galgame-Specific Fields

| Field | Type | Description |
|-------|------|-------------|
| `line_type` | `string` | `dialogue`, `narration`, `choice`, `system` |
| `voice_id` | `string` | Voice asset filename |
| `route` | `string` | Story route (e.g., `route_a`, `true_end`) |
| `choice_group` | `string` | Groups related choices |
| `choice_index` | `int` | Order within choice group |
| `flag_conditions` | `object` | Game flags required for this line |

### Generation Metadata

Machine-generation details (optional).

| Field | Type | Description |
|-------|------|-------------|
| `gen_model` | `string` | Model identifier (e.g., `GLM-4.7`, `Qwen2.5-72B`) |
| `gen_model_version` | `string` | Version or commit hash |
| `gen_provider` | `string` | API provider (e.g., `local`, `openai`, `zhipu`) |
| `gen_temperature` | `float` | Sampling temperature |
| `gen_top_p` | `float` | Top-p value |
| `gen_top_k` | `int` | Top-k value |
| `gen_max_tokens` | `int` | Max tokens setting |
| `gen_seed` | `int` | Random seed |
| `gen_prompt_template` | `string` | Template ID or name |
| `gen_prompt_hash` | `string` | SHA256 of full rendered prompt |
| `gen_timestamp` | `string` | ISO 8601 generation time |
| `gen_batch_id` | `string` | Batch/run identifier |

### Quality Fields

| Field | Type | Description |
|-------|------|-------------|
| `quality_score` | `float` | Overall quality (0.0-1.0) |
| `langid_source_conf` | `float` | Language ID confidence for source |
| `langid_target_conf` | `float` | Language ID confidence for target |
| `length_ratio` | `float` | len(target) / len(source) |
| `needs_review` | `bool` | Flagged for human review |
| `review_status` | `string` | `pending`, `approved`, `rejected` |
| `review_notes` | `string` | Reviewer comments |
| `dedup_hash` | `string` | Hash for deduplication |

### Reasoning/Notes Fields (Optional, Contributor-Defined)

For `COT` datasets, use the required `reasoning_content` field defined in the type-specific section.

`reasoning` is treated as an **opaque, freeform paragraph**.
Do not assume a stable structure across datasets or models.

| Field | Type | Description |
|-------|------|-------------|
| `reasoning` | `string` | Freeform reasoning / translator notes (if present) |
| `glossary` | `string` | Freeform glossary content used for this segment (if present) |
| `notes` | `string` | Any additional contributor-defined notes |

### Content Metadata

| Field | Type | Description |
|-------|------|-------------|
| `content_warnings` | `list[string]` | Content warnings |
| `age_rating` | `string` | `all`, `13+`, `17+`, `18+` |

**Content Warning Vocabulary:**
- `violence`, `gore`, `death`
- `sexual`, `nudity`
- `substance` (drugs/alcohol)
- `self_harm`, `suicide`
- `hate`, `discrimination`
- `horror`, `disturbing`

---

## Data Type Specifications

### String Fields
- Encoding: UTF-8
- Empty strings: Treated as missing/null for required fields
- Whitespace: Preserve meaningful whitespace; trim leading/trailing

### List Fields
- Empty list `[]` is valid (field present but no items)
- Items should be of consistent type

### Object Fields
- Use flat structures where possible
- Nested depth should not exceed 3 levels

### Timestamps
- Format: ISO 8601 with timezone (`2026-01-30T12:00:00Z`)
- Store in UTC

### Numeric Fields
- Floats: Use IEEE 754 double precision
- Integers: 64-bit signed

---

## File Format Notes

### Parquet Column Types

| Field Type | Parquet Type |
|------------|--------------|
| `string` | `STRING` (UTF-8) |
| `int` | `INT64` |
| `float` | `DOUBLE` |
| `bool` | `BOOLEAN` |
| `list[string]` | `LIST<STRING>` |
| `list[object]` | `LIST<STRUCT>` or `STRING` (JSON) |
| `object` | `STRUCT` or `STRING` (JSON) |
| `timestamp` | `TIMESTAMP` or `STRING` (ISO 8601) |

**Recommendation:** For complex nested structures (`notes`, `constraints`), store as JSON strings for maximum compatibility. Parse at load time.

### Parquet Requirements

- Compression: Snappy (default) or Zstd
- All string fields must be UTF-8 encoded
- Use `pyarrow` for reading/writing

---

## Validation Rules

### Required Validations (MUST pass)

1. **UUID uniqueness** - No duplicate UUIDs in dataset
2. **Required fields present** - All core fields non-null, non-empty
3. **Language tags valid** - `source_lang`/`target_lang` use BCP-47 tags (e.g., `ja`, `zh-Hans`, `en-US`)
4. **Type correctness** - Fields match declared types
5. **Chunk line alignment** - Required for `ALIGNED` datasets: `len(source_text.splitlines()) == len(target_text.splitlines())` (not required for `RAW`)

### Recommended Validations (SHOULD pass)

1. **Language ID** - `source_text` matches `source_lang` (high confidence)
2. **Language ID** - `target_text` matches `target_lang` (high confidence)
3. **Length ratio** - Between 0.3 and 3.0 (task-dependent; tune per langpair)
4. **No source-language leakage** - Target side does not contain large spans of the source language
5. **Preference difference** - `chosen` ≠ `rejected` in `PREF` datasets

### Optional Validations (MAY check)

1. **Encoding issues** - No replacement characters (�)
2. **Glossary consistency** - If `glossary` is present, ensure required terms are respected
3. **Context coherence** - `prev_context` flows into `source_text`

---

## Examples

### Minimal Valid Entry (Parallel)

```json
{
  "uuid": "0193f6d0-2f5a-7b1c-8c2d-123456789abc",
  "source_text": "おはよう",
  "target_text": "早上好",
  "source_lang": "ja",
  "target_lang": "zh-Hans"
}
```

### Full SFT Entry

```json
{
  "uuid": "0193f6d0-2f5a-7b1c-8c2d-123456789abd",
  "instruction": "Translate the following Japanese light novel dialogue to Simplified Chinese. Preserve the character's tsundere tone.",
  "input": "「べ、別にあんたのためじゃないんだからね！」",
  "output": "「才、才不是为了你呢！」",

  "doc_id": "novel_example_v01",
  "seg_id": "ch03_p012_s005",
  "segment_type": "paragraph",
  "speaker_name": "Asuka",
  "scene_tags": ["school", "romantic", "tsundere"],
  "notes": "tone=tsundere; ambiguity=implied 'you' resolved by context"
}
```

### Full COT Entry

```json
{
  "uuid": "0193f6d0-2f5a-7b1c-8c2d-123456789ac0",
  "instruction": "Translate the following Japanese sentence to Simplified Chinese and provide your reasoning.",
  "input": "「この件は先に先生に相談しておくべきだった。」",
  "reasoning_content": "The sentence reflects hindsight/regret. 'この件' maps to '这件事'; '先に' implies 'in advance'; '相談しておくべきだった' expresses 'should have consulted beforehand'.",
  "output": "「这件事本来应该先和老师商量的。」"
}
```

### Preference Entry

```json
{
  "uuid": "0193f6d0-2f5a-7b1c-8c2d-123456789abe",
  "prompt": "Translate to Chinese: 「貴様、何様のつもりだ？」\nContext: Villain speaking angrily to hero.",
  "chosen": "「你算个什么东西，竟敢如此放肆？」",
  "rejected": "「你是谁？」",

  "judge_type": "human",
  "score_margin": 0.8
}
```

### Arena Entry (Raw Vote Log)

```json
{
  "uuid": "0193f6d0-2f5a-7b1c-8c2d-123456789abf",
  "prompt": "Translate to Chinese: 「貴様、何様のつもりだ？」\nContext: Villain speaking angrily to hero.",
  "candidate_a": "「你算个什么东西，竟敢如此放肆？」",
  "candidate_b": "「你到底是谁？」",
  "winner": "a",
  "judge_type": "human",
  "model_a": "OpenSakura/translator-a",
  "model_b": "OpenSakura/translator-b",
  "rubric_version": "arena-v1"
}
```

---

## Schema History

### 2026-01-30 - Initial Schema
- Core fields: uuid, source_text, target_text, source_lang, target_lang
- Language tags use BCP-47 format (e.g., `ja`, `zh-Hans`, `en-US`)
- Type-specific schemas: SFT, Preference, Arena, Pretrain
- Optional field categories: Document, Provenance, Context, Galgame, Generation, Quality, Reasoning

### 2026-02-12 - RAW Dataset Type
- Document `RAW` as an allowed dataset type for unaligned translation pairs
- Line alignment invariant is required for `ALIGNED`, not for `RAW`

### 2026-02-19 - COT Dataset Type
- Add `COT` as a dataset type for reasoning-supervised SFT data
- Define required COT fields: `input`, `output`, `reasoning_content`

Note: Schema changes are additive. New optional fields may be added without breaking compatibility.
Removal or modification of core fields requires a new schema namespace.
