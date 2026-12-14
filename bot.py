"""Daily carousel bot.

Written by the Claude app:  brief, then assemble, then submit
Written through the API:    draft
Used by GitHub:             render DATE, review DATE URL, publish DATE URL, check
"""
import json
import os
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
    date.fromisoformat(day)  # Rejects anything that is not a plain date.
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


def save_draft(content):
    day = today()
    folder = Path("posts", day)
    folder.mkdir(parents=True, exist_ok=True)
    post = {"date": day, **content}
    render(post, CONFIG, folder)
    save(folder / "post.json", post)
    print(f"Draft saved in {folder}")
    return day


def draft():
    items = collect(CONFIG)
    print(f"Found {len(items)} recent stories.")
    save_draft(write(items, CONFIG, recent_headlines(today())))


def brief():
    """Print the writing instructions and today's stories for the Claude app."""
    git("switch", "--quiet", "main")
    git("pull", "--quiet", "--ff-only", tries=3)
    items = collect(CONFIG)
    stories = listing(items, CONFIG)
    (WORK / "draft.json").unlink(missing_ok=True)
    (WORK / "day.txt").unlink(missing_ok=True)
    save(WORK / "items.json", items)
    print(SYSTEM.format(count=CONFIG["stories_per_post"]))
    print("\nWrite the result to .work/draft.json as JSON matching this schema:")
    print(json.dumps(Draft.model_json_schema()))
    print("\nAlready covered in the last week:")
    for headline in recent_headlines(today()):
        print(json.dumps(headline, ensure_ascii=False))
    print("\nFeed items:")
    for story in stories:
        print(json.dumps(story, ensure_ascii=False))


def assemble():
    """Check .work/draft.json and draw the slides."""
    items = json.loads((WORK / "items.json").read_text("utf-8"))
    written = Draft.model_validate_json((WORK / "draft.json").read_text("utf-8"))
    (WORK / "day.txt").write_text(save_draft(build_post(written, items, CONFIG)), "utf-8")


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
    media = instagram().publish(urls, alts, post["caption"], CONFIG["mark_as_ai_generated"])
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
