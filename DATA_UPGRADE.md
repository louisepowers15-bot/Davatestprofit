# Historical market model upgrade

## What changed

- `market_models.py` builds independent pre-match goal, BTTS, corners, cards and 1X2 probability estimates from the existing historical match store.
- It filters out matches on or after the fixture date to avoid look-ahead leakage.
- Team rates use venue-specific recent history and goal rates are shrunk toward competition scoring averages.
- Corner and card selections require at least four observed matches for each team's relevant home/away sample. Missing data is omitted, not replaced with a made-up default.
- `generate_tips.py` now emits `full_builder` and `safer_builder`. The full builder uses a 55% selection threshold; the safer builder uses 67%. These are display filters, not calibrated safety guarantees.
- `index.html` and `fb-index.html` retain their existing layout and render both builders plus coverage information.

## Free data already in this project

The uploaded `matches.json` contains 17,481 historical matches. Its records include goals, corners, yellow cards and red cards. The dataset labels most records as `football-data.co.uk`; this change reuses the local dataset and does not add a paid API dependency or require an API key.

Coverage is not uniform. In the supplied snapshot, the National League has much thinner corner coverage than the major leagues, and the European cup samples are very small. Run `python market_coverage.py` to inspect the exact coverage in the current checkout. Individual matches are gated by actual team sample sizes.

The existing dataset's source and licence terms should be checked before redistributing the data or turning the dashboard into a commercial service. This implementation does not fetch or republish third-party datasets.

## Validation

Run:

```bash
python -m unittest -v test_market_models.py
python -m py_compile *.py
python market_coverage.py
```

## Important modelling limitation

The current market probabilities are first-pass statistical estimates, not proven or calibrated betting probabilities. The corners/cards distributions currently use a Poisson approximation; real match counts can be over-dispersed. Before treating the safer builder as a staking signal, run chronological out-of-sample backtests and measure Brier score, log loss, calibration and ROI at timestamped odds. Do not multiply the displayed leg probabilities to estimate a combined builder probability: markets within one match are correlated.


## Historical backtesting

Run `python backtest_models.py` to perform a deterministic chronological sample
backtest. For every test fixture, only matches dated strictly earlier than that
fixture are passed to the model. The default sample is 200 matches spread across
the stored history; increase it with `--max-matches N` (runtime grows with sample
size). Outputs are `backtest_report.json`, `BACKTEST_SUMMARY.txt`, and
`backtest_predictions.csv`.

The report includes market-level Brier score and log loss, binary hit rates,
1X2 top-pick accuracy, and individual full/safer builder-leg performance. It
cannot calculate ROI or combined-builder probability without reliable historical
bookmaker odds and joint outcome modelling. Do not interpret the safer builder's
67% threshold as a validated probability guarantee: the current test is a pilot
sample and must be expanded and repeated prospectively before staking decisions.

### Pilot backtest results (2026-12-28)

A deterministic chronological sample of 200 fixtures was evaluated; 191 had at
least 30 prior same-league matches. The stored history contains 17,996 matches.
The pilot measured 1X2 top-pick accuracy of 47.1%. Across individually selected
builder legs, the Full Builder recorded 70.5% hits (702 legs) and the Safer
Builder 74.5% (538 legs). These are leg-level hit rates, not combined slip win
rates. Selected market Brier scores and log-loss are in `backtest_report.json`.

The sample is deliberately treated as diagnostic, not proof of predictive edge.
The safer builder is not yet validated as a staking strategy; do not increase
stakes based on these results. A larger, league-stratified, season-held-out test
and prospective tracking are still required.
