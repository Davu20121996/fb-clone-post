import random
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = BASE_DIR / "data"
COOKIE_DIR = DATA_DIR / "cookies"
EXPORT_DIR = DATA_DIR / "exports"

COOKIE_DIR.mkdir(parents=True, exist_ok=True)
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

SCROLL_DELAY_MIN = 3
SCROLL_DELAY_MAX = 5
PAGE_LOAD_TIMEOUT = 60000
SCROLL_STEP = 1000
SCROLL_BACK = 200

MAX_POSTS_DEFAULT = 50
MAX_SCROLL_ATTEMPTS = 200

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.6367.208 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:127.0) Gecko/20100101 Firefox/127.0",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
]

EXCEL_COLUMNS = [
    "Tài khoản quét (Target User)",
    "Loại bài viết (Post / Reel)",
    "ID bài viết (Post ID)",
    "Đường dẫn (URL Bài viết/Reel)",
    "Thời gian đăng (Timestamp)",
    "Nội dung văn bản (Caption)",
    "Số lượt thích/Cảm xúc (Likes/Reactions)",
    "Số lượt bình luận (Comments)",
    "Số lượt chia sẻ (Shares)",
    "Thời gian quét (Scraped At)",
]


def get_random_ua():
    return random.choice(USER_AGENTS)


def get_scroll_delay():
    return random.uniform(SCROLL_DELAY_MIN, SCROLL_DELAY_MAX)
