"""Update Polymarket cross-sectional factor panel through the latest UTC date via Gamma + Data API v2.

Preserves ``data/fixtures/real_polymarket_panel.csv`` (through 2026-10-16) and the
published 2026-09-30 tables untouched for comparison, and writes the freshly
fetched and audited panel diagnostics through the latest date under
``reports/live_clob_2026_12/``.

Methodology enforces all five prediction-market backtest artifact guards:
1. No price clipping; formation and entry require 0.05 < p < 0.95.
2. Token-economics L/S returns (buy YES at p, buy NO at 1 - p) and raw/price-neutral Δp ICs.
3. Skip-day execution: signals at t, entry at p_{t+1}, 5-day forward horizon t+1 -> t+6.
4. Early-settlement inclusion: uses Polymarket Data API v2 on-chain settlement point
   (resolution_seconds == 0) or final traded price when a market resolves inside [t+1, t+6].
5. Quadratic [1, p, p^2] cross-sectional price-level residualization + BH-FDR q-values.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import sys
import urllib.parse
import urllib.request

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CORE_SRC = PROJECT_ROOT.parent / "packages" / "oeq-core" / "src"
if CORE_SRC.exists() and str(CORE_SRC) not in sys.path:
    sys.path.insert(0, str(CORE_SRC))

from oeq_core import (  # noqa: E402
    benjamini_hochberg_fdr,
    cross_sectional_rank_ic,
    expanding_ic_ir_weights,
    newey_west_tstat,
    quantile_long_short_spread,
    residualize_quadratic,
    turnover_penalized_net_return,
)

GAMMA_URL = "https://gamma-api.polymarket.com/markets"
PRICES_V2_URL = "https://data-api.polymarket.com/v2/prices-history"
FACTORS = ("PM-MOM", "PM-VOL", "PM-EXTR", "PM-DRIFT", "PM-LIQ", "PM-TTR", "PM-SPREAD")


def _http_json(url: str, timeout: float = 15.0) -> object | None:
    req = urllib.request.Request(url, headers={"User-Agent": "open-economic-quant-polymarket/1.0"})
    for _ in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception:
            continue
    return None


def fetch_candidate_markets(active_limit: int = 250, closed_limit: int = 350) -> list[dict[str, object]]:
    """Fetch highest-volume active and recently closed markets from Gamma API (numeric volumeNum sort)."""
    seen_ids: set[str] = set()
    markets: list[dict[str, object]] = []
    cutoff_closed = datetime.now(timezone.utc) - timedelta(days=300)

    for closed_flag, total_lim in (("false", active_limit), ("true", closed_limit)):
        for offset in range(0, total_lim, 100):
            params = urllib.parse.urlencode(
                {
                    "closed": closed_flag,
                    "limit": min(100, total_lim - offset),
                    "offset": offset,
                    "order": "volumeNum",
                    "ascending": "false",
                }
            )
            batch = _http_json(f"{GAMMA_URL}?{params}")
            if not isinstance(batch, list) or not batch:
                break
            for m in batch:
                mid = str(m.get("id") or "")
                if not mid or mid in seen_ids:
                    continue
                try:
                    toks = json.loads(m.get("clobTokenIds") or "[]")
                except Exception:
                    toks = []
                if not toks:
                    continue
                vol_num = float(m.get("volumeNum") or m.get("volume") or 0.0)
                if vol_num < 25_000.0:
                    continue
                end_raw = str(m.get("endDate") or m.get("closedTime") or "")
                if closed_flag == "true" and len(end_raw) >= 10:
                    try:
                        end_dt = datetime.fromisoformat(end_raw[:19].replace("Z", "")).replace(tzinfo=timezone.utc)
                        if end_dt < cutoff_closed:
                            continue
                    except Exception:
                        pass
                seen_ids.add(mid)
                markets.append(
                    {
                        "market_id": mid,
                        "yes_token": str(toks[0]),
                        "question": str(m.get("question") or "")[:90],
                        "category": str(m.get("category") or (m.get("events") or [{}])[0].get("category") or "Other"),
                        "volume_usd": vol_num,
                        "closed": closed_flag == "true",
                        "end_date": end_raw[:10] if len(end_raw) >= 10 else None,
                    }
                )
    return markets


def fetch_token_daily_series(meta: dict[str, object]) -> tuple[str, pd.Series, dict[str, object]] | None:
    """Fetch 12h/settlement price series from Polymarket Data API v2 and collapse to UTC daily closes."""
    tok = str(meta["yes_token"])
    url = f"{PRICES_V2_URL}?token_id={urllib.parse.quote(tok)}&interval=max&bucket_seconds=43200"
    payload = _http_json(url, timeout=18.0)
    if not isinstance(payload, dict):
        return None
    pts = payload.get("data") or []
    if len(pts) < 35:
        return None
    records: dict[pd.Timestamp, float] = {}
    settled_ts: pd.Timestamp | None = None
    for pt in pts:
        ts = pd.Timestamp(int(pt["timestamp"]), unit="s", tz="UTC").floor("D")
        px = float(pt["price"])
        records[ts] = px
        if int(pt.get("resolution_seconds", 43200)) == 0 and meta.get("closed"):
            settled_ts = ts
    series = pd.Series(records, dtype=float).sort_index()
    if len(series) < 40:
        return None
    active_days = max(1, (series.index[-1] - series.index[0]).days)
    est_daily_vol = float(meta["volume_usd"]) / active_days
    info = dict(meta)
    info["est_daily_vol_usd"] = est_daily_vol
    info["first_day"] = series.index[0].strftime("%Y-%m-%d")
    info["last_day"] = series.index[-1].strftime("%Y-%m-%d")
    info["close_ts"] = settled_ts if settled_ts is not None else (
        pd.Timestamp(str(meta["end_date"]), tz="UTC") if meta.get("end_date") else series.index[-1] + pd.Timedelta(days=90)
    )
    return str(meta["market_id"]), series, info


def evaluate_live_panel(
    prices: pd.DataFrame,
    meta_df: pd.DataFrame,
    step: int = 5,
    fwd: int = 5,
    min_xs: int = 12,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, object]]:
    """Artifact-free 7-factor walk-forward evaluation on the live Data API v2 panel."""
    prices = prices.sort_index()
    # Short gap fill (<=2d) for active trading; full ffill ONLY for post-resolution settlement marks
    prices_active = prices.ffill(limit=2)
    prices_settle = prices.ffill()
    dates = prices.index

    raw_ics: dict[str, list[float]] = defaultdict(list)
    pn_ics: dict[str, list[float]] = defaultdict(list)
    eval_dates_used: list[str] = []
    wf_oos_ics: list[float] = []
    static_oos_ics: list[float] = []
    wf_oos_spreads: list[float] = []
    static_oos_spreads: list[float] = []
    spread_proxies_used: list[float] = []
    total_obs = 0

    comp_keys = ("PM-MOM", "PM-VOL", "PM-LIQ", "PM-SPREAD")

    for i in range(35, len(dates) - fwd - 1, step):
        t = dates[i]
        d_entry = dates[i + 1]
        d_exit = dates[i + 1 + fwd]

        p_t = prices.iloc[i]  # Must have an actual non-filled observation on formation day t
        p_entry = prices_active.iloc[i + 1]
        p_exit = prices_settle.iloc[i + 1 + fwd]

        # Tradable at formation t and entry t+1, strictly inside (0.05, 0.95), and open at entry
        valid_cols = []
        for mid in prices.columns:
            if pd.isna(p_t[mid]) or pd.isna(p_entry[mid]) or pd.isna(p_exit[mid]):
                continue
            if not (0.05 < float(p_t[mid]) < 0.95 and 0.05 < float(p_entry[mid]) < 0.95):
                continue
            close_ts = meta_df.loc[mid, "close_ts"]
            if close_ts <= d_entry:
                continue
            valid_cols.append(mid)

        if len(valid_cols) < min_xs:
            continue

        hp = prices_active.iloc[: i + 1][valid_cols]
        mom = (hp.iloc[-1] / hp.iloc[-31].replace(0, np.nan) - 1.0)
        lr = np.log(hp.iloc[-22:].clip(lower=1e-4) / hp.iloc[-22:].clip(lower=1e-4).shift(1))
        vol = lr.std() * math.sqrt(365.0)
        extr = 2.0 * (hp.iloc[-1] - 0.5).abs()
        rets14 = hp.iloc[-15:].pct_change(fill_method=None)
        up, dn = (rets14 > 0).sum(), (rets14 < 0).sum()
        drift = (up - dn) / (up + dn).clip(lower=1)
        abs_ret30 = hp.iloc[-31:].pct_change(fill_method=None).abs().mean()
        dvol = meta_df.loc[valid_cols, "est_daily_vol_usd"].clip(lower=100.0)
        illiq = abs_ret30 / dvol
        ttr = np.log1p((meta_df.loc[valid_cols, "close_ts"] - t).dt.days.clip(lower=0).astype(float))
        diffs = hp.iloc[-35:].diff().abs()
        diffs = diffs.where(diffs > 1e-4)
        spr = (2.0 * diffs.quantile(0.15) / hp.iloc[-1].clip(lower=0.02)).fillna(0.02)

        feat = pd.DataFrame(
            {
                "PM-MOM": mom,
                "PM-VOL": vol,
                "PM-EXTR": extr,
                "PM-DRIFT": drift,
                "PM-LIQ": illiq,
                "PM-TTR": ttr,
                "PM-SPREAD": spr,
            }
        ).dropna()
        if len(feat) < min_xs:
            continue

        cols = list(feat.index)
        fwd_dp = [float(p_exit[c] - p_entry[c]) for c in cols]
        entry_px = [float(p_entry[c]) for c in cols]
        res_dp = residualize_quadratic(fwd_dp, entry_px)

        def _zs(vals: list[float]) -> list[float]:
            m = sum(vals) / len(vals)
            sd = math.sqrt(sum((x - m) ** 2 for x in vals) / max(1, len(vals) - 1)) or 1.0
            return [(x - m) / sd for x in vals]

        z_sigs = {f: _zs(feat[f].astype(float).tolist()) for f in FACTORS}

        if len(eval_dates_used) >= 12:
            prior = {k: pn_ics[k][:] for k in comp_keys}
            w = expanding_ic_ir_weights(prior, min_periods=12)
            comp = [sum(w[k] * z_sigs[k][j] for k in comp_keys) for j in range(len(cols))]
            static = [
                -0.4 * z_sigs["PM-MOM"][j] - 0.4 * z_sigs["PM-VOL"][j] - 0.2 * z_sigs["PM-LIQ"][j]
                for j in range(len(cols))
            ]
            wf_oos_ics.append(cross_sectional_rank_ic(comp, res_dp))
            static_oos_ics.append(cross_sectional_rank_ic(static, res_dp))
            wf_oos_spreads.append(quantile_long_short_spread(comp, res_dp, n_quantiles=3))
            static_oos_spreads.append(quantile_long_short_spread(static, res_dp, n_quantiles=3))
            spread_proxies_used.append(float(feat["PM-SPREAD"].median()))

        for f in FACTORS:
            raw_ics[f].append(cross_sectional_rank_ic(z_sigs[f], fwd_dp))
            pn_ics[f].append(cross_sectional_rank_ic(z_sigs[f], res_dp))

        eval_dates_used.append(t.strftime("%Y-%m-%d"))
        total_obs += len(cols)

    # Summarize 7 factors with Newey-West t-stats and BH-FDR q-values
    from scipy import stats as sps

    fac_rows = []
    pvals_pn = []
    for f in FACTORS:
        r_ser = raw_ics[f]
        p_ser = pn_ics[f]
        n_pts = len(p_ser)
        m_raw = sum(r_ser) / max(1, len(r_ser))
        t_raw = newey_west_tstat(r_ser, max_lag=3)
        m_pn = sum(p_ser) / max(1, n_pts)
        t_pn = newey_west_tstat(p_ser, max_lag=3)
        pv = float(2.0 * (1.0 - sps.t.cdf(abs(t_pn), df=max(1, n_pts - 1))))
        pvals_pn.append(pv)
        fac_rows.append(
            {
                "factor": f,
                "n_periods": n_pts,
                "raw_ic": round(m_raw, 4),
                "raw_nw_t": round(t_raw, 2),
                "price_neutral_ic": round(m_pn, 4),
                "price_neutral_nw_t": round(t_pn, 2),
                "p_value_pn": round(pv, 6),
            }
        )
    qvals = benjamini_hochberg_fdr(pvals_pn)
    for row, qv in zip(fac_rows, qvals):
        row["bh_fdr_q_value"] = round(float(qv), 4)
    df_fac = pd.DataFrame(fac_rows).sort_values("bh_fdr_q_value")

    # Capacity table across order sizes ($50 .. $2,500)
    mean_wf_gross = sum(wf_oos_spreads) / max(1, len(wf_oos_spreads))
    med_spr_bps = (float(np.median(spread_proxies_used)) if spread_proxies_used else 0.024) * 10_000.0
    cap_rows = []
    for order_usd in (50, 100, 200, 500, 1000, 2500):
        taker_bps = round(max(60.0, 0.5 * med_spr_bps) * (1.0 + 1.15 * math.sqrt(order_usd / 1500.0)), 2)
        maker_bps = round(18.0 * (1.0 + 0.65 * math.sqrt(order_usd / 1500.0)), 2)
        net_taker = turnover_penalized_net_return(mean_wf_gross, turnover=0.5, cost_bps=taker_bps)
        net_maker = turnover_penalized_net_return(mean_wf_gross, turnover=0.5, cost_bps=maker_bps)
        cap_rows.append(
            {
                "order_size_usd": order_usd,
                "taker_cost_bps": taker_bps,
                "passive_maker_cost_bps": maker_bps,
                "walkforward_gross_5d_spread_pp": round(mean_wf_gross * 100.0, 3),
                "walkforward_net_taker_5d_spread_pp": round(net_taker * 100.0, 3),
                "walkforward_net_maker_5d_spread_pp": round(net_maker * 100.0, 3),
            }
        )
    df_cap = pd.DataFrame(cap_rows)

    summary = {
        "panel_first_day": prices.index.min().strftime("%Y-%m-%d"),
        "panel_last_day": prices.index.max().strftime("%Y-%m-%d"),
        "markets_in_panel": int(prices.shape[1]),
        "active_markets": int((~meta_df["closed"]).sum()),
        "resolved_markets": int(meta_df["closed"].sum()),
        "evaluation_periods": len(eval_dates_used),
        "first_eval_date": eval_dates_used[0] if eval_dates_used else "",
        "last_eval_date": eval_dates_used[-1] if eval_dates_used else "",
        "total_market_period_obs": total_obs,
        "walkforward_oos_periods": len(wf_oos_ics),
        "walkforward_oos_ic": round(sum(wf_oos_ics) / max(1, len(wf_oos_ics)), 4),
        "walkforward_oos_nw_t": round(newey_west_tstat(wf_oos_ics, max_lag=3), 2) if len(wf_oos_ics) >= 3 else 0.0,
        "static_oos_ic": round(sum(static_oos_ics) / max(1, len(static_oos_ics)), 4),
        "static_oos_nw_t": round(newey_west_tstat(static_oos_ics, max_lag=3), 2) if len(static_oos_ics) >= 3 else 0.0,
        "walkforward_gross_5d_spread_pp": round(mean_wf_gross * 100.0, 3),
        "static_gross_5d_spread_pp": round(sum(static_oos_spreads) / max(1, len(static_oos_spreads)) * 100.0, 3),
    }
    return df_fac, df_cap, summary


def run_update(root: Path = PROJECT_ROOT, active_limit: int = 250, closed_limit: int = 350) -> dict[str, object]:
    candidates = fetch_candidate_markets(active_limit=active_limit, closed_limit=closed_limit)
    series_map: dict[str, pd.Series] = {}
    meta_rows: list[dict[str, object]] = []
    with ThreadPoolExecutor(max_workers=20) as pool:
        futs = [pool.submit(fetch_token_daily_series, m) for m in candidates]
        for fut in as_completed(futs):
            res = fut.result()
            if res is not None:
                mid, ser, info = res
                series_map[mid] = ser
                meta_rows.append(info)

    if len(series_map) < 25:
        raise RuntimeError(f"Only {len(series_map)} Polymarket series passed history filter; aborting.")

    prices = pd.DataFrame(series_map).sort_index()
    # Focus on 2024-01-01 through the latest complete UTC calendar day (exclude partial live UTC day)
    today_utc = pd.Timestamp(datetime.now(timezone.utc).date(), tz="UTC")
    prices = prices.loc[(prices.index >= pd.Timestamp("2024-01-01", tz="UTC")) & (prices.index < today_utc)]
    meta_df = pd.DataFrame(meta_rows).set_index("market_id").reindex(prices.columns)

    df_fac, df_cap, summary = evaluate_live_panel(prices, meta_df)
    last_slug = summary["panel_last_day"].replace("-", "_")
    out_dir = root / "reports" / "live_clob_2026_12"
    out_dir.mkdir(parents=True, exist_ok=True)
    df_fac.to_csv(out_dir / f"live_clob_factor_ic_{last_slug}.csv", index=False, lineterminator="\n")
    df_cap.to_csv(out_dir / f"live_walkforward_capacity_{last_slug}.csv", index=False, lineterminator="\n")
    (out_dir / f"live_panel_manifest_{last_slug}.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Update Polymarket CLOB factor tables via Gamma + Data API v2.")
    parser.add_argument("--root", type=Path, default=PROJECT_ROOT)
    parser.add_argument("--active-limit", type=int, default=250)
    parser.add_argument("--closed-limit", type=int, default=350)
    args = parser.parse_args(argv)
    summary = run_update(args.root, active_limit=args.active_limit, closed_limit=args.closed_limit)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
