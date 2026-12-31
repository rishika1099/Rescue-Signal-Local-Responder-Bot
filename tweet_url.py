"""Read a single public X post through the unauthenticated oEmbed endpoint."""

from html.parser import HTMLParser
import re
from urllib.parse import urlsplit

import requests


class PostLookupError(Exception):
    pass


def post_url(value):
    """Build a clean permalink rather than following caller-supplied URLs."""
    try:
        parts = urlsplit(value.strip())
    except ValueError:
        raise PostLookupError("Invalid post URL.") from None
    path = re.fullmatch(
        r"/([A-Za-z0-9_]{1,15}/status|i/web/status)/([1-9][0-9]{0,19})(?:/(?:photo|video)/[1-9][0-9]*)?/?",
        parts.path,
    )
    if not (
        parts.scheme in ("https", "http")
        and re.fullmatch(
            r"(?:(?:www|mobile|m)\.)?(?:x|twitter)\.com", parts.netloc.lower()
        )
        and path
    ):
        raise PostLookupError(
            "Use an X or Twitter post URL such as https://x.com/user/status/123."
        )
    return f"https://x.com/{path[1]}/{path[2]}", path[2]


class PostText(HTMLParser):
    """Read the post paragraph only, excluding attribution, scripts and link previews."""

    def __init__(self):
        super().__init__()
        self.quote = False
        self.reading = False
        self.complete = False
        self.skip = None
        self.parts = []
        self.language = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self.complete or self.skip:
            return
        if (
            tag == "blockquote"
            and "twitter-tweet" in (attrs.get("class") or "").split()
        ):
            self.quote = True
        elif tag == "p" and self.quote and not self.reading:
            self.reading = True
            self.language = attrs.get("lang")
        elif self.reading:
            if tag == "br":
                self.parts.append(" ")
            elif tag in ("script", "style") or (
                tag == "a"
                and (attrs.get("href") or "").startswith(
                    ("https://t.co/", "http://t.co/")
                )
            ):
                self.skip = tag
                self.parts.append(" ")

    def handle_endtag(self, tag):
        if self.skip:
            if self.skip == tag:
                self.skip = None
        elif tag == "p" and self.reading:
            self.reading = False
            self.complete = True
        elif tag == "blockquote":
            self.quote = False

    def handle_data(self, text):
        if self.reading and not self.skip:
            self.parts.append(text)


def fetch_post(value):
    url, uid = post_url(value)
    params = {
        "url": url,
        "omit_script": "true",
        "hide_thread": "true",
        "hide_media": "true",
        "dnt": "true",
    }
    try:
        with requests.Session() as client:
            client.trust_env = False  # Do not use netrc credentials for public lookups.
            with client.get(
                "https://publish.x.com/oembed",
                params=params,
                timeout=(5, 15),
                allow_redirects=False,
            ) as response:
                if response.status_code == 429:
                    raise PostLookupError(
                        "X is rate limiting public previews. Try again later."
                    )
                if response.status_code != 200:
                    raise PostLookupError(
                        f"Public post unavailable (HTTP {response.status_code}). Check that it is public and embeddable."
                    )
                data = response.json()
    except (requests.RequestException, ValueError):
        raise PostLookupError(
            "Could not read the public embed from X. Try again or use offline replay."
        ) from None
    if (
        not isinstance(data, dict)
        or not isinstance(data.get("url"), str)
        or post_url(data["url"])[1] != uid
        or not isinstance(data.get("html"), str)
    ):
        raise PostLookupError("X did not return a matching post.")
    parser = PostText()
    parser.feed(data["html"])
    parser.close()
    text = " ".join("".join(parser.parts).split())
    if not parser.complete or not text:
        raise PostLookupError("No readable text in the public embed. Use a text post.")
    # Never use the caller's URL as proof of authorship.
    profile = data.get("author_url")
    if profile is not None:
        match = re.fullmatch(
            r"https?://(?:www\.)?(?:twitter|x)\.com/([a-z0-9_]{1,15})/?",
            str(profile),
            re.I,
        )
        author = match[1] if match else None
    else:
        author = urlsplit(data["url"]).path.split("/")[1]
    if not author or author.casefold() == "i":
        raise PostLookupError("Could not verify the post author.")
    return {"id": uid, "text": text, "name": author}, parser.language
