"use strict";
// Phone page for approving drafts. It talks straight to GitHub with the owner's own access key.
const REPO = "gokulsr710/daily-ai-carousel";
const KEY = "carousel-github-key";
const CAPTION_LIMIT = 2200;
const $ = (selector, root = document) => root.querySelector(selector);
const wait = (seconds) => new Promise((done) => setTimeout(done, seconds * 1000));
let memoryKey = "";  // Used when the browser blocks storage.

function key(value) {
  try {
    if (value === "") localStorage.removeItem(KEY);
    else if (value) localStorage.setItem(KEY, value);
    else return localStorage.getItem(KEY) || memoryKey;
  } catch { /* Keep it in memory only. */ }
  if (value !== undefined) memoryKey = value;
  return memoryKey;
}

async function github(path, method = "GET", body) {
  let response;
  try {
    response = await fetch(`https://api.github.com/repos/${REPO}${path}`, {
      method, cache: "no-store", body: body && JSON.stringify(body),
      headers: { Authorization: `Bearer ${key()}`, Accept: "application/vnd.github+json" },
    });
  } catch {
    throw Object.assign(new Error("Could not reach GitHub. Check your connection and try again."), { code: 0 });
  }
  const data = await response.json().catch(() => ({}));
  if (response.ok) return data;
  const reasons = {
    401: "GitHub did not accept the access key. It may have expired.",
    403: "The access key lacks a permission this needs, or GitHub is limiting requests.",
  };
  throw Object.assign(new Error(reasons[response.status] || `GitHub: ${data.message || response.status}`),
    { code: response.status });
}

const decode = (text) => new TextDecoder().decode(Uint8Array.from(atob(text.replace(/\s/g, "")), (c) => c.charCodeAt(0)));
const encode = (text) => btoa(Array.from(new TextEncoder().encode(text), (b) => String.fromCharCode(b)).join(""));

function parseCollaborators(text) {
  const names = [...new Set(text.split(/[\s,]+/).map((n) => n.replace(/^@/, "").toLowerCase()).filter(Boolean))];
  const bad = names.find((n) => !/^[a-z0-9._]{1,30}$/.test(n));
  if (bad) throw new Error(`"${bad}" is not an Instagram username.`);
  if (names.length > 3) throw new Error("Instagram allows at most 3 collaborators.");
  return names;
}

function say(element, text, isError = false) {
  element.textContent = text;
  element.classList.toggle("error", isError);
  element.hidden = !text;
}

function ask(text, yes) {
  const dialog = $("#confirm");
  $("p", dialog).textContent = text;
  $("button.primary", dialog).textContent = yes;
  dialog.returnValue = "no";
  dialog.showModal();
  return new Promise((done) => dialog.addEventListener("close", () => done(dialog.returnValue === "yes"), { once: true }));
}

const NAMES = { morning: "Morning tech news", evening: "Evening tech news", circuits: "Circuits" };

function describe(name) {
  const [, day, edition] = name.match(/^(\d{4}-\d{2}-\d{2})-?([a-z]*)$/);
  const date = new Date(`${day}T12:00:00`).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
  return { date, title: NAMES[edition] || edition || "Post" };
}

// Says how many posts still need a decision.
function headline() {
  const left = document.querySelectorAll("#posts article:not(.done)").length;
  const dim = document.createElement("span");
  dim.textContent = left ? ` ${left === 1 ? "post" : "posts"}` : " waiting";
  $("#headline").replaceChildren(String(left), dim);
}

async function showPost(pull) {
  const name = pull.head.ref.match(/^draft\/(\d{4}-\d{2}-\d{2}(?:-[a-z]+)?)-/)[1];
  const path = `/contents/posts/${name}/post.json`;
  let head = pull.head.sha;
  const file = await github(`${path}?ref=${head}`);
  let blob = file.sha;
  const post = JSON.parse(decode(file.content));

  const card = $("#post").content.firstElementChild.cloneNode(true);
  const caption = $(".caption", card), people = $(".collaborators", card), status = $(".status", card);
  const buttons = card.querySelectorAll("button");
  const { date, title } = describe(name);
  $("h2", card).textContent = title;
  const account = /^@[A-Za-z0-9._]{1,30}$/.test(post.handle || "") ? post.handle : "Instagram";
  $(".account", card).textContent = account;
  $(".date", card).textContent = date;
  const slides = $(".slides", card), dots = $(".dots", card);
  for (let n = 1; n <= post.stories.length + 2; n++) {
    const image = new Image();
    image.loading = n > 2 ? "lazy" : "eager";
    image.alt = n === 1 ? `Cover: ${post.cover_title}` : post.stories[n - 2]?.headline || "Sources";
    image.src = `https://raw.githubusercontent.com/${REPO}/${head}/posts/${name}/${n}.jpg`;
    slides.append(image);
    dots.append(document.createElement("i"));
  }
  const mark = () => {
    const step = slides.children[1].offsetLeft - slides.children[0].offsetLeft;
    const now = step ? Math.round(slides.scrollLeft / step) : 0;
    [...dots.children].forEach((dot, n) => { dot.className = n === now ? "on" : n < now ? "past" : ""; });
  };
  slides.addEventListener("scroll", mark, { passive: true });
  dots.firstElementChild.className = "on";
  for (const story of post.stories) {
    const link = document.createElement("a"), item = document.createElement("li");
    if (/^https?:\/\//.test(story.link)) link.href = story.link;
    Object.assign(link, { target: "_blank", rel: "noopener noreferrer", textContent: `${story.source}: ${story.headline}` });
    item.append(link);
    $("ul", card).append(item);
  }
  caption.value = post.caption;
  people.value = (post.collaborators || []).join(", ");
  const typedPeople = () => people.value.toLowerCase().split(/[\s,@]+/).filter(Boolean).join();
  const edited = () => caption.value.trim() !== post.caption.trim() || typedPeople() !== (post.collaborators || []).join();
  function refresh() {
    const length = [...caption.value].length, tags = (caption.value.match(/#[\p{L}\p{N}_]+/gu) || []).length;
    $(".count", card).textContent = `${tags || "No"} ${tags === 1 ? "hashtag" : "hashtags"}, ${length} of ${CAPTION_LIMIT}`;
    $(".count", card).classList.toggle("error", !tags || length > CAPTION_LIMIT);
    $(".save", card).hidden = !edited();
  }
  caption.addEventListener("input", refresh);
  people.addEventListener("input", refresh);
  refresh();

  // Writes the caption and collaborators to the draft, if they changed.
  async function save() {
    const text = caption.value.trim(), collaborators = parseCollaborators(people.value);
    if (!text) throw new Error("The caption is empty.");
    if ([...text].length > CAPTION_LIMIT) throw new Error(`The caption is over ${CAPTION_LIMIT} characters.`);
    if (text === post.caption.trim() && collaborators.join() === (post.collaborators || []).join()) return false;
    const changed = { ...post, caption: text, collaborators };
    const result = await github(path, "PUT", {
      message: `Edit caption for ${name}`, branch: pull.head.ref, sha: blob,
      content: encode(`${JSON.stringify(changed, null, 2)}\n`),
    });
    blob = result.content.sha;
    head = result.commit.sha;
    Object.assign(post, changed);
    return true;
  }

  // GitHub needs a moment to notice a new commit, during which it refuses to merge.
  async function merge() {
    for (let left = 6; ; left--) {
      try {
        return await github(`/pulls/${pull.number}/merge`, "PUT", { sha: head });
      } catch (error) {
        if (![405, 409].includes(error.code) || !left) throw error;
        await wait(3);
      }
    }
  }

  async function watch() {
    for (let tries = 0; tries < 60; tries++) {
      await wait(10);
      try {
        const record = JSON.parse(decode((await github(`/contents/published/${name}.json`)).content));
        say(status, "Posted to Instagram. ");
        effects.burst(innerWidth / 2, innerHeight * .6, 70);
        if (/^https:\/\/www\.instagram\.com\//.test(record.permalink || "")) {
          const link = document.createElement("a");
          Object.assign(link, { href: record.permalink, textContent: "Open the post", target: "_blank", rel: "noopener noreferrer" });
          status.append(link);
        }
        return;
      } catch (error) {
        if (![0, 404].includes(error.code)) throw error;  // 404 means not posted yet.
      }
    }
    say(status, "Approved, but not on Instagram after 10 minutes. Check the Actions tab on GitHub.", true);
  }

  async function run(task) {
    const fields = [...buttons, caption, people];
    fields.forEach((f) => { f.disabled = true; });
    let finished = false;
    try {
      finished = await task();
    } catch (error) {
      say(status, error.message, true);
    }
    if (finished) {
      $(".actions", card).hidden = true;
      card.classList.add("done");
      headline();
    } else fields.forEach((f) => { f.disabled = false; });
    return finished;
  }

  $(".save", card).addEventListener("click", () => run(async () => {
    say(status, "Saving…");
    say(status, await save() ? "Changes saved." : "Nothing to save.");
    refresh();
  }));

  $(".approve", card).addEventListener("click", async () => {
    const approved = await run(async () => {
      const collaborators = parseCollaborators(people.value);
      const invited = collaborators.length ? `\n\nCollaborators: ${collaborators.map((n) => `@${n}`).join(", ")}` : "";
      if (!await ask(`Post this publicly on ${account} now?${invited}`, "Post now")) return false;
      say(status, "Approving…");
      await save();
      await merge();
      say(status, "Approved. Posting to Instagram, which usually takes a few minutes. You can close this page.");
      return true;
    });
    if (approved) watch().catch((error) => say(status, `Approved. ${error.message}`, true));
  });

  $(".skip", card).addEventListener("click", () => run(async () => {
    if (!await ask("Skip this post? It will not go on Instagram.", "Skip post")) return false;
    await github(`/pulls/${pull.number}`, "PATCH", { state: "closed" });
    say(status, "Skipped. Nothing was posted.");
    return true;
  }));
  return card;
}

// With nothing to approve, shows the newest published post as if it were in the feed.
let swiping = 0;
async function showLast() {
  const feed = $(".feed"), reel = $(".reel", feed);
  effects.float(feed);
  if (reel.children.length) return;
  // The bot records each post in a commit, newest first.
  const records = await github("/commits?path=published&per_page=10");
  const name = records.map((r) => r.commit.message.match(/^Published (\d{4}-\d{2}-\d{2}(?:-[a-z]+)?)$/m)?.[1]).find(Boolean);
  if (!name) return;
  const post = JSON.parse(decode((await github(`/contents/posts/${name}/post.json`)).content));
  const { date, title } = describe(name);
  $(".who span", feed).textContent = String(post.handle || "").replace("@", "");
  $("#last").textContent = `You're all caught up. This is your last post: ${title}, ${date}.`;
  const slides = Array.from({ length: post.stories.length + 2 }, (_, n) => {
    const image = new Image();
    image.alt = "";
    image.src = `https://raw.githubusercontent.com/${REPO}/main/posts/${name}/${n + 1}.jpg`;
    return image;
  });
  reel.replaceChildren(...slides);
  let now = 0;
  clearInterval(swiping);
  swiping = setInterval(() => {
    now = (now + 1) % slides.length;
    slides.forEach((s) => { s.style.transform = `translateX(${-100 * now}%)`; });
  }, 2600);
}

async function load() {
  const message = $("#message"), list = $("#posts");
  const connected = Boolean(key());
  $("#sign-in").hidden = connected;
  $("#refresh").hidden = $("#sign-out").hidden = !connected;
  list.replaceChildren();
  $("#blank").hidden = true;
  $("#headline").textContent = "Approvals";
  say(message, "");
  if (!connected) return;
  say(message, "Loading…");
  try {
    const pulls = (await github("/pulls?state=open&per_page=50")).filter((p) =>
      p.head.repo?.full_name === REPO && /^draft\/\d{4}-\d{2}-\d{2}-/.test(p.head.ref));
    const cards = await Promise.all(pulls.map(showPost));
    list.replaceChildren(...cards);
    say(message, "");
    headline();
    $("#blank").hidden = cards.length > 0;
    if (!cards.length) showLast().catch(() => {});  // Only decoration, so a failure changes nothing.
  } catch (error) {
    say(message, error.message, true);
    if (error.code === 401) {
      key("");
      $("#sign-in").hidden = false;
      $("#refresh").hidden = $("#sign-out").hidden = true;
    }
  }
}

$("#confirm").addEventListener("click", (event) => {
  if (event.target.matches("button")) $("#confirm").close(event.target.value);
});
$("#sign-in").addEventListener("submit", (event) => {
  event.preventDefault();
  key($("#token").value.trim());
  $("#token").value = "";
  load();
});
$(".feed").addEventListener("click", (event) => {
  const feed = event.currentTarget, box = $(".reel", feed).getBoundingClientRect();
  feed.classList.remove("liked");
  void feed.offsetWidth;  // Restarts the heart when tapped again.
  feed.classList.add("liked");
  effects.burst(box.left + box.width / 2, box.top + box.height / 2);
});
$("#refresh").addEventListener("click", load);
$("#sign-out").addEventListener("click", () => { key(""); load(); });
load();
