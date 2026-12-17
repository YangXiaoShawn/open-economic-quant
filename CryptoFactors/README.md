# Equity Microstructure Factors in Crypto: Funding Rates and Positioning

**Question.** Do the factors of a sell-side market-microstructure series written for
China A-shares (Kaiyuan Securities, *Market Microstructure Research*, reports 1–32) carry
over to crypto, where minute bars, taker-side order flow and perpetual-futures data are
free?

**Answer, in one line.** The data wall disappears, but most factors do not travel. After
charging the stated 5 bp on the traded notional of both legs, low-price **range**
(Sharpe +1.52), the perpetual **funding rate** (+1.16), and **retail positioning**
(+1.18 on the series this panel actually reproduces; the printed +1.39 was not recovered)
stay positive over the publication window. Ideal reversal (+0.25 printed) turns negative
(−0.15). The corrected rerun of the frozen market-neutral composite confirms +4.6% in
June 2026, −6.9% in July and −4.0% in August (−6.5% over the three months). From the
2026-06-19 publication date through 2026-11-29 the same product B hedge is −7.9%
(Sharpe −1.07, 164 days, 15 bp).

Evidence grade: **backtest and out-of-sample backtest** (association). Nothing here is
live trading or investment advice.

## Data

| Item | Source |
|---|---|
| Spot and USDT-margined perpetual 1-minute klines, including taker-buy volume | Binance public dumps, `data.binance.vision` |
| Funding rates (monthly files), open interest and long/short ratios (daily) | `data.binance.vision` |
| Cross-exchange check: daily candles and funding-rate history | OKX public REST, no API key (`www.okx.com`). The older `ccxt` scripts remain in the repo. |
| Panel | 105 coins, publication features through 2026-05-31. The corrected-cost extension reads a local panel through 2026-11-30 (`reports/corrected_cost/panel_manifest.json`). |

Raw data are not in this repository; `binance_pipeline.py`, `perp_pipeline.py`,
`fetch_okx.py` and `update_data.py` download them. The corrected-cost rerun reads
a local snapshot of the Hugging Face dataset
`ShawnChamberlain/open-economic-quant-crypto-factors`. That snapshot is gitignored.

**Backtest conventions.** Daily cross-sectional quintile long–short, stated cost 5 bp per
side; about five names per leg in the large-coin pool; 365-day annualization. Positions
are filled at the same daily close (00:00 UTC) that completes the signal, with no
execution lag. Robustness checks: two-halves split, parameter sensitivity, rolling
windows and the OKX cross-exchange replication.

> **Cost erratum (2026-10-26), rerun on 2026-12-16.** The 2026-06-19 long–short books
> charged the stated cost on the *average* of the two legs' turnover instead of their
> sum, i.e. about **2.5 bp per side, not the stated 5 bp**. The code now charges 5 bp
> per side on the traded notional of both legs and of the overlays
> (`src/crypto_factors/costs.py`, `tests/test_cost_accounting.py`). The publication
> window (features through 2026-05-31, last booked return 2026-05-30) has been rebuilt.
> The generated comparison is
> [`reports/corrected_cost/factor_transfer_corrected.csv`](reports/corrected_cost/factor_transfer_corrected.csv).
> Cell-level before/after figures, including the retail numbers this panel does not
> recover, are in [`STATUS.md`](STATUS.md). `reports/factor_transfer_summary.csv` is the
> locked published file and is unchanged.
>
> The same cost now also covers the extensions under
> [`reports/corrected_cost/`](reports/corrected_cost/): the overlay on corrected sleeves
> (`overlay_corrected.csv`), the OKX replication, the post-publication months through
> November 2026, the weekly baskets, the funding-accrual split, and the N/q grid.
> The panel manifest ends on 2026-11-30. The upper bound remains only on the locked
> overlay files (`data/results/equity_perp.csv`, `reports/real_785d_perp_validation.csv`)
> and on the unreproduced 2026-10 stress test. The script for that stress test is not
> in the repository.

## Results (publication window through 2026-05-31, corrected 5 bp on both legs)

Sharpes below are the corrected column, rounded to two decimals. The old-cost rerun
matches the printed two-decimal Sharpe except where `STATUS.md` says it does not.
The N/q grid and the OKX check were rerun at this cost. The default stays N=5 and q=5.
Higher cells (funding q=4 at +1.48, low-price range N=13 at +1.80) were not adopted.
The OKX funding book is two separate runs, +5.06 then −1.72, and is not a confirmation
of the old printed OKX +5.16. Exact cells are in [`STATUS.md`](STATUS.md).

| Factor | Type | Corrected Sharpe | Printed | What the rerun changes |
|---|---|---:|---:|---|
| Low-price range | price | +1.52 | +1.63 | highest corrected Sharpe; both halves still positive; second half still dominates |
| Retail long/short ratio | perpetual | +1.18 | +1.39 | printed +1.39, NAV 1.70, and H2 +1.18 were not recovered; this is the correction applied to the reproduced +1.28 series, and both halves stay positive |
| Funding rate | perpetual | +1.16 | +1.42 | both halves positive; rolling positive share 91% → 84%; positive on all three pools; not the highest Sharpe |
| Large taker buys | order flow | +0.36 | +0.73 | first half +0.28 → −0.01; mid pool +0.10 → −0.28 |
| "Ideal" reversal | price | −0.15 | +0.25 | wide-pool book and both halves turn negative; big and mid pools stay positive |
| Cross-sectional momentum | price | −0.58 | −0.38 | still negative in both halves; big pool +0.10 → −0.09 |

Other findings recorded in [`reports/REPORT.md`](reports/REPORT.md):

- **Short samples manufacture factors.** The best factors on a 120-day window
  (Sharpe +3.50 and +1.93) turned negative on 730 days.
- **Each factor has its own best universe breadth.** At the corrected cost, taker flow
  is 0.36 / −0.28 / 1.12 across the big, mid, and wide pools (printed 0.73 / 0.10 / 1.62).
  Funding is 1.16 / 2.45 / 2.16 (printed 1.42 / 2.83 / 2.52) and stays positive in all three.
- **Fade the "top traders".** Following Binance's top-trader long/short ratio still loses.
  The printed Sharpe is −1.36; the old-cost rerun is −1.37 at two decimals (−1.3658) and
  the corrected Sharpe is −1.40.
- **Constrained optimization helps by dropping bad factors, not by fine weighting**:
  with only good factors, 1/N beats mean–variance; with bad ones mixed in, constrained
  max-Sharpe wins by setting them to zero (Sharpe 0.39 → 0.89).
- **83% of the funding factor's return is price reversal and 17% carry.** The
  corrected split is 17.5% carry on the publication cut and 20.1% on the panel through
  2026-11-29 (`funding_accrual_corrected.csv`). The price component is Sharpe 1.70 and
  NAV 2.84, the same printed price leg.

**Deliverable composite** (`deploy_spot.py`): z-score of funding + retail ratio + range,
top 8 large coins, equal weight, weekly rebalance.

| Form | NAV | Sharpe | Max drawdown | Weekly turnover |
|---|---|---|---|---|
| Spot long only | 0.59 | −0.54 | −56% | 5% |
| Spot long + perpetual index short (market-neutral) | 1.35 | +1.18 | −11% | 5% |

The corrected rerun through 2026-05-30 (`weekly_basket_corrected.csv`) is NAV 0.596 /
Sharpe −0.54 long-only and NAV 1.346 / Sharpe +1.16 hedged. The printed hedged Sharpe
of +1.18 is not recovered to two decimals. On the panel through 2026-11-29 the same
hedge is Sharpe +0.72 and NAV 1.279. The short index is still uncharged.

The hedged row subtracts an equal-weight index and charges nothing on the short side.
The 2026-10 audit ([`reports/LIVE_READINESS_AUDIT_2026-10.md`](reports/LIVE_READINESS_AUDIT_2026-10.md)
§3, 537 days through 2026-10-20, 1-minute entry delay) rebuilt it with tradable hedges:
Sharpe **0.81** with a 24-perpetual equal-weight short (funding accrual and rebalance fees
included) and **−0.03** with a BTC/ETH 50/50 perpetual short, against 0.86 for the ideal
index over the same window. This is a research result, not a trading recommendation.

## After publication

The factors are cross-sectional ranks with no fitted parameters, so every day after
2026-05-31 is out of sample.

| Update | Window | Market-neutral composite | What changed |
|---|---|---|---|
| [`reports/UPDATE_2026-07.md`](reports/UPDATE_2026-07.md) | June 2026 (30 days) | **+4.6%**, max drawdown −2.0% | Funding reversed in the June sell-off (new-window Sharpe −1.76; its short leg failed); retail ratio and range strengthened |
| [`reports/UPDATE_2026-08.md`](reports/UPDATE_2026-08.md) | July 2026 (31 days) | **−6.9%**, max drawdown −5.6% | Range and retail ratio turned negative; open-interest change became the strongest factor year to date |
| [`reports/UPDATE_2026-09.md`](reports/UPDATE_2026-09.md) | August 2026 (31 days); single factors through 2026-09-28 | **−4.0%** | Altcoins rallied (+21% in August, +35% in September); funding's short leg failed again (−10.1% in August); range lost in both months |
| [`reports/UPDATE_2026-10.md`](reports/UPDATE_2026-10.md) | September 2026 (30 days) + October MTD through 2026-10-21 (`fwd_ret` through 10-20) | **+1.47%** (Sep) / **+2.70%** (Oct MTD), **+4.21%** over 50d since 08-31 | Funding (+5.10% in Sep, +3.38% Oct MTD, +12.05% pure long-only excess over 50d) and retail ratio (+2.82% Sep, +8.73% Oct MTD, +6.66% over 09-29..10-20) recovered strongly; v2.0 `inv_vol_funding_gated_voltarget_15pct` gained +1.59% (MaxDD -1.31%) over 09-29..10-20 |

![Post-publication returns](reports/figures/equity_postpub.png)

The corrected month file confirms June–August at **−6.5%** (the three months compound
to −6.55%, matching the locked summary). It does not replace the locked 92-day max
drawdown of −11.9%. Complete months after that, at the same 15 bp recipe, are
September **+1.47%**, October **+0.48%**, and November **+0.10%**
(`postpub_monthly_corrected.csv`). October's locked note was month-to-date +2.70%
through 2026-10-20; the full month gave that back. From the publication date
2026-06-19 through 2026-11-29 the hedge lost **7.88%** (NAV 0.921, Sharpe −1.07,
max drawdown −12.4%, 164 days). The window that starts on 2026-06-01 is less negative
and is not the headline.

Over June–August (92 days) the published composite returned **−6.5%** with a maximum
drawdown of −11.9%, slightly deeper than the −11.5% of its whole pre-publication
backtest (515 days).
Of its three components, the locked September notes still say only the retail ratio is
positive since publication (+11.8% long–short through September); funding is −13.4%,
almost all of it from the short leg (its long leg alone is +5.7%), and range is −9.7%.
Those component lines are the published notes and were not recomputed here. The
corrected composite does not stop at 2026-08-31. The recipe has not been re-fitted.

A data note: Binance's QNT and SAGA perpetuals made one-sided moves in late September
(the write-up said QNT closed at about 5× its OKX price). QNT and SAGA are not on the
rebuilt OKX panel, so that ratio was not re-checked. The one-sided move is still in
the Binance September closes, so September figures for the broad-universe factors stay
unreliable. The large-coin factors and the composite do not include these coins.

A few months of data say little about Sharpe ratios; the updates report cumulative
returns and day counts instead.

### v2.0 785-day composite overlays (`data/results/equity_perp.csv`): superseded headline

These rows combine the daily net returns (2024-06-03 to 2026-07-27) of the three surviving
perpetual-futures factors (`低价位振幅`, `资金费率`, `散户多空比`). **They overstate
performance and are kept only as the published record**:

- The three factor NAVs carry the under-charged long–short cost (about 2.5 bp per side).
- The published overlay rows charged nothing when the inverse-vol weights, the funding
  gate or the vol-target leverage (up to 1.5×) changed the allocation.
- Selection is in-sample. The core factors, their universes and the gate constants
  (20-day inverse-vol window, 5-day funding trigger at −1.5%, 0.25× scale) were chosen
  on a window that overlaps 728 of the 785 days, and the funding-squeeze gate was added
  on 2026-10-22, after the June–August 2026 squeeze it dampens had been observed and
  published. Only the last 57 days postdate the 2026-05-31 cutoff, and they are not
  independent of the gate's design.
- The Benjamini–Hochberg FDR step in `pipeline.py` runs only on the 10-date sample fixture
  (`data/fixtures/sample_perp_panel.csv`); no multiple-testing adjustment covers these
  strategies.

As published (`reports/real_785d_perp_validation.csv`, no overlay cost):

| Strategy | 785d Cum Return (%) | 785d Sharpe | 785d Max DD (%) | Calmar | NW $t$-stat | Pre-Pub 728d Sharpe |
|---|---:|---:|---:|---:|---:|---:|
| `static_equal_weight` | +150.75 | 1.87 | -16.26 | 3.28 | 2.95 | 1.89 |
| `volatility_targeted_15pct` | +91.00 | 1.85 | -12.54 | 2.80 | 2.79 | 1.91 |
| `inv_vol_funding_squeeze_gated` | +163.88 | 2.19 | -14.88 | 3.83 | 3.23 | 2.23 |
| `inv_vol_funding_gated_voltarget_15pct` | +96.95 | 2.12 | -8.55 | 4.33 | 3.13 | 2.18 |

Overlay re-weighting charged at 5 bp per side on |Δ allocation| × gross exposure, on the
same published factor NAVs (`evaluate_real_785d_perp_nav()` in `pipeline.py`, the default
since 2026-10-26; still upper bounds because these rows sit on the under-charged factor NAVs):

| Strategy | 785d Cum Return (%) | 785d Sharpe | 785d Max DD (%) | Calmar | Overlay cost (%/yr) |
|---|---:|---:|---:|---:|---:|
| `static_equal_weight` | +150.75 | 1.87 | -16.26 | 3.28 | 0.00 |
| `volatility_targeted_15pct` | +86.41 | 1.79 | -12.83 | 2.62 | 1.13 |
| `inv_vol_funding_squeeze_gated` | +147.52 | 2.05 | -14.93 | 3.51 | 2.98 |
| `inv_vol_funding_gated_voltarget_15pct` | +86.57 | 1.96 | -9.25 | 3.64 | 2.52 |

The repository's own stress test of `inv_vol_funding_gated_voltarget_15pct`
([`reports/LIVE_READINESS_AUDIT_2026-10.md`](reports/LIVE_READINESS_AUDIT_2026-10.md) §2,
`reports/live_readiness_2026_10/v2_composite_delay_cost_stress.csv`, 835 days through
2026-10-20) is the most conservative published reading of this strategy:

| Execution | Cost (bp) | 835d Cum (%) | 835d Sharpe | 835d Max DD (%) |
|---|---:|---:|---:|---:|
| Close of the signal day | 5 | +72.34 | 1.48 | -14.32 |
| 1-minute delay (00:01 UTC) | 5 | +70.76 | 1.46 | -15.13 |
| 1-minute delay (00:01 UTC) | 15 | +53.14 | 1.18 | -15.83 |
| 1-minute delay (00:01 UTC) | 30 | +28.26 | 0.72 | -18.39 |
| 1-minute delay (00:01 UTC) | 50 | +1.14 | 0.11 | -24.83 |
| Next-day close | 15 | +54.92 | 1.23 | -14.79 |

The script that produced the audit is not committed and its cost convention ("bp per
trade") is not documented, so that stress test cannot be reproduced from this
repository either; at 5 bp it already sits well below the 1.69 that
`reports/latest_oos_2026_10_composite.csv` reports for the same 835 days. It stays
in "Not rebuilt".

The sleeves themselves were rebuilt at the corrected 5 bp (`overlay_corrected.csv`).
On the same 785 dates the arithmetic Sharpe, which is the published overlay metric,
is 1.73 / 1.64 / 1.90 / 1.79 and the cumulative return is +132.56% / +76.56% /
+131.91% / +76.75%. Those corrected-sleeve rows are not an upper bound. The geometric
Sharpes in the same file (1.97 / 1.78 / 2.20 / 1.96) are a different formula and are
not a recovery of 2.05 / 1.96. After 2026-06-01 the gated vol-targeted overlay has
arithmetic Sharpe −0.36 (NAV 0.965). The in-sample gate caveat still applies. The
new figure is `reports/corrected_cost/equity_postpub_corrected.png`; `reports/figures/`
was not overwritten.

## Limitations

- Fills at the same daily close that completes the signal (no execution lag), no market
  impact, equal weights within quintiles, about five names per leg in the large-coin pool.
  The 2026-10 audit reruns the main signals with 1-minute, 12-hour and next-day delays.
- The publication-window long–short table and the extension tables now use the stated
  cost on traded notional. The locked 785-day overlay file still sits on the
  under-charged factor NAVs. The 2026-10 delay stress test was not rebuilt.
- The 2024–26 sample is an altcoin bear market; part of the range factor's Sharpe is
  bear-market defence.
- OKX public funding-rate history returned by the endpoint starts on 2026-09-15.
  The rebuilt panel has an earlier funding run from 2026-03-16 and a hole after
  2026-06-23. The two runs are not spliced. The second run is negative.
- Capturing the funding factor requires perpetual shorts (margin, liquidation, funding
  accrual).

## Reproduce

```bash
pip install ccxt pandas pyarrow scipy matplotlib
python binance_pipeline.py      # spot dumps
python perp_pipeline.py all     # perpetuals, funding, open interest
python backtest_perp.py         # factor backtests by universe breadth
python -m crypto_factors.rerun_corrected_costs   # publication window at the corrected cost
python -m crypto_factors.extend_panel            # public archives through the latest complete month
python -m crypto_factors.rerun_corrected_extensions  # overlays, OKX, months, baskets, funding, grid, figure
# or, from this directory: make rerun-corrected-costs && make extend-panel && make rerun-corrected-extensions
python backtest_real.py         # funding accrual, long-only and decomposition
python oos_validate.py          # split-sample, parameter and rolling checks
python oos_okx.py               # OKX cross-exchange check
python deploy_spot.py           # deliverable composite
python update_data.py all && python report_postpub.py   # post-publication windows and months
python make_charts_postpub.py                           # equity_postpub.png
```

`live_monitor.py` serves a local dashboard (`dashboard.html`, preview in
`dashboard_preview.png`) that marks the composite to OKX prices.

## Files

The research write-ups are in Chinese: [`README_zh.md`](README_zh.md) (full detail),
[`reports/REPORT.md`](reports/REPORT.md), [`reports/UPDATE_2026-07.md`](reports/UPDATE_2026-07.md),
[`reports/UPDATE_2026-08.md`](reports/UPDATE_2026-08.md), [`reports/UPDATE_2026-09.md`](reports/UPDATE_2026-09.md) and [`reports/UPDATE_2026-10.md`](reports/UPDATE_2026-10.md); the cost, delay and hedge stress tests are in [`reports/LIVE_READINESS_AUDIT_2026-10.md`](reports/LIVE_READINESS_AUDIT_2026-10.md). Result tables are in `data/results/` and `reports/`; figures are in `reports/figures/`.

Research period: June–September 2026. Source series: Kaiyuan Securities (开源证券)
financial-engineering *Market Microstructure Research* series; the reports themselves
are not redistributed here.
