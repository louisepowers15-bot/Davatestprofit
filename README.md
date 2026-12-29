# Football Prediction Dashboard

A static football dashboard with automated fixture/result collection, historical match storage, independent goals/corners/cards market models, and Full and Safer bet builders.

## What's included

- Existing football dashboard (`index.html` and `fb-index.html`).
- Fixture, result, tip and settlement collection scripts.
- Historical match store and data coverage reporting.
- Independent market calculations in `market_models.py`.
- Full and Safer bet-builder outputs in the existing tip generation flow.
- Chronological backtesting (`backtest_models.py`) and example report files.
- GitHub Actions workflow for scheduled refreshes and manual runs.

## Create a new GitHub repository

1. Create an empty repository on GitHub (do not initialise it with another README, licence or `.gitignore`).
2. Download and extract this ZIP.
3. Upload **the contents of the extracted folder** to the repository root, so `.github/`, `index.html`, `README.md` and the Python files are at the top level. Do not upload an extra enclosing folder.
4. Commit the files to the `main` branch.
5. Open **Actions** in the repository and enable GitHub Actions if prompted.
6. Open **Settings → Pages**. If you want the dashboard hosted by GitHub Pages, choose **Deploy from a branch**, select `main` and `/(root)`, then save. The dashboard will be published at the URL GitHub displays.

The included workflow uses `permissions: contents: write` to commit refreshed JSON data. Keep that permission enabled for the workflow, and ensure repository Actions are allowed to write to repository contents under **Settings → Actions → General → Workflow permissions**.

## Run locally

Python 3.11 or newer is recommended.

```bash
python -m pip install -r requirements.txt
python -m unittest -v test_market_models.py
python -m py_compile *.py
```

Open `index.html` in a browser for the dashboard. For local fixture and tip generation, see the commands below.

```bash
python scrape_fixtures.py --date today --days 7 --no-enrich
python scrape_fixtures.py --date today --days 7 --max-enrich 40
python generate_tips.py --date today
```

## Backtesting

```bash
python backtest_models.py
```

The backtest report and CSV are historical evaluation artifacts, not a guarantee of future performance. Use chronological/out-of-sample evaluation when comparing model changes. Do not interpret selection hit rate alone as profitability: that requires valid odds, bookmaker margin, settlement rules, and correlated-builder pricing.

## Free data and API credentials

The project can run its existing collection flow without adding a paid provider. Optional data integrations may require credentials. Never commit API keys or `.env` files. Add any required credentials through **Settings → Secrets and variables → Actions** and read them from environment variables in the workflow. `FOOTBALL_DATA_TOKEN` is an optional environment variable used by the historical-data integration when configured.

Free provider plans have request limits and uneven competition/statistic coverage. Missing corners/cards/referee data should remain missing rather than being filled with invented values. Check `market_coverage.py` before relying on a market for a competition.

## Important limitations

- Coverage varies by competition, season and source. “All competitions” means the competitions already present in the project's data, not guaranteed complete statistics for every competition worldwide.
- The Full and Safer builders are model filters, not guarantees. The Safer builder uses stricter selection criteria; it does not make bets safe.
- Historical backtest results are sensitive to sample size, data quality, selection rules and market availability. Re-run tests after changing the models and validate on held-out dates.
- No bookmaker odds feed is configured as a guaranteed live source in this repository. Do not infer value or expected return without current, comparable odds.

## Main files

| File | Purpose |
|---|---|
| `index.html` / `fb-index.html` | Dashboard interfaces |
| `generate_tips.py` | Generates match tips and builder selections |
| `market_models.py` | Market probability calculations |
| `market_coverage.py` | Reports available historical market data |
| `backtest_models.py` | Historical model evaluation |
| `history_store.py` | Historical match database operations |
| `scrape_fixtures.py` | Fixture collection |
| `scrape_results.py` | Result collection |
| `settle_tips.py` | Settles predictions and updates leaderboard |
| `.github/workflows/main.yml` | Scheduled and manual automation |

## Licence and data

This repository contains project code and historical data files. Check the terms of each underlying data provider before redistributing, republishing or using its data commercially. No third-party data licence is granted by this repository.
