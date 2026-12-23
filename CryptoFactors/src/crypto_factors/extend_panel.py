"""Extend the local daily panel from public Binance Vision and OKX files.

The raw archives and the daily panel stay in the gitignored cache. A small
manifest of source URLs, checksums and the data end date is written for the
commit. The newest month is the newest month whose BTCUSDT perpetual 1-minute
archive is already published, so an incomplete month is not added. Symbols that
are not already in the panel are not added.

OKX funding history from the public endpoint is shorter than the candle
history. Missing days stay missing. They are not forward-filled.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections.abc import Iterable
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from crypto_factors.binance_pipeline import UNIVERSE as SPOT_UNIVERSE
from crypto_factors.binance_pipeline import COLS, day_features

SPOT = "https://data.binance.vision/data/spot"
FUTURES = "https://data.binance.vision/data/futures/um"
OKX = "https://www.okx.com"
USER_AGENT = "open-economic-quant-research/0.1 (public market data; no key)"
HASH_RE = re.compile(r"\b[0-9a-fA-F]{64}\b")
SPOT_SET = set(SPOT_UNIVERSE)
PANEL_END_PROBE = "BTCUSDT"


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def default_panel_root() -> Path:
    return repo_root() / ".cache" / "hf-crypto-factors" / "legacy" / "crypto_micro"


def default_raw_root() -> Path:
    return repo_root() / ".cache" / "crypto-factors-public" / "raw"


def default_manifest() -> Path:
    return repo_root() / "CryptoFactors" / "reports" / "corrected_cost" / "panel_manifest.json"


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def parse_checksum(text: str) -> str | None:
    match = HASH_RE.search(text)
    return match.group(0).lower() if match else None


def month_end(year: int, month: int) -> date:
    if month == 12:
        return date(year + 1, 1, 1) - timedelta(days=1)
    return date(year, month + 1, 1) - timedelta(days=1)


def next_month(year: int, month: int) -> tuple[int, int]:
    if month == 12:
        return year + 1, 1
    return year, month + 1


def months_covering(start: date, end: date) -> list[tuple[int, int]]:
    """Calendar months that overlap the inclusive interval."""
    if start > end:
        return []
    year, month = start.year, start.month
    found: list[tuple[int, int]] = []
    while date(year, month, 1) <= end:
        found.append((year, month))
        year, month = next_month(year, month)
    return found


def kline_url(symbol: str, year: int, month: int) -> str:
    base = SPOT if symbol in SPOT_SET else FUTURES
    return f"{base}/monthly/klines/{symbol}/1m/{symbol}-1m-{year:04d}-{month:02d}.zip"


def daily_kline_url(symbol: str, day: date) -> str:
    base = SPOT if symbol in SPOT_SET else FUTURES
    return f"{base}/daily/klines/{symbol}/1m/{symbol}-1m-{day:%Y-%m-%d}.zip"


def funding_url(symbol: str, year: int, month: int) -> str:
    return (
        f"{FUTURES}/monthly/fundingRate/{symbol}/"
        f"{symbol}-fundingRate-{year:04d}-{month:02d}.zip"
    )


def metrics_url(symbol: str, day: date) -> str:
    return f"{FUTURES}/daily/metrics/{symbol}/{symbol}-metrics-{day:%Y-%m-%d}.zip"


class Limiter:
    """A process-wide gap between HTTP calls."""

    def __init__(self, min_interval: float) -> None:
        self.min_interval = min_interval
        self._lock = threading.Lock()
        self._next = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            if now < self._next:
                time.sleep(self._next - now)
            self._next = time.monotonic() + self.min_interval


class PublicClient:
    def __init__(self, limiter: Limiter, retries: int = 4) -> None:
        self.limiter = limiter
        self.retries = retries

    def get(self, url: str, timeout: float = 60) -> bytes | None:
        """Return the body. A 404 is None. Other failures raise after retries."""
        last: Exception | None = None
        for attempt in range(self.retries):
            self.limiter.wait()
            request = urllib.request.Request(
                url,
                headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
            )
            try:
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    return response.read()
            except urllib.error.HTTPError as exc:
                if exc.code == 404:
                    return None
                last = exc
                time.sleep(min(8, 2**attempt))
            except Exception as exc:
                last = exc
                time.sleep(min(8, 2**attempt))
        raise RuntimeError(f"download failed for {url}: {last}")

    def exists(self, url: str) -> bool:
        self.limiter.wait()
        request = urllib.request.Request(
            url,
            method="HEAD",
            headers={"User-Agent": USER_AGENT},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return 200 <= response.status < 300
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return False
            body = self.get(url)
            return body is not None
        except Exception:
            body = self.get(url)
            return body is not None


def raw_path(raw_root: Path, url: str) -> Path:
    marker = "/data/"
    if "data.binance.vision" in url and marker in url:
        relative = url.split(marker, 1)[1]
        return raw_root / "binance" / relative
    if url.startswith(OKX):
        digest = sha256_bytes(url.encode("utf-8"))[:16]
        return raw_root / "okx" / f"{digest}.json"
    raise ValueError(f"unsupported url host in {url}")


def store_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".partial")
    temporary.write_bytes(payload)
    temporary.replace(path)


def fetch_verified(client: PublicClient, raw_root: Path, url: str) -> tuple[bytes, str] | None:
    """Download a file, or reuse a stored copy whose checksum still matches."""
    path = raw_path(raw_root, url)
    checksum_body = client.get(url + ".CHECKSUM") if "data.binance.vision" in url else None
    expected = parse_checksum(checksum_body.decode("utf-8", "replace")) if checksum_body else None
    if path.is_file():
        current = sha256_file(path)
        if expected is None or current == expected:
            return path.read_bytes(), current
    payload = client.get(url)
    if payload is None:
        return None
    if not payload.startswith(b"PK") and "data.binance.vision" in url:
        raise RuntimeError(f"{url} is not a zip archive")
    actual = sha256_bytes(payload)
    if expected is not None and actual != expected:
        raise RuntimeError(f"checksum mismatch for {url}")
    store_bytes(path, payload)
    return payload, actual


def record(url: str, digest: str, size: int, role: str) -> dict[str, object]:
    return {"url": url, "sha256": digest, "bytes": size, "role": role}


def unzip_csv(payload: bytes, header: str | None) -> pd.DataFrame:
    archive = zipfile.ZipFile(io.BytesIO(payload))
    name = archive.namelist()[0]
    if header == "none":
        return pd.read_csv(archive.open(name), header=None)
    return pd.read_csv(archive.open(name))


def parse_klines(payload: bytes) -> pd.DataFrame:
    frame = unzip_csv(payload, "none")
    if str(frame.iloc[0, 0]).startswith("open"):
        frame = frame.iloc[1:].reset_index(drop=True)
    frame = frame.iloc[:, :12]
    frame.columns = COLS
    for column in ["o", "h", "l", "c", "v", "qv", "tbb", "tbq", "n"]:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    opened = pd.to_numeric(frame["ot"], errors="coerce").astype("int64")
    if int(opened.iloc[0]) > 10**15:
        opened = opened // 1000
    frame["dt"] = pd.to_datetime(opened, unit="ms", utc=True)
    return frame.dropna(subset=["c", "v"])


def kline_rows(payload: bytes, symbol: str, first: date, last: date) -> list[dict[str, object]]:
    frame = parse_klines(payload)
    frame["day"] = frame["dt"].dt.floor("D")
    rows: list[dict[str, object]] = []
    for day, group in frame.groupby("day"):
        day_stamp = pd.Timestamp(day)
        day_date = day_stamp.tz_convert("UTC").date() if day_stamp.tzinfo else day_stamp.date()
        if day_date < first or day_date > last:
            continue
        features = day_features(group)
        if not features:
            continue
        features["day"] = pd.Timestamp(day_date, tz="UTC")
        features["sym"] = symbol
        rows.append(features)
    return rows


def parse_funding(payload: bytes, symbol: str, first: date, last: date) -> pd.DataFrame:
    frame = unzip_csv(payload, "infer")
    frame["calc_time"] = pd.to_numeric(frame["calc_time"], errors="coerce")
    frame["last_funding_rate"] = pd.to_numeric(frame["last_funding_rate"], errors="coerce")
    stamps = frame["calc_time"]
    unit = "us" if float(stamps.dropna().iloc[0]) > 10**15 else "ms"
    frame["day"] = pd.to_datetime(stamps, unit=unit, utc=True).dt.floor("D")
    grouped = (
        frame.groupby("day")["last_funding_rate"]
        .agg(FUND_sum="sum", FUND_mean="mean", FUND_n="count")
        .reset_index()
    )
    grouped["day"] = pd.to_datetime(grouped["day"], utc=True)
    keep = grouped["day"].dt.date.between(first, last)
    grouped = grouped.loc[keep].copy()
    grouped["sym"] = symbol
    grouped["FUND_src"] = "vision"
    return grouped


def parse_metrics(payload: bytes, symbol: str, day: date) -> dict[str, object] | None:
    frame = unzip_csv(payload, "infer")
    if frame.empty:
        return None
    opened = pd.to_numeric(frame["sum_open_interest_value"], errors="coerce")
    if opened.dropna().empty:
        return None
    return {
        "day": pd.Timestamp(day, tz="UTC"),
        "OI_close": float(opened.iloc[-1]),
        "OI_mean": float(opened.mean()),
        "GLS": float(pd.to_numeric(frame["count_long_short_ratio"], errors="coerce").mean()),
        "TLS": float(pd.to_numeric(frame["sum_toptrader_long_short_ratio"], errors="coerce").mean()),
        "TKLS": float(pd.to_numeric(frame["sum_taker_long_short_vol_ratio"], errors="coerce").mean()),
        "sym": symbol,
    }


def last_day(path: Path) -> date | None:
    if not path.is_file():
        return None
    frame = pd.read_parquet(path, columns=["day"])
    if frame.empty:
        return None
    stamps = pd.to_datetime(frame["day"], utc=True)
    return stamps.max().date()


def append_frame(path: Path, frame: pd.DataFrame) -> int:
    """Append rows and keep the last copy of each symbol-day. Return rows added."""
    if frame.empty:
        return 0
    if path.is_file():
        old = pd.read_parquet(path)
        before = len(old)
        combined = pd.concat([old, frame], ignore_index=True)
    else:
        before = 0
        combined = frame
    combined["day"] = pd.to_datetime(combined["day"], utc=True)
    combined = (
        combined.drop_duplicates(subset=["sym", "day"], keep="last")
        .sort_values(["sym", "day"])
        .reset_index(drop=True)
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".partial")
    combined.to_parquet(temporary, index=False)
    temporary.replace(path)
    return max(0, len(combined) - before)


def cached_symbols(directory: Path) -> list[str]:
    return sorted(path.stem for path in directory.glob("*.parquet"))


def latest_complete_month(client: PublicClient, not_before: date) -> date:
    """Last day of the newest published BTCUSDT perpetual monthly kline archive."""
    year, month = not_before.year, not_before.month
    found: tuple[int, int] | None = None
    for _ in range(24):
        url = f"{FUTURES}/monthly/klines/{PANEL_END_PROBE}/1m/{PANEL_END_PROBE}-1m-{year:04d}-{month:02d}.zip"
        if not client.exists(url):
            break
        found = (year, month)
        year, month = next_month(year, month)
    if found is None:
        raise SystemExit(f"no monthly BTCUSDT kline archive on or after {not_before}")
    return month_end(*found)


def latest_daily_archive(client: PublicClient, after_month_end: date, max_days: int = 35) -> date:
    """Newest day after ``after_month_end`` with spot+futures BTCUSDT daily kline and metrics dumps."""
    found = after_month_end
    probe_day = after_month_end + timedelta(days=1)
    for _ in range(max_days):
        spot_ok = client.exists(f"{SPOT}/daily/klines/{PANEL_END_PROBE}/1m/{PANEL_END_PROBE}-1m-{probe_day:%Y-%m-%d}.zip")
        fut_ok = client.exists(f"{FUTURES}/daily/klines/{PANEL_END_PROBE}/1m/{PANEL_END_PROBE}-1m-{probe_day:%Y-%m-%d}.zip")
        met_ok = client.exists(metrics_url(PANEL_END_PROBE, probe_day))
        if not (spot_ok and fut_ok and met_ok):
            break
        found = probe_day
        probe_day += timedelta(days=1)
    return found


def close_on(payload: bytes, day: date) -> float | None:
    frame = parse_klines(payload)
    frame["day"] = frame["dt"].dt.floor("D")
    matched = frame.loc[frame["day"].dt.date == day, "c"]
    if matched.empty:
        return None
    return float(matched.iloc[-1])


def require_same_source(client: PublicClient, raw_root: Path, panel_root: Path) -> None:
    """Stop if the August archive is not the same market as the cached BTC close."""
    symbol = "BTCUSDT"
    check_day = date(2026, 8, 15)
    cached = pd.read_parquet(panel_root / "data_binance" / f"{symbol}.parquet", columns=["day", "close"])
    stamps = pd.to_datetime(cached["day"], utc=True)
    row = cached.loc[stamps.dt.date == check_day, "close"]
    if row.empty:
        raise SystemExit("cached BTCUSDT panel has no 2026-08-15 close to check the source")
    cached_close = float(row.iloc[-1])
    url = kline_url(symbol, 2026, 8)
    fetched = fetch_verified(client, raw_root, url)
    if fetched is None:
        raise SystemExit(f"missing source archive {url}")
    fresh = close_on(fetched[0], check_day)
    if fresh is None or abs(fresh - cached_close) / max(abs(cached_close), 1.0) > 1e-6:
        raise SystemExit(
            "BTCUSDT 2026-08-15 close in the cached panel does not match the public "
            f"spot monthly archive ({cached_close} vs {fresh}). Refusing to extend."
        )


def _pool(symbols: list[str], worker, workers: int) -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(worker, symbol): symbol for symbol in symbols}
        for future in as_completed(futures):
            symbol = futures[future]
            try:
                records.extend(future.result())
            except Exception as exc:
                raise RuntimeError(f"{symbol} failed: {exc}") from exc
    return records


def extend_klines(
    client: PublicClient,
    raw_root: Path,
    panel_root: Path,
    end: date,
    workers: int,
) -> list[dict[str, object]]:
    directory = panel_root / "data_binance"

    def one(symbol: str) -> list[dict[str, object]]:
        path = directory / f"{symbol}.parquet"
        previous = last_day(path)
        if previous is None or previous >= end:
            return []
        found: list[dict[str, object]] = []
        rows: list[dict[str, object]] = []
        start_day = previous + timedelta(days=1)
        for year, month in months_covering(start_day, end):
            m_first = date(year, month, 1)
            m_last = month_end(year, month)
            url = kline_url(symbol, year, month)
            fetched = fetch_verified(client, raw_root, url) if m_last <= end else None
            if fetched is not None:
                payload, digest = fetched
                found.append(record(url, digest, len(payload), "binance_kline"))
                rows.extend(kline_rows(payload, symbol, start_day, end))
                continue
            day_cursor = max(m_first, start_day)
            day_stop = min(m_last, end)
            while day_cursor <= day_stop:
                d_url = daily_kline_url(symbol, day_cursor)
                d_fetched = fetch_verified(client, raw_root, d_url)
                if d_fetched is not None:
                    d_payload, d_digest = d_fetched
                    found.append(record(d_url, d_digest, len(d_payload), "binance_kline_daily"))
                    rows.extend(kline_rows(d_payload, symbol, day_cursor, day_cursor))
                day_cursor += timedelta(days=1)
        added = append_frame(path, pd.DataFrame(rows))
        print(f"kline {symbol} +{added}d -> {last_day(path)}")
        return found

    return _pool(cached_symbols(directory), one, workers)


def extend_funding(
    client: PublicClient,
    raw_root: Path,
    panel_root: Path,
    end: date,
    workers: int,
) -> list[dict[str, object]]:
    directory = panel_root / "data_perp" / "funding"

    def one(symbol: str) -> list[dict[str, object]]:
        path = directory / f"{symbol}.parquet"
        previous = last_day(path)
        if previous is None or previous >= end:
            return []
        found: list[dict[str, object]] = []
        frames = []
        for year, month in months_covering(previous + timedelta(days=1), end):
            url = funding_url(symbol, year, month)
            fetched = fetch_verified(client, raw_root, url)
            if fetched is None:
                continue
            payload, digest = fetched
            found.append(record(url, digest, len(payload), "binance_funding"))
            frames.append(parse_funding(payload, symbol, previous + timedelta(days=1), end))
        added = append_frame(path, pd.concat(frames, ignore_index=True) if frames else pd.DataFrame())
        print(f"funding {symbol} +{added}d -> {last_day(path)}")
        return found

    return _pool(cached_symbols(directory), one, workers)


def extend_open_interest(
    client: PublicClient,
    raw_root: Path,
    panel_root: Path,
    end: date,
    workers: int,
) -> list[dict[str, object]]:
    directory = panel_root / "data_perp" / "oi"

    def one(symbol: str) -> list[dict[str, object]]:
        path = directory / f"{symbol}.parquet"
        previous = last_day(path)
        if previous is None or previous >= end:
            return []
        found: list[dict[str, object]] = []
        rows = []
        day = previous + timedelta(days=1)
        while day <= end:
            url = metrics_url(symbol, day)
            fetched = fetch_verified(client, raw_root, url)
            if fetched is not None:
                payload, digest = fetched
                found.append(record(url, digest, len(payload), "binance_metrics"))
                parsed = parse_metrics(payload, symbol, day)
                if parsed is not None:
                    rows.append(parsed)
            day += timedelta(days=1)
        added = append_frame(path, pd.DataFrame(rows))
        print(f"oi {symbol} +{added}d -> {last_day(path)}")
        return found

    return _pool(cached_symbols(directory), one, workers)


def _okx_json(client: PublicClient, url: str) -> dict[str, object] | None:
    payload = client.get(url)
    if payload is None:
        return None
    parsed = json.loads(payload.decode("utf-8"))
    if str(parsed.get("code")) != "0":
        return None
    return parsed


def okx_pages(client: PublicClient, raw_root: Path, url: str, oldest_needed: date) -> tuple[list[dict], list[dict[str, object]]]:
    """Page backward until ``oldest_needed``. Each response is stored and hashed."""
    rows: list[dict] = []
    records: list[dict[str, object]] = []
    after: str | None = None
    seen: set[str] = set()
    while True:
        page_url = url if after is None else f"{url}&after={after}"
        payload = client.get(page_url)
        if payload is None:
            break
        parsed = json.loads(payload.decode("utf-8"))
        if str(parsed.get("code")) != "0":
            break
        store_bytes(raw_path(raw_root, page_url), payload)
        records.append(record(page_url, sha256_bytes(payload), len(payload), "okx"))
        page = parsed.get("data") or []
        if not page:
            break
        rows.extend(page)
        oldest = _page_oldest(page)
        if oldest is None or oldest in seen:
            break
        seen.add(oldest)
        after = oldest
        oldest_day = datetime.fromtimestamp(int(oldest) / 1000, timezone.utc).date()
        if oldest_day <= oldest_needed:
            break
    return rows, records


def _page_oldest(page: list) -> str | None:
    stamps = []
    for item in page:
        if isinstance(item, dict):
            stamps.append(int(item["fundingTime"]))
        else:
            stamps.append(int(item[0]))
    if not stamps:
        return None
    return str(min(stamps))


def extend_okx(
    client: PublicClient,
    raw_root: Path,
    panel_root: Path,
    end: date,
) -> tuple[list[dict[str, object]], list[str]]:
    path = panel_root / "data_okx" / "okx_panel.parquet"
    if not path.is_file():
        return [], ["OKX panel is not in the local cache, so it was not extended."]
    panel = pd.read_parquet(path)
    panel["day"] = pd.to_datetime(panel["day"], utc=True)
    notes: list[str] = []
    records: list[dict[str, object]] = []
    new_frames = [panel]
    funding_starts: list[date] = []
    for symbol in sorted(panel["sym"].unique()):
        current = panel.loc[panel["sym"] == symbol]
        previous = current["day"].max().date()
        if previous >= end:
            continue
        candle_url = f"{OKX}/api/v5/market/history-candles?instId={symbol}-USDT&bar=1Dutc&limit=100"
        candles, candle_records = okx_pages(client, raw_root, candle_url, previous)
        records.extend(candle_records)
        candle_rows = []
        for item in candles:
            stamp = pd.to_datetime(int(item[0]), unit="ms", utc=True).floor("D")
            if len(item) > 8 and str(item[8]) == "0":
                continue
            day = stamp.date()
            if day <= previous or day > end:
                continue
            candle_rows.append(
                {
                    "day": stamp,
                    "sym": symbol,
                    "o": float(item[1]),
                    "h": float(item[2]),
                    "l": float(item[3]),
                    "c": float(item[4]),
                    "v": float(item[5]),
                    "FUND_sum": float("nan"),
                }
            )
        fund_url = f"{OKX}/api/v5/public/funding-rate-history?instId={symbol}-USDT-SWAP&limit=100"
        funding, fund_records = okx_pages(client, raw_root, fund_url, previous)
        records.extend(fund_records)
        daily: dict[pd.Timestamp, float] = {}
        fund_days: list[date] = []
        seen_funding: set[int] = set()
        for item in funding:
            funding_time = int(item["fundingTime"])
            if funding_time in seen_funding:
                continue
            seen_funding.add(funding_time)
            stamp = pd.to_datetime(funding_time, unit="ms", utc=True).floor("D")
            day = stamp.date()
            fund_days.append(day)
            if day <= previous or day > end:
                continue
            rate = item.get("fundingRate")
            daily[stamp] = daily.get(stamp, 0.0) + (float(rate) if rate not in (None, "") else 0.0)
        if fund_days:
            funding_starts.append(min(fund_days))
        if candle_rows:
            fresh = pd.DataFrame(candle_rows)
            fresh["FUND_sum"] = fresh["day"].map(daily)
            new_frames.append(fresh)
        print(f"okx {symbol} candles+{len(candle_rows)} funding_days+{len(daily)}")
    combined = pd.concat(new_frames, ignore_index=True)
    combined["day"] = pd.to_datetime(combined["day"], utc=True)
    combined = (
        combined.drop_duplicates(subset=["sym", "day"], keep="last")
        .sort_values(["sym", "day"])
        .reset_index(drop=True)
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".partial")
    combined.to_parquet(temporary, index=False)
    temporary.replace(path)
    if funding_starts:
        earliest = min(funding_starts)
        notes.append(
            "OKX public funding-rate-history earliest returned day is "
            f"{earliest.isoformat()}. Earlier missing days were left empty and were not forward-filled."
        )
    return records, notes


def panel_inventory(panel_root: Path) -> list[dict[str, object]]:
    rows = []
    for path in sorted(panel_root.rglob("*.parquet")):
        frame = pd.read_parquet(path, columns=["day"])
        stamps = pd.to_datetime(frame["day"], utc=True)
        relative = path.relative_to(panel_root).as_posix()
        rows.append(
            {
                "name": relative,
                "sha256": sha256_file(path),
                "bytes": path.stat().st_size,
                "rows": int(len(frame)),
                "last_day": stamps.max().date().isoformat() if len(frame) else None,
            }
        )
    return rows


def directory_last(directory: Path) -> str | None:
    dates = [last_day(path) for path in directory.glob("*.parquet")]
    dates = [item for item in dates if item is not None]
    return max(dates).isoformat() if dates else None


def write_manifest(
    path: Path,
    end: date,
    files: Iterable[dict[str, object]],
    panel_root: Path,
    notes: list[str],
) -> None:
    unique: dict[str, dict[str, object]] = {}
    if path.is_file():
        try:
            prior = json.loads(path.read_text(encoding="utf-8"))
            for item in prior.get("sources", []):
                if isinstance(item, dict) and "url" in item:
                    unique[str(item["url"])] = item
        except Exception:
            pass
    for item in files:
        unique[str(item["url"])] = item
    payload = {
        "data_end_date": end.isoformat(),
        "kline_last_day": directory_last(panel_root / "data_binance"),
        "funding_last_day": directory_last(panel_root / "data_perp" / "funding"),
        "oi_last_day": directory_last(panel_root / "data_perp" / "oi"),
        "okx_last_day": directory_last(panel_root / "data_okx"),
        "sources": [unique[key] for key in sorted(unique)],
        "panel_files": panel_inventory(panel_root),
        "notes": notes,
    }
    text = json.dumps(payload, indent=2, sort_keys=False) + "\n"
    if any(token in text for token in (":\\", "Users/", "/Users/")):
        raise SystemExit("manifest contains a local path and was not written")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extend the CryptoFactors panel from public archives.")
    parser.add_argument("--panel-root", type=Path, default=default_panel_root())
    parser.add_argument("--raw-root", type=Path, default=default_raw_root())
    parser.add_argument("--manifest", type=Path, default=default_manifest())
    parser.add_argument("--min-interval", type=float, default=0.12)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--include-daily", action="store_true", help="Extend beyond the latest complete month using verified daily archives and confirmed OKX UTC bars.")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args(argv)
    panel_root = args.panel_root
    for relative in ("data_binance", "data_perp/funding", "data_perp/oi"):
        path = panel_root.joinpath(*relative.split("/"))
        if not path.is_dir() or not any(path.glob("*.parquet")):
            raise SystemExit(f"panel directory is missing or empty: {relative}")
    client = PublicClient(Limiter(args.min_interval))
    require_same_source(client, args.raw_root, panel_root)
    cached_end = last_day(panel_root / "data_binance" / "BTCUSDT.parquet")
    if cached_end is None:
        raise SystemExit("BTCUSDT kline cache has no days")
    monthly_end = latest_complete_month(client, min(cached_end, date(cached_end.year, cached_end.month, 1)))
    end = latest_daily_archive(client, monthly_end) if args.include_daily else monthly_end
    okx_end = (end + timedelta(days=1)) if args.include_daily else end
    print(f"public panel end date {end.isoformat()} (monthly_end={monthly_end.isoformat()}, okx_end={okx_end.isoformat()})")
    if args.check_only:
        return 0
    files: list[dict[str, object]] = []
    files.extend(extend_klines(client, args.raw_root, panel_root, end, args.workers))
    files.extend(extend_funding(client, args.raw_root, panel_root, monthly_end, args.workers))
    files.extend(extend_open_interest(client, args.raw_root, panel_root, end, args.workers))
    okx_files, notes = extend_okx(client, args.raw_root, panel_root, okx_end)
    files.extend(okx_files)
    if args.include_daily and end > monthly_end:
        notes.append(
            f"Binance Vision daily klines and OI metrics extended through {end.isoformat()}; "
            f"Binance Vision fundingRate is monthly-only and ends {monthly_end.isoformat()} (never imputed)."
        )
    notes.insert(
        0,
        "Binance Vision monthly klines and funding, and daily metrics, plus OKX public candle and funding-rate history. No API key.",
    )
    write_manifest(args.manifest, end, files, panel_root, notes)
    print(f"wrote manifest entries {len({item['url'] for item in files})}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
