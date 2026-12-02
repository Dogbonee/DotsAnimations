"""Decode and validate .dots files according to file_layout.md."""

import argparse
from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from pathlib import Path


class DecodeError(ValueError):
    """The input does not match the documented .dots layout."""


@dataclass(frozen=True)
class Animation:
    date: date
    message: str
    frame_time: Fraction | None
    frames: tuple[bytes, ...]


def decode(data: bytes) -> Animation:
    """Return the decoded fields, with one byte per row of each 8×8 frame."""
    offset = 0

    def take(size: int, field: str) -> bytes:
        nonlocal offset
        end = offset + size
        if end > len(data):
            raise DecodeError(
                f"truncated {field} at byte {offset}: "
                f"expected {size} bytes, found {len(data) - offset}"
            )
        chunk = data[offset:end]
        offset = end
        return chunk

    if take(2, "header magic") != b"\xa0\xff":
        raise DecodeError("invalid header magic at byte 0: expected a0 ff")

    day, month, year = take(3, "date")
    try:
        animation_date = date(2000 + year, month, day)
    except ValueError as exc:
        raise DecodeError(f"invalid date at byte 2: {2000 + year}-{month:02}-{day:02}") from exc

    message_length = take(1, "message length")[0]
    if message_length > 60:
        raise DecodeError(f"message length at byte 5 is {message_length}; maximum is 60")
    raw_message = take(message_length, "message")
    if b"\x00" in raw_message:
        raise DecodeError(f"embedded null in message at byte {6 + raw_message.index(0)}")
    try:
        message = raw_message.decode("ascii")
    except UnicodeDecodeError as exc:
        raise DecodeError(f"non-ASCII message byte at byte {6 + exc.start}") from exc
    if take(1, "message terminator") != b"\x00":
        raise DecodeError(f"invalid message terminator at byte {offset - 1}: expected 00")

    frame_count = take(1, "frame count")[0]
    frame_time = None
    frames = ()
    if frame_count:
        encoded_time = take(1, "frame time")[0]
        numerator, denominator = encoded_time >> 4, encoded_time & 0x0F
        if not denominator:
            raise DecodeError(f"zero frame-time denominator at byte {offset - 1}")
        frame_time = Fraction(numerator, denominator)
        rows = take(frame_count * 8, "frame data")
        frames = tuple(rows[i:i + 8] for i in range(0, len(rows), 8))

    if take(2, "footer magic") != b"\xff\xa0":
        raise DecodeError(f"invalid footer magic at byte {offset - 2}: expected ff a0")
    if offset != len(data):
        raise DecodeError(f"{len(data) - offset} trailing bytes after footer at byte {offset}")
    return Animation(animation_date, message, frame_time, frames)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="*",
                        help=".dots files to validate (default: all in the repo's animations directory)")
    args = parser.parse_args()
    files = args.files or sorted(Path(__file__).resolve().with_name("animations").glob("*.dots"))
    if not files:
        parser.error("no .dots files found in the animations directory")

    passed = failed = 0
    for path in files:
        try:
            animation = decode(path.read_bytes())
        except (OSError, DecodeError) as exc:
            print(f"FAIL {path}: {exc}")
            failed += 1
        else:
            detail = ("message only" if animation.frame_time is None else
                      f"{len(animation.frames)} frames, {animation.frame_time} s/frame")
            print(f"PASS {path}: {animation.date}, {len(animation.message)} message bytes, {detail}")
            passed += 1
    print(f"{passed} passed, {failed} failed ({len(files)} tested)")
    return int(failed > 0)


if __name__ == "__main__":
    raise SystemExit(main())
