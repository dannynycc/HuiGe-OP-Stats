"""每日振幅 + 台指 VIX：建表、載入種子、抓最新月份、提供給 comprehensive 合併。

Claude 2026-12-15 10:10 +08:00 新增。

用法（repo 根目錄）：
    python -m app.market_amp            # 補到最新（CI 每次 update 都跑）
    python -m app.market_amp --rebuild-seed   # 由 DB 重新匯出 data/market_seed_*.csv

資料表：
- index_ohlc(date, twii_open/high/low/close, tpex_open/high/low/close, vix, vix_source)
- tx_night(label_date, contract, open_, high, low, close, ref)  ← label_date = 期交所記法（收盤那天）

振幅定義：
- 點數 = 最高 − 最低
- % = 點數 ÷ 參考價。指數用前一交易日收盤；夜盤用期交所「收盤價 − 漲跌價」（前一日結算價）。
- comprehensive 第 D 列的夜盤 = D 日 15:00 開、隔天 05:00 收的那一場
  （= 期交所 label 在 D 之後的第一場），與本 repo「T 日夜盤 = T 15:00 ~ T+1 05:00」一致。
"""
from __future__ import annotations

import bisect
import csv
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .db import connect
from .scrapers import market

ROOT = Path(__file__).resolve().parent.parent
SEED_INDEX = ROOT / "data" / "market_seed_index.csv"
SEED_NIGHT = ROOT / "data" / "market_seed_night.csv"
TPE = timezone(timedelta(hours=8))

SCHEMA = """
CREATE TABLE IF NOT EXISTS index_ohlc (
    date TEXT PRIMARY KEY,
    twii_open REAL, twii_high REAL, twii_low REAL, twii_close REAL,
    tpex_open REAL, tpex_high REAL, tpex_low REAL, tpex_close REAL,
    vix REAL,
    vix_source TEXT                   -- 'taifex' (期交所 log2data) / 'xq' (早期歷史)
);
CREATE TABLE IF NOT EXISTS tx_night (
    label_date TEXT PRIMARY KEY,      -- 期交所記法：夜盤收盤那天
    contract TEXT,                    -- 近月 YYYYMM
    open_ REAL, high REAL, low REAL, close REAL,
    ref REAL                          -- 收盤價 − 漲跌價 = 前一日結算價
);
"""

IDX_COLS = ["date", "twii_open", "twii_high", "twii_low", "twii_close",
            "tpex_open", "tpex_high", "tpex_low", "tpex_close", "vix", "vix_source"]
NIGHT_COLS = ["label_date", "contract", "open_", "high", "low", "close", "ref"]


def ensure_tables() -> None:
    with connect() as con:
        con.executescript(SCHEMA)


def _f(v: str) -> Any:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except ValueError:
        return v


def load_seed() -> None:
    """種子 CSV → DB（INSERT OR IGNORE：DB 已有的日期不覆蓋）。"""
    with connect() as con:
        for path, table, cols in ((SEED_INDEX, "index_ohlc", IDX_COLS),
                                  (SEED_NIGHT, "tx_night", NIGHT_COLS)):
            if not path.exists():
                continue
            with path.open(encoding="utf-8", newline="") as fh:
                rows = [[_f(r[c]) if c not in ("date", "label_date", "contract", "vix_source") else (r[c] or None)
                         for c in cols] for r in csv.DictReader(fh)]
            con.executemany(
                f"INSERT OR IGNORE INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                rows)


def _months_to_fetch(today: date) -> list[date]:
    """當月＋上月必抓；DB 最後一天若更早，把中間缺的月份也補上。"""
    with connect() as con:
        last = con.execute("SELECT MAX(date) FROM index_ohlc WHERE twii_close IS NOT NULL").fetchone()[0]
    start = date(today.year, today.month, 1)
    start = (start - timedelta(days=1)).replace(day=1)          # 上月
    if last:
        ld = date.fromisoformat(last).replace(day=1)
        if ld < start:
            start = ld
    out, m = [], start
    while m <= today:
        out.append(m)
        m = (m.replace(day=28) + timedelta(days=4)).replace(day=1)
    return out


def update(today: date | None = None) -> dict[str, Any]:
    today = today or datetime.now(TPE).date()
    ensure_tables()
    load_seed()
    months = _months_to_fetch(today)
    errors: list[str] = []
    n = {"twii": 0, "tpex": 0, "night": 0, "vix": 0}
    for m in months:
        for key, fn in (("twii", market.fetch_twse_month), ("tpex", market.fetch_tpex_month),
                        ("night", market.fetch_tx_night_month), ("vix", market.fetch_vix_month)):
            try:
                rows = fn(m)
            except Exception as e:  # noqa: BLE001 — 單一來源失敗不擋其他
                errors.append(f"{key} {m:%Y-%m}: {e!r}")
                continue
            with connect() as con:
                if key in ("twii", "tpex"):
                    for d, o, h, l, c in rows:
                        con.execute("INSERT OR IGNORE INTO index_ohlc (date) VALUES (?)", (d,))
                        con.execute(
                            f"UPDATE index_ohlc SET {key}_open=?, {key}_high=?, {key}_low=?, {key}_close=? WHERE date=?",
                            (o, h, l, c, d))
                elif key == "night":
                    con.executemany(
                        f"INSERT OR REPLACE INTO tx_night ({','.join(NIGHT_COLS)}) VALUES (?,?,?,?,?,?,?)", rows)
                else:
                    for d, v in rows:
                        # 只寫到有日盤的交易日（log2data 偶有非交易日的測試列）
                        con.execute("UPDATE index_ohlc SET vix=?, vix_source='taifex' WHERE date=?", (v, d))
            n[key] += len(rows)
    with connect() as con:
        last = con.execute("SELECT MAX(date) FROM index_ohlc WHERE twii_close IS NOT NULL").fetchone()[0]
        lastv = con.execute("SELECT MAX(date) FROM index_ohlc WHERE vix IS NOT NULL").fetchone()[0]
        lastn = con.execute("SELECT MAX(label_date) FROM tx_night").fetchone()[0]
    return {"months": [f"{m:%Y-%m}" for m in months], "rows": n, "errors": errors,
            "last_index": last, "last_vix": lastv, "last_night_label": lastn}


def amp_by_date() -> dict[str, dict[str, Any]]:
    """{date: {twii_amp_pts, twii_amp_pct, tpex_amp_pts, tpex_amp_pct,
               night_amp_pts, night_amp_pct, night_contract, vix}}；表不存在時回 {}。"""
    try:
        with connect() as con:
            idx = [dict(r) for r in con.execute(
                "SELECT * FROM index_ohlc WHERE twii_close IS NOT NULL ORDER BY date")]
            night = [dict(r) for r in con.execute("SELECT * FROM tx_night ORDER BY label_date")]
    except Exception:  # noqa: BLE001
        return {}
    labels = [r["label_date"] for r in night]
    out: dict[str, dict[str, Any]] = {}
    prev: dict[str, Any] | None = None
    for r in idx:
        d = r["date"]
        o: dict[str, Any] = {"vix": r["vix"]}
        for k in ("twii", "tpex"):
            h, l = r[f"{k}_high"], r[f"{k}_low"]
            pc = prev.get(f"{k}_close") if prev else None
            pts = (h - l) if h is not None and l is not None else None
            o[f"{k}_amp_pts"] = round(pts, 2) if pts is not None else None
            o[f"{k}_amp_pct"] = round(pts / pc * 100, 4) if pts is not None and pc else None
        # D 日之後第一場夜盤（D 15:00 → 隔日 05:00）
        i = bisect.bisect_right(labels, d)
        nr = night[i] if i < len(night) else None
        # 防呆：若中間隔了下一個交易日，代表這場不是 D 的夜盤（資料缺漏）
        if nr is not None and nr["label_date"] > _next_idx_date(idx, d, nr["label_date"]):
            nr = None
        if nr:
            pts = nr["high"] - nr["low"]
            o["night_amp_pts"] = round(pts, 2)
            o["night_amp_pct"] = round(pts / nr["ref"] * 100, 4) if nr["ref"] else None
            o["night_contract"] = nr["contract"]
        else:
            o["night_amp_pts"] = o["night_amp_pct"] = o["night_contract"] = None
        out[d] = o
        prev = r
    return out


_IDX_DATES: list[str] = []


def _next_idx_date(idx: list[dict], d: str, fallback: str) -> str:
    """idx 裡 d 的下一個交易日；d 是最後一天時回 fallback（不設限）。"""
    global _IDX_DATES
    if len(_IDX_DATES) != len(idx):
        _IDX_DATES = [r["date"] for r in idx]
    j = bisect.bisect_right(_IDX_DATES, d)
    return _IDX_DATES[j] if j < len(_IDX_DATES) else fallback


def rebuild_seed() -> None:
    """DB → data/market_seed_*.csv（要更新種子時才跑；CI 不需要）。"""
    with connect() as con:
        for path, sql, cols in (
            (SEED_INDEX, "SELECT * FROM index_ohlc ORDER BY date", IDX_COLS),
            (SEED_NIGHT, "SELECT * FROM tx_night ORDER BY label_date", NIGHT_COLS),
        ):
            with path.open("w", encoding="utf-8", newline="\n") as fh:
                w = csv.writer(fh, lineterminator="\n")
                w.writerow(cols)
                for r in con.execute(sql):
                    w.writerow(["" if r[c] is None else r[c] for c in cols])


if __name__ == "__main__":
    if "--rebuild-seed" in sys.argv:
        rebuild_seed()
        print("seed rebuilt")
    else:
        print(json.dumps(update(), ensure_ascii=False))
