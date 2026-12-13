"""Draw the carousel slides as 1080x1350 JPEGs."""
from datetime import date
from pathlib import Path

import font_hanken_grotesk as hanken
from PIL import Image, ImageDraw, ImageFont

W, H, M = 1080, 1350, 84
PAPER, INK = "#F4F6F8", "#12161C"
# One ground colour per weekday, Monday first, so the profile grid changes through the week.
DAY_COLOURS = ["#1F4BFF", "#0B6E4F", "#C2261C", "#5B2A9D", "#0A6C8F", "#A3195B", "#A84300"]


def font(weight, size):
    return ImageFont.truetype(Path(hanken.font_directory, f"HankenGrotesk-{weight}.otf"), size)


def wrap(text, face, width):
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if line and face.getlength(trial) > width:
            lines.append(line)
            line = word
        else:
            line = trial
    return lines + [line] if line else lines


def fit(text, weight, width, height, largest, smallest, leading):
    """Pick the largest size at which the text fits the box."""
    for size in range(largest, smallest - 1, -2):
        face = font(weight, size)
        lines = wrap(text, face, width)
        if len(lines) * size * leading <= height and all(face.getlength(x) <= width for x in lines):
            return face, lines, size * leading
    raise ValueError(f"Text is too long for the slide, please shorten it: {text[:60]}...")


def draw_lines(draw, x, y, fitted, fill):
    face, lines, step = fitted
    for line in lines:
        draw.text((x, y), line, font=face, fill=fill)
        y += step
    return y


def header(draw, left, right, fill):
    face = font("SemiBold", 34)
    draw.text((M, M), left, font=face, fill=fill)
    draw.text((W - M, M), right, font=face, fill=fill, anchor="ra")


def cover(post, config, day, colour):
    image = Image.new("RGB", (W, H), colour)
    draw = ImageDraw.Draw(image)
    header(draw, config["series_name"], f"{day:%A}, {day.day} {day:%B}", "white")
    draw_lines(draw, M, 210, fit(post["cover_title"], "Bold", W - 2 * M, 640, 148, 72, 1.0), "white")
    draw.rectangle((0, 960, W, H), fill=INK)
    count = len(post["stories"])
    rest = post["stories"][1:3]
    draw.text((M, 1010), "Also inside", font=font("SemiBold", 34), fill="#AEB8C4")
    y = 1066
    for story in rest:
        face = font("Medium", 36)
        text = story["headline"]
        if face.getlength(text) > W - 2 * M:
            while face.getlength(text + "…") > W - 2 * M:
                text = text.rsplit(" ", 1)[0]
            text += "…"
        draw.text((M, y), text, font=face, fill="white")
        y += 54
    draw.text((M, H - M), f"{count} stories. Swipe", font=font("Bold", 36), fill="white", anchor="ls")
    arrow(draw, W - M - 90, H - M - 13, "white")
    return image


def arrow(draw, x, y, fill):
    draw.line((x, y, x + 84, y), fill=fill, width=7)
    draw.line((x + 56, y - 28, x + 86, y, x + 56, y + 28), fill=fill, width=7, joint="curve")


def story_slide(story, number, count, colour):
    image = Image.new("RGB", (W, H), PAPER)
    draw = ImageDraw.Draw(image)
    header(draw, story["source"], f"{number} of {count}", colour)
    y = draw_lines(draw, M, 190, fit(story["headline"], "Bold", W - 2 * M, 400, 100, 60, 1.04), INK)
    draw_lines(draw, M, y + 44, fit(story["body"], "Regular", W - 2 * M, 960 - y - 44, 48, 34, 1.36), INK)
    draw.rectangle((0, 1000, W, H), fill=colour)
    draw.text((M, 1050), "Why it matters", font=font("Bold", 36), fill="white")
    draw_lines(draw, M, 1112, fit(story["why_it_matters"], "Medium", W - 2 * M, 180, 46, 32, 1.28), "white")
    return image


def closing(post, config, colour):
    image = Image.new("RGB", (W, H), INK)
    draw = ImageDraw.Draw(image)
    header(draw, config["series_name"], "Sources", "#AEB8C4")
    y = 200
    box = 820 / len(post["stories"])
    for story in post["stories"]:
        draw.text((M, y), story["source"], font=font("SemiBold", 30), fill="#AEB8C4")
        draw_lines(draw, M, y + 40, fit(story["headline"], "Medium", W - 2 * M, box - 60, 40, 26, 1.2), "white")
        y += box
    draw.rectangle((0, 1080, W, H), fill=colour)
    draw_lines(draw, M, 1122, fit("New stories every day", "Bold", W - 2 * M, 90, 72, 40, 1.1), "white")
    draw_lines(draw, M, 1212, fit(f"Follow {config['handle']}", "Medium", W - 2 * M, 64, 46, 28, 1.2), "white")
    return image


def render(post, config, folder):
    day = date.fromisoformat(post["date"])
    colour = DAY_COLOURS[day.weekday()]
    count = len(post["stories"])
    slides = [cover(post, config, day, colour)]
    slides += [story_slide(s, n, count, colour) for n, s in enumerate(post["stories"], 1)]
    slides.append(closing(post, config, colour))
    paths = []
    for n, slide in enumerate(slides, 1):
        path = Path(folder) / f"{n}.jpg"
        slide.save(path, "JPEG", quality=92, subsampling=0)
        paths.append(path)
    return paths


def alt_texts(post):
    stories = [f"{s['headline']} {s['body']} Why it matters: {s['why_it_matters']}" for s in post["stories"]]
    return [f"Cover: {post['cover_title']}", *stories,
            "Sources: " + "; ".join(f"{s['source']}, {s['headline']}" for s in post["stories"])]
