"""TradingView 日線（訪客圖表 websocket，不需帳號）。

Claude 2026-12-15 16:40 +08:00 新增：給 app/us_width.py（美股寬度 MMTW／S5FI）用。
連線流程改寫自使用者提供的本機腳本 fetch_tv.py。

回傳 DataFrame：index = 交易日（YYYY-MM-DD 字串），欄位 open/high/low/close。
"""
from __future__ import annotations

import json
import random
import string
import time
from datetime import datetime, timedelta, timezone

import pandas as pd
from websocket import create_connection

WS_URL = "wss://data.tradingview.com/socket.io/websocket"


def _send(ws, m: str, p: list) -> None:
    msg = json.dumps({"m": m, "p": p}, separators=(",", ":"))
    ws.send(f"~m~{len(msg)}~m~{msg}")


def _ts_to_date(ts: float) -> str:
    if ts > 1e12:
        ts /= 1000.0
    # 用 epoch + timedelta：Windows 的 fromtimestamp 不收 1970 以前的負數時間戳
    return (datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=ts)).strftime("%Y-%m-%d")


def fetch_bars(symbol: str, n_bars: int = 300, interval: str = "D", timeout: int = 120) -> pd.DataFrame:
    """抓最近 n_bars 根 K 棒；沒收到 series_completed 會丟 RuntimeError。"""
    ws = create_connection(WS_URL, header={"Origin": "https://data.tradingview.com"}, timeout=60)
    cs = "cs_" + "".join(random.choice(string.ascii_lowercase) for _ in range(12))
    bars: dict[float, list[float]] = {}
    completed = False
    try:
        _send(ws, "set_auth_token", ["unauthorized_user_token"])
        _send(ws, "chart_create_session", [cs, ""])
        _send(ws, "resolve_symbol", [cs, "symbol_1",
              '={"symbol":"' + symbol + '","adjustment":"splits","session":"regular"}'])
        _send(ws, "create_series", [cs, "s1", "s1", "symbol_1", interval, n_bars])
        _send(ws, "switch_timezone", [cs, "exchange"])
        t0 = time.time()
        while not completed and time.time() - t0 < timeout:
            raw = ws.recv()
            for part in raw.split("~m~"):
                part = part.strip()
                if not part or part.isdigit():
                    continue
                try:
                    obj = json.loads(part)
                except ValueError:
                    continue
                if not isinstance(obj, dict):
                    continue
                if obj.get("m") == "timescale_update":
                    for series in obj["p"][1].values():
                        for e in series.get("s", []):
                            v = e.get("v")
                            if v and len(v) >= 5:
                                bars[v[0]] = v[1:5]
                elif obj.get("m") == "series_completed":
                    completed = True
                elif obj.get("m") == "critical_error":
                    raise RuntimeError(f"TradingView {symbol}: {obj.get('p')}")
    finally:
        ws.close()
    if not completed:
        raise RuntimeError(f"TradingView {symbol}: 逾時，只收到 {len(bars)} 根")
    rows = [(_ts_to_date(ts), *v) for ts, v in sorted(bars.items())]
    df = pd.DataFrame(rows, columns=["date", "open", "high", "low", "close"]).set_index("date")
    return df[~df.index.duplicated(keep="last")]
