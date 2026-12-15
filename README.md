# PTT Stock 板全年資料爬蟲與社群情緒分析

一套 Python CLI 資料管線：完整爬取 PTT Stock 板 2025 年一整年的文章索引，並在此之上提供推／噓文統計、推爆文章圖床彙整與關鍵字檢索四種分析功能，輸出結構化 JSON／JSONL 供後續研究使用。

## 亮點與成果

- **全年完整覆蓋**：從看板最新頁面往回掃描至 2025 年起點文章「[心得] 2024年報」，涵蓋 2025 年 365 天的 Stock 板文章；repo 內附實際爬取產出的 `articles.jsonl`（約 4.2 MB）與 `popular_articles.jsonl`。
- **推爆文章萃取**：以列表頁推文數（推 − 噓 ≥ 100，含「爆」標記解析）篩選，2025 年共萃取 **62 篇**推爆文章（日期範圍 01/02–12/11）。
- **多執行緒分析**：推噓統計、圖床彙整、關鍵字檢索皆以 `ThreadPoolExecutor` 平行抓取文章頁面，worker 數為 `min(os.cpu_count(), 8)`，最高 8 條執行緒。
- **穩健的抓取設計**：共用 `requests.Session` 保持連線、設定 `over18` cookie 跳過年齡確認、瀏覽器 User-Agent、每頁最多重試 5 次（timeout 15 秒、間隔 1 秒）。
- **雙重日期驗證**：除列表頁日期外，再由文章 URL 中的 Unix timestamp（`M.<timestamp>.A.`）二次確認文章落在 2025 年（UTC+8）範圍內，避免跨年文章誤入。

## 技術棧

Python · Requests · BeautifulSoup4（lxml parser）· Click（CLI）· ThreadPoolExecutor · JSON／JSONL

開發環境：Ubuntu 24.04、Python 3.12.3。`requirements.txt` 另含 pandas、tqdm、httpx、scrapy、pyquery、html5lib 等套件，主程式實際使用的是 requests、beautifulsoup4、lxml 與 click。

## 系統架構與方法

整體流程分為「索引爬取」與「內容分析」兩層：先建立全年文章索引（JSONL），後續三種分析皆以索引為輸入、平行抓取文章內頁。

```text
PTT Stock 板列表頁（index*.html）
        │  由最新頁往回掃描至 2025 起點文章
        ▼
列表解析（BeautifulSoup + lxml）
  標題／日期／URL／推文數，過濾 [公告]、空標題、缺 URL
        │  URL timestamp 二次驗證年份
        ▼
articles.jsonl ──────────────► popular_articles.jsonl（推 − 噓 ≥ 100）
        │
        ├─ push：平行抓取推噓文 → 總數 + 前 10 名使用者
        ├─ popular：推爆文章數 + 圖片 URL 彙整
        └─ keyword：內文關鍵字檢索 + 圖片 URL 彙整
```

### 1. Crawl（資料爬取）

- 從看板最新 index 頁碼往回逐頁掃描，直到找到 2025 年起點文章「[心得] 2024年報」（01/01），再依時間由舊到新寫出。
- 過濾條件：忽略標題含 `[公告]` 或 `Fw: [公告]`、標題為空或缺少網址的文章；標題以文章列表頁面顯示為準。
- 推文數解析：列表頁「爆」視為 100、「X1」–「XX」視為負值，其餘直接轉整數；推爆定義為推 − 噓 ≥ 100。
- 輸出 `articles.jsonl`（全部合格文章）與 `popular_articles.jsonl`（僅推爆文章），每行格式為 `{"date": "MMDD", "title": "文章標題", "url": "文章網址"}`。

### 2. Push（推／噓文統計）

- 統計指定日期區間（MMDD）內所有文章的推文與噓文，解析每篇文章的 `div.push` 區塊（`push-tag` 與 `push-userid`）。
- 輸出 `outputs/push_{start_date}_{end_date}.json`，內容為推／噓總數及各自前 10 名 User ID 與次數。

### 3. Popular（推爆文章圖床統計）

- 統計區間內推爆文章數，並抓取文章中所有圖片 URL（`http`／`https` 開頭、`.jpg`／`.jpeg`／`.png`／`.gif` 結尾，不分大小寫，以正則式比對 `<a href>`）。
- 輸出 `outputs/popular_{start_date}_{end_date}.json`，包含 `number_of_popular_articles` 與 `image_urls`。

### 4. Keyword（關鍵字檢索）

- 搜尋文章內文（「作者」至「※ 發信站」之前；無「※ 發信站」標記者忽略）包含關鍵字的文章，統計其圖片 URL。
- 輸出 `outputs/keyword_{start_date}_{end_date}_{keyword}.json`，包含 `image_urls`。

## 專案結構

```text
.
├── <主程式>.py              # 爬蟲與四種 CLI 分析功能（repo 內唯一的 .py 主程式）
├── eval.py                  # 輸出格式比對／驗證工具
├── articles.jsonl           # 2025 年全年文章索引（實際爬取產出）
├── popular_articles.jsonl   # 2025 年推爆文章索引（62 篇）
├── requirements.txt         # Python 依賴
└── README.md
```

## 如何執行

```bash
pip install -r requirements.txt
```

以下 `<主程式>.py` 請替換為 repo 內主程式的實際檔名（或自行改名為 `main.py` 後使用）：

```bash
# 1. 爬取 2025 年全年文章索引
python <主程式>.py crawl

# 2. 推／噓文統計（日期格式 MMDD）
python <主程式>.py push 0304 0430

# 3. 推爆文章與圖片 URL 統計
python <主程式>.py popular 0401 0731

# 4. 關鍵字檢索（範例：台股）
python <主程式>.py keyword 0601 0631 台股
```

`push`、`popular`、`keyword` 的結果寫入 `outputs/` 目錄。`eval.py` 可用於比對輸出格式：`python eval.py 2025_answer outputs`（需自行準備參考答案目錄）。

## 實驗結果與產出

- `articles.jsonl`：2025 年 Stock 板全年文章索引（約 4.2 MB），每筆含日期、標題與 URL。
- `popular_articles.jsonl`：**62 篇**推爆文章（推 − 噓 ≥ 100），日期分布於 2025/01/02–2025/12/11，首篇為「[情報] 114年01月02日 三大法人買賣金額統計表」。
- 三種分析功能皆輸出結構化 JSON，可直接供後續社群情緒、熱門議題或圖床內容分析使用。

> 備註：PTT 資料具變動性（文章可能被刪除或推文數持續變化），重新執行 `crawl` 的結果會與 repo 內附版本略有差異。爬取時請遵守 PTT 使用規範並控制請求頻率。
