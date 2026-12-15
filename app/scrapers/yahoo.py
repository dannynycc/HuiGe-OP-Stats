"""Yahoo Finance 日線（chart API，不需金鑰）。

Claude 2026-12-15 14:40 +08:00 新增：給 app/us_sentiment.py（美股恐懼貪婪自算）用。

回傳 DataFrame：index = 美東交易日（date），欄位 open/high/low/close/adjclose/volume。
"""
from __future__ import annotations

import time
from typing import Any
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pandas as pd
import requests

UA = {"User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                     "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36")}
URL = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}"


def fetch_chart(sym: str, start: str | None = None, range_: str = "2y", tries: int = 3) -> pd.DataFrame:
    params: dict[str, Any] = {"interval": "1d", "events": "div,split", "includeAdjustedClose": "true"}
    if start:
        params["period1"] = int(datetime.fromisoformat(start).replace(tzinfo=timezone.utc).timestamp())
        params["period2"] = int(time.time())
    else:
        params["range"] = range_
    last = None
    for i in range(tries):
        try:
            r = requests.get(URL.format(sym=sym), params=params, headers=UA, timeout=30)
            if r.status_code == 429:
                raise RuntimeError("429 rate limited")
            r.raise_for_status()
            res = r.json()["chart"]["result"][0]
            ts = res.get("timestamp") or []
            q = res["indicators"]["quote"][0]
            adj = (res["indicators"].get("adjclose") or [{}])[0].get("adjclose") or q["close"]
            tz = res["meta"].get("exchangeTimezoneName", "America/New_York")
            idx = pd.to_datetime(ts, unit="s", utc=True).tz_convert(tz).date
            df = pd.DataFrame({"open": q["open"], "high": q["high"], "low": q["low"],
                               "close": q["close"], "adjclose": adj, "volume": q["volume"]},
                              index=pd.Index(idx, name="date"))
            df = df[~df.index.duplicated(keep="last")].dropna(subset=["close"])
            return df
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"yahoo {sym} failed: {last!r}")


def fetch_many(syms: list[str], range_: str = "2y", start: str | None = None,
               workers: int = 6) -> tuple[dict[str, pd.DataFrame], list[str]]:
    """平行抓多檔；回傳 ({sym: df}, [失敗的 sym])。"""
    out: dict[str, pd.DataFrame] = {}
    bad: list[str] = []

    def one(s: str):
        try:
            return s, fetch_chart(s, start=start, range_=range_)
        except Exception:  # noqa: BLE001
            return s, None

    with ThreadPoolExecutor(workers) as ex:
        for s, df in ex.map(one, syms):
            if df is None or df.empty:
                bad.append(s)
            else:
                out[s] = df
    return out, bad
