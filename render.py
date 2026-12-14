"""Draw the carousel slides as 1080x1350 JPEGs, styled like a newspaper front page."""
import re
from datetime import date
from pathlib import Path

import font_source_serif_pro as serif
from PIL import Image, ImageDraw, ImageFont

W, H, M = 1080, 1350, 84
INNER = W - 2 * M
PAPER, INK, ACCENT = "#FFFFFF", "#111111", "#C8102E"
# The font file gives these characters too little width, so the next letter would overlap them.
NARROW = "\"%«»¼½¾“”…"


def font(weight, size):
    return ImageFont.truetype(Path(serif.font_directory, f"SourceSerifPro-{weight}.ttf"), size)


def place(text, face):
    """Split a line into pieces with their x offsets, giving the NARROW characters enough room."""
    x, pieces = 0, []
    for piece in re.findall(f"[{NARROW}]|[^{NARROW}]+", text):
        pieces.append((x, piece))
        x += face.getbbox(piece)[2] + face.size * 0.05 if piece in NARROW else face.getlength(piece)
    return pieces, x


def length(text, face):
    return place(text, face)[1]


def wrap(text, face, width):
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if line and length(trial, face) > width:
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
        if len(lines) * size * leading <= height and all(length(x, face) <= width for x in lines):
            return face, lines, size * leading
    raise ValueError(f"Text is too long for the slide, please shorten it: {text[:60]}...")


def draw_lines(draw, x, y, fitted, fill=INK):
    face, lines, step = fitted
    for line in lines:
        for offset, piece in place(line, face)[0]:
            draw.text((x + offset, y), piece, font=face, fill=fill)
        y += step
    return y


def page():
    image = Image.new("RGB", (W, H), PAPER)
    return image, ImageDraw.Draw(image)


def rule(draw, y, thickness=2):
    draw.rectangle((M, y, W - M, y + thickness), fill=INK)


def header(draw, left, right):
    draw.text((M, 76), left, font=font("Bold", 36), fill=ACCENT)
    draw.text((W - M, 76), right, font=font("Regular", 36), fill=INK, anchor="ra")
    rule(draw, 146, 6)


def arrow(draw, x, y, fill):
    draw.line((x, y, x + 84, y), fill=fill, width=7)
    draw.line((x + 56, y - 28, x + 86, y, x + 56, y + 28), fill=fill, width=7, joint="curve")


def cover(post, config, day):
    image, draw = page()
    name = fit(config["series_name"], "Black", INNER, 132, 132, 68, 1.0)  # Always one line
    draw.text((W / 2, 216), name[1][0], font=name[0], fill=INK, anchor="ms")
    rule(draw, 256, 6)
    draw.text((M, 280), f"{day:%A}, {day.day} {day:%B} {day.year}", font=font("Regular", 32), fill=INK)
    draw.text((W - M, 280), f"{len(post['stories'])} stories", font=font("Regular", 32), fill=INK, anchor="ra")
    rule(draw, 336)
    teasers = post["stories"][1:3]
    draw_lines(draw, M, 372, fit(post["cover_title"], "Bold", INNER, 455 if teasers else 780, 136, 64, 1.0))
    if teasers:
        rule(draw, 884)
        column = (INNER - 60) / 2
        for n, story in enumerate(teasers):
            draw_lines(draw, M + n * (column + 60), 912,
                       fit(story["headline"], "Bold", column, 260, 50, 30, 1.14))
        draw.rectangle((W / 2 - 1, 918, W / 2 + 1, 1170), fill=INK)
    draw.rectangle((0, 1216, W, H), fill=ACCENT)
    draw.text((M, 1283), "Swipe to read", font=font("Bold", 44), fill="white", anchor="lm")
    arrow(draw, W - M - 90, 1284, "white")
    return image


def story_slide(story, number, count):
    image, draw = page()
    header(draw, story["source"], f"{number} of {count}")
    y = draw_lines(draw, M, 186, fit(story["headline"], "Bold", INNER, 400, 108, 60, 1.04))
    draw_lines(draw, M, y + 40, fit(story["body"], "Regular", INNER, 975 - y - 40, 50, 34, 1.36))
    rule(draw, 1010)
    draw.text((M, 1040), "Why it matters", font=font("Bold", 40), fill=ACCENT)
    draw_lines(draw, M, 1102, fit(story["why_it_matters"], "Regular", INNER, 190, 46, 32, 1.28))
    return image


def closing(post, config):
    image, draw = page()
    header(draw, config["series_name"], "Sources")
    y, box = 176, 870 / len(post["stories"])
    for n, story in enumerate(post["stories"]):
        if n:
            rule(draw, y - 12, 1)
        draw.text((M, y), story["source"], font=font("Regular", 30), fill=ACCENT)
        draw_lines(draw, M, y + 42, fit(story["headline"], "Bold", INNER, box - 62, 42, 24, 1.16))
        y += box
    draw.rectangle((0, 1080, W, H), fill=ACCENT)
    draw_lines(draw, M, 1112, fit("New stories every day", "Bold", INNER, 90, 76, 40, 1.1), "white")
    draw_lines(draw, M, 1212, fit(f"Follow {config['handle']}", "Regular", INNER, 64, 48, 28, 1.2), "white")
    return image


def render(post, config, folder):
    count = len(post["stories"])
    slides = [cover(post, config, date.fromisoformat(post["date"]))]
    slides += [story_slide(s, n, count) for n, s in enumerate(post["stories"], 1)]
    slides.append(closing(post, config))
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
