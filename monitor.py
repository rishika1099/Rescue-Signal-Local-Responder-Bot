"""Shadow-only X filtered stream. Replay never needs credentials or a network."""

import argparse
from collections import deque
import json
import os
import re
import sys
import time

import requests

from bot import HASHTAG, draft, pattern
from disaster import load_model
from routing import location

STREAM = "https://api.x.com/2/tweets/search/stream"
RULES = STREAM + "/rules"
FIELDS = {
    "tweet.fields": "created_at,lang,entities,note_tweet,geo,referenced_tweets",
    "expansions": "geo.place_id",
    "place.fields": "country_code",
}


def hashtag(value):
    if not re.fullmatch(r"#?(?=\w*[a-zA-Z])[a-zA-Z0-9_]{1,100}", value):
        raise argparse.ArgumentTypeError(
            "Use one hashtag with letters, digits or underscores."
        )
    return "#" + value.lstrip("#")


class MonitorError(Exception):
    pass


def log(message):
    print(message, file=sys.stderr, flush=True)


def check_status(response):
    if response.status_code not in (200, 201):
        raise MonitorError(
            f"X returned HTTP {response.status_code}. Check access, credits and limits."
        )


def find_rule(session, install=False, tag=HASHTAG):
    """Only the explicit install command can add a rule. Never replace app rules."""
    tag = hashtag(tag)
    params = {}
    while True:
        with session.get(
            RULES, params=params, timeout=20, allow_redirects=False
        ) as response:
            check_status(response)
            page = response.json()
        if page.get("errors"):
            raise MonitorError("X could not list the stream rules.")
        for rule in page.get("data", []):
            if rule["value"].strip().casefold() == tag.casefold():
                return str(rule["id"])
        token = page.get("meta", {}).get("next_token")
        if not token:
            break
        params = {"pagination_token": token}
    if not install:
        raise MonitorError(f"No exact {tag} rule. Use install-rule first.")
    with session.post(
        RULES,
        json={"add": [{"value": tag, "tag": "rescue-signal-shadow"}]},
        timeout=20,
        allow_redirects=False,
    ) as response:
        check_status(response)
        result = response.json()
    if result.get("errors") or not result.get("data"):
        raise MonitorError("X did not confirm rule creation.")
    return str(result["data"][0]["id"])


def stream_lines(session):
    """Reconnect after transient failures. Never redirect the bearer token."""
    delay = 5
    while True:
        wait = delay
        try:
            with session.get(
                STREAM,
                params=FIELDS,
                stream=True,
                timeout=(10, 25),
                allow_redirects=False,
            ) as response:
                code = response.status_code
                if code == 429:
                    retry = response.headers.get("Retry-After", "")
                    wait = max(60, delay, int(retry) if retry.isdecimal() else 0)
                elif 500 <= code < 600:
                    wait = delay
                else:
                    check_status(response)
                    log("Shadow stream connected.")
                    for line in response.iter_lines(chunk_size=1):
                        delay = wait = 5
                        yield line
        except requests.exceptions.SSLError:
            raise MonitorError("TLS verification failed.") from None
        except (
            requests.ConnectionError,
            requests.Timeout,
            requests.exceptions.ChunkedEncodingError,
        ):
            pass
        log(f"Stream interrupted. Retrying in {wait}s. Posts may be missed.")
        time.sleep(wait)
        delay = min(max(wait, delay) * 2, 320)


def parse_event(event, rule_id, tag):
    if not isinstance(event, dict):
        raise ValueError
    if event.get("errors") or event.get("error"):
        log("X reported a stream error. Check stream access and delivery.")
    row = event.get("data")
    if not isinstance(row, dict):
        return None
    if rule_id is not None and not any(
        str(r.get("id")) == rule_id for r in event.get("matching_rules", [])
    ):
        return None
    note = row.get("note_tweet") or {}
    content = note if note.get("text") else row
    text = content.get("text")
    if not isinstance(text, str) or not pattern(tag).search(
        re.sub(r"https?://\S+", " ", text)
    ):
        return None
    tags = content.get("entities", {}).get("hashtags")
    if tags is not None and not any(
        t["tag"].casefold() == tag[1:].casefold() for t in tags
    ):
        return None
    uid = str(row.get("id", ""))
    if not re.fullmatch(r"[1-9][0-9]{0,19}", uid):
        raise ValueError
    place_id = (row.get("geo") or {}).get("place_id")
    country = next(
        (
            p.get("country_code")
            for p in event.get("includes", {}).get("places", [])
            if place_id and p.get("id") == place_id
        ),
        None,
    )
    if country and country != "US":
        reason = "outside_us"
    elif row.get("lang") != "en":
        reason = "review_language"
    elif any(
        ref.get("type") == "retweeted" for ref in row.get("referenced_tweets", [])
    ):
        reason = "review_repost"
    else:
        reason = None
    return {"id": uid, "text": text, "name": None}, reason


def monitor(lines, assets, rule_id=None, capacity=10000, tag=HASHTAG):
    """Keep a bounded ID cache across reconnects. Never output the user's text."""
    tag = hashtag(tag)
    recent = deque()
    seen = set()
    for line in lines:
        if not line.strip():
            continue
        try:
            item = parse_event(json.loads(line), rule_id, tag)
        except (ValueError, KeyError, TypeError, AttributeError):
            log("Skipped malformed stream event.")
            continue
        if not item:
            continue
        post, reason = item
        uid = post["id"]
        if uid in seen:
            continue
        recent.append(uid)
        seen.add(uid)
        if len(recent) > capacity:
            seen.remove(recent.popleft())
        result = dict(
            mode="shadow",
            sent=False,
            source_id=uid,
            status="pending_review",
            reason=reason,
        )
        if not reason and re.search(r"\btest only\b", post["text"], re.I):
            place, issue = location(pattern(tag).sub(" ", post["text"]))
            result.update(
                status="location_test",
                reason=issue or "test_only",
                location=", ".join(place) if place else None,
                category=None,
                agency=None,
                handle=None,
                tagged_draft=None,
            )
        elif not reason:
            out = draft(post, tag, assets)
            notice = out.get("notification", {})
            result.update(
                status=out["status"],
                category=out.get("category"),
                reason=notice.get("reason", out["status"]),
            )
            for key in ("location", "agency", "handle", "tagged_draft"):
                result[key] = notice.get(key)
        yield result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("replay", "install-rule", "watch"))
    parser.add_argument(
        "--hashtag",
        type=hashtag,
        default=HASHTAG,
        help=f"One exact hashtag (default {HASHTAG})",
    )
    args = parser.parse_args()
    try:
        if args.command == "replay":
            for result in monitor(sys.stdin.buffer, load_model(), tag=args.hashtag):
                print(json.dumps(result), flush=True)
            return
        token = os.environ.get("X_BEARER_TOKEN", "").strip()
        if not token:
            parser.error("Set X_BEARER_TOKEN in the environment.")
        with requests.Session() as session:
            session.headers["Authorization"] = "Bearer " + token
            if args.command == "install-rule":
                print("Rule ID", find_rule(session, install=True, tag=args.hashtag))
                return
            assets = load_model()
            rule_id = find_rule(session, tag=args.hashtag)
            for result in monitor(
                stream_lines(session), assets, rule_id, tag=args.hashtag
            ):
                print(json.dumps(result), flush=True)
    except KeyboardInterrupt:
        log("Stopped.")
    except MonitorError as exc:
        parser.error(str(exc))
    except (requests.RequestException, ValueError, KeyError, OSError):
        parser.error("Check the local model, network and X API configuration.")


if __name__ == "__main__":
    main()
