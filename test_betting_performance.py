import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
import settle_tips

class BettingPerformanceTests(unittest.TestCase):
    def test_aggregates_settled_rows_and_ignores_future_dates(self):
        with tempfile.TemporaryDirectory() as td:
            old_root = settle_tips.ROOT
            settle_tips.ROOT = Path(td)
            try:
                (Path(td) / "history" / "archive").mkdir(parents=True)
                rows = {"date": "2026-12-29", "tips": [
                    {"bot": "MatchMind", "kind": "1x2", "league": "Premier League", "won": True, "odds": 2.0, "return": 2.0},
                    {"bot": "GoalsRun", "kind": "goals", "league": "Championship", "won": False, "odds": 1.8, "return": 0.0},
                ]}
                (Path(td) / "settled-2026-12-29.json").write_text(json.dumps(rows))
                future = {"date": "2026-12-31", "tips": [{"won": True, "odds": 3.0, "return": 3.0}]}
                (Path(td) / "settled-2026-12-31.json").write_text(json.dumps(future))
                report = settle_tips.build_performance_summary(date(2026, 12, 30))
                all_time = report["periods"]["all_time"]
                self.assertEqual(all_time["tips"], 2)
                self.assertEqual(all_time["wins"], 1)
                self.assertEqual(all_time["pnl_units"], 0.0)
                self.assertEqual(report["by_market"]["1x2"]["tips"], 1)
                self.assertEqual(report["by_competition"]["Championship"]["tips"], 1)
            finally:
                settle_tips.ROOT = old_root

if __name__ == "__main__":
    unittest.main()
