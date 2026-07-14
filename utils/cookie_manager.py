import json
import os
from datetime import datetime
from pathlib import Path

from config.settings import COOKIE_DIR, get_random_ua


def parse_cookie_string(cookie_string):
    cookies = []
    for item in cookie_string.split(";"):
        item = item.strip()
        if "=" in item:
            name, value = item.split("=", 1)
            cookies.append({
                "name": name.strip(),
                "value": value.strip(),
                "domain": ".facebook.com",
                "path": "/",
                "httpOnly": False,
                "secure": True,
                "sameSite": "Lax",
            })
    return cookies


def parse_cookie_json(cookie_json_str):
    try:
        data = json.loads(cookie_json_str)
        if isinstance(data, list):
            for c in data:
                c.setdefault("domain", ".facebook.com")
                c.setdefault("path", "/")
            return data
        return []
    except json.JSONDecodeError:
        return None


def save_cookies(cookies, account_name):
    filename = COOKIE_DIR / f"{account_name}.json"
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(cookies, f, indent=2)
    return filename


def load_cookies(account_name):
    filename = COOKIE_DIR / f"{account_name}.json"
    if not filename.exists():
        return None
    with open(filename, "r", encoding="utf-8") as f:
        return json.load(f)


def list_cookies():
    accounts = []
    for f in COOKIE_DIR.glob("*.json"):
        accounts.append(f.stem)
    return accounts


def delete_cookie(account_name):
    filename = COOKIE_DIR / f"{account_name}.json"
    if filename.exists():
        filename.unlink()
        return True
    return False


def get_cookie_status(account_name):
    import asyncio
    import sys
    from core.browser import check_cookie_live
    cookies = load_cookies(account_name)
    if not cookies:
        return "Die"
    try:
        if sys.platform == "win32":
            asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            result = loop.run_until_complete(check_cookie_live(cookies))
            return "Live" if result else "Die"
        finally:
            try:
                loop.run_until_complete(loop.shutdown_asyncgens())
                loop.run_until_complete(loop.shutdown_default_executor())
            except Exception:
                pass
            loop.close()
            asyncio.set_event_loop(None)
    except Exception:
        return "Die"
