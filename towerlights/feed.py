"""Read UT's "Why is it lit?" feed (tower.utexas.edu) into a lighting state per night.

States: "top" (orange top), "full" (all orange), "one" (orange with a "1" in the windows),
"dark". A night with no post is the everyday white Tower.
"""
import html
import re
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

FEED_URL = "https://tower.utexas.edu/feed/"
AUSTIN = ZoneInfo("America/Chicago")
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]
NAMED_DATE = re.compile(rf"\b({'|'.join(MONTHS)})\s+(\d{{1,2}})\b")


@dataclass(frozen=True)
class Night:
    state: str
    title: str
    link: str = ""


def _text(item, tag):
    return html.unescape(re.sub(r"<[^>]+>", " ", item.findtext(tag) or "")).strip()


def classify(text):
    t = text.lower()
    if re.search(r"number\s*[“\"']?1\b|no\.\s*1\b|[“\"]1[”\"]", t):
        return "one"
    if re.search(r"\bdark(en|ened)?\b", t):
        return "dark"
    if "top of" in t or "orange top" in t:
        return "top"
    if "orange" in t:
        return "full"
    return None


def _nights_named(text, published):
    """The dates a post names ("Saturday, November 21"), with the year taken from when it was posted."""
    out = []
    for month, day in NAMED_DATE.findall(text):
        m = MONTHS.index(month) + 1
        year = published.year + (1 if published.month == 12 and m == 1 else 0)
        try:
            out.append(date(year, m, int(day)))
        except ValueError:
            pass
    return out or [published]


def parse_nights(xml_bytes):
    """Map each announced night to its Night. The feed lists newest first, and the newest post wins."""
    nights = {}
    for item in ET.fromstring(xml_bytes).iter("item"):
        title = _text(item, "title")
        summary = _text(item, "description").split(" The post ")[0]
        state = classify(f"{title} {summary}")
        pub = item.findtext("pubDate")
        if not state or not pub:
            continue
        published = parsedate_to_datetime(pub).astimezone(AUSTIN).date()
        for night in _nights_named(f"{title} {summary}", published):
            nights.setdefault(night, Night(state, title, item.findtext("link") or ""))
    return nights


def fetch_nights(url=FEED_URL, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "tower-lights (model UT Tower)"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return parse_nights(resp.read())
