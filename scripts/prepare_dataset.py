#!/usr/bin/env python3
"""OpenSakura dataset preparation (template).

Use this as the starting point for dataset-related work such as:

- cleaning / filtering
- schema transformation (e.g. ALIGNED -> SFT/COT)
- normalization (newlines, null bytes, etc.)

Conventions:

- Keep transformation code under `scripts/`.
- Keep all generated artifacts under `data/` (local workspace; gitignored).
- Upload the final dataset files (Parquet or other HF-supported formats) to a
  Hugging Face dataset repo.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

try:
    import pyarrow as pa  # type: ignore
    import pyarrow.parquet as pq  # type: ignore
except ImportError:
    pa = None
    pq = None


# Reuse helpers from scripts/convert.py when available (recommended).
try:
    from convert import ensure_required_fields  # type: ignore
except Exception:  # pragma: no cover
    ensure_required_fields = None  # type: ignore


TEXT_KEYS = {
    # translation-pair
    "source_text",
    "target_text",
    # sft
    "instruction",
    "input",
    "output",
    "reasoning_content",
    # preference / arena
    "prompt",
    "chosen",
    "rejected",
    "candidate_a",
    "candidate_b",
    # pretrain
    "text",
}


def _die(msg: str, *, code: int = 2) -> "NoReturn":
    print(f"[ERROR] {msg}", file=sys.stderr)
    raise SystemExit(code)


def _collect_parquet_files(input_path: Path, *, recursive: bool) -> list[Path]:
    if input_path.is_dir():
        pat = "**/*.parquet" if recursive else "*.parquet"
        return sorted(input_path.glob(pat))
    return [input_path]


def _read_parquet_rows(path: Path) -> list[dict[str, Any]]:
    if pq is None:
        _die("pyarrow required: python -m pip install -r requirements.txt")
    try:
        return pq.read_table(path).to_pylist()
    except Exception as e:
        _die(f"failed to read parquet: {path} ({e})")


def normalize_text(s: str, *, trim: bool) -> str:
    # Keep this conservative by default. Add project-specific rules in transform_row.
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = s.replace("\x00", "")
    return s.strip() if trim else s


def transform_row(row: dict[str, Any], *, trim: bool) -> dict[str, Any]:
    """Per-row transformation hook.

    Replace/extend this function for your dataset. Keep it deterministic.
    """

    out = dict(row)
    for k in TEXT_KEYS:
        v = out.get(k)
        if isinstance(v, str):
            out[k] = normalize_text(v, trim=trim)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Prepare/clean a dataset (template script)"
    )
    ap.add_argument(
        "--input",
        type=Path,
        default=Path("data/raw"),
        help="Input parquet file or directory (local workspace)",
    )
    ap.add_argument(
        "--output",
        type=Path,
        default=Path("data/final/merged.parquet"),
        help="Output parquet file path (local workspace)",
    )
    ap.add_argument(
        "--recursive",
        action="store_true",
        help="Scan input directory recursively for *.parquet",
    )
    ap.add_argument(
        "--trim",
        action="store_true",
        help="Trim leading/trailing whitespace in known text fields",
    )
    ap.add_argument(
        "--add-uuid",
        action="store_true",
        help=(
            "Fill missing required defaults (uuid/lang tags) using scripts/convert.py "
            "helpers, if available"
        ),
    )
    ap.add_argument(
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
        default="aligned",
        help="Dataset type hint (used only with --add-uuid)",
    )
    ap.add_argument(
        "--source-lang",
        default=None,
        help="Default source language tag (BCP-47) when missing (used only with --add-uuid)",
    )
    ap.add_argument(
        "--target-lang",
        default=None,
        help="Default target language tag (BCP-47) when missing (used only with --add-uuid)",
    )
    ap.add_argument(
        "--max-rows",
        type=int,
        default=0,
        help="Optional cap for debugging (0 = no cap)",
    )
    args = ap.parse_args()

    input_files = _collect_parquet_files(args.input, recursive=args.recursive)
    if not input_files:
        _die(f"no parquet files found under: {args.input}")

    if pa is None or pq is None:
        _die("pyarrow required: python -m pip install -r requirements.txt")

    ds_type = "aligned" if args.type == "parallel" else args.type

    out_rows: list[dict[str, Any]] = []
    seen = 0

    for p in input_files:
        for row in _read_parquet_rows(p):
            seen += 1
            if args.max_rows and seen > args.max_rows:
                break

            row2 = transform_row(row, trim=args.trim)

            if args.add_uuid and ensure_required_fields is not None:
                row2 = ensure_required_fields(
                    row2,
                    dataset_type=ds_type,
                    source_lang=args.source_lang,
                    target_lang=args.target_lang,
                )

            out_rows.append(row2)

        if args.max_rows and seen >= args.max_rows:
            break

    args.output.parent.mkdir(parents=True, exist_ok=True)
    table = pa.Table.from_pylist(out_rows)
    pq.write_table(table, args.output, compression="snappy")
    print(f"Wrote {len(out_rows)} rows to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
