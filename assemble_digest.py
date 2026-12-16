#!/usr/bin/env python3
"""Merge independently researched JSON sections without generating or publishing content."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from pydantic import ValidationError

from update_website import DATA_DIR, Digest, DigestError, atomic_write, parse_date, validate_digest


FRAGMENTS = {
    "inside.json": {"domain1", "domain2"},
    "outside.json": {"outside1", "outside2"},
    "markets.json": {"stocks", "earnings"},
    "news.json": {"india", "world"},
    "editorial.json": {"edition", "takeaways"},
}


def read_fragment(directory: Path, name: str) -> dict:
    try:
        payload = json.loads((directory / name).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise DigestError(f"Could not read {name}: {error}") from error
    if not isinstance(payload, dict) or set(payload) != FRAGMENTS[name]:
        expected = ", ".join(sorted(FRAGMENTS[name]))
        raise DigestError(f"{name} must contain exactly these keys: {expected}")
    return payload


def assemble_digest(directory: Path, report_date: date) -> Digest:
    fragments = {name: read_fragment(directory, name) for name in FRAGMENTS}
    payload = {
        **fragments["editorial.json"],
        "news": fragments["news.json"],
        "papers": {**fragments["inside.json"], **fragments["outside.json"]},
        **fragments["markets.json"],
    }
    try:
        digest = Digest.model_validate(payload)
    except ValidationError as error:
        details = "; ".join(
            f"{'.'.join(str(part) for part in item['loc'])}: {item['msg']}"
            for item in error.errors(include_url=False)[:8]
        )
        raise DigestError(f"Research sections failed validation: {details}") from error
    validate_digest(digest, report_date)
    return digest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", required=True, type=parse_date)
    parser.add_argument("--work-dir", required=True, type=Path)
    parser.add_argument("--output", type=Path, help="default: WORK_DIR/digest.json; must be outside data/")
    args = parser.parse_args(argv)
    directory = args.work_dir.resolve()
    output = (args.output or directory / "digest.json").resolve()
    archive = DATA_DIR.resolve()
    if output == archive or archive in output.parents:
        raise DigestError("Prepared JSON must be outside data/; only publish.sh updates the archive.")
    if output in {(directory / name).resolve() for name in FRAGMENTS}:
        raise DigestError("The output must not overwrite a research fragment.")
    digest = assemble_digest(directory, args.date)
    atomic_write(output, (digest.model_dump_json(indent=2) + "\n").encode("utf-8"))
    print(f"Assembled and validated {output}; the archive has not been changed.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except DigestError as error:
        print(f"Digest assembly failed: {error}", file=sys.stderr)
        sys.exit(1)
