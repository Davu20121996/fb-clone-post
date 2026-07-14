import re


def extract_post_id(url):
    patterns = [
        r'/posts/(\d+)',
        r'/posts/pfbid0?(\w+)',
        r'/videos/(\d+)',
        r'/videos/pfbid0?(\w+)',
        r'/reel/(\d+)',
        r'/reel/pfbid0?(\w+)',
        r'[?&]v=(\d+)',
        r'story_fbid=(\d+)',
        r'fbid=(\d+)',
        r'/photo/\?fbid=(\d+)',
        r'/photo/(\d+)',
        r'/share/p/(\w+)',
        r'/share/v/(\w+)',
        r'permalink\.php\?story_fbid=(\d+)',
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    parts = url.rstrip("/").split("/")
    return parts[-1] if parts else ""
