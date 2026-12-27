"""Collect recent stories from the RSS feeds in config.json."""
import calendar
import html
import json
import re
import time
from datetime import date, timedelta
from pathlib import Path

import feedparser
import requests


def clean(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def longest_text(entry):
    """Some feeds carry the article text as well as a one-line summary; use the fuller one."""
    texts = [entry.get("summary"), *(c.get("value") for c in entry.get("content", []))]
    return max((clean(t) for t in texts), key=len)


def used_links(posts_dir, belongs=lambda name: True):
    """Links in earlier drafts that reached the main branch, so stories do not repeat."""
    links = set()
    for file in Path(posts_dir).glob("*/post.json"):
        if not belongs(file.parent.name):
            continue
        links.update(s["link"] for s in json.loads(file.read_text("utf-8"))["stories"])
    return links


def recent_headlines(today, posts_dir="posts", days=7, belongs=lambda name: True):
    """Headlines of the last week's approved drafts, to spot the same news from another site."""
    first = (date.fromisoformat(today) - timedelta(days=days)).isoformat()
    files = sorted(f for f in Path(posts_dir).glob("*/post.json") if first <= f.parent.name[:10] <= today and belongs(f.parent.name))
    return [s["headline"] for f in files for s in json.loads(f.read_text("utf-8"))["stories"]]


def parse_feed(raw, source, now, max_age_hours):
    items = []
    for entry in feedparser.parse(raw).entries:
        stamp = entry.get("published_parsed") or entry.get("updated_parsed")
        link = entry.get("link", "")
        if not stamp or not link.startswith("http"):
            continue
        age = (now - calendar.timegm(stamp)) / 3600
        if age > max_age_hours or age < -2:
            continue
        items.append({"source": source, "title": clean(entry.get("title")),
                      "summary": longest_text(entry)[:4000],
                      "link": link, "age_hours": round(max(age, 0), 1)})
    return items


def collect(config, posts_dir="posts", now=None, skip=(), belongs=lambda name: True):
    now = now or time.time()
    seen, items, failed = used_links(posts_dir, belongs) | set(skip), [], []
    for feed in config["feeds"]:
        try:
            response = requests.get(feed["url"], timeout=30,
                                    headers={"User-Agent": "daily-carousel/1.0 (RSS reader)"})
            response.raise_for_status()
        except requests.RequestException as error:
            failed.append(feed["name"])
            print(f"Skipped {feed['name']}: {type(error).__name__}")
            continue
        for item in parse_feed(response.content, feed["name"], now, config["max_age_hours"]):
            if item["link"] not in seen:
                seen.add(item["link"])
                items.append(item)
    if len(failed) == len(config["feeds"]):
        raise SystemExit("Every news feed failed to load.")
    return sorted(items, key=lambda i: i["age_hours"])
