"""Replay one hashtag search locally. This module has no outbound transport."""

import argparse
import json
from pathlib import Path
import re
import sys
from routing import route
from disaster import MODEL, LABELS, load_model, classify_tweet

HASHTAG = "#RescueSignalSOS"
DESKS = {
    "extreme heat": "emergency management",
    "cyclone": "storm response",
    "earthquake": "urban search and rescue",
    "explosion": "fire and rescue",
    "fire": "fire and rescue",
    "flood": "water rescue",
    "hurricane": "storm response",
    "medical": "emergency medical services",
    "pollution": "environmental response",
    "tornado": "storm response",
    "typhoon": "storm response",
    "volcano": "volcanic emergency management",
}


def pattern(tag):
    if not re.fullmatch(r"#?\w+", tag):
        raise ValueError("Choose one hashtag")
    return re.compile(r"(?<!\w)#" + re.escape(tag.lstrip("#")) + r"(?!\w)", re.I)


def expanded_users(data):
    return {
        str(u["id"]): u.get("username")
        for u in data.get("includes", {}).get("users", [])
        if u.get("id")
    }


def author_name(row, users):
    user = row.get("user") or {}
    if not isinstance(user, dict):
        raise ValueError("Invalid user object")
    uid = row.get("author_id")
    if uid and str(uid) in users:
        return users[str(uid)]
    return user.get("screen_name") or row.get("username")


def get_recent_tweet(data, tag):
    users = {}
    match = pattern(tag)
    if isinstance(data, dict):
        users = expanded_users(data)
        data = data.get("statuses", data.get("data", [data]))
    if not isinstance(data, list):
        raise ValueError("Expected an array of archived tweets")
    matches = []
    for row in data:
        if not isinstance(row, dict):
            raise ValueError("Invalid tweet object")
        text = row.get("full_text") or row.get("text")
        if (
            row.get("lang", "en") != "en"
            or not isinstance(text, str)
            or not match.search(text)
        ):
            continue
        uid = str(row.get("id_str") or row.get("tweet_id") or row.get("id") or "")
        if not re.fullmatch(r"[1-9][0-9]{0,18}", uid):
            raise ValueError("A matching tweet needs its original decimal ID")
        name = author_name(row, users)
        matches.append(dict(id=uid, text=text, name=name))
    return max(matches, key=lambda r: int(r["id"]), default=None)


def draft(post, tag, assets):
    if post is None:
        return dict(status="no_match", sent=False)
    body = pattern(tag).sub(" ", post["text"]).strip()
    if not body:
        return dict(status="empty_message", sent=False)
    label = classify_tweet(body, assets)
    routing = route(body, label, post.get("name") or "")
    return dict(
        status="pending_review",
        sent=False,
        category=label,
        class_id=LABELS.index(label),
        reply=dict(
            in_reply_to_status_id=post["id"],
            text=f"Your {label} report has been flagged for review. No emergency service has been contacted. For immediate help in the US, call 911.",
        ),
        notification=dict(
            suggested_team=DESKS[label],
            source_id=post["id"],
            report=body,
            **routing,
        ),
    )


def main():
    parser = argparse.ArgumentParser(
        description="Rescue Signal | Classify the latest matching post and prepare unsent drafts."
    )
    parser.add_argument(
        "archive", nargs="?", default="-", help="Twitter JSON file, or - for stdin"
    )
    parser.add_argument(
        "--hashtag", default=HASHTAG, help=f"Exact hashtag (default {HASHTAG})"
    )
    parser.add_argument("--model", type=Path, default=MODEL)
    args = parser.parse_args()
    try:
        if args.archive == "-" and sys.stdin.isatty():
            parser.error("Provide an archive file or pipe JSON to stdin.")
        data = (
            json.load(sys.stdin)
            if args.archive == "-"
            else json.loads(Path(args.archive).read_text())
        )
        post = get_recent_tweet(data, args.hashtag)
        assets = None
        if post and pattern(args.hashtag).sub(" ", post["text"]).strip():
            if not (args.model / "config.json").exists():
                parser.error(
                    "Missing local classifier. Run python3 train_disaster.py --fetch"
                )
            assets = load_model(args.model)
        result = draft(post, args.hashtag, assets)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
