# Status

Last updated: 2026-12-16 UTC

## Current conclusion

The August 2026 live-L2 replacement campaign is not an open capture, and this file is not frozen. The v2 calendar in `docs/M8_L2_PROTOCOL.md` is 14:00–15:00 UTC on 2026-08-10 (train), 2026-08-11 (validation), 2026-08-12 (primary test), and 2026-08-13 (replication test). `docs/PUBLICATION.md` says superseded campaign calendars remain historical records and are not current authority. `project.yaml` (`last_updated: 2026-08-23`; `updated_sample_period`) identifies the public website and Space summary as one continuous four-hour BTCUSDT/ETHUSDT L2 pilot across 2026-08-13/14 UTC, and keeps the trade-only M8 terminal as separate historical evidence. `AGENTS.md` in this project requires `STATUS.md` to stay honest and current. The root `AGENTS.md` (effective 2026-12-15) replaces that file's earlier process restrictions where they conflict; it does not publish an L2 terminal. The source-freeze prose is kept under "Historical record" below, including the instruction not to revise tracked text during the campaign and the sentence that the live-L2 campaign was the active milestone.

### Dated terminals recorded in this checkout

Tracked files do not contain a final-run bundle for those four v2 hours. `docs/DATA_POLICY.md` excludes `artifacts/runs/` from the public package, and `artifacts/runs/` in this tree is only the `.gitkeep` placeholder. This file therefore does not mark any of those four hours `COMPLETE` or `INSUFFICIENT_DATA`. `README.md` ("Main findings and current evidence", snapshot dated 2026-08-09) states that no v2 Aug 10–13 L2 session existed when that source-freeze text was written. No later tracked document here publishes a session terminal for those windows.

Superseded v1, from `docs/DECISION_LOG.md`:

- 2026-08-08, 14:00–15:00 UTC train: `INSUFFICIENT_DATA` / `MISSED_WINDOW`. No capture command ran, `data/m8_l2` was absent, and no raw or economic field was opened (entry dated 2026-08-08). That entry says the honest final outcome of that four-date study is aggregate `INSUFFICIENT_DATA`.
- 2026-08-09 validation: the session is immutable and complete, and the v1 development authority is `NOT_CREATED` (entry dated 2026-08-09). The same entry abandons v1 as the active study before any v2 date was observed and does not allow v1 observations as v2 inputs.

Trade-only M8, from `docs/DECISION_LOG.md` (2026-08-08, "Accept the frozen trade-only M8 data-insufficiency terminal"): the canonical bundle `artifacts/runs/binance-m8-multidate` at commit `88060613abe211cd8e80a3499678fca830f8ba2d` is `INSUFFICIENT_DATA`. BTCUSDT training normalization had 2,071,461 rows and no findings. ETHUSDT training normalization had 987,297 rows, zero errors, and 53 `temporal.long_silence` warnings, which failed the predeclared zero-warning gate. Selection did not start. No analysis lock, prediction, held-out member, execution, or P&L was produced. The decision log treats that terminal as evidence of data insufficiency, not as evidence that the economic hypothesis failed.

The fixed 2024-01-02 public sample and the synthetic slice, repeated from the historical section and `README.md`, stay at their original boundaries: `PUBLIC_SAMPLE_PARTIAL` is a bounded pipeline observation with execution and P&L `NOT_RUN`, and `SYNTHETIC_SMOKE` supports software reproducibility only.

The public L2 result after that campaign window is a separate pilot, not the v2 hour-long sessions. `docs/PUBLICATION.md` names the tier `NONCONFIRMATORY_CONTINUOUS_PILOT_EXPLORATION` and says it is not confirmatory evidence, live or realized execution, a prospectively untouched test, cross-day replication, a profitability or capacity result, or a statistical-significance claim. `reports/microstructure_144_scenarios.json` records run `binance-l2-continuous-exploratory-model-2026-08-13` with `status` `COMPLETE` and badge `EXPLORATORY_SIMULATION_REFERENCE_ONLY`. The sample runs continuously from `2026-08-13T21:02:44.772625Z` to `2026-08-14T01:02:43.867862Z`. The four phases below are adjacent slices of that one capture. The JSON disclaimer says they are not a prospectively untouched test or cross-day replication, and that the scenarios must not be summed.

| Phase in `reports/microstructure_144_scenarios.json` | UTC interval in that file |
| --- | --- |
| train | 2026-08-13T21:02:44.772625Z to 2026-08-13T22:02:44.772625Z |
| validation | 2026-08-13T22:02:44.772625Z to 2026-08-13T23:02:44.772625Z |
| primary_test | 2026-08-13T23:02:44.772625Z to 2026-08-14T00:00:00Z |
| replication_test | 2026-08-14T00:00:00Z to 2026-08-14T01:02:43.867862Z |

That JSON reports 144 overlapping market-order scenarios, `taker_fee_bps` 4.0, `gross_positive_count` 110, and `net_positive_count` 0. Every `claim_boundary` flag is false: `capacity`, `confirmatory_evidence`, `cross_day_replication`, `p_values`, `procedural_fit_after_lock`, `profitability`, `prospective_untouched_test`, `realized_execution`, and `significance`. Provenance in the JSON, also stated in `docs/PUBLICATION.md`: source commit `b918673405226467d6e5c2fa1f2fac59cca19d03`, `source_dirty` false, `verified_files` 476, `failed_files` 0.

`reports/maker_queue_fee_sensitivity.csv` re-prices those gross edges. Its frozen baseline row, `Retail Taker (Frozen Baseline)`, has `scenarios_gross_positive` 110 and `scenarios_net_positive` 0 at `fee_bps` 4.00. `README.md` ("Limitations and next milestone") states that the table subtracts a hurdle from published gross edge, that no passive order was simulated, that `fill_probability_assumption` is not applied, and that the +1.9352 bp figure at the 0.45 bp hurdle is a selected single-session observation on ten fills, not an achievable maker edge.

What the tracked files support: the synthetic software path, the bounded public-trade pipeline observation, the trade-only insufficiency terminal, the preserved v1 control facts above, and a completed nonconfirmatory four-hour market-order simulation in which 110 of 144 scenarios have positive gross edge. What they do not support: net edge at the frozen 4 bp taker fee (0 of 144 in the JSON and in the CSV baseline row), any confirmatory, profitability, significance, capacity, or realized-execution claim from that pilot, and any session terminal for the v2 14:00–15:00 windows. `docs/EXPLORATORY_AGGTRADES_2026_08_05_08.md` is a separate Aug 5–8 trade protocol and says it is independent of the live-L2 campaign; this checkout has no result artifact for it, so those dates have no terminal here.

## Historical record: pre-capture source freeze (2026-08-09)

The text from here through "Next evidence sequence" is retained so those evidence statements are not deleted. It is not the current milestone. The sentence "The live-L2 campaign remains the active evidence milestone" and the instruction to capture Aug 10–13 next belong to this older snapshot. The blockquote immediately below was the previous opening of this file. It mentions an Aug 10 capture and an Aug 13 terminal; this checkout still has no final-run bundle for those hours, so that sentence is not a current result. Use the current conclusion above.

> **Replacement-campaign source-freeze snapshot (historical).** This tracked file
> records the state before the v2 four-date L2 campaign. The edit freeze applied
> only between the first Aug 10, 2026 capture and the Aug 13 terminal and has
> ended; this file may be edited again (rules update 2026-12-15, see the root
> `AGENTS.md`). Generated final-run provenance remains the authority for campaign
> results.

## Historical evidence snapshot

The portfolio-quality software vertical slice is complete. Its model and
execution output is labeled `SYNTHETIC_SMOKE` and supports only a software
reproducibility claim.

A credential-free `PUBLIC_SAMPLE_PARTIAL` ingestion and a frozen trade-only
research protocol were also completed for the
fixed 2024-01-02 UTC configuration: 5,000 aggregate trades each for BTCUSDT and
ETHUSDT. Both symbol ranges reached the configured cap and are explicitly
incomplete. The normalized 10,000 rows produced zero current validation errors
and warnings. This supports a bounded data-pipeline observation only—not a market
signal, statistical-significance, profitability, or capacity claim. The public
producer uses per-symbol purged folds and paired model-minus-prior uncertainty;
execution and P&L are explicitly `NOT_RUN` because no contemporaneous book is
present.

The frozen trade-only M8 study has reached its canonical terminal state. The
raw-only authority binds two exchange-metadata responses, eight official
ZIP/CHECKSUM pairs, and 36 retained artifacts totaling 117,897,562 bytes; every
acquisition entry records `csv_member_opened=false` and
`economic_fields_inspected=false`. The corrected clean-source producer at commit
`88060613abe211cd8e80a3499678fca830f8ba2d` published the checksummed
`artifacts/runs/binance-m8-multidate` bundle with status
`INSUFFICIENT_DATA`. BTCUSDT training normalization completed with 2,071,461
rows, zero errors, and zero warnings. ETHUSDT training normalization completed
with 987,297 rows, zero errors, and 53 warnings, triggering the predeclared
quality gate. Selection never started; no development lock or prediction was
published; no validation or held-out archive member was opened; execution and
P&L are `NOT_RUN`. No date or policy was replaced. Its report command revalidates
the terminal/raw authority and writes a fresh external report without modifying
the canonical bundle.

The live-L2 campaign remains the active evidence milestone. The superseded v1
campaign is preserved, not repaired: Aug 8 is `MISSED_WINDOW`, Aug 9 is a
verified complete session, and its development authority is `NOT_CREATED`.
Before observing any v2 session, the user reset the active prospective calendar
to Aug 10 train, Aug 11 validation, Aug 12 primary test, and Aug 13 replication
test. V1 evidence is not an input to v2. The v2 capture config, protocol, and
analysis authority are separately hash-bound. The campaign-authority mechanism
requires all four dates to share one outcome-blind nonce, canonical output-root
filesystem identity, clean commit/source/import origin, and hashed
Python/platform/production-dependency fingerprint. Strict capture and session
verification, verified lazy inputs, observed-interval endpoint frames,
Aug 10/11 `LOCKED | NOT_CREATED` development authority, no-refit Aug 12/13 evaluation, dependency-aware
diagnostics, market-only scenarios, descriptive analyses, and artifact-driven
L2 reporting are integrated in a tested end-to-end producer and CLI/Make path.
Development and final production have explicit 8 GiB and 12 GiB fail-closed
live-memory envelopes respectively; crossing any admission or post-allocation
bound is a system failure and cannot publish a research terminal.
The atomic final bundle is either `COMPLETE` or `INSUFFICIENT_DATA`; it embeds
exact config/protocol, campaign, session-control, and development authority
snapshots, while its verifier also revalidates every external authority. Reports
are regenerated only into an external directory, leaving the immutable run
untouched. The software path was complete at this remaining-campaign source
freeze; the real v2 session-control evidence was not. No v2 session bundle or
L2 empirical metric existed when these tracked bytes were frozen.

## Milestones

| Milestone | Status | Evidence |
| --- | --- | --- |
| M0 Repository contract | Complete | Required files, Python packaging, locked environment, typed configuration and provenance |
| M1 Event data foundation | Complete | Public/synthetic adapters, exact schemas, partitioned Parquet, immutable raw/normalized manifests |
| M2 Book and quality controls | Complete | Gap-safe snapshot/delta replay and non-mutating quality rules covered by tests |
| M3 Leakage-safe dataset | Complete | Causal features, future labels, censoring, continuity isolation, lineage audit |
| M4 Model evaluation | Complete | Purged walk-forward prior/unpenalized/L2/tree ladder with calibration and block bootstrap |
| M5 Execution research | Complete | OOS-only costs, two-stage latency, market/limit partial fills, queue proxy, inventory, liquidation and sensitivity |
| M6 Reproducible vertical slice | Complete | Atomic CLI producer, immutable checksum bundle, deterministic run key, idempotent verification |
| M7 Research communication | Complete | Code-generated report/memo/table, read-only six-tab dashboard, limitations and portfolio material |
| M8 Broader empirical study | In progress | Trade-only branch closed with a canonical `INSUFFICIENT_DATA` terminal; complete frozen L2 software path verified offline; four prospective local-L2 session terminals and the resulting empirical terminal remain required |

## Verification ledger

- 2026-08-08: the final L2 session, input, development-lock, total-producer,
  recursive-verifier, CLI/Make, and external-report paths passed their focused
  offline suites. A consolidated repository gate is run separately before source
  freeze; its volatile test count is not hardcoded in this market-evidence file.
- 2026-08-08: every path listed by the canonical trade M8
  `checksums.sha256` reverified. Its manifest/failure/provenance agree on
  `INSUFFICIENT_DATA`, the clean source identity above, zero selection, zero
  held-out access, and `NOT_RUN` execution.
- 2026-08-07: `make lint` passed across source, tests, and dashboard.
- 2026-08-08: the pre-L2 baseline `make check` passed Ruff, strict mypy across 40 package
  modules, all 574 offline tests on Python 3.12.13, and a fresh current-source
  synthetic bundle. `ruff format --check` also passed across all 92 Python files.
- 2026-08-07: `make check` passed Ruff, strict mypy, all tests, and a fresh
  current-source synthetic bundle produced in an isolated temporary target.
- 2026-08-07: adversarial M8 tests proved that raw acquisition opens no CSV
  member, unsafe ZIP metadata is rejected before the standard ZIP parser, both
  symbol locks precede the first held-out open, tampered/missing authorities
  expose zero held-out rows, and deterministic data failures publish no endpoint.
- 2026-08-08: raw-only M8 acquisition published and independently reverified
  `data/m8/_manifests/m8-acquisition.manifest-04d5c01f3810b6a300ec.json`
  (SHA-256 `04d5c01f3810b6a300ec0f9317052f254b2bec5d89bc0dfefd18cd71ad6582e6`).
  Verification opened no CSV member and found no extra, missing, symlinked, or
  unmanifested raw artifact.
- 2026-08-08: the frozen dual-symbol L2 session core and Binance adapter passed
  82 joint tests. A real adapter-produced mock bundle exposed 19 artifacts that
  passed strict raw-journal, snapshot, Parquet footer/schema, quality, manifest,
  absolute-time, overlap, and 29-gate reconciliation.
- 2026-08-07: pipeline tests independently reproduced two semantically identical
  run bundles, verified their checksums, rejected corruption, and preserved an
  incomplete target without repair.
- 2026-08-07: `make download-sample` succeeded after network permission was
  granted; raw public responses and metadata were manifested and kept outside
  Git. `validate-public-data` passed 10,000 normalized rows with zero findings.
- 2026-08-07: clean-commit canonical synthetic and public bundles were produced,
  checksum-verified, and independently re-rendered into technical report, IC
  memo, and model table. Generated artifacts remain ignored rather than
  committed.

## Empirical claim register

- Supported: the fixed, capped public REST sample can be acquired, normalized
  with exchange-provided scales, content-hashed, partitioned, and validated.
- Exploratory diagnostic: the public producer persists each symbol's selected
  model, paired held-out model-minus-prior loss, fixed-block interval and status
  in a checksum-protected artifact. Exact metrics are read by generated reports
  and are not manually duplicated in this status file; instruments are not
  pooled.
- Not supported: confirmatory order-flow predictability, statistical
  significance, effect half-life, cross-date/instrument stability, economic
  profitability, live fill probability, or deployable capacity. Execution is
  `NOT_RUN` for the public trade-only input.
- Inconclusive by design: the full-archive trade M8 hypothesis was not evaluated
  because ETHUSDT training data failed the frozen warning gate. The terminal is
  evidence of data insufficiency, not evidence that the hypothesis failed.
- Failed/unsupported hypothesis disclosure is generated per symbol for runs
  that reach evaluation. The single capped date cannot test persistence or
  book/liquidity hypotheses, and synthetic output cannot evaluate a market
  hypothesis.

## Next evidence sequence

Retain the canonical trade-only `INSUFFICIENT_DATA` bundle and its source-tagged
predecessor unchanged; do not relax the warning gate, replace a date, or rerun
until a favorable outcome appears. Use the completed L2 producer and explicit
authority interfaces with ignored targets
`artifacts/runs/binance-m8-l2-development-lock` and
`artifacts/runs/binance-m8-live-l2` for the development authority and final run,
respectively. Then capture the exact simultaneous Aug 10--13 BTCUSDT/ETHUSDT
sessions under one new clean v2 campaign authority. After Aug 11, durably publish
either the fitted `LOCKED` authority or the control-only `NOT_CREATED` authority
before Aug 12. A valid `NOT_CREATED` result exits 1 but does not cancel the Aug
12/13 captures; the final producer uses all four control authorities without
opening economic frames. After Aug 13, produce and recursively verify the immutable
final bundle, render reports externally, measure peak RSS, and complete the
clean-room/resource audit. A failed/missed date terminalizes the declared
campaign rather than selecting a substitute. The
frozen facts are in `docs/M8_L2_ANALYSIS_CONTRACT.md`; generated bundles remain
the only authority for any eventual metrics.
