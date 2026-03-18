"""
PROJECT: Beginner-Friendly E-commerce Price Intelligence Scraper (Portfolio Project)

TARGET WEBSITE (safe for practice):
- https://scrapeme.live/shop/  (WooCommerce demo store commonly used for scraping practice)

WHAT IT SCRAPES (Client-ready fields):
- product_name, price, rating, availability, product_url, scraped_at

HYBRID APPROACH (Selenium + BeautifulSoup + requests):
- Selenium: opens listing pages, handles dynamic rendering + scrolling + pagination + waits
- BeautifulSoup: parses listing HTML quickly to extract product links + name + price
- requests + BeautifulSoup: fetches each product detail page faster to get rating + stock

WHY THIS IS CLIENT-READY:
- Clean CSV output (Excel-friendly UTF-8-SIG) ready to deliver
- Logging to both console and logs/scraper.log (progress + errors)
- Safe error handling (missing fields, network errors, retries)
- Simple config variables at the top (easy to modify for other stores)

NOTE ABOUT "STEALTH":
- This script uses a realistic User-Agent (basic best practice).
- It does NOT include code to remove/override navigator.webdriver.
- Reason: that is an evasion technique and can be used to bypass protections on sites that disallow scraping.
- For real client work, always get permission and follow Terms/robots.txt.

HOW TO RUN (VS Code):
1) pip install selenium beautifulsoup4 requests
2) python scraper.py
3) Output CSV: output/products.csv
4) Logs: logs/scraper.log
"""

# ---------------------------- Imports (modules) ----------------------------

import csv  # CSV file banane aur write karne ke liye
import logging  # professional logs (progress/errors) ke liye
import random  # random delay (stability) ke liye
import re  # rating text se number nikalne ke liye
import time  # sleep/delay ke liye
from datetime import datetime  # timestamp add karne ke liye
from pathlib import Path  # folders create/manage karne ke liye

import requests  # fast HTTP calls (detail pages) ke liye
from bs4 import BeautifulSoup  # HTML parse karne ke liye

from selenium import webdriver  # browser automation ke liye
from selenium.webdriver.chrome.options import Options  # Chrome settings ke liye
from selenium.webdriver.common.by import By  # elements locate karne ke liye
from selenium.webdriver.support.ui import WebDriverWait  # smart waits ke liye
from selenium.webdriver.support import expected_conditions as EC  # wait conditions ke liye


# ---------------------------- CONFIG (easy to edit) ----------------------------

START_URL = "https://scrapeme.live/shop/"  # listing page jahan se scraping start hogi
MAX_PAGES = 5  # max kitne pages scrape karne hain (portfolio demo ke liye 5 enough)
HEADLESS = False  # True = browser hide, False = browser show (learning ke liye False)
SELENIUM_TIMEOUT = 15  # Selenium wait timeout seconds
REQUEST_TIMEOUT = 15  # requests timeout seconds
OUTPUT_CSV = "output/products.csv"  # final client CSV file
LOG_FILE = "logs/scraper.log"  # log file path

USER_AGENT = (  # realistic user-agent (basic practice)
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/121.0.0.0 Safari/537.36"
)


# ---------------------------- Logging Setup ----------------------------

def setup_logger() -> logging.Logger:  # logger function start
    Path(LOG_FILE).parent.mkdir(parents=True, exist_ok=True)  # logs folder ensure create
    logger = logging.getLogger("price_intelligence")  # logger object create
    logger.setLevel(logging.INFO)  # INFO level set (progress show)
    if logger.handlers:  # agar re-run pe handlers already hain
        return logger  # duplicate handlers se bachne ke liye return
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")  # log format
    console = logging.StreamHandler()  # console handler
    console.setFormatter(fmt)  # console format set
    file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")  # file handler
    file_handler.setFormatter(fmt)  # file format set
    logger.addHandler(console)  # console attach
    logger.addHandler(file_handler)  # file attach
    return logger  # ready logger return


# ---------------------------- Helper Functions ----------------------------

def human_delay(min_s: float = 0.6, max_s: float = 1.4) -> None:  # delay function
    time.sleep(random.uniform(min_s, max_s))  # random sleep for stability


def build_driver() -> webdriver.Chrome:  # selenium driver builder
    options = Options()  # chrome options object
    if HEADLESS:  # agar headless True hai
        options.add_argument("--headless=new")  # headless enable
    options.add_argument("--window-size=1366,768")  # normal window size
    options.add_argument(f"--user-agent={USER_AGENT}")  # UA set (basic stealth)
    options.add_argument("--disable-gpu")  # stability option
    options.add_argument("--log-level=3")  # chrome extra logs reduce
    driver = webdriver.Chrome(options=options)  # Chrome start (Selenium Manager handles driver)
    driver.implicitly_wait(2)  # small implicit wait (backup)
    return driver  # driver return


def scroll_to_bottom(driver: webdriver.Chrome, logger: logging.Logger) -> None:  # scroll function
    logger.info("Scrolling to load dynamic/lazy content...")  # log start
    last_height = driver.execute_script("return document.body.scrollHeight")  # initial page height
    stable = 0  # no-change counter
    while True:  # loop until page height stops changing
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")  # scroll bottom
        human_delay(0.7, 1.3)  # wait for content load
        new_height = driver.execute_script("return document.body.scrollHeight")  # new height
        if new_height == last_height:  # agar height same hai
            stable += 1  # counter increase
        else:  # agar height change hui
            stable = 0  # reset counter
        last_height = new_height  # update last height
        if stable >= 3:  # 3 rounds no change => stop
            break  # loop break
    driver.execute_script("window.scrollTo(0, document.body.scrollHeight - 600);")  # thora upar
    logger.info("Scrolling done.")  # log done


def parse_listing(html: str) -> list[dict]:  # listing parser function
    soup = BeautifulSoup(html, "html.parser")  # listing HTML parse
    cards = soup.select("li.product")  # product cards select
    items: list[dict] = []  # results list init
    for card in cards:  # each product card
        a = card.select_one("a.woocommerce-LoopProduct-link")  # product link tag
        url = a.get("href", "").strip() if a else ""  # product URL read
        name_tag = card.select_one("h2.woocommerce-loop-product__title")  # name tag
        name = name_tag.get_text(strip=True) if name_tag else ""  # name extract
        price_tag = card.select_one("span.woocommerce-Price-amount")  # price tag
        price = price_tag.get_text(strip=True) if price_tag else ""  # price extract
        if url:  # url must exist
            items.append({"product_url": url, "product_name": name, "price": price})  # store basic info
    return items  # items list return


def fetch_detail(session: requests.Session, url: str, logger: logging.Logger) -> dict:  # detail fetcher
    for attempt in range(1, 3):  # 2 attempts simple retry
        try:  # try start
            r = session.get(url, timeout=REQUEST_TIMEOUT)  # request detail page
            r.raise_for_status()  # raise if HTTP error
            soup = BeautifulSoup(r.text, "html.parser")  # detail HTML parse

            rating_div = soup.select_one("div.star-rating")  # rating div
            aria = rating_div.get("aria-label", "") if rating_div else ""  # aria-label text
            m = re.search(r"Rated\s+([\d.]+)\s+out of\s+5", aria)  # rating number
            rating = m.group(1) if m else ""  # rating value

            stock_tag = soup.select_one("p.stock")  # stock tag
            availability = stock_tag.get_text(strip=True) if stock_tag else ""  # stock text

            return {"rating": rating, "availability": availability}  # detail dict return
        except Exception as e:  # error handle
            logger.error(f"Detail fetch failed (attempt {attempt}) | {url} | {e}")  # log error
            time.sleep(0.8 + attempt * 0.5)  # small wait before retry
    return {"rating": "", "availability": ""}  # final fallback empty


def save_csv(rows: list[dict], logger: logging.Logger) -> None:  # save function
    Path(OUTPUT_CSV).parent.mkdir(parents=True, exist_ok=True)  # output folder ensure
    if not rows:  # if no data
        logger.info("No rows to save.")  # log
        return  # stop
    cols = ["product_name", "price", "rating", "availability", "product_url", "scraped_at"]  # column order
    with open(OUTPUT_CSV, "w", newline="", encoding="utf-8-sig") as f:  # Excel-friendly encoding
        w = csv.DictWriter(f, fieldnames=cols)  # csv writer
        w.writeheader()  # header write
        w.writerows(rows)  # all rows write
    logger.info(f"CSV saved: {OUTPUT_CSV} | Rows: {len(rows)}")  # log success


# ---------------------------- Main Program ----------------------------

def main() -> None:  # main function start
    logger = setup_logger()  # logger ready
    logger.info("Scraper started.")  # start log

    driver = build_driver()  # selenium driver create

    session = requests.Session()  # requests session for fast calls
    session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"})  # headers set

    results: list[dict] = []  # final results list
    seen_urls: set[str] = set()  # duplicates avoid

    try:  # main try block
        driver.get(START_URL)  # open start url
        logger.info(f"Opened: {START_URL}")  # log

        page = 1  # page counter
        while page <= MAX_PAGES:  # paginate until max pages
            logger.info(f"--- Page {page}/{MAX_PAGES} ---")  # log page

            WebDriverWait(driver, SELENIUM_TIMEOUT).until(  # wait for products to appear
                EC.presence_of_all_elements_located((By.CSS_SELECTOR, "li.product"))  # product card selector
            )

            scroll_to_bottom(driver, logger)  # scroll to ensure lazy content loaded
            human_delay(0.4, 1.0)  # small delay

            items = parse_listing(driver.page_source)  # parse listing via BS4
            logger.info(f"Products found on page: {len(items)}")  # log count

            for item in items:  # each listing item
                url = (item.get("product_url") or "").strip()  # url read
                if not url or url in seen_urls:  # empty/duplicate check
                    continue  # skip
                seen_urls.add(url)  # mark seen

                logger.info(f"Scraping detail: {url}")  # log detail start
                detail = fetch_detail(session, url, logger)  # fetch rating + stock

                row = {  # final row build
                    "product_name": item.get("product_name", ""),  # name from listing
                    "price": item.get("price", ""),  # price from listing
                    "rating": detail.get("rating", ""),  # rating from detail page
                    "availability": detail.get("availability", ""),  # stock from detail page
                    "product_url": url,  # product link
                    "scraped_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),  # timestamp
                }

                results.append(row)  # store row
                logger.info(f"OK | {row['product_name']} | {row['price']} | Rating: {row['rating']}")  # progress log
                human_delay(0.6, 1.4)  # polite delay

            next_btns = driver.find_elements(By.CSS_SELECTOR, "a.next.page-numbers")  # next page button
            if not next_btns:  # if no next button
                logger.info("No next page found. Stopping.")  # log stop
                break  # stop pagination

            driver.execute_script("arguments[0].scrollIntoView(true);", next_btns[0])  # bring into view
            human_delay(0.4, 1.0)  # small delay
            next_btns[0].click()  # click next
            human_delay(0.7, 1.4)  # wait after click

            page += 1  # increment page counter

        save_csv(results, logger)  # save final CSV

    except Exception as e:  # unexpected error
        logger.error(f"Unexpected error: {e}")  # log error

    finally:  # cleanup always
        try:
            driver.quit()  # close browser
        except Exception:
            pass  # ignore close errors
        try:
            session.close()  # close requests session
        except Exception:
            pass  # ignore close errors
        logger.info("Scraper finished.")  # end log


# ---------------------------- Entry Point ----------------------------

if __name__ == "__main__":  # only run when file executed directly
    main()  # run main