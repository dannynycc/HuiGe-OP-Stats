"""每日振幅 / 台指 VIX 用的官方資料抓取（月查詢）。

Claude 2026-12-15 10:10 +08:00 新增。

- 加權指數 OHLC：證交所 MI_5MINS_HIST（一次回整月）
- 櫃買指數 OHLC：櫃買中心 indexInfo/inx（一次回整月）
- 台指期夜盤：期交所 futDataDown（TX，交易時段=盤後）。期交所把夜盤記在「收盤那天」
  （前一晚 15:00 開～當日 05:00 收）；近月 = 該場次掛牌的最小月份（排除週契約、價差）。
  參考價 = 收盤價 − 漲跌價（= 該契約前一日結算價，期交所漲跌的基準）。
- 台指 VIX：期交所 log2data 月檔，取每日 13:45 收盤值（期交所只保留近幾個月；
  更早的歷史放在 data/market_seed_vix.csv）。
"""
from __future__ import annotations

import io
import json
import time
from datetime import date

import pandas as pd
import requests

UA = {"User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                     "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36")}
TIMEOUT = 40


def _num(s) -> float | None:
    try:
        return float(str(s).replace(",", "").strip())
    except ValueError:
        return None


def _get(url: str, **kw) -> bytes:
    last = None
    for i in range(3):
        try:
            r = requests.get(url, headers=UA, timeout=TIMEOUT, **kw)
            r.raise_for_status()
            return r.content
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"GET {url} failed: {last!r}")


def _post(url: str, data: dict) -> bytes:
    last = None
    for i in range(3):
        try:
            r = requests.post(url, data=data, headers=UA, timeout=TIMEOUT)
            r.raise_for_status()
            return r.content
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"POST {url} failed: {last!r}")


# ── 解析（與抓取分開，種子建置也共用） ──

def parse_twse(b: bytes) -> list[tuple]:
    """→ [(YYYY-MM-DD, open, high, low, close)]"""
    out = []
    for d, o, h, l, c in json.loads(b).get("data", []) or []:
        y, m, dd = d.split("/")
        out.append((f"{int(y) + 1911:04d}-{int(m):02d}-{int(dd):02d}",
                    _num(o), _num(h), _num(l), _num(c)))
    return out


def parse_tpex(b: bytes) -> list[tuple]:
    out = []
    tables = json.loads(b).get("tables") or []
    for r in (tables[0].get("data", []) if tables else []):
        out.append((pd.Timestamp(r[0]).strftime("%Y-%m-%d"),
                    _num(r[1]), _num(r[2]), _num(r[3]), _num(r[4])))
    return out


def parse_tx_night(b: bytes) -> list[tuple]:
    """→ [(label_date, contract, open, high, low, close, ref)]，每個 label_date 只留近月。"""
    x = pd.read_csv(io.StringIO(b.decode("big5", errors="ignore")), index_col=False, dtype=str)
    x.columns = [c.strip() for c in x.columns]
    if "交易時段" not in x.columns:
        return []
    x = x[(x["交易時段"].str.strip() == "盤後") & (x["契約"].str.strip() == "TX")].copy()
    x["m"] = x["到期月份(週別)"].str.strip()
    x = x[x["m"].str.fullmatch(r"\d{6}")]
    for c in ["開盤價", "最高價", "最低價", "收盤價", "漲跌價"]:
        x[c] = pd.to_numeric(x[c].str.strip(), errors="coerce")
    x = x.dropna(subset=["開盤價", "最高價", "最低價", "收盤價"])
    x["d"] = pd.to_datetime(x["交易日期"].str.strip()).dt.strftime("%Y-%m-%d")
    near = x.sort_values(["d", "m"]).drop_duplicates("d")
    return [(r.d, r.m, float(r.開盤價), float(r.最高價), float(r.最低價), float(r.收盤價),
             None if pd.isna(r.漲跌價) else float(r.收盤價 - r.漲跌價))
            for r in near.itertuples()]


def parse_vix(b: bytes) -> list[tuple]:
    """log2data 月檔：每行 YYYYMMDD HHMMSSxx 值；取每天最後一筆（13:45 收盤）。"""
    last: dict[str, float] = {}
    for line in b.decode("big5", errors="ignore").splitlines():
        p = line.split()
        if len(p) >= 3 and p[0].isdigit() and len(p[0]) == 8:
            v = _num(p[2])
            if v is not None:
                last[f"{p[0][:4]}-{p[0][4:6]}-{p[0][6:]}"] = v
    return sorted(last.items())


# ── 抓取（month = date 物件，取其年月） ──

def fetch_twse_month(month: date) -> list[tuple]:
    return parse_twse(_get("https://www.twse.com.tw/rwd/zh/TAIEX/MI_5MINS_HIST",
                           params={"date": month.strftime("%Y%m01"), "response": "json"}))


def fetch_tpex_month(month: date) -> list[tuple]:
    return parse_tpex(_get("https://www.tpex.org.tw/www/zh-tw/indexInfo/inx",
                           params={"date": month.strftime("%Y/%m/01"), "response": "json"}))


def fetch_tx_night_month(month: date) -> list[tuple]:
    s = month.replace(day=1)
    e = (pd.Timestamp(s) + pd.offsets.MonthEnd(0)).date()
    return parse_tx_night(_post("https://www.taifex.com.tw/cht/3/futDataDown", {
        "down_type": "1", "commodity_id": "TX", "commodity_id2": "",
        "queryStartDate": s.strftime("%Y/%m/%d"), "queryEndDate": e.strftime("%Y/%m/%d")}))


def fetch_vix_month(month: date) -> list[tuple]:
    url = ("https://www.taifex.com.tw/file/taifex/Dailydownload/vix/log2data/"
           f"{month.strftime('%Y%m')}new.txt")
    try:
        return parse_vix(_get(url))
    except RuntimeError:
        return []  # 當月檔案還沒產生（月初第一天開盤前）
