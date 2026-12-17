# Status

Last updated: 2026-12-16

## Current evidence

- **Evidence grade**: Backtest and post-publication out-of-sample backtest association (`PUBLIC_RESEARCH_SNAPSHOT`).
- **Pre-publication panel**: 105 coins, feature rows through 2026-05-31. The corrected-cost rerun rebuilds the forward return inside that cut, so the last booked return is 2026-05-30. Funding, low-price range, large taker buys, and ideal reversal have 728 return days from 2024-06-02. Momentum has 719 return days from 2024-06-11. Retail and top-trader have 514 return days from 2025-01-02.
- **Cost erratum (2026-10-26)**: The published long-short tables charged `cost_bps` on the average of the two legs' turnover, about 2.5 bp per side, instead of the stated 5 bp on the traded notional of both legs. The v2.0 composite overlays also charged nothing when they changed sleeve weights. `src/crypto_factors/costs.py` charges both.
- **Cost correction rerun (2026-12-16)**: The publication-window long-short books were rebuilt with `make rerun-corrected-costs` (`python -m crypto_factors.rerun_corrected_costs`). The generated files are `reports/corrected_cost/factor_transfer_corrected.csv` and `reports/corrected_cost/pool_breadth_corrected.csv`. `reports/factor_transfer_summary.csv` and `data/results/equity_perp.csv` stay as the locked published record.
- **Panel through 2026-11-30**: `make extend-panel` appends Binance Vision monthly klines and funding, daily metrics, and OKX public daily candles and funding-rate history. No API key. The committed record is `reports/corrected_cost/panel_manifest.json` (`data_end_date` 2026-11-30). Raw downloads and the panel stay in the gitignored cache. EOS, MKR, OM, and TON stop earlier because their public archives stop. No new symbols were added. The OKX funding-rate endpoint's earliest returned day on this run is 2026-09-15; days it did not return were left empty and were not forward-filled.
- **Corrected-cost extensions (2026-12-16)**: `make rerun-corrected-extensions` rebuilds the overlay, the OKX replication, the post-publication months, the weekly baskets, the funding-accrual split, the smoothing-window and quantile grid, and a new equity figure. Each piece also has its own `make` target. Recipes stay the published constants. Nothing is re-selected on the later sample. New tables are under `reports/corrected_cost/`. Locked files are unchanged: `reports/factor_transfer_summary.csv`, `data/results/equity_perp.csv`, `reports/real_785d_perp_validation.csv`, `reports/postpub_composite_summary.csv`, `reports/UPDATE_2026-*.md`, `reports/figures/`, and `reports/live_readiness_2026_10/`.
- **Not rebuilt**: the 2026-10 live-readiness delay and cost stress (`reports/live_readiness_2026_10/v2_composite_delay_cost_stress.csv`, 835 days through 2026-10-20, Sharpe 1.48 at 5 bp, 1.18 at 15 bp, 0.72 at 30 bp). The script is not in this repository and its "bp per trade" convention is not documented, so those numbers stay an unreproduced audit. Taker-buy ratio and open-interest change were not in the corrected long-short rerun and stay marked not rerun in `README_zh.md`.
- **Post-publication product B hedge, frozen recipe, 15 bp**: `reports/corrected_cost/postpub_monthly_corrected.csv` gives June +0.0457, July -0.0693, August -0.0397. Those match the locked `reports/postpub_composite_summary.csv` (+4.57% / -6.93% / -3.97%) to about half a basis point and compound to -6.55%, the same published cumulative. The locked 92-day max drawdown of -11.9% is not replaced by the longer-window drawdown. Complete later months, with no locked full-month column: September +0.0147, October +0.0048, November +0.0010. The locked October note was month-to-date +2.70% through 2026-10-20; the full month gave that back. The performance segment is `reports/corrected_cost/postpub_segment.csv`, the single `product_b_hedged` row with `window_id=from_publication_date` (2026-06-19 through 2026-11-29, 164 days, 15 bp): annualized return -0.1670, volatility 0.1560, Sharpe -1.0703, max drawdown -0.1245, NAV 0.9212 (cumulative -7.88%). The research window from 2026-06-01 is less negative (NAV 0.9538, Sharpe -0.5862) and is not the headline.

## How to read the comparison

Sharpe is the geometric annualized return divided by the population standard deviation times sqrt(365), with no risk-free rate (`backtest.metrics`). "Printed" is the figure in the 2026-06-19 write-up. "Old cost" scores the same rebuilt book with the pre-2026-10-26 formula. "Corrected" charges 5 bp on the traded notional of both legs. Halves use the panel calendar midpoint 2025-06-01, the cut in `oos_validate.part1_timesplit`: return days before that date versus days on or after it. The rolling share is the fraction of 120-day windows with a positive Sharpe. Numbers below are the generated CSV rounded to 4 decimals. The CSV is the exact record.

The old-cost column matches the printed two-decimal Sharpe for funding (+1.42), low-price range (+1.63), large taker buys (+0.73), ideal reversal (+0.25), and momentum (-0.38). It also matches the printed half-sample table for those five factors, the printed pool-breadth table, the printed rolling shares at the published integer precision, and the 2026-05-30 NAVs in `data/results/equity_perp.csv`.

## Full-sample long-short books

| Factor | Pool | Printed Sharpe | Old cost | Corrected | Old NAV | Corrected NAV | Old max DD | Corrected max DD |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Funding rate | big | +1.42 | +1.4174 | +1.1580 | 2.4778 | 2.1584 | -0.2868 | -0.2912 |
| Retail long/short ratio | big | +1.39 | +1.2821 | +1.1816 | 1.6531 | 1.5987 | -0.2516 | -0.2548 |
| Low-price range | wide | +1.63 | +1.6255 | +1.5151 | 2.8060 | 2.6546 | -0.3715 | -0.3761 |
| Large taker buys | big | +0.73 | +0.7303 | +0.3624 | 1.5571 | 1.2610 | -0.3323 | -0.3634 |
| Ideal reversal | wide | +0.25 | +0.2467 | -0.1528 | 1.1398 | 0.9180 | -0.2440 | -0.2500 |
| Cross-sectional momentum | wide | -0.38 | -0.3824 | -0.5757 | 0.7320 | 0.6122 | -0.4219 | -0.5130 |
| Top-trader long/short ratio | big | -1.36 | -1.3658 | -1.3971 | 0.4248 | 0.4136 | -0.6067 | -0.6167 |

Annualized return and volatility, old cost then corrected:

| Factor | Old ann. | Corrected ann. | Old vol. | Corrected vol. |
|---|---:|---:|---:|---:|
| Funding rate | +0.5761 | +0.4707 | 0.4064 | 0.4065 |
| Retail long/short ratio | +0.4290 | +0.3954 | 0.3346 | 0.3346 |
| Low-price range | +0.6775 | +0.6315 | 0.4168 | 0.4168 |
| Large taker buys | +0.2486 | +0.1233 | 0.3404 | 0.3403 |
| Ideal reversal | +0.0678 | -0.0420 | 0.2749 | 0.2748 |
| Cross-sectional momentum | -0.1465 | -0.2205 | 0.3831 | 0.3830 |
| Top-trader long/short ratio | -0.4556 | -0.4658 | 0.3336 | 0.3334 |

Half-sample Sharpe and 120-day positive share, old cost then corrected:

| Factor | Old H1 | Corrected H1 | Old H2 | Corrected H2 | Old rolling | Corrected rolling |
|---|---:|---:|---:|---:|---:|---:|
| Funding rate | +0.7464 | +0.5340 | +2.2354 | +1.9179 | 0.9146 | 0.8407 |
| Retail long/short ratio | +1.9306 | +1.8325 | +1.0389 | +0.9381 | 0.6633 | 0.6633 |
| Low-price range | +0.1886 | +0.1254 | +4.7474 | +4.5399 | 0.6929 | 0.6864 |
| Large taker buys | +0.2799 | -0.0134 | +1.3755 | +0.9006 | 0.7947 | 0.7258 |
| Ideal reversal | +0.1531 | -0.1997 | +0.3707 | -0.0942 | 0.7915 | 0.6486 |
| Cross-sectional momentum | -0.5384 | -0.6882 | -0.1493 | -0.4111 | 0.4650 | 0.3750 |
| Top-trader long/short ratio | -1.4966 | -1.5234 | -1.2938 | -1.3273 | 0.1975 | 0.1924 |

## Pool breadth

Old-cost Sharpes match the printed two-decimal breadth table (ideal reversal 0.98 / 1.35 / 0.25, momentum 0.10 / 0.50 / -0.38, range 0.10 / 0.39 / 1.63, large taker 0.73 / 0.10 / 1.62, funding 1.42 / 2.83 / 2.52). Corrected:

| Factor | Big old → corrected | Mid old → corrected | Wide old → corrected |
|---|---|---|---|
| Ideal reversal | +0.9756 → +0.6086 | +1.3492 → +0.8930 | +0.2467 → -0.1528 |
| Cross-sectional momentum | +0.0970 → -0.0858 | +0.4995 → +0.2375 | -0.3824 → -0.5757 |
| Low-price range | +0.1011 → +0.0391 | +0.3940 → +0.3106 | +1.6255 → +1.5151 |
| Large taker buys | +0.7303 → +0.3624 | +0.0991 → -0.2765 | +1.6210 → +1.1188 |
| Funding rate | +1.4174 → +1.1580 | +2.8319 → +2.4483 | +2.5246 → +2.1567 |

## What changed, and what was not recovered

- Low-price range remains the highest full-sample Sharpe (+1.6255 → +1.5151). Both halves stay positive, and the second half still dominates.
- Funding stays positive (+1.4174 → +1.1580), including both halves and all three pools. The rolling positive share falls from 0.9146 to 0.8407. It is not the highest corrected Sharpe.
- Retail long/short: the printed +1.39, NAV 1.70, and second-half +1.18 were not recovered from this panel. The old-cost rerun is +1.2821, NAV 1.6531, halves +1.9306 / +1.0389. The first half matches the printed +1.93. The 2026-05-30 NAV matches `data/results/equity_perp.csv`. `reports/UPDATE_2026-07.md` already recorded a replication of +1.28 against the printed +1.39, with the gap left unexplained. The corrected Sharpe on that reproduced series is +1.1816, and both corrected halves stay positive. +1.1816 is not "+1.39 after the fix."
- Large taker buys fall from +0.7303 to +0.3624. The first half goes from +0.2799 to -0.0134, so "both halves positive" does not survive. The mid pool goes from +0.0991 to -0.2765. The wide pool stays positive. The book remains unstable across pools, and the big-pool number the study trusted is much weaker.
- Ideal reversal goes from +0.2467 to -0.1528. Both halves go from positive to negative. The wide-pool book does not survive the stated 5 bp. The big and mid pools stay positive.
- Momentum stays negative (-0.3824 → -0.5757), and both halves stay negative. The big pool flips from +0.0970 to -0.0858. The mid pool stays positive.
- Top-trader stays negative. Printed -1.36 versus old-cost -1.3658, which rounds to -1.37 at two decimals. Corrected -1.3971. Printed NAV 0.43 versus old-cost NAV 0.4248. The equity file's 2026-05-31 print of 0.43 is one day past this window. Corrected NAV 0.4136.

## Corrected-cost extensions

Source files are under `reports/corrected_cost/`. `sharpe` in the factor books is `backtest.metrics` (geometric annualized return over the population standard deviation, times sqrt(365)). The published overlay Sharpes use the other metric, mean over the sample standard deviation (`ddof=1`), times sqrt(365). That column is `sharpe_arithmetic` in `overlay_corrected.csv`. Compare 1.87 / 2.05 to `sharpe_arithmetic` only.

### Overlay, frozen recipe, corrected sleeves

Sleeves are low-price range, funding, and retail long/short. Weights are 20-day inverse volatility. The funding-squeeze gate scales that sleeve by 0.25 when its 5-day sum is below -0.015, then renormalizes. Vol targeting is 15% with lookback 20 and max leverage 1.5. Overlay rebalance is charged at 5 bp. The gate and the three sleeves were chosen in sample. Zeros fill only the days before a sleeve's first real return. No later gap was filled (`dropped_gap_days` is 0 on every row).

On the published 785 dates (2024-06-03 through 2026-07-27), arithmetic Sharpe and cumulative return move from the locked 5 bp overlay-on-under-charged-sleeves table to the corrected sleeves:

| Strategy | Locked cum. | Corrected cum. | Locked arith. Sharpe | Corrected arith. Sharpe | Corrected geometric Sharpe | Corrected max DD |
|---|---:|---:|---:|---:|---:|---:|
| `static_equal_weight` | +150.75% | +132.56% | 1.87 | 1.7265 | 1.9654 | -0.1699 |
| `volatility_targeted_15pct` | +86.41% | +76.56% | 1.79 | 1.6358 | 1.7756 | -0.1342 |
| `inv_vol_funding_squeeze_gated` | +147.52% | +131.91% | 2.05 | 1.9047 | 2.1986 | -0.1497 |
| `inv_vol_funding_gated_voltarget_15pct` | +86.57% | +76.75% | 1.96 | 1.7854 | 1.9562 | -0.0982 |

The corrected-sleeve rows are not an upper bound. The locked `equity_perp.csv` and `reports/real_785d_perp_validation.csv` rows still are, because those NAVs were not recomputed. The geometric column is higher than the arithmetic column; it is not an improvement on the published 2.05 / 1.96.

The same frozen recipe after 2026-06-01 (182 days through 2026-11-29) does not make money. Geometric / arithmetic Sharpe: static +0.4055 / +0.4982 (NAV 1.0438); vol-target -0.0171 / +0.0613 (NAV 0.9987); gated +0.0051 / +0.1112 (NAV 1.0005); gated and vol-targeted -0.4289 / -0.3623 (NAV 0.9648).

### OKX replication

`okx_replication_corrected.csv` charges 5 bp and restarts the book after a gap of more than 3 days. It does not splice the funding hole. The first funding run is 2026-03-17 through 2026-06-23 (99 days, Sharpe +5.0575, NAV 1.3187), same sign as the Binance publication Sharpe +1.1580 and not the old printed OKX +5.16 on a 97-day window. The next funding run is 2026-09-16 through 2026-11-29 (75 days, Sharpe -1.7208, NAV 0.8239), opposite sign. Daily range over 911 days is Sharpe +0.0022 (same sign as low-price range +1.5151, magnitude not reproduced). Five-day reversal over 907 days is -0.6068 (same sign as ideal reversal -0.1528). Ten-day momentum over 902 days is +0.0352 (opposite sign versus momentum -0.5757). QNT and SAGA are absent from the OKX panel, so the September price-gap note in the README cannot be re-checked there.

### Weekly baskets, 15 bp, frozen top-k and weekly rebalance

`weekly_basket_corrected.csv`, through 2026-05-30: product B long-only NAV 0.5956, Sharpe -0.5388, max drawdown -0.5561 (printed 0.59 / -0.54 / -56%). Product B hedged NAV 1.3459, Sharpe +1.1615, max drawdown -0.1149 (printed 1.35 / +1.18 / -11%). The rebuilt hedged Sharpe is +1.16, not +1.18. On the extended panel the same hedge is Sharpe +0.7198, NAV 1.2786, max drawdown -0.1245 (697 days, 2025-01-02 through 2026-11-29). Product A hedged is Sharpe +0.5109 through 2026-05-30 and +0.2236 on the extended panel. The short index is uncharged.

### Funding accrual

`funding_accrual_corrected.csv`. On the publication cut, carry is 0.1748 of price plus carry (17.5% carry, 82.5% price). The printed "83% price, 17% carry" sentence stands. The price component is Sharpe 1.6953, NAV 2.8445. The cost-inclusive `ls_real` book is Sharpe 1.6451, NAV 2.7843, and does not replace a printed combined 3.20 / 1.94. On the extended panel the carry share is 0.2013.

### Parameter grid, publication cut only

`param_sweep_corrected.csv`. The default stays N=5 and q=5. Those cells match the corrected headlines (ideal reversal -0.1528, low-price range +1.5151, large taker +0.3624, funding +1.1580, retail +1.1816). Cells that score higher were not adopted: funding q=4 is +1.4768; low-price range N=13 is +1.8009 and q=8 is +1.7315; ideal reversal q=4 is +0.0611; large taker q=4 is +0.5178.
