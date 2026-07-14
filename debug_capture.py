import asyncio
import json
import sys
import os
from datetime import datetime
sys.path.insert(0, ".")

from core.browser import BrowserManager
from utils.cookie_manager import load_cookies


async def capture():
    account = input("Nhập tên account (VD: vutran): ").strip()
    target_url = input("Nhập URL profile cần scrape: ").strip()

    cookies = load_cookies(account)
    if not cookies:
        print("Không load được cookie")
        return

    os.makedirs("debug_output", exist_ok=True)

    manager = BrowserManager()
    context = await manager.start(cookies=cookies, headless=False)
    page = await manager.new_page()

    captured = []

    async def on_response(response):
        url = response.url
        captured.append(url)
        if any(p in url for p in ["/graphql", "/api/", "/async/"]):
            try:
                body = await response.body()
                text = body.decode("utf-8", errors="replace")
                fname = f"debug_output/response_{len(captured)}_{datetime.now().strftime('%H%M%S')}.json"
                with open(fname, "w", encoding="utf-8") as f:
                    f.write(f"// URL: {url}\n")
                    f.write(f"// Status: {response.status}\n")
                    f.write(text[:50000])
                print(f"Saved: {fname} ({len(text)}b)")
            except Exception as e:
                print(f"Error reading {url}: {e}")

    page.on("response", on_response)

    print(f"\nNavigating to {target_url}...")
    await page.goto(target_url, wait_until="domcontentloaded", timeout=60000)
    print("Page loaded. Waiting 5s...")
    await asyncio.sleep(5)

    print(f"\nCaptured {len(captured)} responses total")
    print("\nScroll manually or press Enter to scroll...")

    for i in range(5):
        input(f"\nPress Enter to scroll #{i+1}...")
        await page.evaluate("window.scrollBy(0, 1500)")
        await asyncio.sleep(4)
        print(f"After scroll #{i+1}: {len(captured)} responses")

    input("\nPress Enter to close browser...")
    await manager.close()
    print(f"\nDone. {len(captured)} responses captured to debug_output/")


if __name__ == "__main__":
    asyncio.run(capture())
