"""Publish a carousel with the official Instagram API (Instagram Login)."""
import time

import requests


class InstagramError(Exception):
    pass


class Instagram:
    def __init__(self, token, version, session=None, sleep=time.sleep):
        self.token, self.sleep = token, sleep
        self.base = f"https://graph.instagram.com/{version}"
        self.http = session or requests.Session()

    def call(self, method, path, **params):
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
            raise InstagramError(f"{method} {path}: {error.get('message', response.status_code)} "
                                 f"{error.get('error_user_msg', '')}".strip())
        return data

    def find_recent(self, caption):
        """Return an existing post with this caption, so a retry cannot post twice."""
        recent = self.call("GET", "me/media", fields="id,caption,permalink", limit=25)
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

    def publish(self, image_urls, alt_texts, caption, ai_generated):
        existing = self.find_recent(caption)
        if existing:
            print("This post is already on Instagram; not posting again.")
            return existing
        user = self.call("GET", "me", fields="user_id,username")["user_id"]
        children = []
        for url, alt in zip(image_urls, alt_texts, strict=True):
            child = self.call("POST", f"{user}/media", image_url=url, alt_text=alt[:1000],
                              is_carousel_item="true")["id"]
            self.wait_until_ready(child)
            children.append(child)
        carousel = self.call("POST", f"{user}/media", media_type="CAROUSEL", caption=caption,
                             children=",".join(children),
                             is_ai_generated="true" if ai_generated else "false")["id"]
        self.wait_until_ready(carousel)
        media = self.call("POST", f"{user}/media_publish", creation_id=carousel)["id"]
        # The post is live from here on, so a failed lookup must not look like a failed publish.
        try:
            return self.call("GET", media, fields="id,permalink")
        except (InstagramError, requests.RequestException):
            return {"id": media}


def refresh_token(token):
    response = requests.get("https://graph.instagram.com/refresh_access_token", timeout=60,
                            params={"grant_type": "ig_refresh_token", "access_token": token})
    if response.status_code != 200:
        message = response.json().get("error", {}).get("message", response.status_code)
        raise InstagramError(f"Token refresh failed: {message}")
    return response.json()["access_token"]
