# Corrected-cost publication window

`factor_transfer_corrected.csv` and `pool_breadth_corrected.csv` are written by `python -m crypto_factors.rerun_corrected_costs` (`make rerun-corrected-costs` from `CryptoFactors/`). Do not edit them by hand.

The input is a local snapshot of the Hugging Face dataset `ShawnChamberlain/open-economic-quant-crypto-factors`, under the gitignored cache directory `.cache/hf-crypto-factors/legacy/crypto_micro`. The raw panel is not committed. The script exits before writing if that snapshot or a required column is missing.

The publication cut keeps feature rows through 2026-05-31 and rebuilds the forward return inside the cut, which drops the 2026-05-31 forward return. The last booked return day is 2026-05-30.

Columns without an `_old` suffix are the corrected book: 5 bp on the traded notional of both legs (`costs.cost_from_traded`). `sharpe_old_cost`, `nav_old`, `ann_return_old`, `volatility_old`, `max_drawdown_old`, `turnover_old`, `h1_sharpe_old`, `h2_sharpe_old`, and `rolling_pos_share_old` use the pre-2026-10-26 formula, which charged the same rate on the average of the two legs. `sharpe_published` is the figure printed in the 2026-06-19 table. It is not an input to the backtest.

`turnover` is the mean of the two legs' traded notional. It is not one-way turnover. `turnover_old` is the old ratio of name changes to the sum of the two leg sizes. Half-sample columns use `half_split`, the midpoint of the panel's unique days (2025-06-01 on this window). H1 is return days strictly before that date. Sharpe, NAV, drawdown, and volatility use `backtest.metrics`.

The rounded before/after table, including the retail figures that this panel does not recover, is in `CryptoFactors/STATUS.md`.

## Extensions

`python -m crypto_factors.extend_panel` (`make extend-panel`) records public Binance Vision and OKX URLs, checksums, and the panel end date in `panel_manifest.json`. On this run `data_end_date` is 2026-11-30. The raw downloads and the panel parquet files are gitignored and are not in this directory.

`python -m crypto_factors.rerun_corrected_extensions` (`make rerun-corrected-extensions`, or one target per table) writes the files below. Recipes are the published constants. The grid does not pick a new default.

| File | What it is |
|---|---|
| `overlay_corrected.csv` | Frozen overlay on corrected sleeves. `sharpe` is `backtest.metrics`. `sharpe_arithmetic` is the published overlay metric (mean over sample standard deviation). Compare the old 1.87 / 2.05 figures to `sharpe_arithmetic` only. |
| `okx_replication_corrected.csv` | OKX books restarted after a multi-day hole. The funding hole is not filled. |
| `postpub_monthly_corrected.csv` | Frozen product A and B, and the single-factor books, by month from 2026-06. |
| `postpub_windows_corrected.csv` | Same books on `from_2026_06_01` and `from_publication_date`. |
| `postpub_segment.csv` | The one row the performance snapshot may use: `product_b_hedged` and `window_id=from_publication_date`. |
| `weekly_basket_corrected.csv` | Product A and B, long-only and hedged, at 15 bp. |
| `funding_accrual_corrected.csv` | Price, carry, and cost-inclusive funding books. Carry share is `carry_share_of_price_plus_carry`. |
| `param_sweep_corrected.csv` | Smoothing windows and quantiles on the publication cut. `published_default` marks N=5 or q=5. |
| `equity_postpub_corrected.png` | Corrected product B hedge from 2026-06-01. `reports/figures/` is unchanged. |

The 2026-10 live-readiness stress test is not in this directory. Its script is not in the repository.
