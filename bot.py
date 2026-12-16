"""Daily carousel bot.

Written by the Claude app:  brief, then assemble, then submit
Written through the API:    draft
Used by GitHub:             render POST, review POST URL, publish POST URL, check

POST is the name of a folder in posts, such as 2026-12-17-morning.
"""
import json
import os
import re
import subprocess
import sys
import time
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from instagram import Instagram
from news import collect, recent_headlines
from render import alt_texts, render
from writer import SYSTEM, Draft, build_post, listing, write

CONFIG = json.loads(Path("config.json").read_text("utf-8"))
WORK = Path(".work")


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


def gather():
    """Recent stories and headlines to avoid, counting today's drafts that await approval."""
    day = today()
    name = f"{day}-{edition()}"
    if Path("published", f"{name}.json").exists():
        raise SystemExit(f"{name} was already posted. No draft this time.")
    # A newer draft replaces the waiting one of the same edition, so that one may be repeated.
    waiting = [s for other, post in uploaded_today(day).items() if other != name for s in post["stories"]]
    covered = recent_headlines(day) + [s["headline"] for s in waiting]
    return name, collect(CONFIG, skip={s["link"] for s in waiting}), list(dict.fromkeys(covered))


def save_draft(content, day):
    folder = Path("posts", day)
    folder.mkdir(parents=True, exist_ok=True)
    name = day[11:]
    post = {"date": day[:10], "edition": name, "template": CONFIG["editions"][name]["template"], **content}
    render(post, CONFIG, folder)
    save(folder / "post.json", post)
    print(f"Draft saved in {folder}")
    return day


def draft():
    day, items, covered = gather()
    print(f"Found {len(items)} recent stories.")
    save_draft(write(items, CONFIG, covered), day)


def brief():
    """Print the writing instructions and today's stories for the Claude app."""
    git("switch", "--quiet", "main")
    git("pull", "--quiet", "--ff-only", tries=3)
    day, items, covered = gather()
    stories = listing(items, CONFIG)
    (WORK / "draft.json").unlink(missing_ok=True)
    (WORK / "day.txt").write_text(day, "utf-8")
    save(WORK / "items.json", items)
    print(SYSTEM.format(count=CONFIG["stories_per_post"]))
    print("\nWrite the result to .work/draft.json as JSON matching this schema:")
    print(json.dumps(Draft.model_json_schema()))
    print("\nAlready covered in the last week:")
    for headline in covered:
        print(json.dumps(headline, ensure_ascii=False))
    print("\nFeed items:")
    for story in stories:
        print(json.dumps(story, ensure_ascii=False))


def assemble():
    """Check .work/draft.json and draw the slides."""
    items = json.loads((WORK / "items.json").read_text("utf-8"))
    written = Draft.model_validate_json((WORK / "draft.json").read_text("utf-8"))
    save_draft(build_post(written, items, CONFIG), (WORK / "day.txt").read_text("utf-8"))


def submit():
    """Upload the draft on its own branch. GitHub then opens the approval request."""
    day = (WORK / "day.txt").read_text("utf-8")
    branch = f"draft/{day}-{datetime.now():%H%M%S}"
    git("switch", "--quiet", "-c", branch)
    try:
        git("add", f"posts/{day}")
        git("commit", "--quiet", "-m", f"Draft for {day}")
        git("push", "--quiet", "origin", branch, tries=3)
    finally:
        git("switch", "--quiet", "main")
    (WORK / "day.txt").unlink()
    print(f"Uploaded {branch}. GitHub will open the approval request in a minute or two.")


def review_text(day, image_base):
    """Markdown for the approval request."""
    post = load(day)
    slides = range(1, len(post["stories"]) + 3)
    images = " ".join(f'<img src="{image_base}/posts/{day}/{n}.jpg" width="270">' for n in slides)
    links = "\n".join(f"- [{s['source']}]({s['link']}): {s['headline']}" for s in post["stories"])
    return (f"**Merge** this pull request to post the carousel to Instagram. **Close** it to skip.\n\n"
            f"{images}\n\n### Caption\n\n```\n{post['caption']}\n```\n\n### Check against the sources\n\n"
            f"{links}\n\nTo change wording, edit `posts/{day}/post.json` in this pull request before "
            "merging. The slides are redrawn from it when it is posted.\n")


def instagram():
    return Instagram(os.environ["INSTAGRAM_TOKEN"], CONFIG["api_version"], CONFIG["handle"])


def publish(day, image_base):
    record = Path("published", f"{day}.json")
    if record.exists():
        print(f"{day} was already published.")
        return
    post = load(day)
    alts = alt_texts(post)
    urls = [f"{image_base}/posts/{day}/{n}.jpg" for n in range(1, len(alts) + 1)]
    media = instagram().publish(urls, alts, post["caption"], CONFIG["mark_as_ai_generated"],
                                post.get("collaborators", []))
    save(record, {"id": media["id"], "permalink": media.get("permalink")})
    print("Published:", media.get("permalink", media["id"]))


def main(args):
    match args:
        case ["draft"]:
            draft()
        case ["brief"]:
            brief()
        case ["assemble"]:
            assemble()
        case ["submit"]:
            submit()
        case ["render", day]:
            render(load(day), CONFIG, Path("posts", day))
        case ["review", day, base]:
            print(review_text(day, base))
        case ["publish", day, base]:
            publish(day, base)
        case ["check"]:
            instagram().check()
            print(f"Connected to {CONFIG['handle']}. Nothing was posted.")
        case _:
            raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
