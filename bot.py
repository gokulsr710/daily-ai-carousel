"""Daily carousel bot.

Written by the Claude app:  brief [PAGE], then assemble [PAGE], then submit [PAGE]
Written through the API:    draft
PAGE is optional and names one of "pages" in config.json, such as circuits. Without it, the
commands work on the main page. Its lessons are checked with:  read ADDRESS

Used by GitHub:             render POST, review POST URL, publish POST URL, check

POST is the name of a folder in posts, such as 2026-12-17-morning.
"""
import json
import os
import re
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import requests

from instagram import Instagram, InstagramError
from news import clean, collect, recent_headlines
from render import alt_texts, render
from writer import (Draft, Lesson, build_lesson, build_post, instructions, lesson_instructions,
                    listing, write)

CONFIG = json.loads(Path("config.json").read_text("utf-8"))
WORK = Path(".work")


def settings(page):
    """The settings of a page. What a page does not set comes from the main page."""
    return {**CONFIG, **CONFIG["pages"][page]} if page else CONFIG


def page_of(name):
    """The page that a post belongs to, or None for the main one."""
    return name[11:] if name[11:] in CONFIG["pages"] else None


def work(page):
    return WORK / page if page else WORK


@contextmanager
def alone():
    """Keep two drafting runs from switching Git branches at the same moment."""
    lock = WORK / "lock"
    WORK.mkdir(exist_ok=True)
    for left in reversed(range(60)):
        try:
            lock.mkdir()
            break
        except FileExistsError:
            if time.time() - lock.stat().st_mtime > 900:  # Left behind by a run that was cut off.
                break
            if not left:
                raise SystemExit("Another draft is being uploaded. Try again in a few minutes.") from None
            time.sleep(5)
    try:
        yield
    finally:
        lock.rmdir()


def load(day):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}(-[a-z]+)?", day):
        raise ValueError(f"Not the name of a post: {day}")
    date.fromisoformat(day[:10])
    return json.loads(Path("posts", day, "post.json").read_text("utf-8"))


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", "utf-8")


def git(*args, tries=1):
    for left in reversed(range(tries)):
        try:
            return subprocess.run(["git", *args], check=True)
        except subprocess.CalledProcessError:
            if not left:
                raise
            print("GitHub did not respond as expected; trying again in 20 seconds.")
            time.sleep(20)


def today():
    return datetime.now(ZoneInfo(CONFIG["timezone"])).date().isoformat()


def edition():
    """The edition being written now: the latest one whose start hour has passed."""
    hour = datetime.now(ZoneInfo(CONFIG["timezone"])).hour
    started = [(e["from_hour"], name) for name, e in CONFIG["editions"].items() if e["from_hour"] <= hour]
    return max(started)[1]


def uploaded_today(day):
    """Today's uploaded drafts by name, approved or not, read from their branches on GitHub."""
    git("fetch", "--quiet", "origin", "+refs/heads/draft/*:refs/remotes/origin/draft/*", tries=3)
    read = {"check": True, "capture_output": True, "encoding": "utf-8"}
    refs = subprocess.run(["git", "for-each-ref", "--sort=creatordate", "--format=%(refname)",
                           f"refs/remotes/origin/draft/{day}-*"], **read).stdout.split()
    posts = {}
    for ref in refs:
        name = re.search(r"draft/(\d{4}-\d{2}-\d{2}(-[a-z]+)?)-", ref)[1]
        posts[name] = json.loads(subprocess.run(["git", "show", f"{ref}:posts/{name}/post.json"], **read).stdout)
    return posts


def next_name(page):
    name = f"{today()}-{page or edition()}"
    if Path("published", f"{name}.json").exists():
        raise SystemExit(f"{name} was already posted. No draft this time.")
    return name


def lesson_topic(day, page):
    """The subject area for a lesson day, or None on a news day. A page with lessons alternates."""
    topics = settings(page).get("lesson_topics")
    number = date.fromisoformat(day).toordinal()
    return topics[number // 2 % len(topics)] if topics and number % 2 else None


def gather(page=None):
    """Recent stories and headlines to avoid, counting today's drafts that await approval."""
    day, name = today(), next_name(page)

    def belongs(other):
        return page_of(other) == page
    # A newer draft replaces the waiting one of the same edition, so that one may be repeated.
    waiting = [s for other, post in uploaded_today(day).items()
               if other != name and belongs(other) for s in post["stories"]]
    covered = recent_headlines(day, belongs=belongs) + [s["headline"] for s in waiting]
    return name, collect(settings(page), skip={s["link"] for s in waiting}, belongs=belongs), list(dict.fromkeys(covered))


def save_draft(content, day):
    folder = Path("posts", day)
    folder.mkdir(parents=True, exist_ok=True)
    name, page = day[11:], page_of(day)
    config = settings(page)
    template = config["template"] if page else CONFIG["editions"][name]["template"]
    post = {"date": day[:10], "edition": name, "handle": config["handle"], "template": template, **content}
    if page:
        post["tag"] = "learn" if lesson_topic(day[:10], page) else "news"
    render(post, config, folder)
    save(folder / "post.json", post)
    print(f"Draft saved in {folder}")
    return day


def draft():
    day, items, covered = gather()
    print(f"Found {len(items)} recent stories.")
    save_draft(write(items, CONFIG, covered), day)


def start(page, day):
    folder = work(page)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "draft.json").unlink(missing_ok=True)
    (folder / "day.txt").write_text(day, "utf-8")
    return folder


def brief(page=None):
    """Print the writing instructions and today's stories for the Claude app."""
    with alone():
        git("switch", "--quiet", "main")
        git("pull", "--quiet", "--ff-only", tries=3)
    if topic := lesson_topic(today(), page):
        return brief_lesson(page, topic)
    day, items, covered = gather(page)
    stories = listing(items, settings(page))
    folder = start(page, day)
    save(folder / "items.json", items)
    print(instructions(settings(page)))
    print(f"\nWrite the result to {(folder / 'draft.json').as_posix()} as JSON matching this schema:")
    print(json.dumps(Draft.model_json_schema()))
    print("\nAlready covered in the last week:")
    for headline in covered:
        print(json.dumps(headline, ensure_ascii=False))
    print("\nFeed items:")
    for story in stories:
        print(json.dumps(story, ensure_ascii=False))


def brief_lesson(page, topic):
    """Print the instructions for a teaching post, which has no feed items."""
    folder = start(page, next_name(page))
    print(lesson_instructions(settings(page), topic))
    print(f"\nWrite the result to {(folder / 'draft.json').as_posix()} as JSON matching this schema:")
    print(json.dumps(Lesson.model_json_schema()))
    print("\nLessons already published:")
    for file in sorted(Path("posts").glob(f"*-{page}/post.json")):
        post = json.loads(file.read_text("utf-8"))
        if post.get("tag") == "learn":
            print(json.dumps(post["cover_title"], ensure_ascii=False))


def read(address, page="circuits"):
    """Print the text of a page on one of the reference sites."""
    sites = settings(page)["reference_sites"]
    for _ in range(5):
        parts = urlparse(address)
        if parts.scheme != "https" or parts.hostname not in sites:
            raise SystemExit(f"Not on one of the reference sites ({', '.join(sites)}): {address}")
        response = requests.get(address, timeout=30, allow_redirects=False,
                                headers={"User-Agent": "daily-carousel/1.0 (reference check)"})
        if not response.is_redirect:
            break
        address = requests.compat.urljoin(address, response.headers["location"])
    response.raise_for_status()
    if "html" not in response.headers.get("content-type", ""):
        raise SystemExit("That address is not a web page.")
    response.encoding = "utf-8"
    page_text = re.sub(r"(?s)<(script|style|nav|header|footer)\b.*?</\1>", " ", response.text)
    print(address)
    print(clean(page_text)[:30000])


def assemble(page=None):
    """Check the written draft and draw the slides."""
    folder = work(page)
    day = (folder / "day.txt").read_text("utf-8")
    written = (folder / "draft.json").read_text("utf-8")
    if lesson_topic(day[:10], page):
        content = build_lesson(Lesson.model_validate_json(written), settings(page))
    else:
        items = json.loads((folder / "items.json").read_text("utf-8"))
        content = build_post(Draft.model_validate_json(written), items, settings(page))
    save_draft(content, day)


def submit(page=None):
    """Upload the draft on its own branch. GitHub then opens the approval request."""
    note = work(page) / "day.txt"
    day = note.read_text("utf-8")
    branch = f"draft/{day}-{datetime.now():%H%M%S}"
    with alone():
        git("switch", "--quiet", "-c", branch)
        try:
            git("add", f"posts/{day}")
            git("commit", "--quiet", "-m", f"Draft for {day}")
            git("push", "--quiet", "origin", branch, tries=3)
        finally:
            git("switch", "--quiet", "main")
    note.unlink()
    print(f"Uploaded {branch}. GitHub will open the approval request in a minute or two.")


def review_text(day, image_base):
    """Markdown for the approval request."""
    post = load(day)
    slides = range(1, len(post["stories"]) + 3)
    images = " ".join(f'<img src="{image_base}/posts/{day}/{n}.jpg" width="270">' for n in slides)
    links = "\n".join(f"- [{s['source']}]({s['link']}): {s['headline']}" for s in post["stories"])
    return (f"**Merge** this pull request to post the carousel to "
            f"{settings(page_of(day))['handle']} on Instagram. **Close** it to skip.\n\n"
            f"{images}\n\n### Caption\n\n```\n{post['caption']}\n```\n\n### Check against the sources\n\n"
            f"{links}\n\nTo change wording, edit `posts/{day}/post.json` in this pull request before "
            "merging. The slides are redrawn from it when it is posted.\n")


def instagram(page):
    config = settings(page)
    # Meta makes one token per account. A page without its own secret uses the main one.
    token = page and os.environ.get(f"INSTAGRAM_TOKEN_{page.upper()}") or os.environ["INSTAGRAM_TOKEN"]
    return Instagram(token, config["api_version"], config["handle"])


def check():
    """Test the token against every page's account, without posting."""
    failed = False
    for page in (None, *CONFIG["pages"]):
        handle = settings(page)["handle"]
        try:
            instagram(page).check()
            print(f"Connected to {handle}. Nothing was posted.")
        except InstagramError as error:
            failed = True
            print(f"Not connected to {handle}: {error}")
    if failed:
        raise SystemExit(1)


def publish(day, image_base):
    record = Path("published", f"{day}.json")
    if record.exists():
        print(f"{day} was already published.")
        return
    post = load(day)
    alts = alt_texts(post)
    urls = [f"{image_base}/posts/{day}/{n}.jpg" for n in range(1, len(alts) + 1)]
    media = instagram(page_of(day)).publish(urls, alts, post["caption"], CONFIG["mark_as_ai_generated"],
                                post.get("collaborators", []))
    save(record, {"id": media["id"], "permalink": media.get("permalink")})
    print("Published:", media.get("permalink", media["id"]))


def main(args):
    match args:
        case ["draft"]:
            draft()
        case [("brief" | "assemble" | "submit") as command, *page] if len(page) < 2:
            if page and page[0] not in CONFIG["pages"]:
                raise SystemExit(f"There is no page called {page[0]} in config.json.")
            {"brief": brief, "assemble": assemble, "submit": submit}[command](*page)
        case ["read", address]:
            read(address)
        case ["render", day]:
            render(load(day), settings(page_of(day)), Path("posts", day))
        case ["review", day, base]:
            print(review_text(day, base))
        case ["publish", day, base]:
            publish(day, base)
        case ["check"]:
            check()
        case _:
            raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
