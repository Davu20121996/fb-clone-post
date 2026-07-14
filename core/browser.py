import asyncio
import sys
from playwright.async_api import async_playwright

from config.settings import get_random_ua, PAGE_LOAD_TIMEOUT

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())


class BrowserManager:
    def __init__(self):
        self.playwright = None
        self.browser = None
        self.context = None
        self._pages = []

    async def start(self, cookies=None, headless=False):
        print("[DEBUG browser] Starting playwright...")
        self.playwright = await async_playwright().start()
        ua = get_random_ua()
        print(f"[DEBUG browser] Launching chromium (headless={headless})...")

        self.browser = await self.playwright.chromium.launch(
            headless=headless,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-web-security",
                "--disable-features=IsolateOrigins,site-per-process",
            ],
        )
        print("[DEBUG browser] Chromium launched. Creating context...")

        self.context = await self.browser.new_context(
            user_agent=ua,
            viewport={"width": 1366, "height": 768},
            locale="vi-VN",
            timezone_id="Asia/Ho_Chi_Minh",
        )
        print("[DEBUG browser] Context created. Adding init script...")

        await self.context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
            Object.defineProperty(navigator, 'languages', { get: () => ['vi-VN', 'vi', 'en'] });
        """)
        print(f"[DEBUG browser] Adding {len(cookies or [])} cookies...")

        if cookies:
            await self.context.add_cookies(cookies)

        print("[DEBUG browser] Browser ready!")
        return self.context

    async def new_page(self):
        page = await self.context.new_page()
        page.set_default_timeout(PAGE_LOAD_TIMEOUT)
        self._pages.append(page)
        return page

    async def close(self):
        for page in self._pages:
            try:
                await page.close()
            except Exception:
                pass
        self._pages.clear()

        if self.context:
            try:
                await self.context.close()
            except Exception:
                pass
            self.context = None

        if self.browser:
            try:
                await self.browser.close()
            except Exception:
                pass
            self.browser = None

        if self.playwright:
            try:
                await self.playwright.stop()
            except Exception:
                pass
            self.playwright = None


async def check_cookie_live(cookies):
    manager = BrowserManager()
    try:
        context = await manager.start(cookies=cookies, headless=True)
        page = await manager.new_page()
        await page.goto("https://www.facebook.com/", wait_until="domcontentloaded")
        await asyncio.sleep(3)
        title = await page.title()
        await manager.close()

        if "login" in title.lower() or "Log in" in title or "Đăng nhập" in title:
            return False
        return True
    except Exception:
        try:
            await manager.close()
        except Exception:
            pass
        return False
