# Data Access & Provenance

Raw exchange archives are not redistributed in this repository; aggregated result tables live under `data/results/` and `reports/`.

## Public Sources

1. **Binance Public Data Dumps** (`data.binance.vision`): Spot and USDT-margined perpetual 1-minute klines (with taker-buy volume), monthly funding rates, and daily open-interest / long-short ratio series across 105 coins. The corrected-cost manifest ends on 2026-11-30. EOS, MKR, OM, and TON stop earlier because their public archives stop.
2. **OKX public REST** (no API key): daily candles and funding-rate history for the corrected cross-exchange replication. The funding-rate endpoint's earliest day returned on this run is 2026-09-15; missing earlier days were not forward-filled. Older `ccxt` scripts remain in the repo.
