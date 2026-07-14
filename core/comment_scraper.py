import asyncio
import json
import os
import traceback
from datetime import datetime
from typing import Callable, Optional

import pandas as pd

from core.browser import BrowserManager
from core.graphql_parser import parse_comment_response, parse_all_json
from config.settings import EXPORT_DIR


class CommentScraper:
    def __init__(self, cookies: list, log_callback: Callable = print):
        self.cookies = cookies
        self.log_callback = log_callback
        self.browser_manager = BrowserManager()
        self.page = None
        self._stopped = False
        self.all_comments = []
        self._seen_ids = set()
        self._captured_bodies = []
        self._raw_dir = None

    def log(self, msg):
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_callback(f"[{timestamp}] {msg}")

    def stop(self):
        self._stopped = True
        self.log("Đã yêu cầu dừng...")

    def close_browser(self):
        try:
            if self.browser_manager:
                import asyncio
                loop = asyncio.new_event_loop()
                loop.run_until_complete(self.browser_manager.close())
                loop.close()
        except Exception:
            pass

    async def _on_response(self, response):
        url = response.url
        if "graphql" not in url and "api/" not in url:
            return
        try:
            ct = response.headers.get("content-type", "")
            if "json" not in ct and "text" not in ct:
                return
            body = await response.text()
            if not body or len(body) < 100:
                return
            if body.startswith("for (;;);"):
                body = body[9:]
            self._captured_bodies.append(body)
        except Exception:
            pass

    async def _extract_page_data(self):
        js = """
        () => {
            const results = [];
            const scripts = document.querySelectorAll('script[type="application/json"]');
            for (const s of scripts) {
                try {
                    const data = JSON.parse(s.textContent);
                    results.push(data);
                } catch(e) {}
            }
            return results.slice(0, 50);
        }
        """
        try:
            data_chunks = await self.page.evaluate(js)
            if data_chunks:
                self.log(f"  Trích xuất {len(data_chunks)} JSON scripts từ trang")
                for item in data_chunks:
                    self._parse_and_extract(item)
            return data_chunks
        except Exception as e:
            self.log(f"  Lỗi trích xuất page data: {e}")
            return []

    async def run(self, post_url: str, max_scrolls: int = 30):
        self.all_comments = []
        self._seen_ids = set()
        self._captured_bodies = []
        self._stopped = False

        raw_ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._raw_dir = EXPORT_DIR / f"comment_raw_{raw_ts}"
        self._raw_dir.mkdir(parents=True, exist_ok=True)
        self._raw_idx = 0

        try:
            context = await self.browser_manager.start(cookies=self.cookies, headless=False)
            self.log("Trình duyệt đã khởi động.")

            self.page = await self.browser_manager.new_page()
            self.page.on("response", lambda resp: asyncio.ensure_future(self._on_response(resp)))

            self.log(f"Điều hướng đến: {post_url}")
            await self.page.goto(post_url, wait_until="domcontentloaded", timeout=60000)
            self.log("Đã tải trang. Đợi comment load...")
            await asyncio.sleep(5)

            # Phase 1: Extract initial comments from page source
            self.log("Trích xuất comments từ page source...")
            await self._extract_page_data()
            self._flush_captured()
            self.log(f"  Tổng comments ban đầu: {len(self.all_comments)}")

            # Phase 2: Scroll + click to load more via GraphQL
            self.log("Bắt đầu scroll để tải thêm comments...")
            scroll_count = 0
            last_count = 0
            stale_rounds = 0

            while not self._stopped and scroll_count < max_scrolls:
                self._flush_captured()

                if self._stopped:
                    break

                if len(self.all_comments) == last_count:
                    stale_rounds += 1
                    if stale_rounds >= 3:
                        self.log("Không có comment mới sau 3 lần thử. Dừng.")
                        break
                else:
                    stale_rounds = 0

                last_count = len(self.all_comments)
                scroll_count += 1
                self.log(f"Lượt {scroll_count}: {len(self.all_comments)} comments. Đang scroll...")

                await self.page.evaluate("window.scrollBy(0, 800)")
                await asyncio.sleep(3)

                for text in ["Xem thêm bình luận", "View more comments"]:
                    try:
                        btn = await self.page.query_selector(f'text="{text}"')
                        if btn:
                            await btn.click()
                            self.log(f"Đã click '{text}'")
                            await asyncio.sleep(3)
                    except Exception:
                        pass

            self._flush_captured()

            self.log(f"Hoàn tất thu thập: {len(self.all_comments)} comments")

            return self._export()

        except Exception as e:
            self.log(f"LỖI: {e}")
            traceback.print_exc()
            try:
                await self.browser_manager.close()
            except Exception:
                pass
            return None

    def _parse_and_extract(self, obj):
        """Try structured parser first, then fallback to walk."""
        comments = parse_comment_response(obj) if isinstance(obj, dict) else []
        if comments:
            for c in comments:
                cid = c.get("comment_id", "")
                if cid and cid not in self._seen_ids:
                    self._seen_ids.add(cid)
                    self.all_comments.append(c)
                    self.log(f"  Comment #{len(self.all_comments)}: {c['author_name']}")
            return
        # Fallback: walk for Comment objects
        self._walk_and_extract(obj)

    def _flush_captured(self):
        for body in self._captured_bodies[:]:
            try:
                # Save raw JSON
                self._raw_idx += 1
                fname = self._raw_dir / f"comment_{self._raw_idx:04d}.json"
                with open(fname, "w", encoding="utf-8") as f:
                    f.write(body)
                # Parse all JSON objects in this batch
                for obj in parse_all_json(body):
                    self._parse_and_extract(obj)
                self._captured_bodies.remove(body)
            except Exception:
                pass

    def _walk_and_extract(self, obj, depth=0, max_depth=25):
        if depth > max_depth or self._stopped:
            return
        if isinstance(obj, dict):
            typename = obj.get("__typename", "")
            if isinstance(typename, str) and "Comment" in typename and typename not in ("Feedback", "UFI", "CommentDraft"):
                cid = obj.get("id", "")
                if cid and cid not in self._seen_ids:
                    self._seen_ids.add(cid)
                    from core.graphql_parser import parse_comment_response
                    # Wrap in a mock data struct and use the parser
                    wrapped = {"data": {"node": {"__typename": typename, **obj}}}
                    comments = parse_comment_response(wrapped)
                    if comments:
                        self.all_comments.extend(comments)
                        self.log(f"  Comment #{len(self.all_comments)}: {comments[0]['author_name']}")
                    else:
                        # Manual extraction
                        author = obj.get("author", {}) or {}
                        body = obj.get("body", {}) or {}
                        text = body.get("text", "") if isinstance(body, dict) else str(body)
                        ts = ""
                        ct = obj.get("created_time")
                        if isinstance(ct, (int, float)):
                            ts = datetime.fromtimestamp(ct).strftime("%Y-%m-%d %H:%M:%S")
                        elif isinstance(ct, str):
                            ts = ct
                        self.all_comments.append({
                            "comment_id": cid,
                            "post_id": obj.get("feedback", {}).get("id", ""),
                            "parent_comment_id": obj.get("parent", {}).get("id", "") if isinstance(obj.get("parent"), dict) else "",
                            "author_name": author.get("name", ""),
                            "author_id": str(author.get("id", "")),
                            "text": text,
                            "timestamp": ts,
                            "reactions": str(obj.get("like_count", 0) or 0),
                            "reply_count": str(obj.get("comment_reply_count", 0) or 0),
                            "depth": obj.get("depth", 0),
                            "legacy_fbid": obj.get("legacy_fbid", ""),
                            "attachment": "",
                        })
                        self.log(f"  Comment #{len(self.all_comments)}: {author.get('name', '')}")
                    return
            for v in obj.values():
                self._walk_and_extract(v, depth + 1, max_depth)
        elif isinstance(obj, list):
            for item in obj:
                self._walk_and_extract(item, depth + 1, max_depth)

    def _export(self):
        if not self.all_comments:
            self.log("Không có comment nào để xuất!")
            return None

        cols = [
            "comment_id", "post_id", "parent_comment_id",
            "author_name", "author_id", "text",
            "timestamp", "reactions", "reply_count",
            "depth", "legacy_fbid", "attachment",
        ]
        df = pd.DataFrame(self.all_comments)
        for c in cols:
            if c not in df.columns:
                df[c] = ""
        df = df[cols]

        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        filepath = EXPORT_DIR / f"fb_comments_{ts}.xlsx"
        df.to_excel(filepath, index=False, engine="openpyxl")
        self.log(f"Đã xuất {len(df)} comments -> {filepath}")
        return str(filepath)
