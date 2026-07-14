"""
Clone Chrome DevTools Network tab - bắt GraphQL requests/responses từ Facebook.
Dùng Playwright response event, chạy event loop liên tục.
"""
import json
import asyncio
from datetime import datetime
from typing import Callable, Optional


class NetworkCapture:
    def __init__(self, page, log_callback: Callable = print):
        self.page = page
        self.log = log_callback
        self._captured = []
        self._count = 0

    async def start(self):
        self.page.on("response", self._on_response)
        self.log("[NET] Listening for GraphQL responses...")

    async def _on_response(self, response):
        url = response.url
        if not self._is_graphql_url(url):
            return

        try:
            body = await response.body()
            text = body.decode("utf-8", errors="replace")
        except Exception as e:
            return

        if len(text) < 100:
            return

        self._count += 1
        self._captured.append({
            "url": url,
            "status": response.status,
            "body": text,
            "timestamp": datetime.now().isoformat(),
        })

        friendly = ""
        for qp in ["fb_api_req_friendly_name=", "doc_id=", "queries="]:
            if qp in url:
                idx = url.find(qp)
                friendly = url[idx:idx + 80]
                break

        self.log(f"  [{self._count}] {response.status} | {len(text)}b | {friendly or url[-60:]}")

    def _is_graphql_url(self, url):
        if not url or not isinstance(url, str):
            return False
        lower = url.lower()
        # Catch all GraphQL-like endpoints including reels
        return any(x in lower for x in [
            "/graphql", "graphqlbatch", "docid=",
            "fb_api_req_friendly_name=",
            "fb_api_caller_class=",
            "reel", "reels",
            "feed_story",
        ]) or ("/api/" in lower and "facebook.com" in lower)

    def get_graphql_responses(self):
        return [e["body"] for e in self._captured]

    def stop(self):
        self.log(f"[NET] Stopped. Total captured: {self._count}")


class DevToolsCapture:
    def __init__(self, cookies: list, log_callback: Callable = print):
        self.cookies = cookies
        self.log = log_callback
        self.page = None
        self.browser_manager = None
        self.network = None
        self._loop = None
        self._stop_event = asyncio.Event()

    async def _auto_scroll(self, scroll_count: int):
        if scroll_count <= 0:
            return
        import random

        self.log(f"[SCROLL] Bắt đầu auto-scroll {scroll_count} lần...")
        total_scrolled = 0
        total_count = 0

        # Phase 1: Initial batch at normal speed
        for i in range(scroll_count):
            if self._stop_event.is_set():
                return

            scroll_dist = random.randint(800, 1500)
            total_scrolled += scroll_dist
            total_count += 1

            delay = random.uniform(2.5, 5.0)
            self.log(f"[SCROLL] {i+1}/{scroll_count} +{scroll_dist}px (đợi {delay:.0f}s)...")
            try:
                await self.page.evaluate(f"window.scrollBy(0, {scroll_dist})")
                await asyncio.sleep(delay)

                if i % 3 == 2:
                    back = random.randint(50, 200)
                    await self.page.evaluate(f"window.scrollBy(0, -{back})")
                    await asyncio.sleep(1)

            except Exception as e:
                self.log(f"[SCROLL] Lỗi: {e}")
                break

        self.log(f"[SCROLL] Xong đợt đầu ({total_count} lần, ~{total_scrolled}px)")

        # Phase 2: Continue scrolling slowly until user clicks STOP
        self.log(f"[SCROLL] Tiếp tục scroll chậm cho đến khi bấm STOP...")
        while not self._stop_event.is_set():
            scroll_dist = random.randint(600, 1200)
            total_scrolled += scroll_dist
            total_count += 1

            delay = random.uniform(4.0, 7.0)
            try:
                await self.page.evaluate(f"window.scrollBy(0, {scroll_dist})")
                await asyncio.sleep(delay)

                if total_count % 4 == 0:
                    await self.page.evaluate(f"window.scrollBy(0, -{random.randint(50, 150)})")
                    await asyncio.sleep(1)

                if total_count % 10 == 0:
                    self.log(f"[SCROLL] Đã scroll {total_count} lần (~{total_scrolled}px). Bấm STOP khi đủ.")

            except Exception as e:
                self.log(f"[SCROLL] Lỗi: {e}")
                await asyncio.sleep(3)

    async def run(self, initial_url: str = "https://www.facebook.com/", scroll_count: int = 0):
        print("[DEBUG run] Importing BrowserManager...")
        from core.browser import BrowserManager

        print("[DEBUG run] Creating BrowserManager...")
        self.browser_manager = BrowserManager()
        print("[DEBUG run] Starting browser...")
        context = await self.browser_manager.start(cookies=self.cookies, headless=False)
        print("[DEBUG run] Creating page...")
        self.page = await self.browser_manager.new_page()

        print("[DEBUG run] Setting up network capture...")
        self.network = NetworkCapture(self.page, self.log)
        await self.network.start()

        print(f"[DEBUG run] Navigating to: {initial_url}")
        self.log(f"[NAV] Opening: {initial_url}")
        try:
            await self.page.goto(initial_url, wait_until="domcontentloaded", timeout=120000)
            print("[DEBUG run] Navigation done.")
            await asyncio.sleep(1)
        except Exception as e:
            print(f"[DEBUG run] Navigation error: {e}")
            self.log(f"[NAV] Warning: {e}")

        print("[DEBUG run] Page loaded.")
        self.log(f"[NAV] Page loaded. Đợi 90s cho Facebook tải hoàn tất...")
        for i in range(90):
            if self._stop_event.is_set():
                break
            await asyncio.sleep(1)
            if i % 15 == 0 and i > 0:
                self.log(f"[NAV]  ... còn {90-i}s")
        self.log(f"[NAV] OK. Browse & scroll normally.")
        self.log("[NAV] Press STOP when done.")

        if scroll_count > 0:
            self.log(f"[NAV] Auto-scroll: {scroll_count} lần, sau đó scroll chậm cho đến khi bấm STOP...")
            scroll_task = asyncio.create_task(self._auto_scroll(scroll_count))
            await asyncio.wait(
                [scroll_task, asyncio.create_task(self._stop_event.wait())],
                return_when=asyncio.FIRST_COMPLETED,
            )
            # After initial batch, keep waiting for STOP (scroll task continues in bg)
            if not self._stop_event.is_set():
                self.log("[NAV] Đã scroll xong đợt đầu. Đang scroll tiếp... Bấm STOP khi đủ dữ liệu.")
                await self._stop_event.wait()
        else:
            self.log("[NAV] Chế độ thủ công: bấm STOP khi muốn kết thúc.")
            await self._stop_event.wait()

        print("[DEBUG run] Stop signal received, exiting run()")

    def request_stop(self):
        self._stop_event.set()

    def close_browser(self):
        try:
            if self.browser_manager:
                import asyncio
                try:
                    loop = asyncio.get_running_loop()
                    if loop.is_running():
                        loop.create_task(self.browser_manager.close())
                        return
                except RuntimeError:
                    pass
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                loop.run_until_complete(self.browser_manager.close())
                loop.close()
                asyncio.set_event_loop(None)
        except Exception:
            pass

    async def wait_and_export(self):
        import pandas as pd
        from config.settings import EXPORT_DIR

        if self.network:
            self.network.stop()

        from core.graphql_parser import reset_search_skip
        reset_search_skip()

        bodies = self.network.get_graphql_responses() if self.network else []
        self.log(f"[PARSE] Đã capture {len(bodies)} GraphQL responses...")

        # Always save raw GraphQL JSON files
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        raw_dir = EXPORT_DIR / f"graphql_raw_{ts}"
        raw_dir.mkdir(parents=True, exist_ok=True)

        raw_files = []
        for idx, body in enumerate(bodies):
            try:
                text = body
                if text.startswith("for (;;);"):
                    text = text[9:]
                data = json.loads(text)
                fname = raw_dir / f"graphql_{idx+1:04d}.json"
                with open(fname, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                raw_files.append(str(fname))
            except Exception:
                fname = raw_dir / f"graphql_raw_{idx+1:04d}.json"
                with open(fname, "w", encoding="utf-8") as f:
                    f.write(body)
                raw_files.append(str(fname))

        self.log(f"[RAW] Đã lưu {len(raw_files)} file GraphQL JSON -> {raw_dir}")

        # Parse to extract posts (parse ALL JSON objects in batch responses)
        all_posts = []
        seen_ids = set()

        # Extract initial posts from script tags in DOM (first 6-8 posts are often here)
        if self.page:
            self.log("[PARSE] Đang trích xuất bài viết từ các thẻ script trong DOM...")
            js_extract = r"""
            () => {
                const results = [];
                const scripts = document.querySelectorAll('script[type="application/json"]');
                for (const script of scripts) {
                    try {
                        const data = JSON.parse(script.textContent);
                        results.push(data);
                    } catch(e) {}
                }
                return results;
            }
            """
            try:
                script_data = await self.page.evaluate(js_extract)
                self.log(f"[PARSE] Tìm thấy {len(script_data)} thẻ script JSON.")
                from core.graphql_parser import auto_parse
                for data in script_data:
                    posts = auto_parse(data)
                    for p in posts:
                        pid = p.get("post_id", "")
                        url = p.get("url", "")
                        key = pid if pid else url
                        if key and key not in seen_ids:
                            seen_ids.add(key)
                            all_posts.append(p)
            except Exception as e:
                self.log(f"[PARSE] Lỗi khi trích xuất từ script DOM: {str(e)}")

        for body in bodies:
            text = body
            if text.startswith("for (;;);"):
                text = text[9:]
            from core.graphql_parser import auto_parse_all
            posts = auto_parse_all(text)
            for p in posts:
                pid = p.get("post_id", "")
                url = p.get("url", "")
                key = pid if pid else url
                if key and key not in seen_ids:
                    seen_ids.add(key)
                    all_posts.append(p)
                elif not key:
                    all_posts.append(p)

        self.log(f"[RESULT] Trích xuất {len(all_posts)} bài viết unique (bao gồm từ script & network)")

        filepath = None
        if all_posts:
            cols = [
                "url", "post_id", "author_name", "author_id", "caption",
                "timestamp", "reactions", "comments", "shares",
                "media_type", "video_views", "top_reactions", "module_role",
            ]
            df = pd.DataFrame(all_posts)
            for c in cols:
                if c not in df.columns:
                    df[c] = ""
            df = df[cols]

            base = EXPORT_DIR / f"fb_devtools_{ts}"
            reel_file = str(base) + "_reels.xlsx"
            pv_file = str(base) + "_posts_videos.xlsx"

            # Split by media_type
            reel_df = df[df["media_type"].astype(str).str.lower() == "reel"]
            pv_df = df[df["media_type"].astype(str).str.lower() != "reel"]

            out_files = []
            if not reel_df.empty:
                reel_df.to_excel(reel_file, index=False, engine="openpyxl")
                out_files.append(reel_file)
                self.log(f"[EXPORT] Reels: {len(reel_df)} rows -> {reel_file}")
            if not pv_df.empty:
                pv_df.to_excel(pv_file, index=False, engine="openpyxl")
                out_files.append(pv_file)
                self.log(f"[EXPORT] Posts+Videos: {len(pv_df)} rows -> {pv_file}")

            filepath = out_files[0] if out_files else None
        else:
            self.log("[EXPORT] Không có dữ liệu bài viết để xuất Excel!")

        return all_posts, filepath
