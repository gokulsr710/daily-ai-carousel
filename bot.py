"""Daily carousel bot. Commands: draft, render DATE, publish DATE, refresh-token."""
import json
import os
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from instagram import Instagram, refresh_token
from news import collect
from render import alt_texts, render
from writer import write

CONFIG = json.loads(Path("config.json").read_text("utf-8"))


def load(day):
    date.fromisoformat(day)  # Rejects anything that is not a plain date.
    return json.loads(Path("posts", day, "post.json").read_text("utf-8"))


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", "utf-8")


def draft():
    day = datetime.now(ZoneInfo(CONFIG["timezone"])).date().isoformat()
    items = collect(CONFIG)
    print(f"Found {len(items)} recent stories.")
    post = {"date": day, **write(items, CONFIG)}
    folder = Path("posts", day)
    save(folder / "post.json", post)
    render(post, CONFIG, folder)
    print(f"Draft saved in {folder}")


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


def publish(day, image_base):
    record = Path("published", f"{day}.json")
    if record.exists():
        print(f"{day} was already published.")
        return
    post = load(day)
    alts = alt_texts(post)
    urls = [f"{image_base}/posts/{day}/{n}.jpg" for n in range(1, len(alts) + 1)]
    client = Instagram(os.environ["INSTAGRAM_TOKEN"], CONFIG["api_version"])
    media = client.publish(urls, alts, post["caption"], CONFIG["mark_as_ai_generated"])
    save(record, {"id": media["id"], "permalink": media.get("permalink")})
    print("Published:", media.get("permalink", media["id"]))


def rotate_token():
    token = refresh_token(os.environ["INSTAGRAM_TOKEN"])
    print(f"::add-mask::{token}")
    subprocess.run(["gh", "secret", "set", "INSTAGRAM_TOKEN"], input=token, text=True, check=True)
    print("Instagram token renewed for another 60 days.")


def main(args):
    match args:
        case ["draft"]:
            draft()
        case ["render", day]:
            render(load(day), CONFIG, Path("posts", day))
        case ["review", day, base]:
            print(review_text(day, base))
        case ["publish", day, base]:
            publish(day, base)
        case ["refresh-token"]:
            rotate_token()
        case _:
            raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
