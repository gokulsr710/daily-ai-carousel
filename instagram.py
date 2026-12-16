"""Publish a carousel with the official Instagram API (Unified Login)."""
import json
import re
import time

import requests


class InstagramError(Exception):
    pass


class TemporaryError(InstagramError):
    """A fault on Meta's side that may pass."""


class Instagram:
    def __init__(self, token, version, handle, session=None, sleep=time.sleep):
        self.token, self.sleep = token, sleep
        self.handle = handle.lstrip("@").lower()
        self.base = f"https://graph.facebook.com/{version}"
        self.http = session or requests.Session()

    def call(self, method, path, **params):
        """Send a request, trying again after a temporary fault.

        media_publish is sent only once: it may have worked despite an error, and a second try
        would post twice. Nothing else is visible on Instagram, so repeating it is safe.
        """
        waits = [] if path.endswith("/media_publish") else [15, 60, 180]
        for wait in waits:
            try:
                return self.send(method, path, params)
            except (TemporaryError, requests.ConnectionError, requests.Timeout) as error:
                print(f"{error}\nTrying again in {wait} seconds.")
                self.sleep(wait)
        return self.send(method, path, params)

    def send(self, method, path, params):
        # The token goes in a header so that it never appears in a URL or error message.
        kwargs = {"params": params} if method == "GET" else {"data": params}
        response = self.http.request(method, f"{self.base}/{path}", timeout=60,
                                     headers={"Authorization": f"Bearer {self.token}"}, **kwargs)
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.status_code >= 400 or "error" in data:
            error = data.get("error", {})
            temporary = (error.get("is_transient") or error.get("code") in (1, 2)
                         or response.status_code >= 500)
            codes = f"(code {error.get('code')}, subcode {error.get('error_subcode')})"
            raise (TemporaryError if temporary else InstagramError)(
                f"{method} {path}: {error.get('message', response.status_code)} {codes} "
                f"{error.get('error_user_msg', '')}".strip())
        return data

    def account_id(self):
        """Find the configured account. One token can cover several, so never guess."""
        found = self.call("GET", "me/assigned_instagram_accounts", fields="id,username",
                          limit=100).get("data", [])
        for account in found:
            if account["username"].lower() == self.handle:
                return account["id"]
        names = ", ".join(a["username"] for a in found) or "no accounts"
        raise InstagramError(f"The token does not cover @{self.handle}. It covers: {names}.")

    def check(self):
        """Confirm that the token can read and publish, without posting anything."""
        user = self.account_id()
        self.call("GET", f"{user}/media", fields="id", limit=1)  # Needs instagram_basic.
        # Needs instagram_content_publish.
        self.call("GET", f"{user}/content_publishing_limit", fields="quota_usage")

    def find_recent(self, user, caption):
        """Return an existing post with this caption, so a retry cannot post twice."""
        recent = self.call("GET", f"{user}/media", fields="id,caption,permalink", limit=25)
        for media in recent.get("data", []):
            if (media.get("caption") or "").split() == caption.split():
                return media
        return None

    def wait_until_ready(self, container):
        for _ in range(30):
            status = self.call("GET", container, fields="status_code,status")
            if status["status_code"] == "FINISHED":
                return
            if status["status_code"] in ("ERROR", "EXPIRED"):
                raise InstagramError(f"Instagram rejected the media: {status.get('status')}")
            self.sleep(10)
        raise InstagramError("Instagram took longer than 5 minutes to process the media.")

    def publish(self, image_urls, alt_texts, caption, ai_generated, collaborators=()):
        names = [name.lstrip("@") for name in collaborators]
        if len(names) > 3 or not all(re.fullmatch(r"[A-Za-z0-9._]{1,30}", name) for name in names):
            raise InstagramError(f"Use at most 3 valid Instagram usernames as collaborators, not: {names}")
        user = self.account_id()
        existing = self.find_recent(user, caption)
        if existing:
            print("This post is already on Instagram; not posting again.")
            return existing
        children = []
        for url, alt in zip(image_urls, alt_texts, strict=True):
            child = self.call("POST", f"{user}/media", image_url=url, alt_text=alt[:1000],
                              is_carousel_item="true")["id"]
            self.wait_until_ready(child)
            children.append(child)
        extra = {"collaborators": json.dumps(names)} if names else {}
        carousel = self.call("POST", f"{user}/media", media_type="CAROUSEL", caption=caption, **extra,
                             children=",".join(children),
                             is_ai_generated="true" if ai_generated else "false")["id"]
        self.wait_until_ready(carousel)
        media = self.call("POST", f"{user}/media_publish", creation_id=carousel)["id"]
        # The post is live from here on, so a failed lookup must not look like a failed publish.
        try:
            return self.call("GET", media, fields="id,permalink")
        except (InstagramError, requests.RequestException):
            return {"id": media}
