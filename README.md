# NYCU Generative AI Homework 4 - PTT Stock Crawler

## 📢 重要更新通知 (Latest Updates)

- **[2026/05/07]**: 評分腳本 `eval.py` 的第一部分評分需要用到 `popular_articles.jsonl`，請務必確保本地環境具備此檔案進行測試。
- **[2026/05/05]**: 繳交時**只能繳交一份** Python 檔案，檔名必須為 `{student_id}.py`（例如：`414581006.py`）。

## 🎯 目標

開發一個 Python 腳本，爬取 PTT Stock 板 **2025 年一整年** 的文章資訊。

- **2025 年起點文章**：`[心得] 2024年報`
- **繳交期限**：2026/05/19 23:59

---

## 🚀 執行功能需求

腳本需透過命令列界面 (CLI) 支援以下四種功能：

### 1. Crawl (資料爬取)

- **功能**：爬取 2025 年所有 Stock 版文章。
- **過濾條件**：
  - 忽略標題含 `[公告]` 或 `Fw: [公告]`。
  - 忽略標題為空字串或缺少網址的文章。
  - 標題以「文章列表頁面」顯示的為準。
- **指令**：`$ python {student_id}.py crawl`
- **輸出檔案**：
  - `articles.jsonl`：包含所有合格文章。
  - `popular_articles.jsonl`：僅包含「推爆」文章（推文減噓文 > 100）。
- **JSON 格式**：`{"date": "{文章日期}", "title": "{文章標題}", "url": "{文章網址}"}`

### 2. Push (推噓文統計)

- **功能**：統計 `{start_date}` 至 `{end_date}` 區間內的推噓文資訊。
- **指令**：`$ python {student_id}.py push {start_date} {end_date}`
- **輸出**：產出 `push_{start_date}_{end_date}.json`。
- **內容**：推/噓文總數及各自前 10 名 User ID 與次數。

### 3. Popular (推爆圖床統計)

- **功能**：統計區間內「推爆」文章數，並抓取所有圖片 URL。
- **圖片定義**：開頭為 `http` 或 `https`，結尾為 `.jpg`, `.jpeg`, `.png`, `.gif` (不限大小寫)。
- **指令**：`$ python {student_id}.py popular {start_date} {end_date}`
- **輸出**：產出 `popular_{start_date}_{end_date}.json`。

### 4. Keyword (關鍵字檢索)

- **功能**：搜尋內文包含關鍵字的文章，統計其圖片 URL。
- **範圍**：從「作者」(含) 到「※ 發信站」(不含)。若無「※ 發信站」標記則忽略該文。
- **指令**：`$ python {student_id}.py keyword {start_date} {end_date} {keyword}`
- **輸出**：產出 `keyword_{start_date}_{end_date}_{keyword}.json`。

---

## 🛠 測試環境與規範

- **作業系統**：Ubuntu 24.04
- **Python 版本**：3.12.3
- **允許套件**：`beautifulsoup4`, `requests`, `scrapy`, `pandas`, `tqdm`, `click`, `httpx`, `lxml`, `pyquery`, `html5lib`
- **比對工具**：執行 `python eval.py 2025_answer outputs` 以檢查正確性
- **評分注意**：
  - Crawl 佔 25%，其餘三項各佔 25% (各測 5 組參數)
  - 若格式有誤但修正後可執行，成績 x0.8；無法執行則 0 分
  - 執行超過時限會被強制結束
.
├── 2025_answer/             # 助教提供的答案參考格式
│   ├── articles.jsonl
│   └── keyword_0601_0631_台股.json
│   └── popular_0401_0731.json
│   └── popular_articles.jsonl
│   └── push_0304_0430.json
├── outputs/                 # 您的程式產出的檔案
│   ├── articles.jsonl
│   └── keyword_0601_0631_台股.json
├── {student_id}.py          # 您的腳本
└── eval.py                  # 比對工具
└── popular_articles.jsonl   # 評分腳本 eval.py 的第一部分評分需要用到

## 📝 實作備註

- 建議 Crawl 使用 **Append 模式** 開檔寫入，避免異常中斷。
- 多行程請用 `os.cpu_count()` 取得處理器數量並適當調整。
- PTT 資料具變動性，`2025_answer` 僅供參考，最終以批改時產生的答案為準。

---

這份作業要求嚴謹，特別是檔名格式和 `popular_articles.jsonl` 的角色，請在開發時多加留意。祝您作業順利！