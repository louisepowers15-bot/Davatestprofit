# Betting performance tracking

The daily leaderboard remains yesterday-only. A separate rolling performance summary is now embedded in `leaderboard.json` and shown beneath the daily leaderboard.

Tracked from settled pick rows:
- all-time and rolling 30-day settled picks, wins, losses, win rate, £1 level-stake returns, P&L and ROI;
- average stored odds and odds coverage;
- all-time breakdowns by market type and competition;
- historical files are read from both the project root and `history/archive/`, preferring the root copy when the same date exists in both locations.

Important limitations:
- the current data pipeline does not reliably record bookmaker identity or closing odds;
- some stored odds may be fallback/estimated values;
- model confidence is not treated as a calibrated probability;
- individual builder legs are not the same as a settled complete Bet Builder ticket.

Do not infer a betting edge from a short run. Use this report as a transparent tracking baseline while collecting prospective results.
