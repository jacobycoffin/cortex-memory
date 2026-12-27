#!/usr/bin/env python3
"""Differential check for the pure Blood BGE tokenizer.

The native `tokenizer.blood` code never invokes Python. This optional test
harness recomputes the committed synthetic fixture with Hugging Face
`tokenizers`, verifies the fixture is current, and runs the Blood tests that
compare native output against the fixture.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODEL = os.environ.get(
    "CORTEX_BLOOD_TOKENIZER",
    "models/bge-small-en-v1.5/tokenizer.json",
)


def main() -> int:
    from tokenizers import Tokenizer

    tok = Tokenizer.from_file(MODEL)
    tok.enable_truncation(max_length=256)
    rows = json.loads((ROOT / "tokenizer_fixture.json").read_text(encoding="utf-8"))
    mismatches = 0
    for row in rows:
        enc = tok.encode(row["text"])
        if enc.ids != row["ids"] or enc.tokens != row["tokens"]:
            mismatches += 1
            print(
                f"fixture mismatch for {row['text']!r}: "
                f"python={enc.ids} fixture={row['ids']}"
            )
    if mismatches:
        print(f"{mismatches} fixture row(s) disagree with Python tokenizers")
        return 1
    print(f"Python tokenizers agree with {len(rows)} fixture rows")

    blood = os.environ.get("BLOOD", "blood")
    rc = subprocess.run(
        [blood, "test", "tokenizer_tests.blood"],
        cwd=ROOT,
        check=False,
    ).returncode
    if rc != 0:
        return rc
    print("native Blood tokenizer agrees with fixture")
    return 0


if __name__ == "__main__":
    sys.exit(main())
