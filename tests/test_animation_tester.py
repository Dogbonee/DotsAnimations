import subprocess
import sys
import tempfile
import unittest
from datetime import date
from fractions import Fraction
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "animation_tester.py"
HEADER = bytes.fromhex("a0 ff 1d 02 18 02 48 69 00")
FOOTER = bytes.fromhex("ff a0")
ROWS = bytes.fromhex("80 40 20 10 08 04 ff a0")
STILL = HEADER + b"\x00" + FOOTER
ANIMATED = HEADER + b"\x02\x35" + ROWS + ROWS[::-1] + FOOTER


class AnimationTesterTest(unittest.TestCase):
    def test_decodes_date_message_duration_and_frame_rows(self):
        from animation_tester import decode

        result = decode(ANIMATED)
        self.assertEqual(result.date, date(2024, 2, 29))
        self.assertEqual(result.message, "Hi")
        self.assertEqual(result.frame_time, Fraction(3, 5))
        self.assertEqual(result.frames, (ROWS, ROWS[::-1]))

    def test_decodes_message_only_without_frame_time(self):
        from animation_tester import decode

        result = decode(STILL)
        self.assertEqual(result.message, "Hi")
        self.assertIsNone(result.frame_time)
        self.assertEqual(result.frames, ())

    def test_rejects_malformed_structures_with_diagnostics(self):
        from animation_tester import DecodeError, decode

        cases = {
            "header magic": b"\x00" + STILL[1:],
            "date": STILL[:4] + b"\x19" + STILL[5:],
            "message length": STILL[:5] + b"\x3d" + STILL[6:],
            "ASCII": STILL[:6] + b"\x80" + STILL[7:],
            "embedded null": STILL[:6] + b"\x00" + STILL[7:],
            "terminator": STILL[:8] + b"\x01" + STILL[9:],
            "frame time": HEADER + b"\x01",
            "denominator": ANIMATED[:10] + b"\x30" + ANIMATED[11:],
            "frame data": ANIMATED[:-5],
            "footer magic": STILL[:-1] + b"\x00",
            "trailing": STILL + b"\x00",
        }
        for expected, data in cases.items():
            with self.subTest(expected=expected):
                with self.assertRaisesRegex(DecodeError, expected):
                    decode(data)

    def test_cli_reports_each_file_and_exits_nonzero_on_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            good = Path(directory) / "good.dots"
            bad = Path(directory) / "bad.dots"
            good.write_bytes(STILL)
            bad.write_bytes(ANIMATED[:-3])
            result = subprocess.run([sys.executable, str(SCRIPT), str(bad), str(good)],
                                    capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("PASS", result.stdout)
        self.assertIn("good.dots", result.stdout)
        self.assertIn("FAIL", result.stdout)
        self.assertIn("bad.dots", result.stdout)
        self.assertIn("1 passed, 1 failed", result.stdout)

    def test_cli_decodes_one_file_successfully(self):
        with tempfile.TemporaryDirectory() as directory:
            good = Path(directory) / "good.dots"
            good.write_bytes(ANIMATED)
            result = subprocess.run([sys.executable, str(SCRIPT), str(good)],
                                    capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("2 frames", result.stdout)
        self.assertIn("3/5 s/frame", result.stdout)
