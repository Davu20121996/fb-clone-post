import re
import json
from datetime import datetime
from typing import Optional


def parse_first_json(text: str) -> dict | None:
    """Parse only the first JSON object from a text (may contain multiple)."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    decoder = json.JSONDecoder()
    try:
        obj, idx = decoder.raw_decode(text)
        return obj
    except json.JSONDecodeError:
        return None


def parse_all_json(text: str) -> list[dict]:
    """Parse ALL JSON objects from a Facebook batch response.
    Facebook often returns multiple JSON objects concatenated.
    Example: {"data":{...}}{"data":{...}}{"data":{...}}"""
    results = []
    decoder = json.JSONDecoder()
    idx = 0
    text = text.strip()

    # Skip for(;;); prefix
    if text.startswith("for (;;);"):
        text = text[9:].strip()

    while idx < len(text):
        text = text[idx:].strip()
        if not text:
            break
        try:
            obj, parsed_len = decoder.raw_decode(text)
            results.append(obj)
            idx = parsed_len
        except json.JSONDecodeError:
            # Try to find next valid JSON starting point
            next_brace = text.find("{", 1)
            if next_brace == -1:
                break
            idx = next_brace
            continue

    return results


def _safe_get(obj, *keys, default=""):
    if not isinstance(obj, dict):
        return default
    for k in keys:
        if isinstance(obj, dict):
            obj = obj.get(k, {})
        else:
            return default
    if isinstance(obj, (str, int, float, bool)):
        return str(obj) if obj is not None else default
    if isinstance(obj, dict):
        return obj.get("text", default) if "text" in obj else default
    return default


def _get_feedback_data(story: dict) -> dict:
    """Navigate the deeply nested feedback structure to get reaction/comment/share counts."""
    try:
        return (
            story["comet_sections"]["feedback"]["story"]
            ["story_ufi_container"]["story"]
            ["feedback_context"]["feedback_target_with_context"]
            ["comet_ufi_summary_and_actions_renderer"]["feedback"]
        )
    except (KeyError, TypeError):
        return {}


def _get_reel_video_data(story: dict) -> dict:
    """Extract reel-specific video data: views, duration, thumbnail."""
    result = {"video_views": "", "video_duration": "", "thumbnail_url": ""}

    # Try attaching media first (common in reels)
    try:
        media = story["attachments"][0]["media"]
        if "Video" in media.get("__typename", ""):
            result["video_duration"] = str(media.get("length_in_second", ""))
            result["thumbnail_url"] = media.get("first_frame_thumbnail", "") or media.get("playable_url_rewritten", "")
    except (KeyError, IndexError, TypeError):
        pass

    # Try original_subtitle_media for reels
    try:
        osm = story["original_subtitle_media"]
        if isinstance(osm, dict):
            result["video_duration"] = result["video_duration"] or str(osm.get("length_in_second", ""))
            result["thumbnail_url"] = result["thumbnail_url"] or osm.get("first_frame_thumbnail", "")
    except (KeyError, TypeError):
        pass

    # View count - multiple possible locations
    try:
        vv = story["play_count"]
        if vv is not None:
            result["video_views"] = str(vv)
    except (KeyError, TypeError):
        pass

    if not result["video_views"]:
        try:
            vv = story["video_view_count"]
            if vv is not None:
                result["video_views"] = str(vv)
        except (KeyError, TypeError):
            pass

    if not result["video_views"]:
        vv = _safe_get(story, "feedback_context", "video_view_count")
        if vv:
            result["video_views"] = vv

    # Fallback: look for video in feedback
    fb = _get_feedback_data(story)
    if fb:
        vv = fb.get("video_view_count")
        if vv is not None:
            result["video_views"] = result["video_views"] or str(vv)

    return result


def _get_story_message(story: dict) -> str:
    """Extract message text from the deeply nested comet_sections structure."""
    try:
        return (
            story["comet_sections"]["content"]["story"]
            ["comet_sections"]["message"]["story"]
            ["message"]["text"]
        )
    except (KeyError, TypeError):
        return ""


def _extract_story_from_edge(edge: dict) -> dict | None:
    """Try multiple paths to extract the story/result from an edge."""
    paths = [
        ["rendering_strategy", "view_model", "click_model", "story"],
        ["rendering_strategy", "view_model", "story"],
        ["story"],
        ["node"],
        ["node", "story"],
        ["node", "result"],
        ["node", "node"],
        ["result"],
        ["result", "story"],
    ]
    for path in paths:
        obj = edge
        try:
            for key in path:
                obj = obj[key]
            if isinstance(obj, dict):
                # Accept if has id OR has __typename matching story types
                if obj.get("id") or ("__typename" in obj and ("Story" in obj["__typename"] or "Video" in obj["__typename"] or "Reel" in obj["__typename"])):
                    return obj
        except (KeyError, TypeError):
            continue
    return None


def _extract_author(story: dict) -> tuple:
    """Extract author name and id from multiple possible locations."""
    # Try actors
    actors = story.get("actors", []) or []
    if actors and isinstance(actors[0], dict):
        name = actors[0].get("name", "")
        uid = str(actors[0].get("id", ""))
        if name:
            return name, uid

    # Try various paths
    paths = [
        ["feedback", "owning_profile"],
        ["owner"],
        ["profile"],
        ["source"],
        ["author"],
        ["publisher"],
        ["page"],
        ["user"],
        ["actor"],
        ["creator"],
        ["from"],
        ["post_author"],
        ["feedback_actor"],
        ["contributed_by"],
    ]
    for path in paths:
        obj = story
        try:
            for key in path:
                obj = obj[key]
            if isinstance(obj, dict):
                name = obj.get("name", "") or obj.get("full_name", "") or obj.get("short_name", "")
                uid = str(obj.get("id", ""))
                if name:
                    return name, uid
        except (KeyError, TypeError):
            continue

    # Check if story itself has name (e.g. Page name)
    name = story.get("name", "")
    if isinstance(name, str) and name.strip():
        return name, str(story.get("id", ""))

    # Check name in top-level text-like fields
    for key in ["actor_name", "author_name", "owner_name", "page_name"]:
        v = story.get(key)
        if isinstance(v, str) and v.strip():
            return v, str(story.get("id", ""))

    return "", ""


def _extract_caption(story: dict) -> str:
    """Extract caption/text from multiple possible locations."""
    # Try comet_sections path (search result structure)
    try:
        msg = story["comet_sections"]["content"]["story"]["message"]["text"]
        if msg and isinstance(msg, str) and msg.strip():
            return msg
    except (KeyError, TypeError):
        pass

    # Try old comet_sections path (profile page structure)
    msg = _get_story_message(story)
    if msg:
        return msg

    # Try various paths
    for path in [
        ["message", "text"],
        ["message"],
        ["text"],
        ["caption"],
        ["description", "text"],
        ["description"],
        ["body", "text"],
        ["body"],
        ["snippet"],
        ["headline"],
    ]:
        obj = story
        try:
            for key in path[:-1]:
                obj = obj[key]
            val = obj.get(path[-1], "")
            if isinstance(val, str) and val.strip():
                return val
        except (KeyError, TypeError):
            continue

    # Try nested text
    for key in ["message", "text", "caption", "description"]:
        val = story.get(key)
        if isinstance(val, dict):
            t = val.get("text", "")
            if t:
                return str(t)
    return ""


def _get_search_edges(data: dict) -> list | None:
    """Try multiple paths to find search result edges."""
    paths = [
        ["data", "serpResponse", "results", "edges"],
        ["data", "serpResponse", "results"],
        ["data", "serpResponse", "edges"],
        ["data", "top_search", "results", "edges"],
        ["data", "top_search", "results"],
        ["data", "search", "results", "edges"],
        ["data", "search", "results"],
        ["data", "categories", 0, "edges"],
        ["data", "categories", 0, "items"],
    ]
    for path in paths:
        try:
            obj = data
            for key in path:
                obj = obj[key]
            if isinstance(obj, list):
                return obj
        except (KeyError, IndexError, TypeError):
            continue
    return None


_search_skip_done = False

def parse_search_response(data: dict) -> list[dict]:
    global _search_skip_done
    posts = []
    edges = _get_search_edges(data)
    if edges is None:
        return posts

    skip = 0
    _search_skip_done = True

    for edge in edges[skip:]:
        # If edge is not a dict, try using it directly
        if not isinstance(edge, dict):
            if isinstance(edge, str):
                continue
            story = edge
            if isinstance(story, dict) and story.get("__typename"):
                edge = {"node": story}
            else:
                continue
        story = _extract_story_from_edge(edge)
        if story is None:
            continue

        post_id = story.get("post_id", "") or story.get("id", "")
        permalink = story.get("permalink_url", "")
        author_name, author_id = _extract_author(story)

        typename = story.get("__typename", "")
        is_reel = "Reel" in typename

        attachments = story.get("attachments", []) or []
        media_type = "Reel" if is_reel else "Post"
        thumbnail_url = ""
        video_duration = ""
        for att in attachments:
            media = att.get("media", {}) or {}
            t = media.get("__typename", "")
            if "Video" in t:
                if not is_reel:
                    media_type = "Video"
                video_duration = str(media.get("length_in_second", ""))
                thumbnail_url = media.get("first_frame_thumbnail", "")
            elif "Photo" in t or "Image" in t:
                if media_type not in ("Video", "Reel"):
                    media_type = "Photo"
            styles = att.get("styles", {})
            if styles:
                inner_media = styles.get("attachment", {}).get("media", {})
                if inner_media and "Video" in (inner_media.get("__typename", "")):
                    if not is_reel:
                        media_type = "Video"
                    if not video_duration:
                        video_duration = str(inner_media.get("length_in_second", ""))
                    if not thumbnail_url:
                        thumbnail_url = inner_media.get("first_frame_thumbnail", "")

        url = permalink if permalink else (
            f"https://www.facebook.com/reel/{post_id}" if is_reel
            else f"https://www.facebook.com/{author_id}/posts/{post_id}" if author_id
            else f"https://www.facebook.com/photo/?fbid={post_id}" if "Photo" in typename
            else f"https://www.facebook.com/{post_id}"
        )

        message = _extract_caption(story)

        created_time = ""
        ct_raw = story.get("creation_time") or story.get("created_time") or story.get("timestamp")
        if isinstance(ct_raw, (int, float)):
            created_time = datetime.fromtimestamp(ct_raw).strftime("%Y-%m-%d %H:%M:%S")
        elif isinstance(ct_raw, str):
            created_time = ct_raw

        # Deep feedback navigation for counts
        fb = _get_feedback_data(story)
        reactions = "0"
        comments = "0"
        shares = "0"
        video_views = ""
        top_reactions = []

        if fb:
            rc = fb.get("reaction_count", {})
            if isinstance(rc, dict):
                reactions = str(rc.get("count", 0))

            sc = fb.get("share_count", {})
            if isinstance(sc, dict):
                shares = str(sc.get("count", 0))

            cri = fb.get("comment_rendering_instance", {})
            if isinstance(cri, dict):
                c = cri.get("comments", {})
                if isinstance(c, dict):
                    comments = str(c.get("total_count", 0))

            vv = fb.get("video_view_count")
            if vv is not None:
                video_views = str(vv)

            tr = fb.get("top_reactions", {})
            if isinstance(tr, dict):
                for e in tr.get("edges", []):
                    if isinstance(e, dict):
                        node = e.get("node", {})
                        if isinstance(node, dict):
                            top_reactions.append({
                                "type": node.get("localized_name", ""),
                                "count": e.get("reaction_count", 0),
                            })

        # Extra reel video data
        if is_reel and not video_views:
            reel_vd = _get_reel_video_data(story)
            video_views = video_views or reel_vd.get("video_views", "")
            video_duration = video_duration or reel_vd.get("video_duration", "")
            thumbnail_url = thumbnail_url or reel_vd.get("thumbnail_url", "")

        role = _safe_get(edge, "node", "role")

        posts.append({
            "url": url,
            "post_id": post_id,
            "author_name": author_name,
            "author_id": author_id,
            "caption": message,
            "timestamp": created_time,
            "reactions": reactions,
            "comments": comments,
            "shares": shares,
            "media_type": media_type,
            "thumbnail_url": thumbnail_url,
            "video_duration": video_duration,
            "video_views": video_views,
            "top_reactions": json.dumps(top_reactions, ensure_ascii=False),
            "module_role": role,
        })

    return posts


def parse_timeline_response(data: dict) -> list[dict]:
    posts = []
    try:
        edges = data["data"]["user"]["edge_owner_to_timeline_media"]["edges"]
    except (KeyError, TypeError):
        try:
            edges = data["data"]["profile"]["timeline"]["edges"]
        except (KeyError, TypeError):
            return posts

    for edge in edges:
        node = edge.get("node", {})
        if not node:
            continue

        post_id = str(node.get("id", ""))
        url = f"https://www.facebook.com/photo/?fbid={post_id}" if post_id else ""

        message = ""
        for cap in (node.get("edge_media_to_caption", {}).get("edges", []) or []):
            msg_node = cap.get("node", {})
            message = msg_node.get("text", "")
            if message:
                break

        created_time = ""
        ct = node.get("taken_at_timestamp") or node.get("created_time")
        if isinstance(ct, (int, float)):
            created_time = datetime.fromtimestamp(ct).strftime("%Y-%m-%d %H:%M:%S")

        typename = node.get("__typename", "")
        media_type = "Video" if "Video" in typename else "Photo" if "Photo" in typename else "Post"

        owner = node.get("owner", {}) or {}
        author_name = owner.get("full_name", "") or owner.get("username", "")
        author_id = str(owner.get("id", ""))

        likes = _safe_get(node, "edge_media_preview_like", "count") or "0"
        cc = _safe_get(node, "edge_media_to_comment", "count") or "0"

        posts.append({
            "url": url,
            "post_id": post_id,
            "author_name": author_name,
            "author_id": author_id,
            "caption": message,
            "timestamp": created_time,
            "reactions": likes,
            "comments": cc,
            "shares": "0",
            "media_type": media_type,
            "thumbnail_url": "",
            "video_duration": "",
            "video_views": "",
            "top_reactions": "",
            "module_role": "",
        })

    return posts


def parse_reel_response(data: dict) -> list[dict]:
    """Parse Facebook Reel-specific GraphQL responses."""
    # Only trigger if data has reel-related structure
    data_str = json.dumps(data)
    if "reel" not in data_str[:5000].lower():
        return []

    posts = []

    def _walk(obj, depth=0, max_depth=20):
        if depth > max_depth or not isinstance(obj, (dict, list)):
            return
        if isinstance(obj, dict):
            if _looks_like_post(obj):
                vt = (obj.get("__typename") or "").lower()

                pid = obj.get("post_id", "") or obj.get("id", "")
                if not pid:
                    for v in obj.values():
                        _walk(v, depth + 1, max_depth)
                    return

                url = obj.get("permalink_url", "") or obj.get("url", "")
                if isinstance(url, str) and url.startswith("/"):
                    url = "https://www.facebook.com" + url
                if not url:
                    url = f"https://www.facebook.com/reel/{pid}"

                author_name, author_id = _extract_author(obj)

                msg = _safe_get(obj, "message", "text", "caption") or _safe_get(obj, "description", "text")

                ct_raw = obj.get("creation_time") or obj.get("created_time") or obj.get("timestamp") or obj.get("scheduled_publish_time")
                ts = ""
                if isinstance(ct_raw, (int, float)):
                    ts = datetime.fromtimestamp(ct_raw).strftime("%Y-%m-%d %H:%M:%S")
                elif isinstance(ct_raw, str):
                    ts = ct_raw

                reel_vd = _get_reel_video_data(obj)

                reactions = _safe_get(obj, "reactions", "count") or _safe_get(obj, "like_count", "count") or "0"
                comments_c = _safe_get(obj, "comments", "count") or _safe_get(obj, "comment_count", "count") or "0"
                shares_c = _safe_get(obj, "shares", "count") or _safe_get(obj, "share_count", "count") or "0"
                fb = _get_feedback_data(obj)
                if fb:
                    rc = fb.get("reaction_count", {})
                    reactions = str(rc.get("count", 0)) if isinstance(rc, dict) else reactions
                    sc = fb.get("share_count", {})
                    shares_c = str(sc.get("count", 0)) if isinstance(sc, dict) else shares_c
                    cri = fb.get("comment_rendering_instance", {})
                    if isinstance(cri, dict):
                        c = cri.get("comments", {})
                        comments_c = str(c.get("total_count", 0)) if isinstance(c, dict) else comments_c

                mtype = "Reel" if "reel" in vt else ("Video" if "video" in vt else "Post")

                posts.append({
                    "url": url,
                    "post_id": pid,
                    "author_name": author_name,
                    "author_id": author_id,
                    "caption": msg,
                    "timestamp": ts,
                    "reactions": reactions,
                    "comments": comments_c,
                    "shares": shares_c,
                    "media_type": mtype,
                    "thumbnail_url": reel_vd.get("thumbnail_url", ""),
                    "video_duration": reel_vd.get("video_duration", ""),
                    "video_views": reel_vd.get("video_views", ""),
                    "top_reactions": "",
                    "module_role": "reel" if "reel" in vt else "",
                })
                # Continue descending to find more

            for v in obj.values():
                _walk(v, depth + 1, max_depth)
        elif isinstance(obj, list):
            for item in obj:
                _walk(item, depth + 1, max_depth)

    _walk(data)
    return posts


def _looks_like_post(obj: dict) -> bool:
    """Check if a dict looks like a post/reel/video object based on fields."""
    if not isinstance(obj, dict):
        return False
    if not obj.get("id"):
        return False
    typename = obj.get("__typename", "")
    # Skip comment/feedback internal objects
    if "Comment" in typename or "UFI" in typename or "Feedback" in typename:
        return False
    # Must have at least one content-related field (stricter)
    has_field = (
        obj.get("actors")
        or obj.get("permalink_url")
        or (obj.get("message") and isinstance(obj["message"], dict) and obj["message"].get("text"))
        or obj.get("caption")
    )
    return bool(has_field)


def parse_generic_post_search(data: dict) -> list[dict]:
    posts = []

    def _walk(obj, depth=0, max_depth=25):
        if depth > max_depth or not isinstance(obj, (dict, list)):
            return
        if isinstance(obj, dict):
            if _looks_like_post(obj):
                pid = obj.get("post_id", "") or obj.get("id", "")

                url = obj.get("permalink_url", "") or obj.get("url", "")
                if isinstance(url, str) and url.startswith("/"):
                    url = "https://www.facebook.com" + url

                author_name, author_id = _extract_author(obj)

                vt = (obj.get("__typename") or "").lower()
                if not url:
                    if "reel" in vt:
                        url = f"https://www.facebook.com/reel/{pid}" if pid else url
                    elif "video" in vt:
                        url = f"https://www.facebook.com/{author_id}/videos/{pid}" if author_id else url
                    elif "photo" in vt:
                        url = f"https://www.facebook.com/photo/?fbid={pid}" if pid else url
                    else:
                        url = f"https://www.facebook.com/{author_id}/posts/{pid}" if author_id else ""

                msg = _extract_caption(obj)

                ct_raw = obj.get("creation_time") or obj.get("created_time") or obj.get("timestamp")
                ts = ""
                if isinstance(ct_raw, (int, float)):
                    ts = datetime.fromtimestamp(ct_raw).strftime("%Y-%m-%d %H:%M:%S")
                elif isinstance(ct_raw, str):
                    ts = ct_raw

                fb = _get_feedback_data(obj)
                reactions = "0"
                comments_c = "0"
                shares_c = "0"
                if fb:
                    rc = fb.get("reaction_count", {})
                    reactions = str(rc.get("count", 0)) if isinstance(rc, dict) else "0"
                    sc = fb.get("share_count", {})
                    shares_c = str(sc.get("count", 0)) if isinstance(sc, dict) else "0"
                    cri = fb.get("comment_rendering_instance", {})
                    if isinstance(cri, dict):
                        c = cri.get("comments", {})
                        comments_c = str(c.get("total_count", 0)) if isinstance(c, dict) else "0"

                if reactions == "0":
                    reactions = _safe_get(obj, "reactions", "count") or "0"
                if comments_c == "0":
                    comments_c = _safe_get(obj, "comments", "count") or _safe_get(obj, "comments", "total_count") or "0"
                if shares_c == "0":
                    shares_c = _safe_get(obj, "shares", "count") or "0"

                is_reel = "reel" in vt
                mtype = "Reel" if is_reel else ("Video" if "video" in vt else ("Photo" if "photo" in vt else "Post"))

                reel_data = {}
                if is_reel or "video" in vt:
                    reel_data = _get_reel_video_data(obj)

                posts.append({
                    "url": url,
                    "post_id": pid,
                    "author_name": author_name,
                    "author_id": author_id,
                    "caption": msg,
                    "timestamp": ts,
                    "reactions": reactions,
                    "comments": comments_c,
                    "shares": shares_c,
                    "media_type": mtype,
                    "thumbnail_url": reel_data.get("thumbnail_url", ""),
                    "video_duration": reel_data.get("video_duration", ""),
                    "video_views": reel_data.get("video_views", ""),
                    "top_reactions": "",
                    "module_role": "",
                })
                return  # Stop descending to avoid extracting sub-objects of same post

            for v in obj.values():
                _walk(v, depth + 1, max_depth)
        elif isinstance(obj, list):
            for item in obj:
                _walk(item, depth + 1, max_depth)

    _walk(data)
    return posts


def auto_parse(data: str | dict) -> list[dict]:
    if isinstance(data, str):
        data = parse_first_json(data)
        if data is None:
            return []

    if not isinstance(data, dict):
        return []

    return _do_parse(data)


def reset_search_skip():
    global _search_skip_done
    _search_skip_done = False

def auto_parse_all(text: str) -> list[dict]:
    """Parse ALL JSON objects from a batch response and collect all posts."""
    all_objects = parse_all_json(text)
    all_posts = []
    seen_ids = set()
    for obj in all_objects:
        if not isinstance(obj, dict):
            continue
        posts = _do_parse(obj)
        for p in posts:
            pid = p.get("post_id", "")
            if pid and pid not in seen_ids:
                seen_ids.add(pid)
                all_posts.append(p)
            elif not pid:
                all_posts.append(p)
    return all_posts


def parse_comment_response(data: dict) -> list[dict]:
    """Parse comment data from GraphQL response (Feedback node with edges)."""
    comments = []
    node = data.get("data", {}).get("node", {})
    if node.get("__typename") not in ("Feedback", "Comment"):
        return comments

    feedback_id = node.get("id", "")

    # Find edges in known locations
    edges = []
    for location_key in ["comment_rendering_instance_for_feed_location", "top_level_comments", "comments"]:
        cr = node.get(location_key, {})
        if isinstance(cr, dict):
            candidates = cr.get("comments", {}).get("edges", [])
            if candidates:
                edges = candidates
                break

    if not edges:
        return comments

    for edge in edges:
        cn = edge.get("node", {})
        if cn.get("__typename") != "Comment":
            continue

        cid = cn.get("id", "")
        if not cid:
            continue

        author = cn.get("author", {}) or {}
        author_name = author.get("name", "")
        author_id = str(author.get("id", ""))

        body = cn.get("body", {}) or {}
        text = body.get("text", "") if isinstance(body, dict) else str(body)
        if not text:
            text = cn.get("text", "") or cn.get("message", "")

        ts = ""
        ct = cn.get("created_time") or cn.get("timestamp") or cn.get("created_at")
        if isinstance(ct, (int, float)):
            ts = datetime.fromtimestamp(ct).strftime("%Y-%m-%d %H:%M:%S")
        elif isinstance(ct, str):
            ts = ct

        reactions = "0"
        lc = cn.get("like_count")
        if lc:
            reactions = str(lc)
        rc = cn.get("reactions", {})
        if isinstance(rc, dict):
            reactions = str(rc.get("count", 0)) or reactions

        reply_count = "0"
        crc = cn.get("comment_reply_count")
        if crc:
            reply_count = str(crc)
        replies = cn.get("replies")
        if isinstance(replies, dict):
            rc2 = replies.get("count", 0) or replies.get("total_count", 0)
            reply_count = str(rc2)

        parent_id = ""
        parent = cn.get("parent") or cn.get("comment_direct_parent")
        if isinstance(parent, dict):
            parent_id = parent.get("id", "")

        post_id = cn.get("feedback", {}).get("id", "") or feedback_id

        attachment = cn.get("attached_story", "") or cn.get("attachments", "")
        if isinstance(attachment, list):
            attachment = json.dumps(attachment, ensure_ascii=False)[:200]
        elif isinstance(attachment, dict):
            attachment = json.dumps(attachment, ensure_ascii=False)[:200]

        comments.append({
            "comment_id": cid,
            "post_id": post_id,
            "parent_comment_id": parent_id,
            "author_name": author_name,
            "author_id": author_id,
            "text": text,
            "timestamp": ts,
            "reactions": reactions,
            "reply_count": reply_count,
            "depth": cn.get("depth", 0),
            "legacy_fbid": cn.get("legacy_fbid", ""),
            "attachment": attachment,
        })

    return comments


def _do_parse(data: dict) -> list[dict]:
    """Internal: try all parsers on a single JSON object."""
    # Try search/serpResponse first (most structured)
    if "serpResponse" in data.get("data", {}):
        posts = parse_search_response(data)
        if posts:
            return posts

    # Reel-specific data
    if "user" in data.get("data", {}):
        posts = parse_timeline_response(data)
        if posts:
            return posts

    # Reel-specific data
    posts = parse_reel_response(data)
    if posts:
        return posts

    # Universal parser - uses _looks_like_post, catches everything
    posts = parse_generic_post_search(data)
    return posts
