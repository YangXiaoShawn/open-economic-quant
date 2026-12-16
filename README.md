# Open Economic & Quant (`open-economic-quant`)

Unified monorepo for **eight end-to-end applied economics, econometrics, and quantitative finance research systems**, paired with the public research portal ([yangxiaoshawn.github.io](https://yangxiaoshawn.github.io/)), the versioned Hugging Face Dataset ([`ShawnChamberlain/open-economic-quant-research-data`](https://huggingface.co/datasets/ShawnChamberlain/open-economic-quant-research-data)), and the interactive Hugging Face Space ([`ShawnChamberlain/open-economic-quant-research-observatory`](https://huggingface.co/spaces/ShawnChamberlain/open-economic-quant-research-observatory)).

## Research Portfolio (8 Studies)

| # | Directory | Slug | Central Question | Headline Finding & Evidence Boundary |
|---|---|---|---|---|
| 01 | [`CasualLab/`](CasualLab/) | `casuallab` | Who should get the offer? | HTE learner RMSE is **0.0417** vs **0.0247** constant oracle; uniform allocation beats model targeting (68.50 vs 64.50 incremental trips). *Semi-synthetic known-truth validation.* |
| 02 | [`Macroeconomics/`](Macroeconomics/) | `macroeconomics` | Would the forecast work in real time? | Strict as-of mode uses **0** future cells across 7,985 audited cells; revised data at fixed availability imports 5,464 later revisions and changes all 6 GDP model ranks. *Official agency archive.* |
| 03 | [`RealEstate/`](RealEstate/) | `realestate` | Does a cheap mortgage keep a loan in place? | Each +1 pp mortgage rate gap is associated with a **0.817** exit-hazard ratio across 3.81M loan-months (2021–2023). *Observational hazard association.* |
| 04 | [`TariffIncidence/`](TariffIncidence/) | `tariff-incidence` | Who absorbed the tariff? | Pre-duty unit values stay near **+0.025** log points (within $\pm 0.076$ bound) while duty-inclusive values rise ~**+0.154**, pointing to U.S. importer incidence. *Stacked multi-wave event study.* |
| 05 | [`Microstructure/`](Microstructure/) | `microstructure` | How much short-horizon edge does order flow carry? | **110 of 144** execution scenarios show positive gross edge (up to **2.39 bp**) against a frozen **4.00 bp** taker fee. *Exploratory simulation · research reference only.* |
| 06 | [`EMFactorTiming/`](EMFactorTiming/) | `em-factor-timing` | Can machine learning time equity factors in emerging markets? | Against each series own mean, ML models show $R^2_{\text{OS}}$ +0.73% to +1.16%, but a non-timing regional **shrinkage mean reaches +1.20%** ($t = 9.05$) and **1.91 net Sharpe** at 20 bp. *Out-of-sample predictive comparison (801,536 country-factor-months).* |
| 07 | [`PolymarketFactors/`](PolymarketFactors/) | `polymarket-factors` | Which prediction-market signals survive a realistic backtest? | Five backtest artifacts inflate 30-day momentum IC eightfold (**-0.440 → -0.054**). After correction, illiquidity (**-0.072** price-neutral IC), volatility (**-0.069**), and reversal (**-0.032**) survive out of sample. *Backtest association (~$100–200 capacity).* |
| 08 | [`CryptoFactors/`](CryptoFactors/) | `crypto-factors` | Do equity microstructure factors travel to crypto? | At the corrected 5 bp on both legs, **low-price range (+1.52 Sharpe)**, **retail positioning (+1.18 on the reproduced series; printed +1.39 was not recovered)**, and **funding (+1.16)** stay positive; ideal reversal (+0.25) turns **−0.15**. Frozen post-publication tracking (Jun–Aug 2026), not rerun, returned **-6.5%**. *Backtest & post-publication OOS audit.* |

## Shared Infrastructure (`packages/oeq-core` v0.2.1)

[`packages/oeq-core/`](packages/oeq-core/) provides shared primitives used across the workspace:
- `oeq_core.provenance`: Deterministic SHA-256 hashing and run-manifest verification (`build_run_manifest`, `verify_manifest_checksums`).
- `oeq_core.claim_guard`: Evidence-grade taxonomy, automated diagnostic demotion (`auto_demote_claim`), and claim-boundary enforcement (`validate_claim_boundary`).
- `oeq_core.factors`: Cross-sectional Rank IC, quadratic price-level residualization ($[1, p, p^2]$), Newey-West $t$-statistics, Benjamini-Hochberg FDR $q$-values (`benjamini_hochberg_fdr`), quantile long-short spreads (`quantile_long_short_spread`), volatility-targeted weights (`volatility_target_weights`), walk-forward expanding IC-IR weights (`expanding_ic_ir_weights`), inverse-volatility risk-parity weights (`inverse_volatility_weights`), and Empirical Bayes shrinkage weights (`empirical_bayes_shrinkage_weight`).

## v2.0 Real-Data Empirical Validation Highlights

| Study | Real Empirical Dataset | Key Finding and Evidence Status |
|---|---|---|
| [`PolymarketFactors/`](PolymarketFactors/) | 1,810 5-day obs across 70 CLOB markets & 82 dates (`2024-01` to `2026-10`) | Walk-forward `expanding_ic_ir_weights` achieves OOS Rank IC **+0.0671 ($t = +3.24$)** and **+0.475 pp** gross 5d Q3-Q1 spread vs **-0.0240 ($t = -0.77$)** for fixed signs; `PM-SPREAD` survives 5% BH-FDR ($t = -3.11, q = 0.0131$); passive maker preserves **+0.338 pp** net spread at `$100` while taker is **-0.327 pp**. |
| [`CryptoFactors/`](CryptoFactors/) | 785 daily Binance perpetual factor returns (`2024-06-03` to `2026-07-27`) | **Superseded headline.** The published 20d `inverse_volatility_weights` + 5d funding-squeeze-gate overlay (Sharpe 2.19; 2.12 with 15% vol targeting, MaxDD -8.55%, Calmar 4.33) charged nothing for re-weighting and sits on factor returns whose long–short cost was under-charged by half (about 2.5 instead of 5 bp per side). Factors and gate were chosen in sample (728 of the 785 days precede publication; the gate was added after the Jun–Aug 2026 squeeze). Charging the overlay's re-weighting at 5 bp per side gives Sharpe **2.05** / **1.96** (MaxDD -9.25%, Calmar 3.64), still upper bounds. The repo's own 2026-10 stress test of the vol-targeted version (835 days to 2026-10-20) gives Sharpe **1.48** at 5 bp, **1.18** at 15 bp and **0.72** at 30 bp. The publication-window single-factor books were rerun on 2026-12-16 (`CryptoFactors/reports/corrected_cost/`); these overlay rows were not, so they remain upper bounds. |
| [`EMFactorTiming/`](EMFactorTiming/) | 312 monthly JKP EM factor timing portfolios (`2000-01` to `2025-12`) | In-sample selection table (`reports/jkp_em/eb_and_long_only_summary.csv`, cells unchanged): fixed $\kappa = 240$ has the highest net Sharpe at 20 bp (**2.0522** vs **1.9054** at $\kappa = 120$); the adaptive-$\kappa$ row (**1.9186**, $t = 8.81$) was not reproduced; a 75/25 blend of $\kappa=240$ and `gbrt_rs:own` has the highest gross Sharpe (**2.1719**) and a lower net Sharpe (**2.0122**). $\kappa$ and the 75/25 weight were chosen on these same 312 months. Walk-forward selection on 2003-01 to 2025-12, using only prior net returns, has joint net Sharpe **2.0415**, below fixed $\kappa=240$ on the same 276 months (**2.0512**). |
| [`Microstructure/`](Microstructure/) | 144 Binance BTCUSDT/ETHUSDT L2 execution scenarios (`2026-08-13/14`) | 110/144 scenarios have positive gross edge (max **2.3852 bp**, median **0.1445 bp**); none is net-positive at the frozen **4.00 bp** taker fee. Re-pricing the same market-order scenarios at lower hurdles leaves 9/144 above a 1.50 bp VIP-9 taker fee and 19/144 above an assumed 0.45 bp front-of-queue maker hurdle. The best of these (+1.9352 bp) is the maximum over 144 overlapping scenarios, taken from a 10-fill ETHUSDT scenario, with no multiplicity adjustment, no simulated passive fills and the table's fill-probability assumption unused: exploratory, not an achievable maker edge. |
| [`TariffIncidence/`](TariffIncidence/) | 923,440-row official U.S. Census HS10 × country × month panel (`2017-01` to `2020-02`); stacked event study on 395,468 obs | Duty-inclusive landed unit values rise **+0.1544** log points (`CLEAN`, passes the date placebo) while pre-duty customs unit values move only **+0.0253** (`PRECISE_NULL_EFFECT_BOUNDED`, within ±0.076). Sourcing is a **qualified** finding: counterfactual-adjusted third-country replacement of lost Chinese import value is **11.16%** across 1,376 treated HS6 headings, but the quantity outcome fails its date placebo. |

The CryptoFactors Sharpes in the Research Portfolio table are the corrected-cost publication window. The printed pre-correction figures were +1.42, +1.39, and +1.63. Retail's printed +1.39 was not recovered (old-cost rerun +1.28). The before/after list is [`CryptoFactors/STATUS.md`](CryptoFactors/STATUS.md).

## Quick Verification & Ecosystem Sync

```bash
# Run oeq-core tests, 8-project contract & AST import hygiene checks, and sample reproductions
make verify-all

# Refresh YangXiaoShawn.github.io manifest/evidence and Space catalogs from the monorepo
# (the former standalone open-economic-quant-<project> repos are archived)
make sync-local
```

## Integrator progress and performance

`tools/write_enlightenment.py` writes one root `.enlightenment/progress.json` and one `.enlightenment/performance.json` for 引擎的进度规范 v1. `make test-contracts` checks the counts, the byte-for-byte repeat, and the schema. The generator reads committed files only and does not use the clock.

`as_of` and `health.data_as_of` are both the latest data date found in result filenames and in the archived monitor files. They are not the day the JSON is generated. `health.last_commit` is the latest commit that touches a study's `data/`, `reports/`, `results/`, or `paper/tables/` tree. The generator does not observe a CI run, so `health.ci` stays `unknown`.

### Counting rules

- Subprojects: directories named by the root `Makefile` `PROJECTS` list that contain `project.yaml`. There are eight. Each study's `project.yaml` `status` is a text metric, and a done milestone uses that file's `last_updated` date.
- Replication counts stay 0. This repository has no replication ledger, and original research is not marked verified.
- `strategy.total`: studies declared `BACKTEST_ASSOCIATION` in `scripts/verify_monorepo.py` (EMFactorTiming, PolymarketFactors, CryptoFactors).
- `backtested`: those studies with a committed positive trading cost. EMFactorTiming uses `reports/jkp_em/run_manifest.json` `cost_bps`. CryptoFactors uses a positive `cost_bps` in `reports/live_readiness_2026_10/v2_composite_delay_cost_stress.csv` (or `cost_and_delay_stress.csv` when the first file is absent). PolymarketFactors uses a positive taker or maker cost in basis points in `reports/walkforward_capacity_summary.csv`. Dollar notionals in that file are not copied.
- `oos_validated`: 1 when CryptoFactors is in `backtested` and `reports/postpub_composite_summary.csv` has a window label that starts with `Post-publication`. The label is only a count. That row is not a performance segment, because it does not contain every required metric.
- `paper_trading` and `live` are 0. October 2026 day-by-day files are an archived research monitor. They are not a paper book and not live signals. `.enlightenment/signals/` has no signal files. `project.yaml` status `public-live` is a website flag stored in `site_public_live`. It is not `strategy.live`.
- `stage` stays `validating`. The crypto publication-window long-short rerun is done, and the emerging-market 312-month summary now has a walk-forward selection. The daily monitor stays archived, and whether to resume it is undecided. The adaptive-kappa row was not reproduced, and the 2026 emerging-market extension tables still have no generator.

### Performance segments

EMFactorTiming and CryptoFactors have committed rows with annualized return, volatility, Sharpe, max drawdown, and turnover together. For the EM rows, mean and volatility are gross and Sharpe is net. The risk-free rate is 0 because `src/emft/evaluate.py` does not subtract one. Annualized one-way turnover is `0.5 * turnover_monthly * 12`: the stored turnover is the sum of absolute weight changes, and the schema asks for annualized one-way turnover. Costs are the single stated bps figure, recorded as `commission_bps`, with slippage and stamp duty at 0 because the file does not split them. Currency is the USD named by the EMFactorTiming README phrase "excess returns in USD".

- `em-factor-timing` / `walk-forward` (primary): `reports/jkp_em/walk_forward_summary.csv`, row `walk_forward_joint`. Each month selects from kappa 60, 120, and 240 and from blend weights 1, 0.75, and 0 using only earlier net returns, after a 36-month burn-in. The interval is 2003-01-01 through 2025-12-31. The original `eb_and_long_only_summary.csv` is the in-sample selection reference and its cells are unchanged.
- `em-factor-timing` / `backtest` (in-sample reference): `reports/jkp_em/portfolios.csv` for `shrink_mean:rule`, the baseline in `reports/jkp_em/run_manifest.json` (kappa 120), not the kappa 240 manifest, joined to `max_dd_pct` in `eb_and_long_only_summary.csv` when the four-decimal net Sharpe matches. The interval is the first and last `target_month` in `portfolio_monthly.csv` for that strategy, from the first day of the first month through the last day of the last month.
- `em-factor-timing` / `oos-2026`, with kind `backtest`: `reports/post_2025_oos_2026_10/portfolios_2026.csv`. The start is the first day of the month in the heading of `reports/UPDATE_2026-10.md`, and the end is the date written in that heading. Max drawdown is `mdd_2026_pct` on the same row. The README still points at `paper/draft.pdf`, so this window is not post-publication. The day-by-day monitor does not supply these six metrics. The segment is marked `已归档，截至` the latest monitor date. It is not live.
- `crypto-factors` / `backtest`: `CryptoFactors/reports/corrected_cost/factor_transfer_corrected.csv`, the Funding rate row. That row is the pre-specified headline, not the highest corrected Sharpe (low-price range). `annualized_return`, `volatility`, `sharpe`, and `max_drawdown` are the corrected columns from `backtest.metrics`, and the risk-free rate is 0. `turnover` in the CSV is the mean traded notional of both legs; the segment stores annualized one-way turnover `0.5 * turnover * 365`. `commission_bps` is `COST_BPS` in `backtest.py`. The locked `reports/factor_transfer_summary.csv` is not the source. The interval is that row's first and last return day.
- `nav_ref` values are reserved `hf://datasets/ShawnChamberlain/open-economic-quant-nav/<strategy>/<segment>/nav.csv` URIs. `data_source` says the objects are not uploaded yet.

Kappa 240 and the 75/25 blend in the original 312-month table were chosen on that same sample. The walk-forward segment is the out-of-sample selection. `post_2025_oos_2026_10/` and `live_readiness_2026_10/` still have no generator. The adaptive-kappa row was not reproduced.
