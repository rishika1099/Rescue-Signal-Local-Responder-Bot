"""Resolve a place mention to a sourced agency draft. Never contact a service."""

import csv
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path
import re
from urllib.parse import urlsplit

import geonamescache
from disaster import incident_cues, clean

SERVICES = {
    "extreme heat": "emergency",
    "fire": "fire",
    "explosion": "fire",
    "medical": "medical",
    "flood": "emergency",
    "hurricane": "emergency",
    "tornado": "emergency",
    "cyclone": "emergency",
    "typhoon": "emergency",
    "earthquake": "emergency",
    "volcano": "emergency",
}
NYC = ("New York City", "NY")
ALIASES = {"nyc": NYC, "new york city": NYC, "washington dc": ("Washington", "DC")}
BOROUGHS = {
    "brooklyn",
    "bronx",
    "the bronx",
    "queens",
    "manhattan",
    "staten island",
    "new york",
}
SUFFIX = re.compile(
    r"^\s+(?:county|area|metro|region|suburbs?|road|rd|st|street|ave|avenue|dr|drive|blvd|boulevard|airport|highway|university|border|state|heights|beach)\b",
    re.I,
)
REMOTE = re.compile(
    r"\b(?:outside(?: of)?|near(?:by)?|live in|based in|watching in|traveling to|visiting from|towards?|from|leaving|heading to|not in|south of|north of|west of|east of|(?:[nsew]|[ns][ew]|[nsew][ns][ew]) of|just past)\s*$",
    re.I,
)


@lru_cache
def directory():
    """Load agency evidence. Check activity separately so cached entries can expire."""
    index = {}
    with Path(__file__).with_name("agencies.csv").open(
        encoding="utf-8", newline=""
    ) as f:
        for row in csv.DictReader(f):
            checked = date.fromisoformat(row["source_checked"])
            if row["evidence"] not in {"agency_link", "agency_publication"}:
                raise ValueError("Missing account source evidence")
            if row["post_url"]:
                match = re.fullmatch(
                    r"https://x[.]com/"
                    + re.escape(row["handle"][1:])
                    + r"/status/([0-9]{16,20})",
                    row["post_url"],
                )
                if not match:
                    raise ValueError("Post URL must match the agency handle")
                posted = datetime.fromtimestamp(
                    ((int(match[1]) >> 22) + 1288834974657) / 1000, timezone.utc
                ).date()
                if posted.isoformat() != row["post_date"] or posted > checked:
                    raise ValueError(
                        "Post date does not match the X post ID or review date"
                    )
            elif row["post_date"] or not row["review"]:
                raise ValueError("Missing post evidence must be flagged for review")
            source = urlsplit(row["source"])
            if not (
                re.fullmatch(r"@[a-zA-Z0-9_]{1,15}", row["handle"])
                and source.scheme == "https"
                and source.hostname
                and (
                    source.hostname.endswith(".gov")
                    or source.hostname
                    in {
                        "lafd.org",
                        "dallascityhall.com",
                        "www.denvergov.org",
                        "www.muni.org",
                        "www.cityofboise.org",
                        "www.bereadylexington.com",
                        "www.arlingtonva.us",
                        "www.readygallatin.com",
                        "doverfire.org",
                        "colafire.net",
                        "indianapolisems.org",
                        "www.hindscountyms.com",
                        "www.ccems.org",
                        "www.ohiocountyemergency.com",
                        "charlestonfire.org",
                        "www.metro911.org",
                        "sbcfire.org",
                        "ocfa.org",
                        "vcfd.org",
                        "rvcfire.org",
                        "www.auroragov.org",
                        "www.readyharris.org",
                        "www.orangecountyfl.net",
                        "www.broward.org",
                        "www.cityoftulsa.org",
                    }
                )
            ):
                raise ValueError("Invalid agency directory entry")
            for service in row["services"].split():
                key = (row["locality"], row["state"], service)
                if key in index or service not in SERVICES.values():
                    raise ValueError("Invalid or duplicate route")
                index[key] = {
                    k: row[k]
                    for k in (
                        "agency",
                        "handle",
                        "source",
                        "source_checked",
                        "evidence",
                        "post_date",
                        "post_url",
                        "review",
                    )
                }
    return index


@lru_cache
def geography():
    geo = geonamescache.GeonamesCache(min_city_population=1000)
    states = {v["name"].casefold(): k for k, v in geo.get_us_states().items()}
    states.update({k.lower(): k for k in list(states.values())})
    cities = {}
    for c in geo.get_cities().values():
        if c["countrycode"] == "US":
            cities.setdefault(c["name"].casefold(), {})[c["admin1code"]] = c["name"]
    for name in BOROUGHS:
        cities.setdefault(name, {})["NY"] = "New York City"
    for locality, state, _ in directory():
        if locality.endswith(" County"):
            cities.setdefault(locality.casefold(), {})[state] = locality
    cities["st. paul"] = cities["saint paul"]
    cities["st louis"] = cities["st. louis"]
    cities["san josé"] = cities["san jose"]
    return cities, states


@lru_cache
def city_tags():
    """Only expand a compact hashtag when its spelling has one interpretation."""
    cities, _ = geography()
    forms = {}
    for name in cities.keys() | ALIASES.keys():
        forms.setdefault(name.replace(" ", ""), set()).add(name)
    return {key: next(iter(names)) for key, names in forms.items() if len(names) == 1}


def location(text):
    """Match longest city first. Require state for names with multiple US matches."""
    cities, states = geography()
    text = re.sub(r"\bD\.C\.?", "DC", clean(text), flags=re.I)
    text = re.sub(
        r"(?<!\w)#(\w+)",
        lambda m: "#" + city_tags().get(m[1].casefold().replace("_", ""), m[1]),
        text,
    )
    text = re.sub(r"(?<=\w)['’]s\b", "", text, flags=re.I)
    words = list(re.finditer(r"[\w'-]+", text))

    def phrase(i, n):
        if i + n > len(words):
            return ""
        return text[words[i].start() : words[i + n - 1].end()].casefold()

    found = set()
    i = 0
    while i < len(words):
        name = next(
            (
                phrase(i, n)
                for n in range(5, 0, -1)
                if phrase(i, n) in cities or phrase(i, n) in ALIASES
            ),
            None,
        )
        if name is None:
            i += 1
            continue
        start = words[i].start()
        i += len(name.split())
        end = words[i - 1].end()
        before, after = text[:start], text[end:]
        state = None
        if i < len(words) and re.fullmatch(r"\s*,?\s*", text[end : words[i].start()]):
            for n in (3, 2, 1):
                token = phrase(i, n)
                if token in states and (
                    token not in {"in", "or", "me", "hi", "ok", "id"}
                    or words[i].group().isupper()
                ):
                    state = states[token]
                    i += n
                    break
        hint = re.search(
            r"(?:^|\b(?:in|at|near|from|to|outside|and|or|across|throughout|including|affecting|for)|[#:/📍])\s*$",
            before,
            re.I,
        )
        if name.endswith(" county") and not state:
            return None, "ambiguous_county"
        if not state and name not in ALIASES and not hint:
            continue
        if (
            SUFFIX.match(after)
            or REMOTE.search(before.rstrip("#"))
            or re.search(r"\b(?:county|suburbs|outskirts) of\s*$", before, re.I)
            or re.match(
                r"\s*,?\s*(?:Canada|Mexico|UK|Australia|Ontario|British Columbia)\b",
                after,
                re.I,
            )
        ):
            return None, "uncertain_location"
        if name in ALIASES:
            city, code = ALIASES[name]
            if state and code != state:
                return None, "conflicting_state"
        else:
            options = cities[name]
            if not state and (
                len(options) != 1
                or name in BOROUGHS
                or name
                in {
                    "home",
                    "forest",
                    "west",
                    "spring",
                    "normal",
                    "mobile",
                    "reading",
                    "union",
                    "orange",
                    "paradise",
                    "central",
                    "college",
                    "strong",
                    "progress",
                    "brush",
                    "christmas",
                    "midtown",
                }
            ):
                return None, "ambiguous_city"
            code = state or next(iter(options))
            if code not in options:
                return None, "conflicting_state"
            city = options[code]
        found.add((city, code))
    if len(found) != 1:
        return None, "multiple_locations" if found else "missing_location"
    return next(iter(found)), None


def account_available(entry, today):
    """Require a dated, attributed post and an unflagged source review."""
    if entry["review"] or not entry["post_date"]:
        return False
    posted = date.fromisoformat(entry["post_date"])
    checked = date.fromisoformat(entry["source_checked"])
    return posted <= checked <= today and (today - posted).days <= 90


def utc_today():
    return datetime.now(timezone.utc).date()


def route(text, label, author=None):
    place, reason = location(text)
    result = dict(
        service=None,
        location=None,
        agency=None,
        handle=None,
        source=None,
        source_checked=None,
        evidence=None,
        post_url=None,
        post_date=None,
        tagged_draft=None,
        reason=reason,
    )
    if not place:
        return result
    city, state = place
    result["location"] = f"{city}, {state}"
    words = " ".join(re.findall("[a-z]+", clean(text).lower()))
    entry = directory().get((city, state, SERVICES.get(label)))
    if entry:
        if author is not None and (
            not isinstance(author, str)
            or not re.fullmatch(r"@?[a-zA-Z0-9_]{1,15}", author)
        ):
            result["reason"] = "unknown_author"
            return result
        target = entry["handle"].casefold()
        if isinstance(author, str) and "@" + author.lstrip("@").casefold() == target:
            result["reason"] = "original_author"
            return result
        if target in re.findall(r"(?<!\w)@[a-z0-9_]+", text.casefold()):
            result["reason"] = "already_mentioned"
            return result
    cues = incident_cues(text)
    if cues != {label} or re.search(
        r"\b(?:no|not|drill|test|hoax|fake|yesterday|resolved|false alarm)\b", words
    ):
        result["reason"] = "review_incident"
        return result
    if entry is None:
        result["reason"] = "no_verified_route"
        return result
    result["service"] = SERVICES[label]
    if not account_available(entry, utc_today()):
        result["reason"] = "review_account"
        return result
    result.update({key: value for key, value in entry.items() if key != "review"})
    result["reason"] = "review_tag"
    result["tagged_draft"] = (
        f"{entry['handle']} Unverified {label} report in {city}, {state}. For situational awareness only."
    )
    return result


def coverage_table():
    """Build the README service matrix from the same entries used by the bot."""
    routes = directory()
    places = sorted({(state, name) for name, state, _ in routes})
    lines = [
        "| State | City or county | Fire | Medical | Emergency management |",
        "| --- | --- | --- | --- | --- |",
    ]
    for state, name in places:
        cells = [state, name]
        for service in ("fire", "medical", "emergency"):
            entry = routes.get((name, state, service))
            cell = ""
            if entry:
                cell = f"[{entry['handle']}]({entry['source']})"
                if account_available(
                    entry, date.fromisoformat(entry["source_checked"])
                ):
                    cell += f" [post]({entry['post_url']})"
                else:
                    cell += " (held)"
            cells.append(cell)
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


if __name__ == "__main__":
    print(coverage_table())
