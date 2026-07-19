#!/usr/bin/env python3
"""statusline.py の受け入れ基準向けテスト (sc-47)。"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import statusline  # noqa: E402

SCRIPT = Path(__file__).resolve().parent / "statusline.py"
NOW = 1_700_000_000  # fixed unix epoch for deterministic remaining-time checks


def base_payload(**overrides):
    data = {
        "model": {"display_name": "Fable 5"},
        "cwd": "/tmp",
        "workspace": {"current_dir": "/tmp"},
        "cost": {"total_cost_usd": 0.48, "total_duration_ms": 32000},
    }
    data.update(overrides)
    return data


class FormatRemainingTests(unittest.TestCase):
    @patch("statusline.datetime")
    def test_future_resets_at(self, mock_dt):
        mock_dt.now.return_value.timestamp.return_value = NOW
        # 2h 5min = 7500 seconds
        self.assertEqual(statusline.format_remaining(NOW + 7500), "2h 5min")

    @patch("statusline.datetime")
    def test_past_resets_at(self, mock_dt):
        mock_dt.now.return_value.timestamp.return_value = NOW
        self.assertIsNone(statusline.format_remaining(NOW - 1))

    def test_invalid_resets_at(self):
        self.assertIsNone(statusline.format_remaining(None))
        self.assertIsNone(statusline.format_remaining("not-a-number"))


class BuildStatuslineTests(unittest.TestCase):
    def setUp(self):
        self.branch_patch = patch("statusline.get_git_branch", return_value="")
        self.event_patch = patch("statusline.get_next_event", return_value=None)
        self.branch_patch.start()
        self.event_patch.start()

    def tearDown(self):
        self.branch_patch.stop()
        self.event_patch.stop()

    @patch("statusline.datetime")
    def test_resets_at_future(self, mock_dt):
        mock_dt.now.return_value.timestamp.return_value = NOW
        # keep format_event path unused; datetime.now used by format_remaining
        mock_dt.now.return_value.astimezone.return_value.date.return_value = None
        data = base_payload(
            rate_limits={
                "five_hour": {"used_percentage": 25, "resets_at": NOW + 7500},
                "seven_day": {"used_percentage": 29},
            }
        )
        out = statusline.build_statusline(data)
        self.assertEqual(
            out,
            "🤖: Fable 5 | 5h: 25% (2h 5min) | 7d: 29% | 💰 $0.48 | ⏱️ 0m 32s",
        )

    def test_resets_at_missing(self):
        data = base_payload(
            rate_limits={
                "five_hour": {"used_percentage": 25},
                "seven_day": {"used_percentage": 29},
            }
        )
        out = statusline.build_statusline(data)
        self.assertIn("🤖: Fable 5", out)
        self.assertIn("5h: 25%", out)
        self.assertNotIn("5h: 25% (", out)
        self.assertIn("7d: 29%", out)

    @patch("statusline.datetime")
    def test_resets_at_past(self, mock_dt):
        mock_dt.now.return_value.timestamp.return_value = NOW
        data = base_payload(
            rate_limits={
                "five_hour": {"used_percentage": 25, "resets_at": NOW - 10},
                "seven_day": {"used_percentage": 29},
            }
        )
        out = statusline.build_statusline(data)
        self.assertIn("5h: 25%", out)
        self.assertNotIn("5h: 25% (", out)

    def test_rate_limits_absent(self):
        data = base_payload()
        out = statusline.build_statusline(data)
        self.assertEqual(out, "🤖: Fable 5 | 💰 $0.48 | ⏱️ 0m 32s")
        self.assertNotIn("5h:", out)
        self.assertNotIn("7d:", out)

    def test_model_has_no_brackets(self):
        out = statusline.build_statusline(base_payload())
        self.assertTrue(out.startswith("🤖: Fable 5"))
        self.assertNotIn("[Fable 5]", out)


class ScriptExitTests(unittest.TestCase):
    """stdin 経由でスクリプトが 4 ケースとも exit 0 であること。"""

    def _run(self, payload):
        # カレンダー・git 副作用を避けるため cwd を空ディレクトリにし、
        # キャッシュが効くよう空イベントを先に置く必要はない(失敗時は従来予定なし)。
        # gws 失敗時も例外にせず statusline は続行する。
        proc = subprocess.run(
            [sys.executable, str(SCRIPT)],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            cwd=tempfile.gettempdir(),
            timeout=10,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(proc.stdout.startswith("🤖: Fable 5"), proc.stdout)
        return proc.stdout.strip()

    def test_script_cases(self):
        future = NOW + 7200
        cases = [
            base_payload(
                rate_limits={
                    "five_hour": {"used_percentage": 25, "resets_at": future},
                    "seven_day": {"used_percentage": 29},
                }
            ),
            base_payload(rate_limits={"five_hour": {"used_percentage": 25}}),
            base_payload(
                rate_limits={"five_hour": {"used_percentage": 25, "resets_at": NOW - 1}}
            ),
            base_payload(),
        ]
        for payload in cases:
            with self.subTest(payload=payload.get("rate_limits")):
                out = self._run(payload)
                if not payload.get("rate_limits"):
                    self.assertNotIn("5h:", out)


if __name__ == "__main__":
    unittest.main()
