import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

import settle_tips


class DailyLeaderboardTests(unittest.TestCase):
    def test_rebuild_uses_only_requested_day_and_preserves_history_files(self):
        with tempfile.TemporaryDirectory() as td:
            original_root = settle_tips.ROOT
            settle_tips.ROOT = Path(td)
            try:
                old = {
                    "date": "2026-12-28",
                    "bots": {"MatchMind": {"tips": 90, "wins": 80, "stake": 90, "returns": 150, "odds_sum": 180}},
                    "tips": [],
                    "hot_pick": {"tips": 1, "wins": 1, "stake": 1, "returns": 2.0},
                }
                yesterday = {
                    "date": "2026-12-29",
                    "bots": {"MatchMind": {"tips": 2, "wins": 1, "stake": 2, "returns": 2.5, "odds_sum": 4.5}},
                    "tips": [
                        {"bot": "MatchMind", "match": "A v B", "pick_label": "A win", "odds": 2.5, "won": True, "return": 2.5, "ft": "1-0"},
                        {"bot": "HotPick", "match": "A v B", "pick_label": "A win", "odds": 2.5, "won": True, "return": 2.5, "ft": "1-0"},
                    ],
                    "hot_pick": {"tips": 1, "wins": 1, "stake": 1, "returns": 2.5},
                }
                (Path(td) / "settled-2026-12-28.json").write_text(json.dumps(old))
                (Path(td) / "settled-2026-12-29.json").write_text(json.dumps(yesterday))
                out = settle_tips.rebuild_leaderboard(date(2026, 12, 29))
                self.assertEqual(out["window"], "yesterday_only")
                self.assertEqual(out["bots"]["MatchMind"]["tips"], 2)
                self.assertEqual(out["bots"]["MatchMind"]["wins"], 1)
                self.assertEqual(len(out["history"]["MatchMind"]), 1)
                self.assertEqual(len(out["history"]["HotPick"]), 1)
                self.assertTrue((Path(td) / "settled-2026-12-28.json").exists())
            finally:
                settle_tips.ROOT = original_root


if __name__ == "__main__":
    unittest.main()
