import asyncio
import json
import traceback
import re
from datetime import datetime

from config.settings import get_scroll_delay, SCROLL_STEP, SCROLL_BACK, MAX_SCROLL_ATTEMPTS
from core.browser import BrowserManager
from core.parser import extract_post_id
from utils.excel_helper import export_to_excel


def _get_text(obj, *keys):
    if not isinstance(obj, dict):
        return ""
    for k in keys:
        v = obj.get(k)
        if v is not None:
            if isinstance(v, dict):
                return v.get("text", "")
            if isinstance(v, (int, float)):
                return datetime.fromtimestamp(v).strftime("%Y-%m-%d %H:%M:%S")
            return str(v)
    return ""


def _is_facebook_post_url(url):
    if not url or not isinstance(url, str):
        return False
    return bool(re.search(r"(?:/posts/|/photo/|/video/|/reel/|/reels/|story\.php|story_fbid|/watch/)", url))


def _try_extract_post(obj):
    if not isinstance(obj, dict):
        return None

    url = obj.get("url") or ""
    if isinstance(url, str) and url.startswith("/"):
        url = "https://www.facebook.com" + url

    typename = (obj.get("__typename") or "") if isinstance(obj.get("__typename"), str) else ""
    has_id = bool(obj.get("id"))

    # Xác định xem object này có phải post data không
    is_post_type = typename in {
        "Story", "Video", "Reel", "FeedStory", "ProfileStory",
        "StoryContainer", "VideoContainer", "ReelContainer",
        "CommercePostContainer", "SearchResult", "Post",
        "GroupStory", "StoryBucket", "StorySet",
    }
    has_post_url = _is_facebook_post_url(url)

    if not is_post_type and not has_post_url:
        return None
    if not has_post_url and not has_id:
        return None

    if not url:
        return None

    message = _get_text(obj, "message", "text", "caption")
    created_time = _get_text(obj, "created_time", "creation_time", "timestamp")
    reaction_count = _get_text(obj.get("reactions") or {}, "count") or "0"
    comments_data = _get_text(obj.get("comments") or {}, "count", "total_count") or "0"
    shares_count = _get_text(obj.get("shares") or {}, "count") or "0"

    vt = typename.lower()
    post_type = "Video" if ("reel" in vt or "video" in vt) else "Post"

    return {
        "url": url,
        "caption": message,
        "timestamp": created_time,
        "reactions": str(reaction_count),
        "comments": str(comments_data),
        "shares": str(shares_count),
        "post_type": post_type,
    }


def find_post_data(obj, depth=0, max_depth=30):
    if depth > max_depth or not isinstance(obj, (dict, list)):
        return []

    found = []
    if isinstance(obj, dict):
        post = _try_extract_post(obj)
        if post:
            found.append(post)
        for v in obj.values():
            found.extend(find_post_data(v, depth + 1, max_depth))
    elif isinstance(obj, list):
        for item in obj:
            found.extend(find_post_data(item, depth + 1, max_depth))
    return found


class FacebookScraper:
    def __init__(self, cookies, log_callback=None, progress_callback=None):
        self.cookies = cookies
        self.log_callback = log_callback or print
        self.progress_callback = progress_callback
        self.browser_manager = BrowserManager()
        self.page = None
        self._stopped = False
        self.all_data = []
        self._seen_urls = set()
        self._graphql_responses = []

    def log(self, msg):
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_callback(f"[{timestamp}] {msg}")

    def stop(self):
        self._stopped = True
        self.log("Đã yêu cầu dừng...")

    async def _setup_interception(self):
        async def on_response(response):
            if self._stopped:
                return
            url = response.url
            if any(p in url for p in ["/graphql", "/api/", "/async/", "DocID"]):
                try:
                    body = await response.body()
                    text = body.decode("utf-8", errors="replace")
                    ct = len(text)
                    if ct > 200:
                        self._graphql_responses.append(text)
                        if len(self._graphql_responses) <= 3:
                            self.log(f"Response captured ({ct}b): {url[-80:]}")
                except Exception:
                    pass

        self.page.on("response", on_response)

    async def _extract_data_from_scripts(self, target_user):
        js = r"""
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
            script_data = await self.page.evaluate(js)
            for data in script_data:
                found = find_post_data(data)
                for item in found:
                    if item["url"] not in self._seen_urls:
                        self._seen_urls.add(item["url"])
                        post_id = extract_post_id(item["url"])
                        row = [target_user, item["post_type"], post_id, item["url"],
                               item["timestamp"], item["caption"], item["reactions"],
                               item["comments"], item["shares"],
                               datetime.now().strftime("%Y-%m-%d %H:%M:%S")]
                        self.all_data.append(row)
                        self.log(f"Bài #{len(self.all_data)} (script): {row[3]}")
                        if self.progress_callback:
                            self.progress_callback(len(self.all_data), 0)
            if script_data:
                self.log(f"Script data: {len(script_data)} chunks")
        except Exception as e:
            self.log(f"Script extract err: {e}")

    def _parse_graphql_responses(self, target_user):
        posts = []
        for raw in self._graphql_responses:
            text = raw
            if text.startswith("for (;;);"):
                text = text[9:]

            from core.graphql_parser import parse_first_json
            data = parse_first_json(text)
            if data is None:
                continue

            found = find_post_data(data)
            for item in found:
                if item["url"] not in self._seen_urls:
                    self._seen_urls.add(item["url"])
                    post_id = extract_post_id(item["url"])
                    row = [
                        target_user,
                        item["post_type"],
                        post_id,
                        item["url"],
                        item["timestamp"],
                        item["caption"],
                        item["reactions"],
                        item["comments"],
                        item["shares"],
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    ]
                    posts.append(row)

        return posts

    async def _human_scroll(self, page, times=1):
        for i in range(times):
            if self._stopped:
                return False
            await page.evaluate(f"window.scrollBy(0, {SCROLL_STEP})")
            self.log(f"Cuộn lần {i+1}...")
            delay = get_scroll_delay()
            await asyncio.sleep(delay)
            await page.evaluate(f"window.scrollBy(0, -{SCROLL_BACK})")
            await asyncio.sleep(0.5)
        return True

    async def _extract_fb_dtsg(self):
        js = """
        () => {
            const el = document.querySelector('[name="fb_dtsg"]');
            if (el) return el.value;
            // Try to find it in the page data
            const scripts = document.querySelectorAll('script');
            for (const s of scripts) {
                const m = s.textContent.match(/"DTSGInitialData"[^}]*"token":"([^"]+)"/);
                if (m) return m[1];
            }
            return '';
        }
        """
        return await self.page.evaluate(js)

    async def scrape_via_graphql(self, target_url, target_user, max_posts=50):
        self.log("Bắt đầu chặn GraphQL responses...")
        await self._setup_interception()

        self.log(f"Điều hướng đến: {target_url}")
        await self.page.goto(target_url, wait_until="domcontentloaded")
        await asyncio.sleep(5)

        self.log(f"GraphQL responses captured: {len(self._graphql_responses)}")

        await self._extract_data_from_scripts(target_user)

        posts = self._parse_graphql_responses(target_user)
        if posts:
            self.log(f"Tìm thấy {len(posts)} bài từ GraphQL (đợt 1)")
            for row in posts:
                self.all_data.append(row)
                if self.progress_callback:
                    self.progress_callback(len(self.all_data), max_posts)

        self.log(f"GraphQL responses captured: {len(self._graphql_responses)}")
        self.log(f"Số bài hiện tại: {len(self.all_data)}")

        scroll_count = 0
        last_data_len = 0

        while len(self.all_data) < max_posts and not self._stopped:
            if scroll_count >= MAX_SCROLL_ATTEMPTS:
                break

            cont = await self._human_scroll(self.page, 1)
            if not cont:
                break

            await asyncio.sleep(3)

            await self._extract_data_from_scripts(target_user)

            new_posts = self._parse_graphql_responses(target_user)
            for row in new_posts:
                if self._stopped:
                    break
                if len(self.all_data) >= max_posts:
                    break
                self.all_data.append(row)
                self.log(f"Bài #{len(self.all_data)}: {row[3]}")
                if self.progress_callback:
                    self.progress_callback(len(self.all_data), max_posts)

            scroll_count += 1

            if len(self._graphql_responses) == last_data_len and len(new_posts) == 0:
                self.log(f"Không có dữ liệu mới (lần {scroll_count}). GraphQL: {len(self._graphql_responses)}")
            last_data_len = len(self._graphql_responses)

        self.log(f"Tổng GraphQL responses thu được: {len(self._graphql_responses)}")
        self.log(f"Tổng bài: {len(self.all_data)}")

    async def run(self, target_url, scrape_posts=True, scrape_reels=True, max_posts=50):
        self.all_data = []
        self._seen_urls = set()
        self._graphql_responses = []
        self._stopped = False

        try:
            context = await self.browser_manager.start(cookies=self.cookies, headless=False)
            self.log("Trình duyệt đã khởi động.")

            self.page = await self.browser_manager.new_page()

            if scrape_posts:
                await self.scrape_via_graphql(target_url, target_url, max_posts)

            if scrape_reels and not self._stopped and len(self.all_data) < max_posts:
                reels_url = target_url.rstrip("/") + "/reels"
                self.log(f"Chuyển sang quét Reel: {reels_url}")
                await self.scrape_via_graphql(reels_url, target_url, max_posts)

            await self.browser_manager.close()

            if self.all_data:
                filepath = export_to_excel(self.all_data)
                self.log(f"Đã xuất dữ liệu ra file: {filepath}")
                return {"success": True, "count": len(self.all_data), "filepath": str(filepath)}
            else:
                self.log("Không có dữ liệu nào được thu thập.")
                return {"success": True, "count": 0, "filepath": None}

        except Exception as e:
            self.log(f"LỖI: {str(e)}")
            traceback.print_exc()
            try:
                await self.browser_manager.close()
            except Exception:
                pass
            return {"success": False, "error": str(e), "count": len(self.all_data)}
