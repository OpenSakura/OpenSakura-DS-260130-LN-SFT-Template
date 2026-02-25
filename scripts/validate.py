#!/usr/bin/env python3
"""
OpenSakura Dataset Validator

Validates Parquet dataset entries against the OpenSakura schema standard.
Run this before publishing any dataset to ensure compliance.

Language tags:
    `source_lang`, `target_lang`, and pretrain `lang` are validated as BCP-47
    language tags (e.g., "ja", "en", "zh-Hans", "pt-BR").

Usage:
    python validate.py path/to/data.parquet
    python validate.py path/to/data/
    # Directories are scanned recursively for *.parquet files.
    python validate.py path/to/data/ --type raw
    python validate.py path/to/data/ --type cot

Exit codes:
    0 - All validations passed
    1 - Validation errors found
    2 - File/format errors
"""

import argparse
import re
import sys
import uuid as uuid_module
from pathlib import Path
from typing import Any

try:
    import pyarrow.parquet as pq  # type: ignore
except ImportError:
    pq = None


# =============================================================================
# SCHEMA DEFINITION
# =============================================================================


# A permissive BCP-47-ish language tag check.
#
# We intentionally do not hardcode language pairs (ja<->zh) so this template can
# be reused for other translation directions.
#
# Recommendation (canonical casing): language lower, script Title, region UPPER.
# Examples: "zh-Hans", "sr-Cyrl", "pt-BR".
LANG_TAG_RE = re.compile(
    r"^(?:"
    r"(?:[A-Za-z]{2,8})(?:-[A-Za-z0-9]{1,8})*"  # standard tags
    r"|x(?:-[A-Za-z0-9]{1,8})+"  # private use
    r"|i(?:-[A-Za-z0-9]{1,8})+"  # grandfathered
    r")$"
)

CORE_FIELDS = {
    "uuid": {"type": str, "required": True},
    "source_text": {"type": str, "required": True, "min_length": 1},
    "target_text": {"type": str, "required": True, "min_length": 1},
    "source_lang": {"type": str, "required": True, "pattern": LANG_TAG_RE},
    "target_lang": {"type": str, "required": True, "pattern": LANG_TAG_RE},
}

SFT_FIELDS = {
    "instruction": {"type": str, "required": True},
    "input": {"type": str, "required": True},
    "output": {"type": str, "required": True},
}

COT_FIELDS = {
    "input": {"type": str, "required": True},
    "output": {"type": str, "required": True},
    "reasoning_content": {"type": str, "required": True},
}

PREFERENCE_FIELDS = {
    "prompt": {"type": str, "required": True},
    "chosen": {"type": str, "required": True},
    "rejected": {"type": str, "required": True},
    "judge_type": {
        "type": str,
        "required": True,
        "allowed": ["human", "model", "hybrid"],
    },
}

ARENA_FIELDS = {
    "prompt": {"type": str, "required": True},
    "candidate_a": {"type": str, "required": True},
    "candidate_b": {"type": str, "required": True},
    "winner": {"type": str, "required": True, "allowed": ["a", "b", "tie"]},
    "judge_type": {
        "type": str,
        "required": True,
        "allowed": ["human", "model", "hybrid"],
    },
}

PRETRAIN_FIELDS = {
    "text": {"type": str, "required": True, "min_length": 1},
    "lang": {"type": str, "required": True, "pattern": LANG_TAG_RE},
}

# Quality thresholds
LENGTH_RATIO_MIN = 0.3
LENGTH_RATIO_MAX = 3.0


# =============================================================================
# VALIDATORS
# =============================================================================


class ValidationError:
    def __init__(self, row_idx: int, field: str, message: str, severity: str = "error"):
        self.row_idx = row_idx
        self.field = field
        self.message = message
        self.severity = severity  # "error" or "warning"

    def __str__(self):
        return f"[{self.severity.upper()}] Row {self.row_idx}, field '{self.field}': {self.message}"


def validate_uuid(value: Any, row_idx: int) -> list[ValidationError]:
    """Validate UUIDv7 format (RFC4122 variant)."""
    errors = []
    if not isinstance(value, str):
        errors.append(
            ValidationError(
                row_idx, "uuid", f"Expected string, got {type(value).__name__}"
            )
        )
        return errors

    try:
        u = uuid_module.UUID(value)
    except ValueError:
        errors.append(
            ValidationError(row_idx, "uuid", f"Invalid UUID format: {value[:50]}...")
        )
        return errors

    # Enforce UUIDv7 (time-ordered) as the OpenSakura standard.
    if u.version != 7:
        errors.append(
            ValidationError(
                row_idx, "uuid", f"UUID must be version 7, got v{u.version}"
            )
        )

    # Enforce RFC4122 variant for interoperability.
    if u.variant != uuid_module.RFC_4122:
        errors.append(ValidationError(row_idx, "uuid", "UUID variant must be RFC 4122"))

    return errors


def validate_line_alignment(
    source: Any, target: Any, row_idx: int
) -> list[ValidationError]:
    """Ensure source/target line counts match for chunk-aligned datasets."""
    errors = []

    if (
        not isinstance(source, str)
        or not isinstance(target, str)
        or not source
        or not target
    ):
        return errors

    src_lines = len(source.splitlines())
    tgt_lines = len(target.splitlines())
    if src_lines != tgt_lines:
        errors.append(
            ValidationError(
                row_idx,
                "source_text/target_text",
                f"Line count mismatch: source has {src_lines}, target has {tgt_lines}",
            )
        )

    return errors


def validate_field(
    value: Any, field_name: str, spec: dict, row_idx: int
) -> list[ValidationError]:
    """Validate a single field against its specification."""
    errors = []

    # Check required
    if value is None or value == "":
        if spec.get("required", False):
            errors.append(
                ValidationError(
                    row_idx, field_name, "Required field is missing or empty"
                )
            )
        return errors

    # Check type
    expected_type = spec.get("type")
    if expected_type and not isinstance(value, expected_type):
        errors.append(
            ValidationError(
                row_idx,
                field_name,
                f"Expected {expected_type.__name__}, got {type(value).__name__}",
            )
        )
        return errors

    # Check allowed values
    allowed = spec.get("allowed")
    if allowed and value not in allowed:
        errors.append(
            ValidationError(
                row_idx, field_name, f"Value '{value}' not in allowed set: {allowed}"
            )
        )

    # Check regex pattern
    pattern = spec.get("pattern")
    if pattern and isinstance(value, str) and not pattern.match(value):
        errors.append(
            ValidationError(
                row_idx,
                field_name,
                f"Invalid language tag '{value}'. Expected a BCP-47 tag like 'ja', 'en', 'zh-Hans', 'pt-BR'.",
            )
        )

    # Check min length
    min_length = spec.get("min_length")
    if min_length and isinstance(value, str) and len(value) < min_length:
        errors.append(
            ValidationError(
                row_idx, field_name, f"String too short: {len(value)} < {min_length}"
            )
        )

    return errors


def validate_length_ratio(
    source: Any, target: Any, row_idx: int
) -> list[ValidationError]:
    """Check if source/target length ratio is reasonable."""
    errors = []

    if (
        not isinstance(source, str)
        or not isinstance(target, str)
        or not source
        or not target
    ):
        return errors

    ratio = len(target) / len(source)

    if ratio < LENGTH_RATIO_MIN or ratio > LENGTH_RATIO_MAX:
        errors.append(
            ValidationError(
                row_idx,
                "length_ratio",
                f"Unusual length ratio: {ratio:.2f} (expected {LENGTH_RATIO_MIN}-{LENGTH_RATIO_MAX})",
                severity="warning",
            )
        )

    return errors


def validate_preference_different(
    chosen: Any, rejected: Any, row_idx: int
) -> list[ValidationError]:
    """Ensure chosen and rejected are different in preference data."""
    errors = []

    if (
        isinstance(chosen, str)
        and isinstance(rejected, str)
        and chosen
        and rejected
        and chosen.strip() == rejected.strip()
    ):
        errors.append(
            ValidationError(
                row_idx,
                "chosen/rejected",
                "Chosen and rejected responses are identical",
            )
        )

    return errors


def validate_arena_different(
    candidate_a: Any, candidate_b: Any, row_idx: int
) -> list[ValidationError]:
    """Ensure candidate_a and candidate_b are different in arena data."""
    errors = []

    if (
        isinstance(candidate_a, str)
        and isinstance(candidate_b, str)
        and candidate_a
        and candidate_b
        and candidate_a.strip() == candidate_b.strip()
    ):
        errors.append(
            ValidationError(
                row_idx,
                "candidate_a/candidate_b",
                "Candidate outputs are identical",
            )
        )

    return errors


def detect_dataset_type(row: dict) -> str:
    """Detect dataset type based on present fields."""
    if "candidate_a" in row and "candidate_b" in row and "winner" in row:
        return "arena"
    if "chosen" in row and "rejected" in row:
        return "preference"
    if "reasoning_content" in row and "output" in row:
        return "cot"
    if "instruction" in row and "output" in row:
        return "sft"
    if "text" in row and "lang" in row and "source_text" not in row:
        return "pretrain"
    # RAW vs ALIGNED cannot be inferred from fields alone.
    # Default to ALIGNED unless --type raw is explicitly provided.
    return "aligned"


def validate_row(
    row: dict, row_idx: int, dataset_type: str | None = None
) -> list[ValidationError]:
    """Validate a single data row."""
    errors = []

    # Auto-detect type if not specified
    if dataset_type is None:
        dataset_type = detect_dataset_type(row)

    # Backwards-compatible alias
    if dataset_type == "parallel":
        dataset_type = "aligned"

    # Validate UUID specially
    if "uuid" in row:
        errors.extend(validate_uuid(row.get("uuid"), row_idx))
    elif dataset_type != "pretrain":
        errors.append(ValidationError(row_idx, "uuid", "Required field is missing"))

    # Validate translation-pair fields (skip for pretrain).
    # Other dataset types may include these fields, but they are optional.
    if dataset_type != "pretrain":
        for field_name, spec in CORE_FIELDS.items():
            if field_name == "uuid":
                continue  # Already validated
            if dataset_type in {"aligned", "raw"}:
                field_spec = spec
            else:
                field_spec = {**spec, "required": False}
            errors.extend(
                validate_field(row.get(field_name), field_name, field_spec, row_idx)
            )

    # Validate type-specific fields
    if dataset_type == "sft":
        for field_name, spec in SFT_FIELDS.items():
            errors.extend(
                validate_field(row.get(field_name), field_name, spec, row_idx)
            )

    elif dataset_type == "cot":
        for field_name, spec in COT_FIELDS.items():
            errors.extend(
                validate_field(row.get(field_name), field_name, spec, row_idx)
            )

    elif dataset_type == "preference":
        for field_name, spec in PREFERENCE_FIELDS.items():
            errors.extend(
                validate_field(row.get(field_name), field_name, spec, row_idx)
            )
        errors.extend(
            validate_preference_different(
                row.get("chosen"), row.get("rejected"), row_idx
            )
        )

        # Conditional requirement
        if row.get("judge_type") == "model" and not row.get("judge_model"):
            errors.append(
                ValidationError(
                    row_idx,
                    "judge_model",
                    "judge_model is required when judge_type is 'model'",
                )
            )

    elif dataset_type == "arena":
        for field_name, spec in ARENA_FIELDS.items():
            errors.extend(
                validate_field(row.get(field_name), field_name, spec, row_idx)
            )

        errors.extend(
            validate_arena_different(
                row.get("candidate_a"), row.get("candidate_b"), row_idx
            )
        )

        # Conditional requirement
        if row.get("judge_type") == "model" and not row.get("judge_model"):
            errors.append(
                ValidationError(
                    row_idx,
                    "judge_model",
                    "judge_model is required when judge_type is 'model'",
                )
            )

    elif dataset_type == "pretrain":
        for field_name, spec in PRETRAIN_FIELDS.items():
            errors.extend(
                validate_field(row.get(field_name), field_name, spec, row_idx)
            )

    # Cross-field validations
    if "source_text" in row and "target_text" in row:
        errors.extend(
            validate_length_ratio(
                row.get("source_text"), row.get("target_text"), row_idx
            )
        )

        # Strict line-alignment is required for ALIGNED datasets.
        # RAW datasets intentionally allow mismatched line counts.
        if dataset_type == "aligned":
            errors.extend(
                validate_line_alignment(
                    row.get("source_text"), row.get("target_text"), row_idx
                )
            )

    return errors


# =============================================================================
# FILE LOADER
# =============================================================================


def read_parquet(path: Path) -> list[dict]:
    """Read Parquet file."""
    if pq is None:
        print(
            "[ERROR] pyarrow required: pip install -r requirements.txt", file=sys.stderr
        )
        sys.exit(2)

    table = pq.read_table(path)
    return table.to_pylist()


# =============================================================================
# MAIN
# =============================================================================


def validate_dataset(
    path: Path, dataset_type: str | None = None, max_errors: int = 100
) -> tuple[int, int, list[ValidationError]]:
    """
    Validate a dataset file or directory.

    Returns:
        (total_rows, error_count, errors_list)
    """
    all_errors = []
    total_rows = 0
    seen_uuids = set()
    seen_target_langs: set[str] = set()

    # Collect files
    if path.is_dir():
        files = list(path.glob("**/*.parquet"))
    else:
        files = [path]

    if not files:
        print(f"[ERROR] No Parquet files found in {path}", file=sys.stderr)
        return 0, 1, []

    for file_path in files:
        print(f"Validating: {file_path}")
        rows = read_parquet(file_path)

        for idx, row in enumerate(rows):
            total_rows += 1
            errors = validate_row(row, total_rows, dataset_type)

            # Dataset-level hygiene: avoid mixing script variants in one dataset
            # (e.g., zh-Hans vs zh-Hant, sr-Latn vs sr-Cyrl).
            row_type = dataset_type or detect_dataset_type(row)
            if row_type != "pretrain":
                tlang = row.get("target_lang")
                if isinstance(tlang, str) and tlang:
                    seen_target_langs.add(tlang)

            # Check UUID uniqueness
            row_uuid = row.get("uuid")
            if row_uuid:
                if row_uuid in seen_uuids:
                    errors.append(
                        ValidationError(
                            total_rows, "uuid", f"Duplicate UUID: {row_uuid[:36]}"
                        )
                    )
                seen_uuids.add(row_uuid)

            all_errors.extend(errors)

            if len(all_errors) >= max_errors:
                print(
                    f"[WARN] Stopping early after {max_errors} errors", file=sys.stderr
                )
                break

        if len(all_errors) >= max_errors:
            break

    # Recommend publishing zh-Hans and zh-Hant as separate datasets.
    def _extract_lang_and_script(tag: str) -> tuple[str, str | None]:
        parts = tag.split("-")
        if not parts:
            return tag.lower(), None
        lang = parts[0].lower()
        script = None
        for subtag in parts[1:]:
            if len(subtag) == 4 and subtag.isalpha():
                script = subtag.title()
                break
        return lang, script

    # If a language uses multiple scripts within one dataset (e.g. zh-Hans vs zh-Hant,
    # sr-Latn vs sr-Cyrl), recommend splitting by script for consistency.
    scripts_by_lang: dict[str, set[str]] = {}
    tags_by_lang: dict[str, set[str]] = {}
    for tag in seen_target_langs:
        lang, script = _extract_lang_and_script(tag)
        if script:
            scripts_by_lang.setdefault(lang, set()).add(script)
            tags_by_lang.setdefault(lang, set()).add(tag)

    mixed_langs = {
        lang for lang, scripts in scripts_by_lang.items() if len(scripts) > 1
    }
    mixed_tags = sorted(
        {t for lang in mixed_langs for t in tags_by_lang.get(lang, set())}
    )
    if mixed_tags:
        all_errors.append(
            ValidationError(
                0,
                "target_lang",
                f"Mixed target_lang script variants in one dataset: {mixed_tags}",
                severity="warning",
            )
        )

    return total_rows, len([e for e in all_errors if e.severity == "error"]), all_errors


def main():
    parser = argparse.ArgumentParser(
        description="Validate OpenSakura dataset (Parquet only)"
    )
    parser.add_argument(
        "path",
        type=Path,
        help="Path to Parquet file or directory (directories are scanned recursively)",
    )
    parser.add_argument(
        "--type",
        choices=[
            "aligned",
            "parallel",
            "raw",
            "sft",
            "cot",
            "preference",
            "arena",
            "pretrain",
        ],
        help=(
            "Force dataset type (auto-detected if not specified). "
            "Use '--type raw' for RAW translation-pair datasets, or '--type cot' for COT datasets."
        ),
    )
    parser.add_argument(
        "--max-errors",
        type=int,
        default=100,
        help="Maximum errors to report before stopping",
    )
    parser.add_argument(
        "--warnings", action="store_true", help="Include warnings in output"
    )

    args = parser.parse_args()

    if not args.path.exists():
        print(f"[ERROR] Path not found: {args.path}", file=sys.stderr)
        sys.exit(2)

    total_rows, error_count, errors = validate_dataset(
        args.path, args.type, args.max_errors
    )

    # Filter and print errors
    for err in errors:
        if err.severity == "warning" and not args.warnings:
            continue
        print(err)

    # Summary
    warning_count = len([e for e in errors if e.severity == "warning"])
    print(f"\n{'=' * 60}")
    print(f"Validated {total_rows} rows")
    print(f"Errors: {error_count}")
    print(f"Warnings: {warning_count}")

    if error_count == 0:
        print("\n✓ Validation PASSED")
        sys.exit(0)
    else:
        print(f"\n✗ Validation FAILED with {error_count} error(s)")
        sys.exit(1)


if __name__ == "__main__":
    main()
