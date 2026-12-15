"""美股寬度：MMTW（快）、S5FI（慢），TradingView 日線，每日更新、合併進 comprehensive。

Claude 2026-12-15 16:40 +08:00 新增。

| 欄位     | TradingView 代號 | 意思                                         | 圖上門檻線                                   |
|----------|------------------|----------------------------------------------|----------------------------------------------|
| us_mmtw  | INDEX:MMTW       | 全美股站上 20 日均線的家數比例（%）（快）     | 85 狂熱／75 貪婪／25 恐懼／15 投降           |
| us_s5fi  | INDEX:S5FI       | S&P 500 成分股站上 50 日均線的比例（%）（慢）  | 90 狂歡／70 貪婪／30 超賣／17.5 恐懼／5 投降 |

- 原始資料（開高低收）種子：data/us_seed_width_MMTW.csv（2002 起）、data/us_seed_width_S5FI.csv（2006 起）。
  2024-11 以前多數日子只有收盤（開高低收相同），圖表與綜合整理只用收盤。
- 每次更新只抓最近 RECENT_BARS 根覆寫，更早的由種子帶入。

用法（repo 根目錄）：
    python -m app.us_width                 # 補到最新（CI 每次 update 都跑）
    python -m app.us_width --rebuild-seed  # 整段重抓，重寫兩個種子 CSV

comprehensive 第 D 列（台股日期）放「D 之前最後一個美股交易日」的值，也就是台股開盤前看得到的那一晚。
"""
from __future__ import annotations

import bisect
import csv
import json
import sys
from pathlib import Path
from typing import Any

from .db import connect
from .scrapers.tradingview import fetch_bars

ROOT = Path(__file__).resolve().parent.parent
SYMBOLS = {"MMTW": "INDEX:MMTW", "S5FI": "INDEX:S5FI"}
RECENT_BARS = 300

SCHEMA = """
CREATE TABLE IF NOT EXISTS us_width (
    date TEXT NOT NULL,                -- 美東交易日
    symbol TEXT NOT NULL,              -- MMTW / S5FI
    open REAL, high REAL, low REAL, close REAL,
    PRIMARY KEY (date, symbol)
);
"""


def _seed_path(sym: str) -> Path:
    return ROOT / "data" / f"us_seed_width_{sym}.csv"


def ensure_table() -> None:
    with connect() as con:
        con.executescript(SCHEMA)


def _rows(sym: str, records) -> list[tuple]:
    return [(d, sym, float(o), float(h), float(lo), float(c)) for d, o, h, lo, c in records]


def load_seed() -> None:
    with connect() as con:
        for sym in SYMBOLS:
            p = _seed_path(sym)
            if not p.exists():
                continue
            with p.open(encoding="utf-8", newline="") as fh:
                recs = [(r["date"], r["open"], r["high"], r["low"], r["close"]) for r in csv.DictReader(fh)]
            con.executemany("INSERT OR IGNORE INTO us_width VALUES (?,?,?,?,?,?)", _rows(sym, recs))


def update() -> dict[str, Any]:
    ensure_table()
    load_seed()
    out: dict[str, Any] = {"errors": []}
    for sym, tv in SYMBOLS.items():
        try:
            df = fetch_bars(tv, RECENT_BARS)
            with connect() as con:
                con.executemany("INSERT OR REPLACE INTO us_width VALUES (?,?,?,?,?,?)",
                                _rows(sym, df.itertuples(name=None)))
            out[sym] = {"bars": len(df), "last": df.index[-1], "close": float(df.close.iloc[-1])}
        except Exception as e:  # noqa: BLE001
            out["errors"].append(f"{sym}: {e!r}")
    return out


US_WIDTH_KEYS = ("us_width_date", "us_mmtw", "us_s5fi")


def by_tw_date(tw_dates: list[str]) -> dict[str, dict[str, Any]]:
    """{台股日期: 該日開盤前最後一個美股交易日的 MMTW／S5FI 收盤}。表不存在時回空。"""
    try:
        with connect() as con:
            rows = con.execute("SELECT date, symbol, close FROM us_width ORDER BY date").fetchall()
    except Exception:  # noqa: BLE001
        return {}
    by_date: dict[str, dict[str, float]] = {}
    for d, sym, c in rows:
        by_date.setdefault(d, {})[sym] = c
    us_dates = sorted(by_date)
    out = {}
    for d in tw_dates:
        i = bisect.bisect_left(us_dates, d) - 1          # 嚴格早於 d
        if i < 0:
            continue
        ud = us_dates[i]
        v = by_date[ud]
        out[d] = {"us_width_date": ud, "us_mmtw": v.get("MMTW"), "us_s5fi": v.get("S5FI")}
    return out


def rebuild_seed() -> None:
    for sym, tv in SYMBOLS.items():
        df = fetch_bars(tv, 20000)
        with _seed_path(sym).open("w", encoding="utf-8", newline="\n") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["date", "open", "high", "low", "close"])
            for d, o, h, lo, c in df.itertuples(name=None):
                w.writerow([d, o, h, lo, c])
        print(sym, len(df), df.index[0], df.index[-1])


if __name__ == "__main__":
    if "--rebuild-seed" in sys.argv:
        rebuild_seed()
    else:
        print(json.dumps(update(), ensure_ascii=False))
