#!/usr/bin/env python3
"""
OpenSakura Dataset Converter

Converts datasets to Parquet format and generates statistics.

Language tags:
    This template uses BCP-47 language tags for `source_lang`, `target_lang`, and
    (for pretrain data) `lang`.

    Examples: "ja", "en", "zh-Hans", "zh-Hant", "pt-BR".
    Use "und" if the language is unknown/undefined.

Usage:
    # Convert to Parquet with schema mapping
    python convert.py input.parquet output.parquet --mapping mapping.json

    # Generate statistics
    python convert.py input.parquet stats.json --stats

    # Merge a directory of parquet shards
    python convert.py data/raw/ merged.parquet --recursive

    # Add UUIDs and required fields
    python convert.py input.parquet output.parquet --add-uuid
"""

import argparse
import json
import os
import sys
import uuid as uuid_module
from pathlib import Path
from datetime import datetime
import time

try:
    import pyarrow as pa  # type: ignore
    import pyarrow.parquet as pq  # type: ignore
except ImportError:
    pa = None
    pq = None


# =============================================================================
# UUID GENERATION
# =============================================================================


def generate_uuid7() -> str:
    """Generate a RFC 4122 UUID version 7 (time-ordered)."""

    # UUIDv7 uses a 48-bit Unix epoch timestamp in milliseconds.
    ts_ms = time.time_ns() // 1_000_000
    if ts_ms < 0 or ts_ms >= 2**48:
        raise ValueError(f"UUIDv7 timestamp out of range: {ts_ms}")

    b = bytearray(16)
    b[0:6] = ts_ms.to_bytes(6, "big")
    b[6:16] = os.urandom(10)

    # Set version (7) and RFC4122 variant bits.
    b[6] = (b[6] & 0x0F) | 0x70
    b[8] = (b[8] & 0x3F) | 0x80

    return str(uuid_module.UUID(bytes=bytes(b)))


# =============================================================================
# PARQUET I/O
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


def write_parquet(rows: list[dict], path: Path):
    """Write Parquet file with Snappy compression."""
    if pa is None or pq is None:
        print(
            "[ERROR] pyarrow required: pip install -r requirements.txt", file=sys.stderr
        )
        sys.exit(2)

    path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.Table.from_pylist(rows)
    pq.write_table(table, path, compression="snappy")
    print(f"Wrote {len(rows)} rows to {path}")


# =============================================================================
# SCHEMA MAPPING
# =============================================================================

DEFAULT_MAPPING = {
    # Common field aliases -> OpenSakura field names
    "src": "source_text",
    "source": "source_text",
    "ja": "source_text",
    "japanese": "source_text",
    "tgt": "target_text",
    "target": "target_text",
    "zh": "target_text",
    "chinese": "target_text",
    "translation": "target_text",
    "id": "uuid",
    "chosen_response": "chosen",
    "rejected_response": "rejected",
    "positive": "chosen",
    "negative": "rejected",
}


SFT_MAPPING = {
    "prompt": "instruction",
    "query": "instruction",
    "response": "output",
    "completion": "output",
    "answer": "output",
}


COT_MAPPING = {
    "prompt": "input",
    "query": "input",
    "response": "output",
    "completion": "output",
    "answer": "output",
    "reasoning": "reasoning_content",
    "rationale": "reasoning_content",
    "chain_of_thought": "reasoning_content",
    "cot": "reasoning_content",
}


TYPE_MAPPINGS = {
    "sft": SFT_MAPPING,
    "cot": COT_MAPPING,
}


def apply_mapping(row: dict, mapping: dict, dataset_type: str = "aligned") -> dict:
    """Apply field name mapping to row."""
    result = {}
    type_mapping = TYPE_MAPPINGS.get(dataset_type, {})

    for key, value in row.items():
        # `prompt` is required for preference/arena rows; never remap it away.
        if dataset_type in {"preference", "arena"} and key == "prompt":
            new_key = "prompt"
        else:
            new_key = type_mapping.get(key, mapping.get(key, key))
        result[new_key] = value
    return result


def ensure_required_fields(
    row: dict,
    dataset_type: str = "aligned",
    source_lang: str | None = None,
    target_lang: str | None = None,
) -> dict:
    """Ensure required fields exist with defaults.

    Note: `source_lang` and `target_lang` are expected to be BCP-47 language tags.
    """
    result = row.copy()

    def _contains_kana(text: str) -> bool:
        # Hiragana, Katakana, half-width Katakana
        return any(
            ("\u3040" <= c <= "\u309f")
            or ("\u30a0" <= c <= "\u30ff")
            or ("\uff65" <= c <= "\uff9f")
            for c in text
        )

    def _contains_han(text: str) -> bool:
        # CJK Unified Ideographs (incl. Ext A via 3400-4DBF)
        return any("\u3400" <= c <= "\u9fff" for c in text)

    # Generate UUID if missing
    if "uuid" not in result or not result["uuid"]:
        result["uuid"] = generate_uuid7()

    # Set language defaults (not applicable to pretrain datasets)
    if dataset_type != "pretrain":
        if "source_lang" not in result or not result.get("source_lang"):
            if source_lang:
                result["source_lang"] = source_lang
            else:
                src_text = result.get("source_text")
                # Keep the old template's convenience default for Japanese, but avoid
                # incorrectly labelling non-Japanese datasets.
                if isinstance(src_text, str) and _contains_kana(src_text):
                    result["source_lang"] = "ja"
                else:
                    result["source_lang"] = "und"

        if "target_lang" not in result or not result.get("target_lang"):
            if target_lang:
                result["target_lang"] = target_lang
            else:
                tgt_text = result.get("target_text")
                # If the target looks like Chinese, keep the old script heuristic.
                if (
                    isinstance(tgt_text, str)
                    and _contains_han(tgt_text)
                    and not _contains_kana(tgt_text)
                ):
                    # Simple heuristic: Traditional Chinese often uses 這/裡/為.
                    if any(
                        c in tgt_text for c in "這裡為說們學國會點來個時機種應義發當難"
                    ):
                        result["target_lang"] = "zh-Hant"
                    else:
                        result["target_lang"] = "zh-Hans"
                else:
                    result["target_lang"] = "und"

    return result


# =============================================================================
# STATISTICS
# =============================================================================


def compute_statistics(rows: list[dict]) -> dict:
    """Compute dataset statistics."""
    stats = {
        "total_rows": len(rows),
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "fields": {},
        "source_text": {},
        "target_text": {},
    }

    if not rows:
        return stats

    # Collect all field names
    all_fields = set()
    for row in rows:
        all_fields.update(row.keys())

    # Per-field stats
    for field in sorted(all_fields):
        values = [row.get(field) for row in rows if row.get(field) is not None]
        field_stats = {
            "present_count": len(values),
            "present_ratio": len(values) / len(rows),
        }

        # String stats
        str_values = [v for v in values if isinstance(v, str)]
        if str_values:
            lengths = [len(v) for v in str_values]
            field_stats["avg_length"] = sum(lengths) / len(lengths)
            field_stats["min_length"] = min(lengths)
            field_stats["max_length"] = max(lengths)

            # Unique values (for categorical fields)
            if len(set(str_values)) < 100:
                field_stats["unique_values"] = len(set(str_values))
                if len(set(str_values)) < 20:
                    field_stats["value_distribution"] = {
                        v: str_values.count(v) for v in set(str_values)
                    }

        stats["fields"][field] = field_stats

    # Source/target specific stats
    for text_field in ["source_text", "target_text"]:
        texts = [row.get(text_field) for row in rows]
        texts = [t for t in texts if isinstance(t, str) and t]
        if texts:
            lengths = [len(t) for t in texts]
            stats[text_field] = {
                "count": len(texts),
                "total_chars": sum(lengths),
                "avg_length": sum(lengths) / len(lengths),
                "min_length": min(lengths),
                "max_length": max(lengths),
            }

    # Length ratio stats
    ratios = []
    for row in rows:
        src = row.get("source_text")
        tgt = row.get("target_text")
        if isinstance(src, str) and isinstance(tgt, str) and src and tgt:
            ratios.append(len(tgt) / len(src))

    if ratios:
        stats["length_ratio"] = {
            "mean": sum(ratios) / len(ratios),
            "min": min(ratios),
            "max": max(ratios),
        }

    # UUID uniqueness
    uuids = [row.get("uuid") for row in rows if row.get("uuid")]
    stats["uuid_stats"] = {
        "present": len(uuids),
        "unique": len(set(uuids)),
        "duplicate_count": len(uuids) - len(set(uuids)),
    }

    return stats


# =============================================================================
# MAIN
# =============================================================================


def main():
    parser = argparse.ArgumentParser(
        description="OpenSakura dataset converter (Parquet only)"
    )
    parser.add_argument("input", type=Path, help="Input Parquet file or directory")
    parser.add_argument(
        "output",
        type=Path,
        nargs="?",
        help="Output file path (Parquet in convert mode, JSON in --stats mode)",
    )

    parser.add_argument(
        "--mapping", "-m", type=Path, help="JSON file with field name mapping"
    )
    parser.add_argument(
        "--type",
        "-t",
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
        default="aligned",
        help="Dataset type for schema completion ('parallel' is an alias of 'aligned')",
    )
    parser.add_argument(
        "--stats",
        "-s",
        action="store_true",
        help="Generate statistics instead of converting",
    )
    parser.add_argument(
        "--add-uuid", action="store_true", help="Add UUIDv7 values to rows missing them"
    )
    parser.add_argument(
        "--recursive", "-r", action="store_true", help="Process directory recursively"
    )

    parser.add_argument(
        "--source-lang",
        help=(
            "Default source language tag to set when missing (non-pretrain only). "
            "Use a BCP-47 tag like 'ja', 'en', 'pt-BR'."
        ),
    )
    parser.add_argument(
        "--target-lang",
        help=(
            "Default target language tag to set when missing (non-pretrain only). "
            "Use a BCP-47 tag like 'zh-Hans', 'en', 'fr', 'pt-BR'."
        ),
    )

    args = parser.parse_args()
    dataset_type = "aligned" if args.type == "parallel" else args.type

    # Load mapping
    mapping = DEFAULT_MAPPING.copy()
    if args.mapping and args.mapping.exists():
        with open(args.mapping) as f:
            custom_mapping = json.load(f)
            mapping.update(custom_mapping)

    # Collect input files
    if args.input.is_dir():
        pattern = "**/*.parquet" if args.recursive else "*.parquet"
        input_files = list(args.input.glob(pattern))
    else:
        input_files = [args.input]

    if not input_files:
        print(f"[ERROR] No Parquet files found: {args.input}", file=sys.stderr)
        sys.exit(2)

    # Process files
    all_rows = []
    for input_file in input_files:
        print(f"Reading: {input_file}")
        rows = read_parquet(input_file)

        # Apply transformations
        for i, row in enumerate(rows):
            row = apply_mapping(row, mapping, dataset_type=dataset_type)
            if args.add_uuid:
                row = ensure_required_fields(
                    row,
                    dataset_type=dataset_type,
                    source_lang=args.source_lang,
                    target_lang=args.target_lang,
                )
            rows[i] = row

        all_rows.extend(rows)

    print(f"Total rows: {len(all_rows)}")

    # Statistics mode
    if args.stats:
        stats = compute_statistics(all_rows)
        output_path = args.output or Path("stats.json")
        output_path.write_text(
            json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(f"Statistics written to: {output_path}")

        # Print summary
        print(f"\n{'=' * 50}")
        print(f"Total rows: {stats['total_rows']}")
        if "source_text" in stats and stats["source_text"]:
            print(f"Avg source length: {stats['source_text'].get('avg_length', 0):.1f}")
        if "target_text" in stats and stats["target_text"]:
            print(f"Avg target length: {stats['target_text'].get('avg_length', 0):.1f}")
        if "length_ratio" in stats:
            print(f"Length ratio mean: {stats['length_ratio']['mean']:.2f}")
        if "uuid_stats" in stats:
            print(f"UUID duplicates: {stats['uuid_stats']['duplicate_count']}")
        return

    # Conversion mode
    if not args.output:
        print("[ERROR] Output path required for conversion", file=sys.stderr)
        sys.exit(2)

    write_parquet(all_rows, args.output)


if __name__ == "__main__":
    main()
