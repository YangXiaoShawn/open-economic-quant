# Corrected-cost publication window

`factor_transfer_corrected.csv` and `pool_breadth_corrected.csv` are written by `python -m crypto_factors.rerun_corrected_costs` (`make rerun-corrected-costs` from `CryptoFactors/`). Do not edit them by hand.

The input is a local snapshot of the Hugging Face dataset `ShawnChamberlain/open-economic-quant-crypto-factors`, under the gitignored cache directory `.cache/hf-crypto-factors/legacy/crypto_micro`. The raw panel is not committed. The script exits before writing if that snapshot or a required column is missing.

The publication cut keeps feature rows through 2026-05-31 and rebuilds the forward return inside the cut, which drops the 2026-05-31 forward return. The last booked return day is 2026-05-30.

Columns without an `_old` suffix are the corrected book: 5 bp on the traded notional of both legs (`costs.cost_from_traded`). `sharpe_old_cost`, `nav_old`, `ann_return_old`, `volatility_old`, `max_drawdown_old`, `turnover_old`, `h1_sharpe_old`, `h2_sharpe_old`, and `rolling_pos_share_old` use the pre-2026-10-26 formula, which charged the same rate on the average of the two legs. `sharpe_published` is the figure printed in the 2026-06-19 table. It is not an input to the backtest.

`turnover` is the mean of the two legs' traded notional. It is not one-way turnover. `turnover_old` is the old ratio of name changes to the sum of the two leg sizes. Half-sample columns use `half_split`, the midpoint of the panel's unique days (2025-06-01 on this window). H1 is return days strictly before that date. Sharpe, NAV, drawdown, and volatility use `backtest.metrics`.

The rounded before/after table, including the retail figures that this panel does not recover, is in `CryptoFactors/STATUS.md`.
