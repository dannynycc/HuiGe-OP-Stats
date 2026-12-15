# 法人OP日夜盤數據 (HuiGe-OP-Stats)

期交所三大法人選擇權/期貨日夜盤數據 + 上市/上櫃信用交易彙整 — 網頁版（取代輝哥 Excel）。

## 🔗 直接看這裡

### **https://dannynycc.github.io/HuiGe-OP-Stats/**

| 頁面 | 網址 | 看什麼 |
|---|---|---|
| 主表 | [/](https://dannynycc.github.io/HuiGe-OP-Stats/) | 柴柴 法人部位彙整（每天開盤前看的 6 列總表） |
| 綜合整理 | [/comprehensive.html](https://dannynycc.github.io/HuiGe-OP-Stats/comprehensive.html) | 歷史總表（每天一列，往回看全部） |
| 走勢圖 | [/chart.html](https://dannynycc.github.io/HuiGe-OP-Stats/chart.html) | 融資/法人部位 vs 指數的走勢圖；v0.12.0 起多一張「每日振幅 + 台指VIX」；v0.13.0 起多「美股恐懼貪婪（自算）」 |

- **每天自動更新 3 次**（台北 15:00 / 21:00 / 07:00），打開就是最新，不用按任何東西。
- 主表左上角可選日期，回看任何一天「開盤前」的部位。
- 〔維護者專用〕想手動立刻更新：repo → **Actions** → `update-data` → **Run workflow**。
  只有對 repo 有寫入權限的人（= 你）能觸發；一般訪客看得到紀錄但**按不了**。

---

> 以下是給開發者 / 維護者看的技術文件。版本紀錄見 [CHANGELOG.md](CHANGELOG.md)。

> Codex 交接註記：Codex 於 2026-05-07 16:40:44 +08:00 第一次接手此 repo。
> 後續由 Codex 發版時，需在 Codex 修改的檔案標註 `Codex` 與台北時間，
> 發版前掃過所有 `*.md`，視情況更新 README / CHANGELOG 與必要文件，
> 並依既有 `vX.Y.Z` 命名規則打 tag。

## 目的

每天開盤前快速看「柴柴 法人部位彙整」**橫向 6 列總表**（v0.2 砍到只剩這個 view）：

| 列 | 日盤口數 | 日盤成本 | 收盤價 | 淨部位 | 淨部位成本 | 夜盤口數 | 夜盤成本 | 開盤前部位 | 開盤前多空 |
|---|---|---|---|---|---|---|---|---|---|
| 台指期 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | |
| 電子期 | ✓ | ✓ | | ✓ | ✓ | ✓ | ✓ | | |
| 金融期 | ✓ | ✓ | | ✓ | ✓ | ✓ | ✓ | | |
| 買權 CALL | ✓ | ✓ | | ✓ | ✓ | ✓ | ✓ | ✓ | ✓(共用) |
| 賣權 PUT | ✓ | ✓ | | ✓ | ✓ | ✓ | ✓ | ✓ | ✓(共用) |
| 股票期貨 | ✓ | ✓ | | ✓ | ✓ | ✓ | ✓ | | |

## 架構

```
[手動 Refresh / Backfill]
    │
    ▼
scrapers (12 endpoints)
    │
    ▼
SQLite raw 表 (op_legal / fut_legal / fut_price / credit_*)
    │
    ▼
build_dashboard() 套 Excel 公式 (排除投信，等效大台/電/金、微台 ×20、股期 ÷2)
    │
    ▼
/api/dashboard?view_date=YYYY-MM-DD ──→ 單頁 HTML + vanilla JS
```

- **後端**：Python 3 + FastAPI + requests + pandas + BeautifulSoup
- **DB**：SQLite (`data/data.db`)，7 張表
- **前端**：單頁 HTML + vanilla JS（無 framework；走勢圖用 uPlot via CDN）
- **更新方式**：本機可手動按 refresh 抓當日；**GitHub Actions cron 每日 3 次自動抓**
  （台北 15:00 / 21:00 / 07:00）並發佈到 GitHub Pages（見下方「GitHub Pages 自動更新」）；
  `scripts/backfill.py` 抓歷史
- **Holiday-aware**：`data_date` / `view_date` 都用 DB lookup 自動 skip 假日，
  不需 hardcode holiday list（兒童節、清明、過年、228、元旦、勞動節等都 OK）

## GitHub Pages 自動更新（v0.11.0 起）

網站以**靜態檔**形式發佈在 GitHub Pages（從 `main` 的 `/docs` 資料夾），由
GitHub Actions 定時重建，無需自架伺服器長時間開機。

> ⚠️ **觸發來源（2026-06-23 更正）**：本 repo 的 GitHub 內建 `schedule` cron 實測
> **不會觸發**（push / 手動 / pages build 都正常，唯獨 schedule 0 觸發）。故每日更新
> **主力改用外部排程器**（cron-job.org → 打 `workflow_dispatch` API），`update.yml` 內
> 的 3 班 cron 僅作備援。設定與排查紀錄見 **[docs/SCHEDULING.md](SCHEDULING.md)**。

```
外部排程器 cron-job.org（台北 15:00 / 21:00 / 07:00）→ workflow_dispatch
   │  （備援：update.yml 內 schedule cron :17，若 GitHub 排程器活過來才會幫忙）
   │  還原 data.db（actions/cache，rolling key；cache miss 則解壓 data_seed.db.gz）
   ▼
catch_up_refresh()  抓 last_db_date+1 ~ today 的缺漏
   ▼
scripts/export_static.py  把 /api/* 輸出倒成 docs/data/*.json + 複製前端到 docs/
   ▼
commit & push docs/ 回 main  →  GitHub Pages 自動重建
```

- **網址**：`https://dannynycc.github.io/HuiGe-OP-Stats/`
- **雙模式前端**：`app/static` 是單一來源；本機 FastAPI 跑時走 `/api/*`，
  `docs/` 版本注入 `window.__STATIC__=true` 改讀 `./data/*.json`。
- **state 策略**：`data.db`（20MB）**不進 git**，靠 Actions cache 在 run 之間帶著走；
  另 commit 一份壓縮種子 `data/data_seed.db.gz`（~6MB，cache 掉時解壓 + `catch_up`
  自我修復）。對外歷史記錄 = commit 在 `docs/` 的 JSON。
- **種子保鮮**：`refresh-seed.yml` 每週日（台北 08:00）把種子重壓成最新版，
  確保萬一 cache 掉時還原不用補抓太多天。
- **手動觸發**：Actions 頁面 → `update-data`（或 `refresh-seed`）→ Run workflow。
- **每日自動觸發（主力）**：外部排程器 cron-job.org 打 `workflow_dispatch` API。
  設定步驟見 [docs/SCHEDULING.md](SCHEDULING.md)。（GitHub 內建 cron 此 repo 不觸發。）
- 本機重建 docs/：`python -m scripts.export_static`

## 資料來源（12 個 endpoint）

### TAIFEX（5）
| Endpoint | Method | Date 支援 | 對應 |
|---|---|---|---|
| `/cht/3/callsAndPutsDate` | POST | ✅ | 三大法人 OP 日盤 |
| `/cht/3/callsAndPutsDateAh` | POST | ✅ | 三大法人 OP 夜盤 |
| `/cht/3/futContractsDate` | POST | ✅ | 三大法人期貨日盤 |
| `/cht/3/futContractsDateAh` | POST | ✅ | 三大法人期貨夜盤 |
| `/cht/3/futDailyMarketReport` | POST | ✅ | 期貨各月收盤；v0.9.4 起同時抓 TX (台指) + TE (電子) + TF (金融)，commodity_id 切換 |

POST body: `queryDate=YYYY/MM/DD&commodityId=&MarketCode=0&queryType=1`
（fut_price 的 commodity_id：`TX` / `TE` / `TF`，三個 contract 都進同一張表，`contract` 欄區分）

### TWSE（5）
| URL | 編碼 | 用途 |
|---|---|---|
| `twse.com.tw/exchangeReport/MI_MARGN?response=csv&date=YYYYMMDD&selectType=ALL` | Big5 | 上市信用交易 |
| `twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=YYYYMMDD&response=json` | UTF-8 JSON | 上市成交金額 |
| `twse.com.tw/rwd/zh/homeApi/mkt_cap` | UTF-8 JSON | 上市總市值 (**只回最近 5 天**) |
| `twse.com.tw/rwd/zh/TAIEX/MI_5MINS_HIST?date=YYYYMMDD&response=json` | UTF-8 JSON | 加權指數 OHLC (整月) |
| `twse.com.tw/zh/trading/statistics/week.html` (xls 下載) | xls | 市值週報 (週頻、2005-09 起) |

### TPEX（3）
| URL | 編碼 |
|---|---|
| `tpex.org.tw/web/stock/margin_trading/margin_balance/margin_bal_result.php?l=zh-tw&o=csv&d=NNN/MM/DD&s=0,asc,0` | Big5 CSV |
| `tpex.org.tw/www/zh-tw/afterTrading/marketStats?type=Daily&date=YYYY%2FMM%2FDD&id=&response=json` | UTF-8 JSON |
| `tpex.org.tw/www/zh-tw/afterTrading/highlight?date=YYYY%2FMM%2FDD&id=&response=json` | UTF-8 JSON (上櫃總市值 + **收市指數** = 上櫃指數收盤, v0.10.42 起) |

### 每日振幅 + 台指 VIX（v0.12.0 起，`app/market_amp.py` + `app/scrapers/market.py`）

> Claude 2026-12-15 10:10 +08:00 新增。

| 來源 | 用途 |
|---|---|
| `twse.com.tw/rwd/zh/TAIEX/MI_5MINS_HIST?date=YYYYMM01&response=json` | 加權指數 OHLC（整月） |
| `tpex.org.tw/www/zh-tw/indexInfo/inx?date=YYYY/MM/01&response=json` | 櫃買指數 OHLC（整月） |
| `taifex.com.tw/cht/3/futDataDown`（POST，`commodity_id=TX`，取「盤後」） | 台指期近月夜盤 OHLC；參考價 = 收盤價 − 漲跌價（前一日結算價） |
| `taifex.com.tw/file/taifex/Dailydownload/vix/log2data/YYYYMMnew.txt` | 台指 VIX（取每日 13:45 收盤值；期交所只保留近幾個月） |

- 振幅點數 = 最高 − 最低；振幅% = 點數 ÷ 參考價（指數用前一交易日收盤，夜盤用前一日結算價）。
- 綜合整理第 D 列的夜盤 = D 日 15:00 開、隔天 05:00 收的那一場（期交所記在隔天），
  與本 repo「T 日夜盤 = T 15:00 ~ T+1 05:00」一致；隔天 07:00 那班更新後才會有值。
- 歷史用 `data/market_seed_index.csv`、`data/market_seed_night.csv` 帶入（2019-12 起；
  VIX 在 2026-08 以前為 XQ 歷史收盤值，與期交所重疊 42 天逐日比對完全相同）。
  CI 每次跑 `python -m app.market_amp`：載入種子（不覆蓋 DB 既有值）→ 重抓當月＋上月（缺月自動補）。

### 美股恐懼貪婪（自算）（v0.13.0 起，`app/us_sentiment.py` + `app/scrapers/yahoo.py`）

> Claude 2026-12-15 14:40 +08:00 新增。

參考 [CNN Fear & Greed](https://edition.cnn.com/markets/fear-and-greed) 的成分，用 Yahoo Finance 公開日線自己算；
**不是 CNN 官方數字**（CNN 的分數不轉載）。CNN 七項中的 Put/Call 比沒有免費近期資料，未納入，所以是六項：

| 欄位 | 對應 CNN 成分 | 算法 |
|---|---|---|
| `us_mom_pct` | 市場動能 | S&P 500 ÷ 125 日均線 − 1（%）；均線本身在 `us_spx_ma125`（v0.15.0 起，走勢圖 `?category=us_ma125`） |
| `us_strength` | 股價強度 | S&P 500 成分股收盤創 52 週新高家數 − 新低家數，÷ 家數（%） |
| `us_breadth` | 股價廣度 | 成分股上漲量 vs 下跌量的 McClellan 總和指標（起點 2019，只看相對高低） |
| `us_vix` / `us_vix_rel` | 市場波動 | VIX；VIX ÷ 50 日均線 − 1（%） |
| `us_safe_pp` | 避險需求 | S&P 500 20 日報酬 − IEF（美債 7–10 年 ETF，含息）20 日報酬（百分點） |
| `us_junk_pp` | 垃圾債需求 | HYG（高收益債 ETF）20 日報酬 − IEF 20 日報酬（百分點） |
| `us_fg` | 綜合分數 | 六項各自在過去 252 個美股交易日的百分位平均（VIX 反向），0 = 極度恐懼、100 = 極度貪婪 |

- 綜合整理第 D 列放「D 之前最後一個美股交易日」（`us_date`），也就是台股開盤前看得到的那一晚。
- 成分股 = `data/sp500_tickers.txt`（2026-12 現行 503 檔，有存活者偏差；名單變動時手動更新）。
- 指數／ETF 每次從 2018 整段重抓（4 檔）；成分股每次抓近 2 年、只覆寫最近 15 個美股交易日，
  更早的成分股統計由 `data/us_seed_breadth.csv` 帶入（`python -m app.us_sentiment --rebuild-seed` 重建）。
- CI 步驟 `python -m app.us_sentiment`（約 1 分鐘，`continue-on-error`）。
- 要更新種子：`python -m app.market_amp --rebuild-seed`。

### 美股寬度 MMTW／S5FI（v0.14.0 起，`app/us_width.py` + `app/scrapers/tradingview.py`）

> Claude 2026-12-15 16:50 +08:00 新增。

TradingView 的寬度指標日線（訪客圖表連線，不需帳號），存開高低收，圖表與綜合整理用收盤：

| 欄位 | TradingView 代號 | 意思 | 圖上門檻線 |
|---|---|---|---|
| `us_mmtw` | `INDEX:MMTW` | 全美股站上 20 日均線的家數比例（%），快 | 85 狂熱／75 貪婪／25 恐懼／15 投降 |
| `us_s5fi` | `INDEX:S5FI` | S&P 500 成分股站上 50 日均線的比例（%），慢 | 90 狂歡／70 貪婪／30 超賣／17.5 恐懼／5 投降 |

- 綜合整理第 D 列放「D 之前最後一個美股交易日」（`us_width_date`），和美股恐懼貪婪同一規則。
- 原始資料種子：`data/us_seed_width_MMTW.csv`（2002-01-02 起）、`data/us_seed_width_S5FI.csv`（2006-12-29 起）；
  2024-11 以前多數日子只有收盤（開高低收相同）。
- CI 步驟 `python -m app.us_width`（只抓最近 300 根覆寫，`continue-on-error`）；
  `python -m app.us_width --rebuild-seed` 整段重抓、重寫種子。

### Reference: TWSE 官方休市日曆（驗證用，不入庫）
- 網頁版：<https://www.twse.com.tw/zh/trading/holiday.html>
- JSON API：<https://www.twse.com.tw/rwd/zh/holidaySchedule/holidaySchedule?date=YYYYMMDD&response=json>
- HTML API：<https://www.twse.com.tw/rwd/zh/holidaySchedule/holidaySchedule?date=YYYYMMDD&response=html>
- `?date=` 帶該年內任何一天即回該年（例 `date=20250101` 回民國 114 年清單）。
- ⚠️ **注意「說明」欄**：list 內含 3 種 entry，不能整片視為 holiday：
  1. **真 holiday**（依規定放假 / 補假）→ 不交易
  2. **「市場無交易，僅辦理結算交割作業」**（如 2025/1/23、1/24）→ 不交易
  3. **「開始/最後交易日」標記**（如 2025/1/2、1/22、2/3）→ **是 trading day**
  4. 政府補班日（如 2025/2/8 Sat）TWSE「補行上班，**但不交易亦不交割**」→ 不交易
- 本專案 holiday 判定不查這個 API，而是 **endpoint 真實 response 為 ground truth**
  （endpoint 給 30 rows = trading；給 0 rows = holiday）。已驗證跟 TWSE 公告
  18/18 一致（見「已驗證資料正確性」段）。

## 目錄結構

```
app/
  main.py              # FastAPI app
  db.py                # SQLite schema + init
  scrapers/
    taifex.py          # 5 TAIFEX endpoints
    twse.py            # 3 TWSE endpoints
    tpex.py            # 3 TPEX endpoints
    summarize.py       # 把 raw 資料聚合成 daily_summary 一列
  static/
    index.html         # 單頁 UI
data/
  data.db              # SQLite (gitignore)
scripts/
  init_db.py           # 建表
  migrate_excel.py     # 一次性把 Excel「綜合整理」import 進 daily_summary
  refresh_now.py       # CLI 觸發 refresh（測試用）
logs/                  # 執行紀錄 (gitignore)
start.bat / stop.bat
```

## SQLite Schema

- `op_legal(date, daynight, product, callput, role, buy_lots, buy_amt, sell_lots, sell_amt, net_lots, net_amt, oi_buy_lots, oi_buy_amt, oi_sell_lots, oi_sell_amt, oi_net_lots, oi_net_amt, PK(date,daynight,product,callput,role))`
- `fut_legal(date, daynight, product, role, buy_lots, buy_amt, sell_lots, sell_amt, net_lots, net_amt, [oi 6 cols], PK(date,daynight,product,role))`
- `fut_price(date, contract, expiry, open, high, low, close, settle, change, ah_vol, day_vol, total_vol, oi, best_bid, best_ask, PK(date,contract,expiry))`
- `credit_twse(date, item, buy, sell, repay, prev_balance, today_balance, PK(date,item))`
- `credit_summary(date, twse_margin_balance, twse_turnover, twse_mkt_cap, tpex_margin_balance, tpex_turnover, tpex_mkt_cap, PK(date))`
- `daily_summary(date PK, tx_close, op_legal_net, op_call_net, op_put_net, op_cp_net, fut_pre_open_net, stock_fut_legal_net, twse_margin_pct, tpex_margin_pct, twse_margin_amt_oku, tpex_margin_amt_oku, twse_mkt_cap_chao, tpex_mkt_cap_chao, twii_close, mkt_cap_source, op_pre_open_cp_net, tpex_index_close)` *(18 cols; tpex_index_close v0.10.42 起)*
- `mkt_cap_weekly(date PK, twse_mkt_cap_oku, source)` *(v0.9.7 起；TWSE 市值週報 import)*
- `option_settlement_dates(date, product, contract_month, settlement_price, PK(date,product))` *(v0.10.15 起；TEO 月選結算日)*
- `refresh_log(id, ts, ok, errors_json)`
- `index_ohlc(date PK, twii_open/high/low/close, tpex_open/high/low/close, vix, vix_source)` *(v0.12.0 起)*
- `tx_night(label_date PK, contract, open_, high, low, close, ref)` *(v0.12.0 起；label_date = 期交所記法)*
- `us_index(date PK, spx, vix, ief, hyg)` *(v0.13.0 起；美東日期，ief/hyg 為含息還原價)*
- `us_breadth(date PK, n, adv_vol, dec_vol, new_hi, new_lo)` *(v0.13.0 起；S&P 500 成分股每日統計)*

## 啟動

```
start.bat   # 背景啟動 uvicorn :8765
stop.bat    # 停掉
```

> 完整 server 啟動 / 停止 / debug / 排查教學見 [docs/SERVER.md](docs/SERVER.md)
>
> 法人 CP + 大台 OI 淨 對加權指數預測力 deep statistical 研究:
> - [docs/RESEARCH_cp_fut.md](docs/RESEARCH_cp_fut.md) (v0.10.53, v1 — 大部分被 v2 推翻)
> - **[docs/RESEARCH_cp_fut_v2.md](docs/RESEARCH_cp_fut_v2.md)** (v0.10.54, **7 round self-audit, 真實結論**)
>
> v1 vs v2 對照: v1 的「DIVERGE → 大跌」、「持續負 → 反彈」 兩大 finding 都
> 死於 audit (lookahead bias / regime concentration / 方向相反). 用戶的
> 「持續負部位 → 下跌壓力」 hypothesis 在 6 年資料**得不到統計支持**.

瀏覽器：
- `http://localhost:8765/` — 主表「For X 開盤前看」(柴柴 6 列彙整)
- `http://localhost:8765/comprehensive` — **綜合整理 view**：完整 timeseries
  table，復刻 Excel「綜合整理」 sheet（v0.9 起）
- `http://localhost:8765/chart` — **走勢圖 (Category dropdown + multi-mode)** (v0.10.41-46)
  - **Category dropdown** (v0.10.46):
    - `融資餘額佔市值比 + 指數` (default, 含 A/B/C mode bar)
    - `股票期貨 法人淨部位` (2 dual-axis panel + cursor/zoom 同步, v0.10.50):
      - **Panel 1**: 股期淨部位 (左軸 紫實線, 口) + 台指期 (右軸 灰虛線, 點)
      - **Panel 2**: 期現價差 = 台指期 − 加權 (左軸 翠綠實線, 點) + 台指期 (右軸 灰虛線, 點)
      - 兩 panel 共用同一條台指期 reference (灰虛, 弱化避免搶主資料)
      - **probe 同步**: hover 任一 panel 的 cursor 垂直線, 另一 panel 同步顯示
      - **zoom 同步**: wheel zoom / drag 框選 zoom / 雙擊 reset 都跨 panel 同步
    - `法人CP合計多空 vs 加權指數漲跌幅` (v0.10.52, 4 horizon toggle):
      - Sub-mode bar: T 同期 / T+1 隔日 / T+5 一週 / T+20 一個月
      - **Panel 1**: time series, 3 series — cp 當天 細實 (cyan) + cp 5 日平均
        粗實 (深 teal, 看持續性) + 加權漲跌% 右軸虛線
      - **Panel 2**: 散佈圖 X=cp Y=horizon 漲跌%, Pearson r 白話 verdict
      - Statistical 結論 (n=1536): T 同期 r=+0.30 (中度弱同步), T+1/+5/+20 都 ≈ 0
        → CP 部位「沒有預測力」, 只反映同期狀態
  - 融資 category 下 3 mode toggle (header button bar):
    - **A · 上下雙圖** (default): 上 panel 加權指數+上市%, 下 panel OTC+上櫃% (各自 dual axis)
    - **B · 純融資%**: 兩條 % line dual axis (= v0.10.41 base, 不含指數)
    - **C · 散佈圖**: 兩 panel scatter, X=指數 Y=融資%, 點 alpha 由淡(2020)→濃(2026),
      全段「同步度」 (Pearson r) 白話解讀 (v0.10.44)
  - 互動 (line modes A/B): 滑鼠滾輪 zoom, 拖曳 pan, 雙擊 reset
  - **zoom-out 上限 = 全部 data 跨度** (v0.10.42, clamp 到 [xs[0], xs[last]])
  - 線圖用 uPlot CDN, scatter 用 vanilla canvas

### Refresh 行為 (v0.10.27 起 catch-up mode, v0.10.37 統一兩 view, v0.10.55 修 completeness)
- 兩 view (主表 / 綜合整理) Refresh button 行為**完全一致**:
  - 都 `POST /api/refresh` (no date param)
  - catch_up_refresh: 補 last_db_date+1 ~ today 所有 weekdays
  - **always include today** (= today data evolving, 一定 refetch)
  - **always include last_db_date** (v0.10.51 起): 「T 日夜盤」 = T 15:00 ~ T+1
    05:00 早上才釋出, 必須重抓昨天才不會 missing
  - **日盤未收盤時不寫 daily_summary** (v0.10.51): 早上跑 refresh, fut_price 早盤
    quote 已釋出但 op_legal day < 30 row → 跳過 daily_summary 寫入 (= 綜合整理
    13:30 收盤前不顯示今天 row)
  - **綜合整理完整性看核心欄位，不看 TAIFEX 商品總數** (v0.10.55):
    若交易所少了不影響綜合表的商品（例如 `東證期貨`），但 `op_legal_net`、CALL/PUT/CP、
    股票期貨法人淨部位等核心欄位都算得出來，仍會寫入 `daily_summary`
- API 仍保留 `?date=YYYY-MM-DD` (= override single-day) + `?catch_up=false` 給 backend testing
- UI: 跑時轉圈 spinner + 「抓取資料中…」 (v0.10.38)
- Status 白話訊息 (v0.10.38, v0.10.55 更新): 以 `daily_summary` 是否生成為準，
  不再把 `fut_legal` 商品總數 70/73 直接視為錯誤
- 三層正確性防護:
  1. Endpoint `actual_date == target` 防 stale (year-bug guard)
  2. Summary-field sanity: op day row count + 綜合表核心欄位都必須可計算
  3. Conflict detection: snapshot DB before refresh, 比對 9 cols diff > 0.5% 列出
  4. TWII sanity: 加權指數優先 TWSE FMTQIK、fallback FinMind，且需與 TX close 差距合理
- 跑完 outlier audit on 補的 dates (day-over-day mkt_cap / margin vs TWII)
- 兩 view (主表 / 綜合整理) 都 query `daily_summary`, refresh 後**自動 reload** (無需 Ctrl+F5, v0.10.28)
- 兩 view header 都有 Refresh button (主表 / 綜合整理 都可 trigger refresh)
- API responses 加 `Cache-Control: no-cache` 強制 browser fresh fetch

### 主表 layout (v0.10.29-32)
- `table-layout: fixed` — col widths 鎖死, 切日期不抖動 (v0.10.29)
- `max-width: 1300px` (v0.10.32, 從 1050 拉寬容下日期/header)
- col widths 經 Playwright 多 viewport / 多 dates 驗證 0 overflow
  (corner cell 14% 容 「For YYYY/M/D(週) 開盤前看」, 開盤前多空 12% 容 header + paren)
- 數字 cells `font-variant-numeric: tabular-nums` (v0.10.32)
  - 每 char (digit/comma/minus/paren) 等寬 9.5px
  - row 之間 digit 位置上下對齊 (column-style alignment)

### 綜合整理 view 功能 (v0.10.x)
- **18 cols** layout：For 開盤前看 / 前一日 / 加權指數 / 台指期收盤 / **OTC指數** /
  法人淨部位 / 開盤前多空 / CALL / PUT / CP合計 / 選擇權開盤前多空 / 股期 /
  上市%/上櫃% / 上市億/上櫃億 / 上市兆/上櫃兆
  *(v0.10.42: 「指數收盤」 group 加第三 col「OTC指數」 = 上櫃指數收盤)*
- **電子選擇權月選結算日 highlight**：那 row 整列淡黃 (`#FEF3C7`)，hover 變 amber
- **色階 (融資餘額佔市值比)**：上市/上櫃 各自獨立綠 → 黃 → 紅 漸層
- **窄 viewport** (≤1500px) 自動橫向 scroll，每欄 nowrap fit
- **Header**: Refresh button + 回主表 button + 資料日期 / 綜合整理日期 / 上次 refresh info
  (v0.10.35, v0.10.55 加 `last_summary_date`)
- **「For 開盤前看」cell 可 click** → 跳主表該 view_date (v0.10.35)

## Backfill (歷史資料抓取)

```
python scripts/backfill.py --from 2024-01-01 --to today --sleep 0.6
python scripts/backfill.py --from 2024-01-01 --to 2024-12-31
python scripts/backfill.py --dates 2024-03-15,2024-03-18
```

**Limitations**:
- `twse_mkt_cap` (上市總市值) — `homeApi/mkt_cap` 只給最近 5 天；老資料從
  Excel migration「綜合整理」覆蓋 5 個月歷史，更早需另尋資料源。
- 其他 11 個 endpoint（含 v0.8 起新加的 `futDailyMarketReport`）都 honor date
  param，可以無上限 backfill。

**Backfill 專用 fast path**：
- `python scripts/backfill_fut_price.py [--from] [--to] [--only-missing]` —
  只跑 fut_price endpoint，比 full refresh 快約 3 倍。適合補齊 `tx_close` 欄。

## 已驗證資料正確性

### Backfill 涵蓋範圍 (v0.10.x 現況)
- DB 涵蓋 **2020-01-02 ~ 2026-05-07**，共 **1,538 個 trading days**
- 2023/05/05 起 TAIFEX 直抓 (TX/TE/TF/op/fut)
- 2020/01 ~ 2023/05/04 用 FinMind (TaiwanFuturesDaily + Options/Futures Institutional)
- 加權指數 1538 days 全段用 TWSE FMTQIK / FinMind `TaiwanStockPrice` data_id='TAIEX'
- 上市總市值 1538 days 全段 (263 official + 1275 interp via 週報 + TWII)
- 全部從官方 / 第三方 endpoints 真實抓取（非 Excel migration）
- TAIFEX endpoint cutoff = **2023/05/05**，更早只能用 FinMind (有 sub-product 限制)
- **仍缺**：2020-2023/05 段 信用餘額 (TWSE+TPEX) / 上櫃總市值 / 個股期合計法人
  + 2023-05-05 後 11 個 dates 也缺 信用餘額 (詳「已知尚未實作」段)

### Sanity check 結果
- **Row count / summary 一致性**：歷史段 op_legal day=30；`daily_summary` 以綜合表核心欄位
  完整為準，不再假設每日 `fut_legal` 商品總數一定是 73
- **連續性**：5 個 gap > 4 天 全部對應預期 holiday cluster（春節 ×2、清明 ×2、勞動 ×1）
- **隨機 sample 重 fetch**：5 個隨機 2025 dates 重打 endpoint 跟 DB **100% match**（net_lots、net_amt、oi_net_lots 三欄）
- **Holiday 對齊 TWSE 公告**：2025 18 個 weekday holiday，DB 跟 TWSE 公告
  ([holidaySchedule API](https://www.twse.com.tw/rwd/zh/holidaySchedule/holidaySchedule?date=20250101&response=json))
  18/18 完全一致，0 mismatch 兩邊

### Cross-holiday night session 處理
TAIFEX night endpoint 用「session 結束日」當 queryDate。當 holiday/long-weekend
中間夾 trading days 時，cross-holiday night session 會被 endpoint label 在
re-open 日。我們 **sweep 後重 label 到「假期前最後 trading day」** 才符合柴柴/輝哥
Excel 慣例。已驗證 14 個 cross-holiday absorbing dates 全部 day=30 night=6。

### Cross-check 對 Excel `4_7` / `2_23` ground truth
- **For 4/7 開盤前看（跨清明 4-day 連假）**：data_date 自動跳到 4/2，6 列
  總表跟 Excel R237-R245 freeze 1:1 match。
- **For 2/23 開盤前看（跨春節 12-day 連假）**：data_date 自動跳到 2/11，6 列
  總表跟 Excel R237-R245 freeze 1:1 match。

### Holiday-aware 邏輯（不需 hardcode 假期表）
- `data_date` = `MAX(date) FROM op_legal WHERE date < view_date AND daynight='day'`
- `view_date` (response) = `MIN(date) FROM op_legal WHERE date > data_date AND daynight='day'`
- Orphan night sweep = 把「該日無 day-session 但有 night-session」的 row 重 label
  到「之前最近有 day-session 的日期」。

## 已知尚未實作

- 損益圖（Excel「損益圖」sheet 的 9 checkbox S1-S3/U1-U6 互斥邏輯）— 用戶決定不做
- 自動排程 / 定時 refresh — 用戶決定不做

## 資料完整度 (v0.10.55, 1538 dates × 18 cols)

`scripts/full_sweep_all_cols.py` 曾於 v0.10.42 跑完全段 endpoint cross-check:
- **0 mismatch / 0 failed** — 歷史段 DB 跟 endpoint 真值 100% 一致
- v0.10.55 spot-check：2026-05-07 `daily_summary` 已生成，`twii_close=41,933.78`



`daily_summary` 16/17 cols 0 NULL（`op_pre_open_cp_net` 在 2020-2023/04 為 NULL
是預期，因 TAIFEX 夜盤 endpoint 那段沒料）。

### Audit / Sweep 工具 (v0.10.x 累積)
| script | 用途 |
|---|---|
| `scripts/audit_and_fix_all.py` | NULL audit + auto-fix (derive pct / interp / TWSE MI_MARGN) |
| `scripts/full_audit.py` | 8-section comprehensive audit (NULL / schema / derived / orphan / continuity / UI alignment / spot-check) |
| `scripts/detect_outliers.py` | 5-method outlier detection (weekly anchor / TWII MAD-z / day-over-day jumps for both mkt_cap & margin) |
| `scripts/sweep_margin_outliers.py` | 全段 1535 dates 對 TWSE MI_MARGN endpoint 比對, fix stale |
| `scripts/full_sweep_all_cols.py` | 全段 endpoint sweep (tx_close / twse_margin / tpex_margin / tpex_mkt_cap) |
| `scripts/audit_raw_vs_endpoint.py` | Random sample audit, 30 dates × 4 cols sanity-check |

### Outlier-detection 方法 (robust, 不用固定 threshold)
1. **Weekly anchor exact match** — `mkt_cap_weekly` vs `daily_summary` cell 對 cell
2. **TWII × ratio MAD-z** — rolling 21-day median absolute deviation, 5σ outlier
3. **Day-over-day mkt_cap jump** w/ TWII cross-check (mkt_cap > 3% 但 TWII < 3%)
4. **Margin / mkt_cap ratio MAD-z** — same logic for margin
5. **Day-over-day margin jump** w/ TWII cross-check (排除真實 market crash)

### Caveat: fut_pre_open_net 對 2020-2023/04 段
- 公式: `fut_pre_open_net = 日盤 OI net (大台等效) + 夜盤 net_lots`
- 但 TAIFEX 夜盤 endpoint cutoff = **2023/05/05**, FinMind 也沒歷史夜盤
- → 2020-2023/04 段 (~800 dates) `fut_pre_open_net` = `op_legal_net`
  (= 純日盤 OI, 沒夜盤加成)
- 看「綜合整理」view 那段「開盤前多空」 column 跟「台指期 法人淨部位」 一樣
  是預期, 不是 bug

## 上市總市值 (twse_mkt_cap_chao) 資料策略 (v0.10.0 起)

公開 endpoint `homeApi/mkt_cap` 只回最近 5 天 → 歷史靠下面組合補：

1. **TWSE 市值週報 .xls** (`mkt_cap_weekly` 表): 週頻、2005-09 起 1059 筆
2. **加權指數 daily** (`daily_summary.twii_close`): **FinMind `TaiwanStockPrice` data_id='TAIEX'** 抓
   （v0.9.7 原本用 TWSE `MI_5MINS_HIST` 但連續抓 50+ 月份觸發 WAF ban，
   改用 FinMind 全段 26 chunks 一次 backfill 完成）
3. **內插**: `daily_mkt_cap_chao = weekly_anchor × (TWII_daily / TWII_anchor)`

`mkt_cap_source` 欄區分:
- `'official'`: TWSE homeApi 抓的真值 (refresh 那天 + Excel migration import)
- `'interp'`: 用上述內插算的近似 (誤差預估 1-3%)
- `NULL`: 應該不再有 (v0.10.0 後 1536 trading days 全 cover)

Backfill 流程:
```
python scripts/import_weekly_mktcap.py "path/to/week1-new.xls"
# (TWII 直接用 inline FinMind script, 見 v0.10.0 changelog)
python scripts/recompute_mktcap_interp.py
```

**v0.10.1 起 refresh 後自動 trigger** `_post_refresh_aggregate()`:
- 該天若 mkt_cap NULL → 自動 interp
- 重算 `twse_margin_pct = margin / (mkt_cap × 10000)`

## 公式（v0.9.3 全 reverse-engineered）

- `op_call_net` / `op_put_net` / `stock_fut_legal_net` =
  外資 + 自營商 OI 淨口（**排除投信**，隱藏 Excel 慣例）
- `op_cp_net` = `op_call_net` - `op_put_net`
- `op_legal_net`（台指期 等效大台 OI 淨）=
  外資+自營商 OI 淨 of (大台 + 小台/4 + 微台/20)
  *微台 2022-03-28 launch，之前忽略*
- `fut_pre_open_net`（開盤前部位）= `op_legal_net` + 同樣 components 的夜盤交易淨
- `tx_close` = TX 近月收盤（`futDailyMarketReport` `commodity_id=TX` 第一筆）
- `twse_margin_amt_oku` = 仟元 / 100000（仟元 → 億元）
- `twse_mkt_cap_chao` = 億元 / 10000（億元 → 兆元）
- `tpex_mkt_cap_chao` = 佰萬元 / 1,000,000（佰萬元 → 兆元）
