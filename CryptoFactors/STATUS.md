# Status

Last updated: 2026-12-16

## Current evidence

- **Evidence grade**: Backtest and post-publication out-of-sample backtest association (`PUBLIC_RESEARCH_SNAPSHOT`).
- **Pre-publication panel**: 105 coins, feature rows through 2026-05-31. The corrected-cost rerun rebuilds the forward return inside that cut, so the last booked return is 2026-05-30. Funding, low-price range, large taker buys, and ideal reversal have 728 return days from 2024-06-02. Momentum has 719 return days from 2024-06-11. Retail and top-trader have 514 return days from 2025-01-02.
- **Cost erratum (2026-10-26)**: The published long-short tables charged `cost_bps` on the average of the two legs' turnover, about 2.5 bp per side, instead of the stated 5 bp on the traded notional of both legs. The v2.0 composite overlays also charged nothing when they changed sleeve weights. `src/crypto_factors/costs.py` charges both.
- **Cost correction rerun (2026-12-16)**: The publication-window long-short books were rebuilt with `make rerun-corrected-costs` (`python -m crypto_factors.rerun_corrected_costs`). The generated files are `reports/corrected_cost/factor_transfer_corrected.csv` and `reports/corrected_cost/pool_breadth_corrected.csv`. `reports/factor_transfer_summary.csv` and `data/results/equity_perp.csv` stay as the locked published record.
- **Not rebuilt**: the June-October 2026 post-publication month tables, the OKX replication, the funding-accrual decomposition, the smoothing-window and quantile sweep, the weekly spot basket, the figures, and the 785-day overlays. The panel snapshot used for this rerun ends on 2026-08-15, so August is incomplete there and September-October cannot be rebuilt from it. Overlay Sharpes still sit on the under-charged factor NAVs and remain upper bounds. Long-only lines and the weekly spot basket were already charged on traded notional and were not regenerated.
- **Post-publication tracking, frozen recipe, not rerun**: Over June-August 2026 (92 days) the market-neutral composite returned +4.6% in June, -6.9% in July, and -4.0% in August (-6.5% cumulative, max drawdown -11.9%). Those month figures still use the pre-correction sleeves.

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
