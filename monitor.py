"""Check a public tweet URL without credentials, replay offline, or monitor X. Only live-test can publish."""

import argparse
from collections import deque
import json
import os
import re
import sys
import time

import requests

import tweet_url
from x_login import login, LoginError
from bot import expanded_users, author_name, HASHTAG, draft, pattern
from disaster import load_model
from routing import directory, location

STREAM = "https://api.x.com/2/tweets/search/stream"
RULES = STREAM + "/rules"
FIELDS = {
    "tweet.fields": "author_id,created_at,lang,entities,note_tweet,geo,referenced_tweets",
    "expansions": "author_id,geo.place_id",
    "user.fields": "username",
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
                    log("Filtered stream connected.")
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
    users = expanded_users(event)
    return {"id": uid, "text": text, "name": author_name(row, users)}, reason


def events(lines, rule_id, tag):
    for line in lines:
        if not line.strip():
            continue
        try:
            event = json.loads(line)
            item = parse_event(event, rule_id, tag)
        except (ValueError, KeyError, TypeError, AttributeError):
            log("Skipped malformed stream event.")
            continue
        if item:
            yield event["data"], *item


def monitor(lines, assets, rule_id=None, capacity=10000, tag=HASHTAG):
    """Keep a bounded ID cache across reconnects. Never output the user's text."""
    tag = hashtag(tag)
    recent = deque()
    seen = set()
    for _, post, reason in events(lines, rule_id, tag):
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
        if not reason and TEST_PREFIX.match(post["text"].strip()):
            result.update(test_preview(post, tag, assets))
        elif not reason and re.search(r"\btest only\b", post["text"], re.I):
            result.update(location_test(post, tag))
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


TEST_PREFIX = re.compile(r"^TEST ONLY[.] No emergency[.]\s+Simulated\s+", re.I)


def location_test(post, tag):
    place, issue = location(pattern(tag).sub(" ", post["text"]))
    return dict(
        status="location_test",
        reason=issue or "test_only",
        location=", ".join(place) if place else None,
        category=None,
        agency=None,
        handle=None,
        tagged_draft=None,
    )


def test_preview(post, tag, assets):
    scenario = TEST_PREFIX.sub("", post["text"].strip())
    result = draft(dict(post, text=scenario), tag, assets)
    notice = result.get("notification") or {}
    return dict(
        status="preview",
        sent=False,
        source_id=post["id"],
        category=result.get("category"),
        location=notice.get("location"),
        would_tag=notice.get("handle"),
        agency=notice.get("agency"),
        suggested_team=notice.get("suggested_team"),
        source=notice.get("source"),
        reason=notice.get("reason", result["status"]),
    )


def url_preview(value, tag=HASHTAG):
    post, lang = tweet_url.fetch_post(value)
    result = dict(
        mode="url",
        status="preview",
        sent=False,
        source_id=post["id"],
        category=None,
        location=None,
        suggested_team=None,
        agency=None,
        would_tag=None,
        source=None,
    )
    text = post["text"]
    if lang != "en":
        result.update(status="pending_review", reason="review_language")
    elif re.search(r"\btest only\b", text, re.I) and not TEST_PREFIX.match(text):
        result.update(location_test(post, tag))
    else:
        result.update(test_preview(post, tag, load_model()))
    return result


def self_account(user):
    with user.get(
        "https://api.x.com/2/users/me", timeout=20, allow_redirects=False
    ) as response:
        check_status(response)
        data = response.json().get("data") or {}
    uid, name = data.get("id"), data.get("username")
    if not (
        isinstance(uid, str)
        and re.fullmatch(r"[1-9][0-9]{0,19}", uid)
        and isinstance(name, str)
        and re.fullmatch(r"[A-Za-z0-9_]{1,15}", name)
    ):
        raise MonitorError("Could not verify the signed-in X account.")
    handle = "@" + name
    if any(
        entry["handle"].casefold() == handle.casefold()
        for entry in directory().values()
    ):
        raise MonitorError("Use a personal test account outside the agency directory.")
    return uid, handle


def live_test(lines, assets, rule_id, tag, user):
    """Respond once to the authenticated user's explicitly marked self-mention."""
    owner, handle = self_account(user)
    log(
        f"Live test armed for {handle}. One qualifying post will trigger a public self-reply."
    )
    log(
        f"Example: TEST ONLY. No emergency. Simulated fire in Austin, TX. {handle} {tag}"
    )
    for row, post, reason in events(lines, rule_id, tag):
        if (
            reason
            or row.get("author_id") != owner
            or row.get("referenced_tweets")
            or row.get("in_reply_to_user_id")
        ):
            continue
        text = post["text"].strip()
        mentions = re.findall(r"@[A-Za-z0-9_]+", text)
        if (
            not TEST_PREFIX.match(text)
            or text.count("@") != 1
            or not mentions
            or mentions[0].casefold() != handle.casefold()
        ):
            continue
        post["name"] = handle
        preview = dict(
            test_preview(post, tag, assets), mode="live-test", test_recipient=handle
        )
        print(json.dumps(preview), flush=True)
        if not preview["would_tag"]:
            log("No eligible agency for this scenario. No reply attempted.")
            return
        # Never interpolate the original message, location or agency into the public reply.
        payload = {
            "text": f"{handle} Rescue Signal self-test complete. No emergency. No responders contacted.",
            "reply": {"in_reply_to_tweet_id": post["id"]},
        }
        try:
            with user.post(
                "https://api.x.com/2/tweets",
                json=payload,
                timeout=20,
                allow_redirects=False,
            ) as response:
                if 400 <= response.status_code < 500:
                    check_status(response)
                if response.status_code not in (200, 201):
                    raise ValueError
                reply_id = response.json()["data"]["id"]
                if not isinstance(reply_id, str) or not reply_id.isdecimal():
                    raise ValueError
        except (requests.RequestException, ValueError, KeyError, TypeError):
            raise MonitorError(
                "Reply delivery unknown. Check your account before another attempt."
            ) from None
        print(
            json.dumps(dict(preview, status="posted", sent=True, reply_id=reply_id)),
            flush=True,
        )
        return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=("url", "replay", "install-rule", "watch", "auth-check", "live-test"),
    )
    parser.add_argument(
        "post_url", nargs="?", help="Public post link for the url command"
    )
    parser.add_argument(
        "--hashtag",
        type=hashtag,
        default=HASHTAG,
        help=f"One exact hashtag (default {HASHTAG})",
    )
    parser.add_argument(
        "--confidential",
        action="store_true",
        help="Prompt privately for a Web App or Bot client secret",
    )
    args = parser.parse_args()
    if args.command != "url" and args.post_url is not None:
        parser.error("Only the url command accepts a post link.")
    if args.confidential and args.command not in ("auth-check", "live-test"):
        parser.error("--confidential is for auth-check and live-test only.")
    try:
        if args.command == "url":
            value = args.post_url
            if value is None:
                if not sys.stdin.isatty():
                    parser.error("Provide a public X post URL.")
                value = input("Paste a public X post URL and press Return: ")
            print(json.dumps(url_preview(value, args.hashtag), indent=2))
            return
        if args.command == "replay":
            for result in monitor(sys.stdin.buffer, load_model(), tag=args.hashtag):
                print(json.dumps(result), flush=True)
            return
        if args.command == "auth-check":
            with requests.Session() as user:
                user.headers["Authorization"] = "Bearer " + login(
                    confidential=args.confidential
                )
                _, handle = self_account(user)
                print(f"Authorized {handle}. No stream or post requested.")
            return
        token = os.environ.get("X_BEARER_TOKEN", "").strip()
        if not token:
            parser.error("Set X_BEARER_TOKEN in the environment.")
        if args.command == "live-test":
            user_token = os.environ.get("X_USER_ACCESS_TOKEN", "").strip()
            if user_token == token:
                parser.error(
                    "Set a separate OAuth 2.0 X_USER_ACCESS_TOKEN for live-test."
                )
        with requests.Session() as session:
            session.headers["Authorization"] = "Bearer " + token
            if args.command == "install-rule":
                print("Rule ID", find_rule(session, install=True, tag=args.hashtag))
                return
            assets = load_model()
            rule_id = find_rule(session, tag=args.hashtag)
            if args.command == "live-test":
                if args.confidential or not user_token:
                    user_token = login(write=True, confidential=args.confidential)
                with requests.Session() as user:
                    user.headers["Authorization"] = "Bearer " + user_token
                    live_test(
                        stream_lines(session), assets, rule_id, args.hashtag, user
                    )
                return
            for result in monitor(
                stream_lines(session), assets, rule_id, tag=args.hashtag
            ):
                print(json.dumps(result), flush=True)
    except (KeyboardInterrupt, EOFError):
        log("Stopped.")
    except (tweet_url.PostLookupError, LoginError, MonitorError) as exc:
        parser.error(str(exc))
    except (requests.RequestException, ValueError, KeyError, OSError):
        parser.error("Check the local model, network and X API configuration.")


if __name__ == "__main__":
    main()
