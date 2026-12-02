"""The custom title bar: a bar the page shows when the native window frame is hidden.

With ``Window(custom_title_bar=True)`` the window has no native frame, and Cornea adds a small
script and style sheet to every HTML page it serves. They draw a title, the minimize, maximize and
close buttons, and a strip that drags the window, so the page does not have to.

The script and style sheet are served by Cornea itself (see :mod:`cornea.core.page.routes`), so
they pass the default content security policy; nothing inline is added to the page.
"""

import re
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

TITLEBAR_SCRIPT = "/titlebar.js"
TITLEBAR_STYLE = "/titlebar.css"
MARKER = "cornea-titlebar"
"""Present in a page that already has the bar, so it is never added twice."""

_HEAD_END = re.compile(rb"</head\s*>", re.IGNORECASE)
_BODY_START = re.compile(rb"<body[\s>]", re.IGNORECASE)


def snippet(api_prefix: str, *, resizable: bool = True) -> bytes:
    """The tags that load the bar's style sheet and script."""
    resizable_attribute = "" if resizable else ' data-resizable="false"'
    return (
        f'<link rel="stylesheet" href="{api_prefix}{TITLEBAR_STYLE}" data-{MARKER}>'
        f'<script src="{api_prefix}{TITLEBAR_SCRIPT}" defer data-{MARKER}{resizable_attribute}>'
        "</script>"
    ).encode()


def inject(page: bytes, tags: bytes) -> bytes:
    """Put ``tags`` into an HTML page: at the end of ``<head>``, else before ``<body>``, else last.

    Nothing goes in front of a ``<!doctype>``, which would put the page in quirks mode.

    Example:
        >>> inject(b"<html><head></head><body>x</body></html>", b"<i>")
        b'<html><head><i></head><body>x</body></html>'
    """
    if f"data-{MARKER}".encode() in page:
        return page
    for pattern in (_HEAD_END, _BODY_START):
        found = pattern.search(page)
        if found:
            return page[: found.start()] + tags + page[found.start() :]
    return page + tags


class TitleBarMiddleware:
    """Adds the title bar to the HTML pages the app answers with."""

    def __init__(self, app: ASGIApp, api_prefix: str, *, resizable: bool = True) -> None:
        self.app = app
        self.api_prefix = api_prefix.rstrip("/")
        self.tags = snippet(self.api_prefix, resizable=resizable)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "GET" or self._is_api(scope["path"]):
            await self.app(scope, receive, send)
            return
        # Compressed pages cannot be edited, so ask the app for plain ones.
        headers = [(k, v) for k, v in scope["headers"] if k.lower() != b"accept-encoding"]
        scope = {**scope, "headers": [*headers, (b"accept-encoding", b"identity")]}
        await self.app(scope, receive, self._wrap(send))

    def _is_api(self, path: str) -> bool:
        return path == self.api_prefix or path.startswith(f"{self.api_prefix}/")

    def _wrap(self, send: Send) -> Send:
        start: Message | None = None
        body = bytearray()
        editing = False

        async def wrapped(message: Message) -> None:
            nonlocal start, editing
            if message["type"] == "http.response.start":
                editing = self._is_page(message)
                if editing:
                    start = message  # held back until the new length is known
                    return
            elif editing and message["type"] == "http.response.body":
                body.extend(message.get("body", b""))
                if message.get("more_body", False):
                    return
                held = start or {"status": 200, "headers": []}
                page = inject(bytes(body), self.tags)
                headers: list[Any] = [
                    (k, v) for k, v in held["headers"] if k.lower() != b"content-length"
                ]
                headers.append((b"content-length", str(len(page)).encode()))
                await send({**held, "headers": headers})
                await send({"type": "http.response.body", "body": page})
                editing = False
                return
            await send(message)

        return wrapped

    @staticmethod
    def _is_page(message: Message) -> bool:
        if message.get("status") != 200:
            return False
        headers = {k.lower(): v for k, v in message.get("headers", ())}
        if b"content-encoding" in headers:
            return False
        return bool(headers.get(b"content-type", b"").lower().startswith(b"text/html"))
