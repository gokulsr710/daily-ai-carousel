"""Draw the carousel slides as 1080x1350 JPEGs in one of the TEMPLATES."""
import re
from datetime import date
from pathlib import Path

import font_manrope as sans
import font_source_serif_pro as serif
from PIL import Image, ImageDraw, ImageFont

W, H, M = 1080, 1350, 84
INNER = W - 2 * M
PAPER, INK, ACCENT = "#FFFFFF", "#111111", "#C8102E"  # Newspaper colours
# The serif font file gives these characters too little width, so the next letter would overlap them.
NARROW = "\"%«»¼½¾“”…"


# The same text layout on every computer, and no joined-up symbols in code.
BASIC = ImageFont.Layout.BASIC


def font(weight, size):
    """Serif weights are Regular, Bold and Black; sans weights are SansMedium, SansBold and SansExtraBold.

    Files in the fonts folder go by their own names, such as Poppins-Bold.
    """
    if weight.startswith(("Poppins", "Tinos", "JetBrains")):
        return ImageFont.truetype(Path(__file__).with_name("fonts") / f"{weight}.ttf", size, layout_engine=BASIC)
    if weight.startswith("Sans"):
        return ImageFont.truetype(Path(sans.font_directory, f"Manrope-{weight[4:]}.ttf"), size, layout_engine=BASIC)
    return ImageFont.truetype(Path(serif.font_directory, f"SourceSerifPro-{weight}.ttf"), size, layout_engine=BASIC)


def place(text, face):
    """Split a line into pieces with their x offsets, giving the NARROW characters enough room."""
    if not face.getname()[0].startswith("Source Serif"):
        return [(0, text)], face.getlength(text)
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


def draw_code(image, draw, area, code, colours):
    """Monospaced text on a rounded panel that ends at the bottom of the area. Returns the panel's top."""
    left, top, right, bottom = area
    lines = code.split("\n")
    for size in range(36, 25, -1):
        face, step = font("JetBrainsMono-Regular", size), round(size * 1.38)
        if max(face.getlength(x) for x in lines) <= right - left - 56 and len(lines) * step + 48 <= bottom - top:
            break
    else:
        raise ValueError(f"The code is too long for the slide, please shorten it: {lines[0]}")
    top = bottom - len(lines) * step - 48
    box(image, (left, top, right, bottom), 20, colours[0])
    for n, line in enumerate(lines):
        draw.text((left + 28, top + 22 + n * step), line, font=face, fill=colours[1])
    return top


def draw_lines(draw, x, y, fitted, fill):
    face, lines, step = fitted
    for line in lines:
        for offset, piece in place(line, face)[0]:
            draw.text((x + offset, y), piece, font=face, fill=fill)
        y += step
    return y


def page(colour=PAPER):
    image = Image.new("RGB", (W, H), colour)
    return image, ImageDraw.Draw(image)


def arrow(draw, x, y, half, fill):
    """An arrow centred on x, y."""
    tip = half * 2 // 3
    draw.line((x - half, y, x + half, y), fill=fill, width=7)
    draw.line((x + half - tip, y - tip, x + half + 2, y, x + half - tip, y + tip), fill=fill, width=7, joint="curve")


def box(image, area, radius, fill):
    """A rounded box, drawn large and shrunk so that its corners are smooth."""
    left, top, right, bottom = (round(v) for v in area)
    size = (right - left, bottom - top)
    mask = Image.new("L", (size[0] * 4, size[1] * 4))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0] * 4 - 1, size[1] * 4 - 1), radius * 4, fill=255)
    image.paste(Image.new("RGB", size, fill), (left, top), mask.resize(size, Image.LANCZOS))


def edition_label(post):
    if post.get("edition"):
        return f"{post['edition'].capitalize()} edition"
    return f"{len(post['stories'])} stories"


class Newspaper:
    """White and red, like a front page."""

    def rule(self, draw, y, thickness=2):
        draw.rectangle((M, y, W - M, y + thickness), fill=INK)

    def header(self, draw, left, right):
        draw.text((M, 76), left, font=font("Bold", 36), fill=ACCENT)
        draw.text((W - M, 76), right, font=font("Regular", 36), fill=INK, anchor="ra")
        self.rule(draw, 146, 6)

    def cover(self, post, config, day):
        image, draw = page()
        name = fit(config["series_name"], "Black", INNER, 132, 132, 68, 1.0)  # Always one line
        draw.text((W / 2, 216), name[1][0], font=name[0], fill=INK, anchor="ms")
        self.rule(draw, 256, 6)
        draw.text((M, 280), day, font=font("Regular", 32), fill=INK)
        draw.text((W - M, 280), edition_label(post), font=font("Regular", 32), fill=INK, anchor="ra")
        self.rule(draw, 336)
        teasers = post["stories"][1:3]
        title = fit(post["cover_title"], "Bold", INNER, 455 if teasers else 780, 136, 64, 1.0)
        draw_lines(draw, M, 372, title, INK)
        if teasers:
            self.rule(draw, 884)
            column = (INNER - 60) / 2
            for n, story in enumerate(teasers):
                draw_lines(draw, M + n * (column + 60), 912,
                           fit(story["headline"], "Bold", column, 260, 50, 30, 1.14), INK)
            draw.rectangle((W / 2 - 1, 918, W / 2 + 1, 1170), fill=INK)
        draw.rectangle((0, 1216, W, H), fill=ACCENT)
        draw.text((M, 1283), "Swipe to read", font=font("Bold", 44), fill="white", anchor="lm")
        arrow(draw, W - M - 46, 1284, 43, "white")
        return image

    def story(self, story, number, count, config):
        image, draw = page()
        self.header(draw, story["source"], f"{number} of {count}")
        y = draw_lines(draw, M, 186, fit(story["headline"], "Bold", INNER, 400, 108, 60, 1.04), INK)
        draw_lines(draw, M, y + 40, fit(story["body"], "Regular", INNER, 975 - y - 40, 50, 34, 1.36), INK)
        self.rule(draw, 1010)
        draw.text((M, 1040), "Why it matters", font=font("Bold", 40), fill=ACCENT)
        draw_lines(draw, M, 1102, fit(story["why_it_matters"], "Regular", INNER, 190, 46, 32, 1.28), INK)
        return image

    def closing(self, post, config):
        image, draw = page()
        self.header(draw, config["series_name"], "Sources")
        y, box = 190, min(870 / len(post["stories"]), 270)
        for n, story in enumerate(post["stories"]):
            if n:
                self.rule(draw, y - 12, 1)
            draw.text((M, y), story["source"], font=font("Regular", 30), fill=ACCENT)
            draw_lines(draw, M, y + 42, fit(story["headline"], "Bold", INNER, box - 62, 54, 24, 1.16), INK)
            y += box
        draw.rectangle((0, 1080, W, H), fill=ACCENT)
        draw_lines(draw, M, 1118, fit(config["tagline"], "Bold", INNER, 80, 76, 40, 1.1), "white")
        draw_lines(draw, M, 1206, fit(f"Follow {config['handle']}", "Regular", INNER, 64, 48, 28, 1.2), "white")
        return image


class Modern:
    """Dark slides with sans lettering and one bright accent colour."""

    def __init__(self, back, surface, text, soft, accent, on_accent):
        self.back, self.surface, self.text, self.soft = back, surface, text, soft
        self.accent, self.on_accent = accent, on_accent

    def top(self, draw, left, right, colour=None, y=84):
        colour = colour or self.soft
        draw.text((M, y), left, font=font("SansBold", 32), fill=colour, anchor="lm")
        draw.text((W - M, y), right, font=font("SansMedium", 32), fill=colour, anchor="rm")

    def masthead(self, draw, config, colour):
        draw_lines(draw, M, 56, fit(config["series_name"], "SansExtraBold", INNER, 100, 84, 40, 1.15), colour)

    def foot(self, image, draw, post, day):
        draw.text((M, 1246), f"{edition_label(post)}, {day}", font=font("SansMedium", 32), fill=self.soft, anchor="lm")
        box(image, (W - M - 112, 1190, W - M, 1302), 56, self.accent)
        arrow(draw, W - M - 56, 1246, 24, self.on_accent)

    def closing(self, post, config):
        image, draw = page(self.back)
        self.top(draw, config["series_name"], "Sources")
        y, step = 150, min(880 / len(post["stories"]), 284)
        for story in post["stories"]:
            box(image, (M - 30, y, W - M + 30, y + step - 20), 32, self.surface)
            draw.text((M + 10, y + 26), story["source"], font=font("SansBold", 28), fill=self.accent)
            draw_lines(draw, M + 10, y + 70, fit(story["headline"], "SansBold", INNER - 20, step - 108, 48, 24, 1.2), self.text)
            y += step
        box(image, (M - 30, 1050, W - M + 30, H - 54), 32, self.accent)
        draw_lines(draw, M + 10, 1094, fit(config["tagline"], "SansExtraBold", INNER - 20, 70, 60, 34, 1.1), self.on_accent)
        draw_lines(draw, M + 10, 1186, fit(f"Follow {config['handle']}", "SansBold", INNER - 20, 64, 44, 28, 1.2), self.on_accent)
        return image


class Cards(Modern):
    """Rounded cards with a progress bar."""

    def cover(self, post, config, day):
        image, draw = page(self.back)
        self.masthead(draw, config, self.accent)
        draw_lines(draw, M, 190, fit(post["cover_title"], "SansExtraBold", INNER, 560, 138, 64, 1.1), self.text)
        teasers = post["stories"][1:3]
        for n, story in enumerate(teasers):
            y = 780 + n * 188
            box(image, (M - 30, y, W - M + 30, y + 168), 32, self.surface)
            draw_lines(draw, M + 10, y + 30, fit(story["headline"], "SansBold", INNER - 20, 112, 42, 28, 1.24), self.text)
        self.foot(image, draw, post, day)
        return image

    def story(self, story, number, count, config):
        image, draw = page(self.back)
        width = (INNER - 16 * (count - 1)) / count
        for n in range(count):
            x = M + n * (width + 16)
            box(image, (x, 64, x + width, 76), 6, self.accent if n < number else self.surface)
        self.top(draw, story["source"], f"{number} of {count}", y=124)
        y = draw_lines(draw, M, 180, fit(story["headline"], "SansExtraBold", INNER, 390, 92, 54, 1.12), self.text)
        draw_lines(draw, M, y + 34, fit(story["body"], "SansMedium", INNER, 930 - y - 34, 44, 32, 1.42), self.text)
        box(image, (M - 30, 970, W - M + 30, H - 54), 32, self.accent)
        draw.text((M + 10, 1006), "Why it matters", font=font("SansExtraBold", 34), fill=self.on_accent)
        draw_lines(draw, M + 10, 1064, fit(story["why_it_matters"], "SansBold", INNER - 20, 200, 42, 30, 1.34), self.on_accent)
        return image


class Split(Modern):
    """Headlines on a block of the accent colour, details on the dark half."""

    def cover(self, post, config, day):
        image, draw = page(self.back)
        draw.rectangle((0, 0, W, 850), fill=self.accent)
        self.masthead(draw, config, self.on_accent)
        fitted = fit(post["cover_title"], "SansExtraBold", INNER, 620, 146, 64, 1.08)
        draw_lines(draw, M, 800 - len(fitted[1]) * fitted[2], fitted, self.on_accent)
        for n, story in enumerate(post["stories"][1:3]):
            draw_lines(draw, M, 890 + n * 146, fit(story["headline"], "SansBold", INNER, 112, 42, 28, 1.24), self.text)
        self.foot(image, draw, post, day)
        return image

    def story(self, story, number, count, config):
        image, draw = page(self.back)
        draw.rectangle((0, 0, W, 560), fill=self.accent)
        self.top(draw, story["source"], f"{number} of {count}", self.on_accent)
        fitted = fit(story["headline"], "SansExtraBold", INNER, 370, 96, 54, 1.1)
        draw_lines(draw, M, 520 - len(fitted[1]) * fitted[2], fitted, self.on_accent)
        draw_lines(draw, M, 604, fit(story["body"], "SansMedium", INNER, 400, 46, 32, 1.42), self.text)
        draw.text((M, 1040), "Why it matters", font=font("SansExtraBold", 34), fill=self.accent)
        draw_lines(draw, M, 1096, fit(story["why_it_matters"], "SansMedium", INNER, 200, 42, 30, 1.38), self.text)
        return image


class Numbers(Modern):
    """A giant number behind each story."""

    def giant(self, draw, text):
        draw.text((W + 30, -70), text, font=font("SansExtraBold", 760), fill=self.surface, anchor="ra")

    def cover(self, post, config, day):
        image, draw = page(self.back)
        self.giant(draw, str(len(post["stories"])))
        self.masthead(draw, config, self.accent)
        fitted = fit(post["cover_title"], "SansExtraBold", INNER, 760, 160, 64, 1.08)
        draw_lines(draw, M, 1120 - len(fitted[1]) * fitted[2], fitted, self.text)
        self.foot(image, draw, post, day)
        return image

    def story(self, story, number, count, config):
        image, draw = page(self.back)
        self.giant(draw, str(number))
        self.top(draw, story["source"], f"{number} of {count}", self.accent)
        body = fit(story["body"], "SansMedium", INNER, 340, 44, 32, 1.42)
        y = 970 - len(body[1]) * body[2]
        draw_lines(draw, M, y, body, self.text)
        fitted = fit(story["headline"], "SansExtraBold", INNER, y - 190, 92, 54, 1.1)
        draw_lines(draw, M, y - 34 - len(fitted[1]) * fitted[2], fitted, self.text)
        draw.text((M, 1040), "Why it matters", font=font("SansExtraBold", 34), fill=self.accent)
        draw_lines(draw, M, 1096, fit(story["why_it_matters"], "SansMedium", INNER, 200, 42, 30, 1.38), self.accent)
        return image


class Canva(Modern):
    """Rebuilt from the carousel templates in the owner's Canva account."""

    source_rule = False
    radius = 40

    def __init__(self, *colours, label, panel, on_panel, panel_title):
        super().__init__(*colours)
        self.label, self.panel, self.on_panel, self.panel_title = label, panel, on_panel, panel_title

    def canvas(self, bright=False):
        image, draw = page(self.back)
        self.texture(image, draw, bright)
        return image, draw

    def cover(self, post, config, day):
        image, draw = self.canvas(bright=True)
        draw_lines(draw, M, 108, fit(config["series_name"], "SansExtraBold", INNER, 100, 80, 40, 1.15), self.text)
        title = fit(post["cover_title"], "SansExtraBold", INNER - 30, 690, 148, 64, 1.1)
        y = draw_lines(draw, M, 290, title, self.text)
        draw.text((M, y + 40), edition_label(post), font=font("SansExtraBold", 42), fill=self.label)
        draw.text((M, y + 100), day, font=font("SansMedium", 34), fill=self.soft)
        box(image, (W - M - 112, 1146, W - M, 1258), 56, self.accent)
        arrow(draw, W - M - 56, 1202, 24, self.on_accent)
        draw.text((W - M - 140, 1202), "Swipe", font=font("SansBold", 34), fill=self.soft, anchor="rm")
        return image

    def story(self, story, number, count, config):
        image, draw = self.canvas()
        draw.text((M, 124), story["source"], font=font("SansExtraBold", 36), fill=self.label, anchor="lm")
        draw.text((W - M, 124), f"{number} of {count}", font=font("SansMedium", 34), fill=self.soft, anchor="rm")
        if self.source_rule:
            draw.rectangle((M, 164, W - M, 166), fill=self.soft)
        headline = fit(story["headline"], "SansExtraBold", INNER, 340, 88, 54, 1.12)
        y = draw_lines(draw, M, 200, headline, self.text) + 32
        draw_lines(draw, M, y, fit(story["body"], "SansMedium", INNER, 886 - y, 44, 32, 1.4), self.text)
        box(image, (M - 24, 910, W - M + 24, 1214), self.radius, self.panel)
        draw.text((M + 16, 942), "Why it matters", font=font("SansExtraBold", 38), fill=self.panel_title)
        draw_lines(draw, M + 16, 1004,
                   fit(story["why_it_matters"], "SansMedium", INNER - 32, 190, 42, 30, 1.34), self.on_panel)
        return image

    def closing(self, post, config):
        image, draw = self.canvas(bright=True)
        y = draw_lines(draw, M, 100, fit(config["tagline"], "SansExtraBold", INNER, 190, 84, 50, 1.12), self.text) + 50
        draw.text((M, y), "Sources", font=font("SansExtraBold", 38), fill=self.soft)
        y += 74
        step = min((1060 - y) / len(post["stories"]), 220)
        for story in post["stories"]:
            draw.text((M, y), story["source"], font=font("SansExtraBold", 28), fill=self.label)
            draw_lines(draw, M, y + 40, fit(story["headline"], "SansBold", INNER, step - 56, 40, 22, 1.2), self.text)
            y += step
        follow = fit(f"Follow {config['handle']}", "SansExtraBold", INNER - 120, 60, 42, 28, 1.2)
        box(image, (M, 1092, M + length(follow[1][0], follow[0]) + 120, 1202), 55, self.accent)
        draw.text((M + 60, 1147), follow[1][0], font=follow[0], fill=self.on_accent, anchor="lm")
        return image


class Halftone(Canva):
    """Black with a grid of faint dots."""

    source_rule = True
    radius = 4

    def texture(self, image, draw, bright):
        for row, y in enumerate(range(16, H, 26)):
            for x in range(16 + row % 2 * 14, W, 28):
                draw.ellipse((x - 1, y - 1, x + 1, y + 1), fill=self.surface)


class Circuit(Canva):
    """Navy with circuit lines along the edges."""

    def texture(self, image, draw, bright):
        def trace(points, colour):
            draw.line(points, fill=colour, width=3, joint="curve")
            for x, y in (points[0], points[-1]):
                if x < W:
                    draw.ellipse((x - 6, y - 6, x + 6, y + 6), fill=colour)

        trace([(640, 47), (700, 47), (730, 78), (W, 78)], self.surface)
        trace([(1030, 146), (1030, 402), (1058, 430), (1058, 640)], self.surface)
        trace([(1030, 700), (1050, 722), (1050, 1040)], self.surface)
        trace([(M, 1290), (300, 1290), (340, 1250), (620, 1250)], self.accent if bright else self.surface)


class White:
    """Off-white with large serif headlines, rebuilt from the owner's "White Simple Carousel" in Canva."""

    paper, ink, accent = "#F9F9F9", "#000000", "#8C52FF"
    margin = 108
    inner = W - 2 * margin

    def frame(self, config, left, right, corner="SWIPE"):
        image, draw = page(self.paper)
        end = W - self.margin
        draw.text((self.margin, 125), left, font=font("Poppins-Regular", 34), fill=self.ink, anchor="lm")
        draw.text((end, 125), right, font=font("Poppins-Bold", 34), fill=self.accent, anchor="rm")
        draw.text((self.margin, 1236), config["handle"], font=font("Poppins-MediumItalic", 32), fill=self.ink, anchor="ls")
        if corner:
            draw.text((end, 1236), corner, font=font("Poppins-BoldItalic", 32), fill=self.ink, anchor="rs")
        else:  # A bookmark
            draw.polygon([(end - 40, 1180), (end, 1180), (end, 1240), (end - 20, 1222), (end - 40, 1240)],
                         fill=self.accent)
        return image, draw

    def cover(self, post, config, day):
        label = "#" + (post.get("tag") or post.get("edition") or day.split()[-1]).capitalize()
        image, draw = self.frame(config, "", label)
        draw.text((self.margin, 125), config["series_name"], font=font("Poppins-Bold", 48), fill=self.ink, anchor="lm")
        title = fit(post["cover_title"], "Tinos-Regular", self.inner, 790, 214, 90, 0.95)
        y = draw_lines(draw, self.margin, 250, title, self.ink)
        draw.text((self.margin, y + 46), day, font=font("Poppins-LightItalic", 38), fill=self.ink)
        return image

    def story(self, story, number, count, config):
        image, draw = self.frame(config, story["source"], f"{number}/{count}")
        code = story.get("code")
        headline = fit(story["headline"], "Tinos-Regular", self.inner, 220 if code else 350, 150, 66, 0.96)
        y = draw_lines(draw, self.margin, 200, headline, self.ink) + 34
        end = 916
        if code:
            end = draw_code(image, draw, (self.margin, y + 90, W - self.margin, 906), code, ("#ECE6FA", "#1E1433")) - 20
        draw_lines(draw, self.margin, y,
                   fit(story["body"], "Poppins-LightItalic", self.inner, end - y, 44, 30, 1.32), self.ink)
        draw.text((self.margin, 940), story.get("note_title", "Why it matters"), font=font("Poppins-Bold", 38), fill=self.accent)
        draw_lines(draw, self.margin, 998,
                   fit(story["why_it_matters"], "Poppins-MediumItalic", self.inner, 166, 40, 28, 1.32), self.ink)
        return image

    def closing(self, post, config):
        image, draw = self.frame(config, config["series_name"], "Sources", corner=None)
        title = fit("Don\u2019t forget to save this post", "Tinos-Regular", self.inner, 300, 150, 90, 0.96)
        y = draw_lines(draw, self.margin, 200, title, self.ink) + 60
        step = min((1090 - y) / len(post["stories"]), 200)
        for story in post["stories"]:
            draw.text((self.margin, y), story["source"], font=font("Poppins-Bold", 28), fill=self.accent)
            draw_lines(draw, self.margin, y + 38,
                       fit(story["headline"], "Poppins-Regular", self.inner, step - 50, 36, 20, 1.28), self.ink)
            y += step
        draw.text((self.margin, 1190), config["tagline"],
                  font=font("Poppins-LightItalic", 28), fill=self.ink, anchor="ls")
        return image


TEMPLATES = {
    "white": White(),
    "canva-red": Halftone("#000000", "#3A3733", "#E9E1D7", "#B5ADA3", "#C92222", "#FFFFFF",
                          label="#F0483E", panel="#E3DACF", on_panel="#14110F", panel_title="#14110F"),
    "canva-navy": Circuit("#0A1424", "#1E3560", "#FFFFFF", "#B4C1D8", "#00E5FF", "#04202A",
                          label="#00E5FF", panel="#172747", on_panel="#FFFFFF", panel_title="#00E5FF"),
    "front-page": Newspaper(),
    "cards": Cards("#0B1424", "#1A2740", "#F3F6FC", "#A9B7D0", "#4FE3C1", "#06261F"),
    "split": Split("#121316", "#23252B", "#F6F4F1", "#B4B1AC", "#FF7A45", "#1D0D05"),
    "numbers": Numbers("#170F2E", "#2A1E4D", "#F6F3FF", "#B9AEDB", "#D4FF4A", "#1B2400"),
}


def render(post, config, folder):
    look = TEMPLATES[post.get("template", "front-page")]
    if not isinstance(look, White) and any(s.get("code") for s in post["stories"]):
        raise ValueError("Only the white template can show code.")
    day = date.fromisoformat(post["date"])
    count = len(post["stories"])
    slides = [look.cover(post, config, f"{day:%A}, {day.day} {day:%B} {day.year}")]
    slides += [look.story(s, n, count, config) for n, s in enumerate(post["stories"], 1)]
    slides.append(look.closing(post, config))
    paths = []
    for n, slide in enumerate(slides, 1):
        path = Path(folder) / f"{n}.jpg"
        slide.save(path, "JPEG", quality=92, subsampling=0)
        paths.append(path)
    return paths


def alt_texts(post):
    stories = [f"{s['headline']} {s['body']} {s.get('code', '')} "
               f"{s.get('note_title', 'Why it matters')}: {s['why_it_matters']}" for s in post["stories"]]
    return [f"Cover: {post['cover_title']}", *stories,
            "Sources: " + "; ".join(f"{s['source']}, {s['headline']}" for s in post["stories"])]
