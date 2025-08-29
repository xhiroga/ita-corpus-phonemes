#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12"
# dependencies = ["pyopenjtalk>=0.4.1"]
# ///

"""
Generate phoneme sequences using pyopenjtalk for ITA corpus transcripts.

Inputs (UTF-8, one per line):
  - emotion_transcript_utf8.txt
  - recitation_transcript_utf8.txt

Each line format (comma-separated after the first colon):
  ID:sentence,reading
    - example: EMOTION100_001:えっ嘘でしょ。,エッウソデショ。

Outputs (overwrites):
  - emotion_transcript_phonemes_utf8.txt
  - recitation_transcript_phonemes_utf8.txt

Default behavior:
  - Use reading if present; otherwise use sentence for G2P.
  - Strip leading/trailing "sil".
  - Collapse consecutive "pau" tokens to a single "pau".

CLI usage examples:
  - uv run phonemize.py                 # process both files
  - uv run phonemize.py --keep-silence  # keep leading/trailing sil
  - uv run phonemize.py --no-collapse-pau
"""

from __future__ import annotations

import argparse
import pathlib
import sys
from typing import Iterable, Tuple

try:
    import pyopenjtalk
except Exception as e:  # pragma: no cover
    print("pyopenjtalk import failed. Please ensure it is installed.", file=sys.stderr)
    raise


ROOT = pathlib.Path(__file__).resolve().parent


def parse_line(line: str) -> Tuple[str, str, str]:
    """Parse a line of the form "ID:sentence,reading".

    Returns: (utterance_id, sentence, reading)
    - reading may be an empty string if not present.
    - preserves original punctuation/whitespace.
    """
    line = line.rstrip("\n")
    if not line:
        raise ValueError("empty line")
    # Split at the first ':' only
    try:
        uid, rest = line.split(":", 1)
    except ValueError:
        raise ValueError(f"line missing ':' separator: {line}")
    # Split at the first ',' only (reading may contain commas in theory, but corpus uses '、')
    if "," in rest:
        sentence, reading = rest.split(",", 1)
    else:
        sentence, reading = rest, ""
    return uid, sentence, reading


def postprocess_phonemes(
    phones: Iterable[str], keep_silence: bool, collapse_pau: bool
) -> str:
    tokens = list(phones)

    # Strip leading/trailing sil
    if not keep_silence:
        while tokens and tokens[0] == "sil":
            tokens.pop(0)
        while tokens and tokens[-1] == "sil":
            tokens.pop()

    if collapse_pau and tokens:
        collapsed = []
        prev = None
        for t in tokens:
            if t == "pau" and prev == "pau":
                continue
            collapsed.append(t)
            prev = t
        tokens = collapsed

    return " ".join(tokens)


def g2p(text: str) -> str:
    """Run G2P with pyopenjtalk returning space-separated phonemes.

    pyopenjtalk.g2p(text, kana=False) returns a space-separated string.
    """
    # Normalize newlines and strip; leave punctuation as-is for pau insertion
    s = text.replace("\n", " ").strip()
    return pyopenjtalk.g2p(s, kana=False)


def process_file(
    in_path: pathlib.Path,
    out_path: pathlib.Path,
    keep_silence: bool,
    collapse_pau: bool,
) -> int:
    """Process one transcript file and write phoneme output.

    Returns number of processed lines.
    """
    lines_out = []
    count = 0
    with in_path.open("r", encoding="utf-8") as f:
        for raw in f:
            raw = raw.rstrip("\n")
            if not raw:
                continue
            try:
                uid, sentence, reading = parse_line(raw)
            except ValueError as e:
                print(f"Skip malformed line in {in_path.name}: {e}", file=sys.stderr)
                continue

            source = reading if reading else sentence
            try:
                ph = g2p(source)
            except Exception as e:
                print(
                    f"G2P failed for {uid} in {in_path.name}: {e}. Fallback to sentence.",
                    file=sys.stderr,
                )
                try:
                    ph = g2p(sentence)
                except Exception as e2:  # pragma: no cover
                    print(
                        f"G2P failed again for {uid}: {e2}. Leaving empty.",
                        file=sys.stderr,
                    )
                    ph = ""

            phones = ph.split()
            ph_proc = postprocess_phonemes(phones, keep_silence=keep_silence, collapse_pau=collapse_pau)
            lines_out.append(f"{uid}:{sentence},{ph_proc}")
            count += 1

    with out_path.open("w", encoding="utf-8", newline="\n") as w:
        for line in lines_out:
            w.write(line + "\n")

    return count


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Phonemize ITA corpus transcripts using pyopenjtalk.")
    ap.add_argument(
        "--keep-silence",
        action="store_true",
        help="Keep leading/trailing 'sil' tokens.",
    )
    ap.add_argument(
        "--no-collapse-pau",
        action="store_true",
        help="Do not collapse consecutive 'pau' tokens.",
    )
    ap.add_argument(
        "--only",
        choices=["emotion", "recitation"],
        help="Process only the selected split.",
    )

    args = ap.parse_args(argv)
    keep_silence = args.keep_silence
    collapse_pau = not args.no_collapse_pau

    tasks = []
    if args.only in (None, "emotion"):
        tasks.append(
            (
                ROOT / "emotion_transcript_utf8.txt",
                ROOT / "emotion_transcript_phonemes_utf8.txt",
            )
        )
    if args.only in (None, "recitation"):
        tasks.append(
            (
                ROOT / "recitation_transcript_utf8.txt",
                ROOT / "recitation_transcript_phonemes_utf8.txt",
            )
        )

    total = 0
    for inp, out in tasks:
        if not inp.exists():
            print(f"Input not found: {inp}", file=sys.stderr)
            continue
        n = process_file(inp, out, keep_silence=keep_silence, collapse_pau=collapse_pau)
        print(f"Wrote {n} lines -> {out.relative_to(ROOT)}")
        total += n

    return 0 if total > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

