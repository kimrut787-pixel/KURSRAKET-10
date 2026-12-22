"""Private daily watchlist. Only derived indicators leave this module."""
from __future__ import annotations

import csv
import io
import json
import math
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from functools import lru_cache
from threading import Lock
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from kursraket.engine import REQUIRED, analyze

MAX_WATCH = 8
TICKER = re.compile(r"[A-Z0-9][A-Z0-9.-]{0,17}")
MARKETS = {"US": "America/New_York", "SE": "Europe/Stockholm"}
SOURCE = {"US": "Market History", "SE": "Twelve Data"}
# Striped locks avoid fetching the same benchmark once per worker on a cold start.
_LOCKS = [Lock() for _ in range(32)]


class DataError(ValueError):
    """Only these codes may cross the API boundary."""


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"(US|SE):[A-Z0-9][A-Z0-9.-]{0,17}", value):
        raise DataError("BAD_SYMBOL")
    return value.split(":")


def body_of(request):
    try:
        with urlopen(request, timeout=5) as response:
            data = response.read(256001)
        if len(data) > 256000:
            raise DataError("FORMAT")
        return data.decode("utf-8-sig")
    except HTTPError as exc:
        if exc.code in (401, 402, 403):
            raise DataError("ACCESS") from None
        if exc.code == 429:
            raise DataError("LIMIT") from None
        if exc.code in (400, 404, 422):
            raise DataError("NOT_FOUND") from None
        raise DataError("PROVIDER") from None
    except (TimeoutError, URLError, OSError):
        raise DataError("NETWORK") from None


def market_history(symbol):
    # The anonymous daily endpoint only. No account, paid query or checkout.
    request = Request(f"https://getmarkethistory.com/api/v1/bars/stocks/us/{symbol}/1d",
                      headers={"User-Agent": "Kursraket/1.0"})
    text = body_of(request)
    rows = []
    for line in text.splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("symbol") != symbol or row.get("is_gap"):
            raise DataError("MISMATCH")
        stamp = datetime.fromisoformat(row["timestamp"])
        if stamp.tzinfo is None:
            raise DataError("FORMAT")
        # A regular US daily bucket starts at midnight in New York.
        session = stamp.astimezone(ZoneInfo(MARKETS["US"])).date()
        rows.append(dict(row, date=session.isoformat()))
    return rows


def stockholm(symbol):
    key = os.getenv("TWELVE_DATA_API_KEY", "").strip()
    if not key:
        raise DataError("SE_KEY")
    query = urlencode({"symbol": symbol, "mic_code": "XSTO", "country": "Sweden",
                       "interval": "1day", "outputsize": 100, "adjust": "splits"})
    payload = json.loads(body_of(Request("https://api.twelvedata.com/time_series?" + query,
                                         headers={"Authorization": "apikey " + key})))
    if payload.get("status") == "error":
        code = str(payload.get("code"))
        raise DataError({"401": "ACCESS", "403": "ACCESS", "429": "LIMIT",
                         "400": "NOT_FOUND", "404": "NOT_FOUND"}.get(code, "PROVIDER"))
    meta = payload["meta"]
    if (meta["symbol"] != symbol or meta.get("mic_code") != "XSTO"
            or meta.get("currency") != "SEK" or meta.get("interval") != "1day"):
        raise DataError("MISMATCH")
    return [dict(row, date=row["datetime"]) for row in payload["values"]]


@lru_cache(maxsize=128)
def _load(market, symbol, slot):
    # slot is part of the cache key. Neither CSV nor credentials are cached.
    try:
        data = market_history(symbol) if market == "US" else stockholm(symbol)
        if not data:
            raise DataError("NOT_FOUND")
        return data
    except DataError:
        raise
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
        raise DataError("FORMAT") from None


def fetch(market, symbol):
    with _LOCKS[hash((market, symbol)) % len(_LOCKS)]:
        return _load(market, symbol, int(time.time() // 900))


def number(value):
    try:
        n = float(value)
    except (TypeError, ValueError, OverflowError):
        raise DataError("FORMAT") from None
    if isinstance(value, bool) or not math.isfinite(n) or not 0 < n <= 1e17 or n < 1e-10:
        raise DataError("FORMAT")
    return n


def sessions(rows, market, now, with_index=False):
    today = now.astimezone(ZoneInfo(MARKETS[market])).date()
    result = {}
    seen = set()
    for row in rows:
        try:
            day = date.fromisoformat(row["date"])
        except (ValueError, KeyError, TypeError):
            raise DataError("DATE") from None
        if day.isoformat() != row["date"] or day in seen or day > today or day.weekday() > 4:
            raise DataError("DATE")
        seen.add(day)
        # Exclude today's bars even after market close. No live or unfinished days.
        if day == today:
            continue
        bar = {k: number(row.get(k)) for k in ("open", "high", "low", "close", "volume")}
        if not bar["low"] <= min(bar["open"], bar["close"]) <= max(bar["open"], bar["close"]) <= bar["high"]:
            raise DataError("FORMAT")
        if with_index:
            bar["index_close"] = number(row.get("index_close"))
        result[day] = dict(bar, date=day.isoformat())
    return result


def summarize(ticker, bars, now, source, benchmark, historical=False):
    market, _ = identifier(ticker)
    if len(bars) < 30:
        raise DataError("SHORT")
    today = now.astimezone(ZoneInfo(MARKETS[market])).date()
    dates = [date.fromisoformat(b["date"]) for b in bars]
    if not historical and (today - dates[-1]).days > 4:
        raise DataError("STALE")
    if any((b - a).days > 6 for a, b in zip(dates[-30:-1], dates[-29:])):
        raise DataError("GAP")
    # Large discontinuities in unadjusted series can be corporate actions.
    if any(abs(b["open"] / a["close"] - 1) >= .45 for a, b in zip(bars[-30:-1], bars[-29:])):
        raise DataError("JUMP")
    latest = analyze(ticker, bars)
    signal = latest["signal"]
    m = latest["metrics"]
    close = bars[-1]["close"]
    # Flag a close back under the previous session's confirmed breakout level.
    if len(bars) >= 31:
        prior = analyze(ticker, bars[:-1])
        if prior["signal"] == "BREAKOUT" and close <= max(b["high"] for b in bars[-22:-2]):
            signal = "FAILED"
    series = []
    for i in range(max(20, len(bars) - 30), len(bars)):
        b, old = bars[i], bars[i - 20]
        strength = 100 * (b["close"] / old["close"] - b["index_close"] / old["index_close"])
        series.append([b["date"], round(strength, 2)])
    # Only return derived indicators. No raw quotes, OHLCV bars or price levels.
    result = {"id": ticker, "signal": signal, "date": latest["as_of"],
              "source": source, "benchmark": benchmark, "historical": historical,
              "volume": m["volume_ratio"], "distance": m["distance_from_resistance_pct"],
              "strength": m["relative_strength_20d_pct"], "volatility": m["daily_volatility_pct"],
              "series": series}
    stop = latest["invalidation"]
    if signal in ("BREAKOUT", "WATCH") and stop and 0 < stop < close:
        risk = (1 - stop / close) * 100
        result.update(risk=round(risk, 2), twoR=round(2 * risk, 2))
    return result


def online_one(ticker, now):
    market, symbol = identifier(ticker)
    benchmark = "EWD" if market == "SE" else ("QQQ" if symbol == "SPY" else "SPY")
    try:
        prices = sessions(fetch(market, symbol), market, now)
        index = sessions(fetch("US", benchmark), "US", now)
        dates = sorted(prices.keys() & index.keys())
        if not dates:
            raise DataError("SHORT")
        if dates[-1] != max(prices) or (market == "US" and dates[-1] != max(index)):
            raise DataError("UNALIGNED")
        if market == "US" and sorted(index)[-30:] != sorted(prices)[-30:]:
            raise DataError("GAP")
        bars = [dict(prices[d], index_close=index[d]["close"]) for d in dates]
        source = SOURCE[market] if market == "US" else "Twelve Data + Market History"
        return summarize(ticker, bars, now, source, benchmark)
    except DataError as err:
        return {"id": ticker, "error": str(err)}


def scan(tickers, now):
    if not isinstance(tickers, list) or not 1 <= len(tickers) <= MAX_WATCH:
        raise DataError("LIST")
    for item in tickers:
        identifier(item)
    if len(set(tickers)) != len(tickers):
        raise DataError("LIST")
    with ThreadPoolExecutor(max_workers=3) as pool:
        return list(pool.map(lambda item: online_one(item, now), tickers))


def from_csv(content, market, now):
    if market not in MARKETS or not isinstance(content, str) or len(content) > 200000:
        raise DataError("CSV")
    text = content.lstrip("\ufeff").strip()
    if not text:
        raise DataError("CSV")
    sep = ";" if ";" in text.splitlines()[0] else ","
    groups = {}
    try:
        reader = csv.DictReader(io.StringIO(text), delimiter=sep, strict=True)
        headers = [x.strip().lower() for x in reader.fieldnames or []]
        if len(headers) != len(set(headers)) or not set(REQUIRED).issubset(headers):
            raise DataError("CSV")
        reader.fieldnames = headers
        for row in reader:
            if None in row or None in row.values():
                raise DataError("CSV")
            ticker = market + ":" + row["symbol"].strip().upper()
            identifier(ticker)
            fields = {k: row[k].strip().replace(",", ".") for k in REQUIRED if k != "symbol"}
            groups.setdefault(ticker, []).append(fields)
            if len(groups) > MAX_WATCH or len(groups[ticker]) > 500:
                raise DataError("LIST")
    except csv.Error:
        raise DataError("CSV") from None
    if not groups:
        raise DataError("CSV")
    results = []
    for ticker, rows in groups.items():
        try:
            mapping = sessions(rows, market, now, with_index=True)
            bars = [mapping[d] for d in sorted(mapping)]
            results.append(summarize(ticker, bars, now, "CSV", "CSV-index", historical=True))
        except DataError as err:
            results.append({"id": ticker, "error": str(err)})
    return results
