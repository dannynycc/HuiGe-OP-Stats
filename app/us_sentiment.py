"""美股恐懼貪婪（自算，參考 CNN Fear & Greed 的成分），每日更新、合併進 comprehensive。

Claude 2026-12-15 14:40 +08:00 新增。

不轉載 CNN 的分數；用公開價格自己算。CNN 七項中的 Put/Call 比沒有免費的近期資料（CBOE 免費檔只到 2019），
所以只算六項：

| 欄位            | 對應 CNN 成分       | 算法                                                     |
|-----------------|---------------------|----------------------------------------------------------|
| us_mom_pct      | 市場動能            | S&P 500 ÷ 125 日均線 − 1（%）                            |
| us_strength     | 股價強度            | S&P 500 成分股（收盤）創 52 週新高家數 − 新低家數，÷ 有效家數（%） |
| us_breadth      | 股價廣度            | 成分股上漲量 vs 下跌量的 McClellan 總和指標（起點 2019，只看相對高低） |
| us_vix / us_vix_rel | 市場波動        | VIX；VIX ÷ 50 日均線 − 1（%）                            |
| us_safe_pp      | 避險需求            | S&P 500 20 日報酬 − IEF（7–10 年美債 ETF，含息）20 日報酬（百分點） |
| us_junk_pp      | 垃圾債需求          | HYG（高收益債 ETF）20 日報酬 − IEF 20 日報酬（百分點）   |
| us_fg           | 綜合分數            | 六項各自在過去 252 個交易日的百分位（VIX 反向）取平均，0～100 |

成分股 = data/sp500_tickers.txt（現行名單，有存活者偏差）；早期由 data/us_seed_breadth.csv 帶入。

用法（repo 根目錄）：
    python -m app.us_sentiment                 # 補到最新（CI 每次 update 都跑）
    python -m app.us_sentiment --rebuild-seed  # 從 2018 重抓全部成分股，重建 data/us_seed_breadth.csv

comprehensive 第 D 列（台股日期）放「D 之前最後一個美股交易日」的值，也就是台股開盤前看得到的那一晚。
"""
from __future__ import annotations

import bisect
import csv
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .db import connect
from .scrapers.yahoo import fetch_chart, fetch_many

ROOT = Path(__file__).resolve().parent.parent
TICKERS = ROOT / "data" / "sp500_tickers.txt"
SEED = ROOT / "data" / "us_seed_breadth.csv"
INDEX_START = "2018-01-01"
RECENT_DAYS = 15                       # 每次只覆寫最近這幾個美股交易日的成分股統計

SCHEMA = """
CREATE TABLE IF NOT EXISTS us_index (
    date TEXT PRIMARY KEY,             -- 美東交易日
    spx REAL, vix REAL, ief REAL, hyg REAL      -- ief/hyg 為含息還原價
);
CREATE TABLE IF NOT EXISTS us_breadth (
    date TEXT PRIMARY KEY,
    n INTEGER,                         -- 有效家數（有 252 日歷史）
    adv_vol REAL, dec_vol REAL,        -- 上漲股成交量、下跌股成交量
    new_hi INTEGER, new_lo INTEGER     -- 收盤創 52 週新高／新低家數
);
"""
BR_COLS = ["date", "n", "adv_vol", "dec_vol", "new_hi", "new_lo"]


def ensure_tables() -> None:
    with connect() as con:
        con.executescript(SCHEMA)


def _tickers() -> list[str]:
    return [t.strip() for t in TICKERS.read_text(encoding="utf-8").split() if t.strip()]


def breadth_from_prices(px: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """成分股日線 → 每日 n / 上漲量 / 下跌量 / 52 週新高 / 新低。"""
    close = pd.DataFrame({s: d["close"] for s, d in px.items()}).sort_index()
    vol = pd.DataFrame({s: d["volume"] for s, d in px.items()}).sort_index()
    chg = close.diff()
    hi = close.rolling(252, min_periods=252).max()
    lo = close.rolling(252, min_periods=252).min()
    valid = hi.notna() & close.notna()
    out = pd.DataFrame({
        "n": valid.sum(axis=1),
        "adv_vol": vol.where((chg > 0) & valid).sum(axis=1),
        "dec_vol": vol.where((chg < 0) & valid).sum(axis=1),
        "new_hi": ((close >= hi) & valid).sum(axis=1),
        "new_lo": ((close <= lo) & valid).sum(axis=1),
    })
    out = out[out.n >= 100]                       # 歷史不足 252 日的前段不要
    out.index = pd.Index([str(d) for d in out.index], name="date")
    return out


def _upsert_breadth(df: pd.DataFrame) -> None:
    with connect() as con:
        con.executemany(
            f"INSERT OR REPLACE INTO us_breadth ({','.join(BR_COLS)}) VALUES (?,?,?,?,?,?)",
            [(d, int(r.n), float(r.adv_vol), float(r.dec_vol), int(r.new_hi), int(r.new_lo))
             for d, r in df.iterrows()])


def load_seed() -> None:
    if not SEED.exists():
        return
    with SEED.open(encoding="utf-8", newline="") as fh, connect() as con:
        con.executemany(
            f"INSERT OR IGNORE INTO us_breadth ({','.join(BR_COLS)}) VALUES (?,?,?,?,?,?)",
            [(r["date"], int(r["n"]), float(r["adv_vol"]), float(r["dec_vol"]),
              int(r["new_hi"]), int(r["new_lo"])) for r in csv.DictReader(fh)])


def update_index() -> int:
    """指數與 ETF：每次從 2018 整段重抓（只有 4 檔），含息還原價才不會前後接不起來。"""
    ser = {}
    for col, sym, fld in (("spx", "^GSPC", "close"), ("vix", "^VIX", "close"),
                          ("ief", "IEF", "adjclose"), ("hyg", "HYG", "adjclose")):
        ser[col] = fetch_chart(sym, start=INDEX_START)[fld]
    df = pd.DataFrame(ser).dropna(subset=["spx"]).sort_index()
    with connect() as con:
        con.execute("DELETE FROM us_index")
        con.executemany("INSERT INTO us_index (date, spx, vix, ief, hyg) VALUES (?,?,?,?,?)",
                        [(str(d), *[None if pd.isna(v) else float(v) for v in r]) for d, r in df.iterrows()])
    return len(df)


def update() -> dict[str, Any]:
    ensure_tables()
    load_seed()
    errors: list[str] = []
    n_idx = 0
    try:
        n_idx = update_index()
    except Exception as e:  # noqa: BLE001
        errors.append(f"index: {e!r}")
    px, bad = fetch_many(_tickers(), range_="2y")
    if len(bad) > 50:
        errors.append(f"成分股抓取失敗過多（{len(bad)} 檔），本次不更新寬度")
    elif px:
        br = breadth_from_prices(px)
        _upsert_breadth(br.iloc[-RECENT_DAYS:])
    with connect() as con:
        li = con.execute("SELECT MAX(date) FROM us_index").fetchone()[0]
        lb = con.execute("SELECT MAX(date) FROM us_breadth").fetchone()[0]
    return {"index_rows": n_idx, "stocks_ok": len(px), "stocks_bad": bad[:20],
            "last_index": li, "last_breadth": lb, "errors": errors}


def _pct_rank(s: pd.Series, win: int = 252) -> pd.Series:
    """今天的值在過去 win 日（含今天）裡的百分位，0～100。"""
    return s.rolling(win, min_periods=win // 2).apply(lambda a: (a[:-1] < a[-1]).mean() * 100 + (a[:-1] == a[-1]).mean() * 50
                                                      if len(a) > 1 else np.nan, raw=True)


def sentiment_frame() -> pd.DataFrame:
    """以美股日期為 index 的六項指標＋綜合分數；表不存在或沒資料時回空 DataFrame。"""
    try:
        with connect() as con:
            idx = pd.read_sql("SELECT * FROM us_index ORDER BY date", con, index_col="date")
            br = pd.read_sql("SELECT * FROM us_breadth ORDER BY date", con, index_col="date")
    except Exception:  # noqa: BLE001
        return pd.DataFrame()
    if idx.empty:
        return pd.DataFrame()
    d = idx.join(br, how="left")
    out = pd.DataFrame(index=d.index)
    out["us_spx"] = d.spx
    out["us_spx_ma125"] = d.spx.rolling(125).mean()   # Claude 2026-12-15 17:10：和 CNN 市場動能的 125 日均線一致（2020-07 起最大差 0.03%）
    out["us_mom_pct"] = (d.spx / d.spx.rolling(125).mean() - 1) * 100
    out["us_strength"] = (d.new_hi - d.new_lo) / d.n * 100
    tot = d.adv_vol + d.dec_vol
    rana = ((d.adv_vol - d.dec_vol) / tot * 1000).where(tot > 0)
    osc = rana.ewm(span=19, adjust=False).mean() - rana.ewm(span=39, adjust=False).mean()
    out["us_breadth"] = osc.cumsum().where(rana.notna())
    out["us_vix"] = d.vix
    out["us_vix_rel"] = (d.vix / d.vix.rolling(50).mean() - 1) * 100
    out["us_safe_pp"] = (d.spx.pct_change(20) - d.ief.pct_change(20)) * 100
    out["us_junk_pp"] = (d.hyg.pct_change(20) - d.ief.pct_change(20)) * 100
    ranks = pd.DataFrame({
        "mom": _pct_rank(out.us_mom_pct), "str": _pct_rank(out.us_strength),
        "brd": _pct_rank(out.us_breadth), "vix": 100 - _pct_rank(out.us_vix_rel),
        "safe": _pct_rank(out.us_safe_pp), "junk": _pct_rank(out.us_junk_pp),
    })
    out["us_fg"] = ranks.mean(axis=1).where(ranks.notna().sum(axis=1) >= 4)
    return out


US_KEYS = ("us_date", "us_spx", "us_spx_ma125", "us_mom_pct", "us_strength", "us_breadth", "us_vix",
           "us_vix_rel", "us_safe_pp", "us_junk_pp", "us_fg")


def by_tw_date(tw_dates: list[str]) -> dict[str, dict[str, Any]]:
    """{台股日期: 該日開盤前最後一個美股交易日的各欄}。"""
    f = sentiment_frame()
    if f.empty:
        return {}
    us_dates = list(f.index)
    recs = f.round(4).replace({np.nan: None}).to_dict("index")
    out = {}
    for d in tw_dates:
        i = bisect.bisect_left(us_dates, d) - 1          # 嚴格早於 d
        if i < 0:
            continue
        ud = us_dates[i]
        out[d] = {"us_date": ud, **recs[ud]}
    return out


def rebuild_seed() -> None:
    ensure_tables()
    px, bad = fetch_many(_tickers(), start=INDEX_START)
    print(f"ok {len(px)} bad {bad}")
    br = breadth_from_prices(px)
    _upsert_breadth(br)
    with SEED.open("w", encoding="utf-8", newline="\n") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(BR_COLS)
        for d, r in br.iterrows():
            w.writerow([d, int(r.n), int(r.adv_vol), int(r.dec_vol), int(r.new_hi), int(r.new_lo)])


if __name__ == "__main__":
    if "--rebuild-seed" in sys.argv:
        rebuild_seed()
        print("seed rebuilt")
    else:
        print(json.dumps(update(), ensure_ascii=False))
