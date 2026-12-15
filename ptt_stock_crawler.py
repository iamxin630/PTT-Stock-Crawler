import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

import click
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://www.ptt.cc" # PTT 的官方主域名
BOARD = "Stock" # 本次作業指定爬取的板
SESSION = requests.Session() # 建立一個 Session ，可以在多次請求間保持連線狀態
SESSION.cookies.set("over18", "1") # 設置 Cookie 以跳過 PTT 的是否滿 18 歲確認頁面

HEADERS = { # 設置 User-Agent 模擬真實瀏覽器行為
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

IMAGE_RE = re.compile( # 圖片正則表達式
    r'https?://\S+\.(?:jpg|jpeg|png|gif)', re.IGNORECASE
)

# 2025-01-01 00:00:00 UTC+8 in Unix time
YEAR_2025_START = 1735660800
# 2026-01-01 00:00:00 UTC+8 in Unix time
YEAR_2025_END = 1767196800


def url_to_timestamp(url):
    """Extract Unix timestamp from PTT article URL like M.1735671336.A.BD5.html."""
    m = re.search(r'/M\.(\d+)\.A\.', url)
    if m:
        return int(m.group(1))
    return 0


def is_2025_article(url):
    """Return True if the article URL's timestamp falls within 2025 (UTC+8)."""
    ts = url_to_timestamp(url)
    return YEAR_2025_START <= ts < YEAR_2025_END

# 具備重試機制的網頁抓取
def get_page(url, retries=5, delay=1):
    for i in range(retries):
        try:
            resp = SESSION.get(url, headers=HEADERS, timeout=15)
            resp.raise_for_status()
            return resp.text
        except Exception:
            if i < retries - 1:
                time.sleep(delay)
    return None


def parse_push_count(nrec_text):
    """Parse push count from nrec div text. Returns integer (positive=push, negative=boo)."""
    text = nrec_text.strip()
    if text == "爆":
        return 100
    if text.startswith("X"):
        rest = text[1:]
        if rest == "X" or rest == "":
            return -100
        try:
            return -int(rest)
        except ValueError:
            return -100
    try:
        return int(text)
    except ValueError:
        return 0


def get_article_list_page(url):
    """Fetch and parse a board index page. Returns (articles, prev_url)."""
    html = get_page(url) # 取得網頁原始碼
    if not html:
        return [], None
    soup = BeautifulSoup(html, "lxml") # 使用 lxml 解析器將 HTML 轉化為可搜尋的物件

    # Get previous page link
    prev_url = None
    btns = soup.select("div.btn-group-paging a") # 定位到 PTT 頁面上方的分頁按鈕區塊
    for btn in btns:
        if "上頁" in btn.text:
            prev_url = BASE_URL + btn["href"]
            break

    articles = []
    # 遍歷網頁中每一行文章條目
    for entry in soup.select("div.r-ent"):
        # 尋找文章標題所在的超連結標籤
        title_tag = entry.select_one("div.title a")
        if not title_tag:
            continue
        title = title_tag.text.strip()
        href = title_tag.get("href", "").strip()
        if not title or not href:
            continue
        # Skip announcements
        if "[公告]" in title or "Fw: [公告]" in title:
            continue

        url_full = BASE_URL + href
        date_tag = entry.select_one("div.date")
        date_str = date_tag.text.strip() if date_tag else ""
        # Convert " 1/01" or "12/31" to "MMDD"
        date_str = date_str.strip().replace("/", "")
        if len(date_str) == 3:
            date_str = "0" + date_str  # e.g. "101" -> "0101"

        nrec_tag = entry.select_one("div.nrec span")
        nrec_text = nrec_tag.text if nrec_tag else "0"
        push_count = parse_push_count(nrec_text)

        articles.append({
            "date": date_str,
            "title": title,
            "url": url_full,
            "push_count": push_count,
        })

    return articles, prev_url


def find_start_index_url():
    """找出 PTT Stock 板最新的頁碼"""
    # Get the latest index page number
    html = get_page(f"{BASE_URL}/bbs/{BOARD}/index.html")
    if not html:
        return None
    # 將網頁 HTML 字串轉換成結構化的樹狀物件，讓程式可以用 CSS 選擇器來尋找標籤
    soup = BeautifulSoup(html, "lxml")
    # 使用 CSS 選擇器，選取畫面上方分頁導覽按鈕區
    btns = soup.select("div.btn-group-paging a")
    for btn in btns:
        if "上頁" in btn.text:
            href = btn["href"]
            # e.g. /bbs/Stock/index10038.html -> 10038
            m = re.search(r'index(\d+)\.html', href)
            if m:
                # 上一頁頁碼 + 1 就是目前最新的頁碼
                current_page = int(m.group(1)) + 1
                return current_page
    return None


def crawl_all_articles():
    """Crawl all 2025 articles from PTT Stock board."""
    print("Finding starting page...")
    current_max = find_start_index_url()
    if not current_max:
        print("Failed to find starting page")
        return

    articles_path = "articles.jsonl"
    popular_path = "popular_articles.jsonl"

    # Search backwards to find the page with start article
    # The start article '[心得] 2024年報' is dated 0101
    # We need to find pages that contain 2025 articles
    # Strategy: scan from current page backwards until we pass 2025/01/01

    print(f"Current latest page index: {current_max}")

    all_articles = []
    stop_crawling = False
    # 將當前最新（最大）的頁碼賦值給變數 page_num，準備從最新的頁面倒著（由新到舊）往前掃描
    page_num = current_max

    print("Scanning pages to collect 2025 articles...")

    found_start = False
    pages_to_process = []

    while page_num >= 1:
        # 組合出該分頁的完整網址
        url = f"{BASE_URL}/bbs/{BOARD}/index{page_num}.html"
        # 抓取該分頁內的文章列表與上一頁連結
        articles, prev_url = get_article_list_page(url)

        if not articles and not prev_url:
            break
        
        # 將當前的 (頁碼, 文章列表) 打包成一個元組（Tuple），塞進 pages_to_process 中
        pages_to_process.append((page_num, articles))

        # Check if this page contains the start article
        for art in articles:
            if "[心得] 2024年報" in art["title"] and art["date"] == "0101":
                found_start = True
                break

        if found_start:
            break

        page_num -= 1
        if page_num % 50 == 0:
            print(f"  Scanning page {page_num}...")

    if not found_start:
        print("Warning: Could not find start article, using all collected articles")

    # Process pages in order (oldest first)
    print(f"Processing {len(pages_to_process)} pages...")
    # 變成「從舊到新」的歷史順序
    pages_to_process.reverse()

    start_found = False
    with open(articles_path, "w", encoding="utf-8") as af, \
         open(popular_path, "w", encoding="utf-8") as pf:

        for page_num, articles in pages_to_process:
            for art in articles:
                if not start_found:
                    # 檢查當前這篇文章是否就是起點文
                    if "[心得] 2024年報" in art["title"]:
                        start_found = True
                    else:
                        continue
                # 二次雙重保險檢查，確保這篇文章的發文時間精確落在 2025 年內
                if not is_2025_article(art["url"]):
                    continue
                record = {
                    "date": art["date"],
                    "title": art["title"],
                    "url": art["url"],
                }
                # 寫入 articles.jsonl
                af.write(json.dumps(record, ensure_ascii=False) + "\n")
                
                # 過濾推爆文章
                if art["push_count"] >= 100:
                    # 寫入 popular_articles.jsonl
                    pf.write(json.dumps(record, ensure_ascii=False) + "\n")

    print(f"Done! Articles saved to {articles_path} and {popular_path}")

# 資料載入器
def load_articles_jsonl(path="articles.jsonl"):
    articles = []
    with open(path, encoding="utf-8") as f:
        # 逐行讀取檔案
        for line in f:
            # 去除這行文字前後所有的空白字元、換行符號（\n）或縮排
            line = line.strip()
            if line:
                # 將這一行的 JSON 格式字串反序列化（Decode）轉換成 Python 的字典 (Dictionary)型態
                articles.append(json.loads(line))
    return articles


def date_in_range(date_str, start_date, end_date):
    """Check if date_str (MMDD) is in [start_date, end_date] (MMDD)."""
    return start_date <= date_str <= end_date


def fetch_article_content(url):
    """Fetch article and return full text content (from 作者 to ※ 發信站)."""
    html = get_page(url)
    if not html:
        return None, []

    soup = BeautifulSoup(html, "lxml")
    # 使用 CSS 選擇器 div#main-content 準確將這個核心區塊撈出來
    main_content = soup.select_one("div#main-content")
    if not main_content:
        return None, []

    return html, main_content


def get_push_boo_from_article(url):
    """Fetch article and return list of (tag, user_id) for push/boo."""
    html = get_page(url)
    if not html:
        return []

    soup = BeautifulSoup(html, "lxml")
    results = []
    # 撈出畫面上所有的留言區塊，並用迴圈逐一處理
    for push_div in soup.select("div.push"):
        # 尋找留言類型的符號，例如：推 、噓  或 →
        tag_span = push_div.select_one("span.push-tag")
        # 尋找發言者的 PTT 帳號（User ID）
        uid_span = push_div.select_one("span.push-userid")
        # 防呆檢查
        if not tag_span or not uid_span:
            continue
        # 取得標籤文字
        tag = tag_span.text.strip()
        uid = uid_span.text  # preserve trailing spaces — PTT pads user IDs to 12 chars
        # 打包成一個元組，塞進 results列表中
        results.append((tag, uid))

    return results


def get_images_from_article(url, keyword=None):
    """
    Fetch article content and extract image URLs from <a href> tags.
    For popular: collect all image href links from the entire page.
    For keyword: check the article body (before ※ 發信站) for the keyword;
                 if found, collect all image href links from the entire page.
    Returns list of image URLs, or None if article should be skipped (no ※ 發信站 when keyword mode).
    """
    html = get_page(url)
    if not html:
        return None

    soup = BeautifulSoup(html, "lxml")
    main_content = soup.select_one("div#main-content")
    if not main_content:
        return None

    if keyword is not None:
        # For keyword mode: check article body (before ※ 發信站) for keyword
        full_text = main_content.get_text("\n")
        station_idx = full_text.find("※ 發信站")
        if station_idx == -1:
            return None  # Per spec: ignore articles without ※ 發信站
        content_text = full_text[:station_idx]
        if keyword not in content_text:
            return []

    # Extract image URLs from <a href> tags across the entire page
    images = []
    for a in main_content.find_all("a", href=IMAGE_RE):
        images.append(a["href"])

    return images


@click.group()
def cli():
    pass


@cli.command()
def crawl():
    """Crawl all 2025 Stock board articles."""
    crawl_all_articles()


@cli.command()
@click.argument("start_date")
@click.argument("end_date")
def push(start_date, end_date):
    """Count push/boo statistics in date range."""
    articles = load_articles_jsonl()
    target_articles = [
        a for a in articles
        if date_in_range(a["date"], start_date, end_date)
    ]

    print(f"Found {len(target_articles)} articles in range {start_date}-{end_date}")

    push_counter = Counter()
    boo_counter = Counter()

    def process(art):
        data = get_push_boo_from_article(art["url"])
        return data

    max_workers = min(os.cpu_count() or 4, 8)
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(process, art): art for art in target_articles}
        done = 0
        for future in as_completed(futures):
            done += 1
            if done % 50 == 0:
                print(f"  Processed {done}/{len(target_articles)}...")
            results = future.result()
            for tag, uid in results:
                if tag == "推":
                    push_counter[uid] += 1
                elif tag == "噓":
                    boo_counter[uid] += 1

    push_top10 = [{"user_id": uid, "count": cnt}
                  for uid, cnt in push_counter.most_common(10)]
    boo_top10 = [{"user_id": uid, "count": cnt}
                 for uid, cnt in boo_counter.most_common(10)]

    output = {
        "push": {
            "total": sum(push_counter.values()),
            "top10": push_top10,
        },
        "boo": {
            "total": sum(boo_counter.values()),
            "top10": boo_top10,
        },
    }

    filename = f"push_{start_date}_{end_date}.json"
    os.makedirs("outputs", exist_ok=True)
    out_path = os.path.join("outputs", filename)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"Saved to {out_path}")


@cli.command()
@click.argument("start_date")
@click.argument("end_date")
def popular(start_date, end_date):
    """Count popular articles and collect image URLs in date range."""
    # Load popular articles from popular_articles.jsonl
    popular_articles_path = "popular_articles.jsonl"
    if not os.path.exists(popular_articles_path):
        # Fall back to outputs/popular_articles.jsonl
        popular_articles_path = os.path.join("outputs", "popular_articles.jsonl")

    if not os.path.exists(popular_articles_path):
        print("popular_articles.jsonl not found, loading from articles.jsonl with push count filter")
        popular_articles_path = None

    if popular_articles_path:
        target_articles = []
        with open(popular_articles_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    art = json.loads(line)
                    if date_in_range(art["date"], start_date, end_date):
                        target_articles.append(art)
    else:
        # Won't happen in normal flow
        target_articles = []

    print(f"Found {len(target_articles)} popular articles in range {start_date}-{end_date}")

    all_images = []

    def process(art):
        imgs = get_images_from_article(art["url"])
        return imgs if imgs else []

    max_workers = min(os.cpu_count() or 4, 8)
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(process, art): art for art in target_articles}
        done = 0
        for future in as_completed(futures):
            done += 1
            if done % 20 == 0:
                print(f"  Processed {done}/{len(target_articles)}...")
            all_images.extend(future.result())

    output = {
        "number_of_popular_articles": len(target_articles),
        "image_urls": all_images,
    }

    filename = f"popular_{start_date}_{end_date}.json"
    os.makedirs("outputs", exist_ok=True)
    out_path = os.path.join("outputs", filename)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"Saved to {out_path}")


@cli.command()
@click.argument("start_date")
@click.argument("end_date")
@click.argument("keyword")
def keyword(start_date, end_date, keyword):
    """Search articles with keyword and collect image URLs."""
    articles = load_articles_jsonl()
    target_articles = [
        a for a in articles
        if date_in_range(a["date"], start_date, end_date)
    ]

    print(f"Found {len(target_articles)} articles in range {start_date}-{end_date}")
    print(f"Searching for keyword: {keyword}")

    all_images = []

    def process(art):
        imgs = get_images_from_article(art["url"], keyword=keyword)
        return imgs if imgs else []

    max_workers = min(os.cpu_count() or 4, 8)
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(process, art): art for art in target_articles}
        done = 0
        for future in as_completed(futures):
            done += 1
            if done % 50 == 0:
                print(f"  Processed {done}/{len(target_articles)}...")
            all_images.extend(future.result())

    output = {
        "image_urls": all_images,
    }

    filename = f"keyword_{start_date}_{end_date}_{keyword}.json"
    os.makedirs("outputs", exist_ok=True)
    out_path = os.path.join("outputs", filename)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"Saved to {out_path}")


if __name__ == "__main__":
    cli()
