import json

import anthropic
import httpx2
import pytest

import bot
from instagram import Instagram, InstagramError
from news import parse_feed, recent_headlines
from render import NARROW, TEMPLATES, font, place, render
from writer import Draft, Lesson, build_lesson, build_post, instructions, lesson_instructions, write

CONFIG = {**bot.CONFIG, "stories_per_post": 5}
ITEMS = [{"source": "S", "title": f"t{n}", "summary": "x", "link": f"https://e.com/{n}", "age_hours": 1}
         for n in range(6)]


def draft(picks=range(5), **over):
    story = {"headline": "H" * 8, "body": "Body text.", "why_it_matters": "Reason.", **over}
    return {"cover_title": "Cover", "caption": "Hello.", "stories": [{"item": n, **story} for n in picks]}


def test_feed_keeps_only_recent_items_and_strips_html():
    raw = b"""<rss version="2.0"><channel>
      <item><title>New &amp;amp; good</title><link>https://e.com/a</link>
        <description>&lt;p&gt;Hi&lt;/p&gt;</description><pubDate>Sun, 13 Dec 2026 00:00:00 GMT</pubDate></item>
      <item><title>Old</title><link>https://e.com/b</link><pubDate>Tue, 01 Dec 2026 00:00:00 GMT</pubDate></item>
    </channel></rss>"""
    items = parse_feed(raw, "S", 1797120000 + 3600, 48)
    assert [(i["title"], i["summary"]) for i in items] == [("New & good", "Hi")]


def fake_claude(result, stop="end_turn"):
    sent = []

    def handler(request):
        sent.append(json.loads(request.content))
        events = [
            {"type": "message_start", "message": {"id": "m", "type": "message", "role": "assistant",
             "model": "claude-opus-5-5", "content": [], "stop_reason": None, "stop_sequence": None,
             "usage": {"input_tokens": 1, "output_tokens": 1}}},
            {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
            {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": json.dumps(result)}},
            {"type": "content_block_stop", "index": 0},
            {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None},
             "usage": {"output_tokens": 5}},
            {"type": "message_stop"}]
        body = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)
        return httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=body)

    http = httpx2.Client(transport=httpx2.MockTransport(handler))
    return anthropic.Anthropic(api_key="test", http_client=http), sent


def test_writer_request_and_post():
    client, sent = fake_claude(draft())
    post = write(ITEMS, CONFIG, ["Old news"], client)
    assert post["stories"][2]["link"] == "https://e.com/2"
    assert "#AI" in post["caption"] and "Sources: S" in post["caption"]
    assert sent[0]["output_config"]["format"]["type"] == "json_schema"
    assert sent[0]["output_config"]["effort"] == "medium"
    assert sent[0]["fallbacks"] == "default"
    assert json.loads(sent[0]["messages"][0]["content"])["already_covered"] == ["Old news"]


def test_recent_headlines_cover_one_week(tmp_path):
    for day in ("2026-12-06", "2026-12-07", "2026-12-14-morning"):
        (tmp_path / day).mkdir()
        (tmp_path / day / "post.json").write_text(json.dumps({"stories": [{"headline": day}]}), "utf-8")
    assert recent_headlines("2026-12-14", tmp_path) == ["2026-12-07", "2026-12-14-morning"]


@pytest.mark.parametrize("picks", [[0, 0, 1, 2, 3], [0, 1, 2, 3, 99], [0, 1]])
def test_bad_story_picks_are_refused(picks):
    with pytest.raises(SystemExit):
        build_post(Draft(**draft(picks)), ITEMS, CONFIG)


class FakeInstagram:
    """Stands in for requests.Session."""

    def __init__(self, captions=(), status="FINISHED", faults=()):
        self.captions, self.status, self.calls = captions, status, []
        self.faults = list(faults)  # (end of path, error code) pairs, each returned once

    def request(self, method, url, headers, timeout, params=None, data=None):
        path = url.split("/v27.0/")[1]
        self.calls.append((method, path, params or data))
        if path == "77/media" and method == "GET":
            result = {"data": [{"id": "old", "caption": c, "permalink": "p"} for c in self.captions]}
        elif path == "me/assigned_instagram_accounts":
            result = {"data": [{"id": "66", "username": "other"}, {"id": "77", "username": "mine"}]}
        elif method == "POST":
            result = {"id": f"c{len(self.calls)}"}
        else:
            result = {"status_code": self.status, "permalink": "https://instagram.com/p/x", "id": path}

        if method == "POST" and self.faults and path.endswith(self.faults[0][0]):
            result = {"error": {"message": "Fault.", "code": self.faults.pop(0)[1]}}

        class Response:
            status_code = 200

            @staticmethod
            def json():
                return result
        return Response

    def published(self):
        return [c for c in self.calls if c[1].endswith("media_publish")]


def client(session, handle="@mine"):
    return Instagram("token", "v27.0", handle, session, sleep=lambda _: None)


def test_publish_order():
    session = FakeInstagram()
    client(session).publish(["u1", "u2"], ["a1", "a2"], "cap", True)
    posts = [c for c in session.calls if c[0] == "POST"]
    assert [p[2].get("image_url") for p in posts] == ["u1", "u2", None, None]
    assert posts[2][2]["media_type"] == "CAROUSEL" and posts[2][2]["children"].count(",") == 1
    assert [p[1] for p in session.published()] == ["77/media_publish"]


def test_temporary_faults_are_retried():
    session = FakeInstagram(faults=[("77/media", 1), ("77/media", 2)])
    client(session).publish(["u1"], ["a1"], "cap", True)
    assert len(session.published()) == 1


@pytest.mark.parametrize("fault", [("77/media", 190), ("media_publish", 1)])
def test_permanent_faults_and_publishing_are_not_retried(fault):
    session = FakeInstagram(faults=[fault])
    with pytest.raises(InstagramError, match="Fault"):
        client(session).publish(["u1"], ["a1"], "cap", True)
    assert len([c for c in session.calls if c[0] == "POST" and c[1].endswith(fault[0])]) == 1


def test_never_posts_to_a_different_account():
    session = FakeInstagram()
    with pytest.raises(InstagramError, match="does not cover @missing"):
        client(session, "@missing").publish(["u"], ["a"], "cap", True)
    assert all(c[0] == "GET" for c in session.calls)


def test_check_only_reads():
    session = FakeInstagram()
    client(session).check()
    assert len(session.calls) == 3 and all(c[0] == "GET" for c in session.calls)


def test_never_posts_twice():
    session = FakeInstagram(captions=["cap\n\n#AI"])
    assert client(session).publish(["u"], ["a"], "cap #AI", True)["id"] == "old"
    assert not session.published()


def test_rejected_media_is_not_published():
    session = FakeInstagram(status="ERROR")
    with pytest.raises(InstagramError):
        client(session).publish(["u"], ["a"], "cap", True)
    assert not session.published()


@pytest.mark.parametrize("count", [3, 5])
@pytest.mark.parametrize("template", TEMPLATES)
def test_longest_allowed_text_fits_and_overlong_is_refused(tmp_path, template, count):
    config = {**CONFIG, "stories_per_post": count}
    words = "considerable performance improvements "
    post = build_post(Draft(**draft(range(count), headline=(words * 9)[:70], body=(words * 9)[:230],
                                    why_it_matters=(words * 9)[:130])), ITEMS, config)
    post |= {"date": "2026-12-13", "cover_title": (words * 9)[:60],
             "edition": "evening", "template": template}
    assert len(render(post, config, tmp_path)) == count + 2
    post["stories"][0]["body"] = words * 40
    with pytest.raises(ValueError):
        render(post, CONFIG, tmp_path)


@pytest.mark.parametrize("weight", ["Regular", "Bold", "SansMedium", "SansBold", "SansExtraBold",
                                    "Tinos-Regular", "Poppins-LightItalic", "Poppins-MediumItalic"])
def test_no_character_overlaps_the_next(weight):
    face = font(weight, 46)
    for char in NARROW + "abf0$€£’&":
        (_, first), *rest = place(char + "s", face)[0]
        if rest:
            assert face.getbbox(first)[2] <= rest[0][0]
        else:
            assert face.getbbox(char)[2] - face.getlength(char) < 5  # Normal overhang only.


def test_git_retries_then_gives_up(monkeypatch):
    calls = []

    def fail(command, check):
        calls.append(command)
        raise bot.subprocess.CalledProcessError(1, command)

    monkeypatch.setattr(bot.subprocess, "run", fail)
    monkeypatch.setattr(bot.time, "sleep", lambda _: None)
    with pytest.raises(bot.subprocess.CalledProcessError):
        bot.git("push", tries=3)
    assert len(calls) == 3


@pytest.mark.parametrize("hour, expected", [(0, "morning"), (14, "morning"), (15, "evening"), (23, "evening")])
def test_edition_follows_the_clock(monkeypatch, hour, expected):
    class Clock(bot.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 17, hour, 30, tzinfo=tz)

    monkeypatch.setattr(bot, "datetime", Clock)
    assert bot.edition() == expected


def test_evening_avoids_the_waiting_morning_draft(monkeypatch, tmp_path):
    def run(*args):
        bot.subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@e.com", *args], check=True)

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(bot, "today", lambda: "2026-12-17")
    monkeypatch.setattr(bot, "edition", lambda: "evening")
    monkeypatch.setattr(bot, "collect", lambda config, skip, belongs: skip)
    run("init", "--quiet", "--bare", "remote.git")
    run("init", "--quiet", "-b", "main")
    run("remote", "add", "origin", "remote.git")
    run("commit", "--quiet", "--allow-empty", "-m", "start")
    for name in ("2026-12-16-evening", "2026-12-17-morning", "2026-12-17-circuits", "2026-12-17-evening"):
        run("switch", "--quiet", "-c", f"draft/{name}-101500", "main")
        bot.save(bot.Path("posts", name, "post.json"), {"stories": [{"headline": f"{name} é", "link": name}]})
        run("add", "posts")
        run("commit", "--quiet", "-m", name)
        run("push", "--quiet", "origin", "HEAD")
    run("switch", "--quiet", "main")
    assert bot.gather() == ("2026-12-17-evening", {"2026-12-17-morning"}, ["2026-12-17-morning é"])
    bot.save(bot.Path("published", "2026-12-17-evening.json"), {})
    with pytest.raises(SystemExit, match="already posted"):
        bot.gather()


@pytest.mark.parametrize("name", ["../secrets", "2026-12-17-../x", "2026-13-40-morning"])
def test_unexpected_post_names_are_refused(name):
    with pytest.raises(ValueError):
        bot.load(name)


def test_collaborators_go_on_the_carousel_only():
    session = FakeInstagram()
    client(session).publish(["u1"], ["a1"], "cap", True, ["@one", "two.x"])
    slide, carousel = [c[2] for c in session.calls if c[0] == "POST" and c[1] == "77/media"]
    assert "collaborators" not in slide and json.loads(carousel["collaborators"]) == ["one", "two.x"]


@pytest.mark.parametrize("names", [["a", "b", "c", "d"], ["not a name"], [""]])
def test_bad_collaborators_stop_before_anything_is_sent(names):
    session = FakeInstagram()
    with pytest.raises(InstagramError, match="collaborators"):
        client(session).publish(["u1"], ["a1"], "cap", True, names)
    assert not session.calls


CIRCUITS = bot.settings("circuits")


def lesson(count=4, **over):
    step = {"headline": "Blink without delay", "body": "Use a timer.", "code": "", "remember": "It wraps.",
            "source_name": "Wikipedia", "source_url": "https://en.wikipedia.org/wiki/CMOS", **over}
    return Lesson(cover_title="Cover", caption="Hello.", steps=[step] * count)


def test_circuits_page_has_its_own_account_and_shares_the_rest():
    assert CIRCUITS["handle"] == "@_gr_tech_circuits" and bot.CONFIG["handle"] == "@gr.techupdates"
    assert CIRCUITS["api_version"] == bot.CONFIG["api_version"]
    assert bot.page_of("2026-12-28-circuits") == "circuits"
    assert bot.page_of("2026-12-28-morning") is None and bot.page_of("2026-12-16") is None


def test_news_and_lessons_alternate_and_every_topic_comes_up():
    days = [f"2027-01-{n:02}" for n in range(1, 31)]
    topics = [bot.lesson_topic(d, "circuits") for d in days]
    assert all(bool(a) != bool(b) for a, b in zip(topics, topics[1:]))
    assert set(filter(None, topics)) == set(CIRCUITS["lesson_topics"])
    assert not any(bot.lesson_topic(d, None) for d in days)


def test_instructions_are_complete():
    for text in (instructions(bot.CONFIG), instructions(CIRCUITS), lesson_instructions(CIRCUITS, "PCB design tips")):
        assert "{" not in text and "  " not in text.replace("\n  ", "\n")


@pytest.mark.parametrize("bad", [{"count": 3}, {"source_url": "https://example.com/x"},
                                 {"source_url": "http://en.wikipedia.org/wiki/CMOS"},
                                 {"code": "x" * 39}, {"code": "x\n" * 7}, {"code": "\tx"}])
def test_bad_lessons_are_refused(bad):
    with pytest.raises(SystemExit):
        build_lesson(lesson(**bad), CIRCUITS)


def test_longest_lesson_with_code_fits(tmp_path):
    words = "considerable performance improvements "
    content = build_lesson(lesson(headline=(words * 9)[:40], body=(words * 9)[:120], remember=(words * 9)[:130],
                                  code="\n".join(["x" * 38] * 6)), CIRCUITS)
    post = {"date": "2026-12-29", "edition": "circuits", "tag": "learn", "template": "white", **content}
    assert len(render(post, CIRCUITS, tmp_path)) == 6
    with pytest.raises(ValueError, match="white template"):
        render({**post, "template": "cards"}, CIRCUITS, tmp_path)


def test_posts_go_to_their_own_account(monkeypatch, tmp_path):
    used = []

    class Fake:
        def __init__(self, token, version, handle):
            used.append((token, handle))

        def publish(self, *args):
            return {"id": "1"}

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("INSTAGRAM_TOKEN", "main")
    monkeypatch.setenv("INSTAGRAM_TOKEN_CIRCUITS", "own")
    monkeypatch.setattr(bot, "Instagram", Fake)
    for name in ("2026-12-28-circuits", "2026-12-28-evening"):
        # A handle edited into the draft must not redirect the post.
        bot.save(bot.Path("posts", name, "post.json"),
                 {"cover_title": "c", "caption": "c", "stories": [], "handle": "@someone.else"})
        bot.publish(name, "https://e.com")
    monkeypatch.setenv("INSTAGRAM_TOKEN_CIRCUITS", "")  # What GitHub passes for a missing secret
    bot.instagram("circuits")
    assert used == [("own", "@_gr_tech_circuits"), ("main", "@gr.techupdates"), ("main", "@_gr_tech_circuits")]


def test_reading_stays_on_the_reference_sites(monkeypatch):
    class Redirect:
        is_redirect, headers = True, {"location": "https://evil.example/x"}

    asked = []
    monkeypatch.setattr(bot.requests, "get", lambda address, **_: asked.append(address) or Redirect)
    for address in ("https://evil.example/", "http://en.wikipedia.org/", "https://en.wikipedia.org@evil.example/"):
        with pytest.raises(SystemExit):
            bot.read(address)
    assert not asked
    with pytest.raises(SystemExit):
        bot.read("https://en.wikipedia.org/wiki/CMOS")
    assert asked == ["https://en.wikipedia.org/wiki/CMOS"]


def test_only_one_run_uses_git_at_a_time(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(bot.time, "sleep", lambda _: None)
    with bot.alone():
        with pytest.raises(SystemExit, match="Another draft"):
            with bot.alone():
                pass
    with bot.alone():
        pass
