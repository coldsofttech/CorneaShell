"""The custom title bar: the Window setting, the page it is added to, and the files it loads."""

from pathlib import Path
from typing import Any

import pytest
from starlette.applications import Starlette

from asgi_client import AsgiClient
from cornea import Shell, Static, Url, Window
from cornea.core.app.app import AppFactory
from cornea.core.window.titlebar import TitleBarMiddleware, inject, snippet

HOST = "127.0.0.1:8000"
PAGE = "<!doctype html><html><head><title>t</title></head><body><p>hi</p></body></html>"


def build(tmp_path: Path, window: Window | None, page: str = PAGE) -> tuple[Starlette, AsgiClient]:
    (tmp_path / "index.html").write_text(page, encoding="utf-8")
    (tmp_path / "data.json").write_text("{}", encoding="utf-8")
    app = AppFactory.create(Static(tmp_path), window=window)
    AppFactory.allow_host(app, HOST)
    return app, AsgiClient(app)


def sign_in(app: Starlette, client: AsgiClient) -> dict[str, str]:
    response = client.request("/", query=f"cornea_token={app.state.bootstrap_token}")
    return {"cookie": (response.header("set-cookie") or "").split(";")[0]}


# ----- the setting ----------------------------------------------------------------------------


def test_a_custom_title_bar_hides_the_native_frame() -> None:
    assert Window(custom_title_bar=True).frameless is True
    assert Window().custom_title_bar is False
    assert Window().frameless is False


def test_a_direct_address_cannot_have_the_custom_title_bar() -> None:
    with pytest.raises(ValueError, match="custom title bar"):
        Shell(Url("http://localhost:5173"), window=Window(custom_title_bar=True, js_api=True))


# ----- adding it to a page --------------------------------------------------------------------


def test_the_bar_is_added_to_a_served_page(tmp_path: Path) -> None:
    app, client = build(tmp_path, Window(custom_title_bar=True))
    cookie = sign_in(app, client)

    response = client.request("/", headers=cookie)

    body = response.body.decode()
    assert response.status == 200
    assert '<link rel="stylesheet" href="/api/titlebar.css"' in body
    assert '<script src="/api/titlebar.js" defer' in body
    assert body.index("titlebar.js") < body.index("</head>")
    assert body.startswith("<!doctype html>")
    assert response.header("content-length") == str(len(response.body))


def test_a_page_is_left_alone_without_the_option(tmp_path: Path) -> None:
    app, client = build(tmp_path, Window(frameless=True))
    cookie = sign_in(app, client)

    assert client.request("/", headers=cookie).body.decode() == PAGE


def test_only_html_pages_are_changed(tmp_path: Path) -> None:
    app, client = build(tmp_path, Window(custom_title_bar=True))
    cookie = sign_in(app, client)

    assert client.request("/data.json", headers=cookie).body == b"{}"


def test_the_api_is_not_changed(tmp_path: Path) -> None:
    app, client = build(tmp_path, Window(custom_title_bar=True))
    cookie = sign_in(app, client)

    assert client.request("/health", headers=cookie).body == b'{"status":"ok"}'


def test_a_page_that_asks_for_compression_gets_one_that_can_be_changed(tmp_path: Path) -> None:
    seen: dict[str, Any] = {}

    async def app(scope: Any, receive: Any, send: Any) -> None:
        seen["encoding"] = dict(scope["headers"]).get(b"accept-encoding")
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"content-type", b"text/html")],
            }
        )
        await send({"type": "http.response.body", "body": b"<html></html>"})

    client = AsgiClient(TitleBarMiddleware(app, "/api"))

    client.request("/", headers={"accept-encoding": "gzip, br"})

    assert seen["encoding"] == b"identity"


def test_an_already_compressed_page_is_passed_through() -> None:
    async def app(scope: Any, receive: Any, send: Any) -> None:
        headers = [(b"content-type", b"text/html"), (b"content-encoding", b"gzip")]
        await send({"type": "http.response.start", "status": 200, "headers": headers})
        await send({"type": "http.response.body", "body": b"\x1f\x8b-not-html"})

    response = AsgiClient(TitleBarMiddleware(app, "/api")).request("/")

    assert response.body == b"\x1f\x8b-not-html"


def test_a_page_in_several_chunks_is_changed_once() -> None:
    async def app(scope: Any, receive: Any, send: Any) -> None:
        headers = [(b"content-type", b"text/html; charset=utf-8"), (b"content-length", b"999")]
        await send({"type": "http.response.start", "status": 200, "headers": headers})
        await send({"type": "http.response.body", "body": b"<html><head></he", "more_body": True})
        await send({"type": "http.response.body", "body": b"ad><body></body></html>"})

    response = AsgiClient(TitleBarMiddleware(app, "/api")).request("/")

    assert response.body.count(b"titlebar.js") == 1
    assert response.header("content-length") == str(len(response.body))


def test_a_fixed_window_gets_a_bar_without_a_maximize_button(tmp_path: Path) -> None:
    app, client = build(tmp_path, Window(custom_title_bar=True, resizable=False))
    cookie = sign_in(app, client)

    assert 'data-resizable="false"' in client.request("/", headers=cookie).body.decode()


# ----- where the tags go ----------------------------------------------------------------------


def test_the_tags_go_at_the_end_of_the_head() -> None:
    tags = snippet("/api")

    page = inject(b"<html><head><title>t</title></head><body></body></html>", tags)

    assert page == b"<html><head><title>t</title>" + tags + b"</head><body></body></html>"


def test_without_a_head_they_go_before_the_body() -> None:
    page = inject(b"<!doctype html><body>x</body>", b"<i>")

    assert page == b"<!doctype html><i><body>x</body>"


def test_a_fragment_gets_them_at_the_end() -> None:
    assert inject(b"<p>x</p>", b"<i>") == b"<p>x</p><i>"


def test_the_tags_are_never_added_twice() -> None:
    once = inject(PAGE.encode(), snippet("/api"))

    assert inject(once, snippet("/api")) == once


def test_the_prefix_is_used_in_the_tags() -> None:
    assert b'href="/x/titlebar.css"' in snippet("/x")


# ----- the files it loads ---------------------------------------------------------------------


def test_the_script_and_style_are_served(tmp_path: Path) -> None:
    app, client = build(tmp_path, Window(custom_title_bar=True))
    cookie = sign_in(app, client)

    script = client.request("/api/titlebar.js", headers=cookie)
    style = client.request("/api/titlebar.css", headers=cookie)

    assert script.status == 200
    assert script.header(
        "content-type",
    ).startswith("text/javascript")  # type: ignore[union-attr]
    assert 'var PREFIX = "/api";' in script.body.decode()
    assert "__API_PREFIX__" not in script.body.decode()
    assert style.status == 200
    assert style.header(
        "content-type",
    ).startswith("text/css")  # type: ignore[union-attr]
    assert ".cornea-titlebar" in style.body.decode()


def test_the_files_need_a_session(tmp_path: Path) -> None:
    _, client = build(tmp_path, Window(custom_title_bar=True))

    assert client.request("/api/titlebar.js").status == 401


def test_the_script_uses_no_inline_code_or_style() -> None:
    """The default policy allows neither, so the bar must build itself from the DOM."""
    from importlib import resources

    source = resources.files("cornea.core").joinpath("titlebar.js").read_text(encoding="utf-8")

    for forbidden in (
        "innerHTML",
        "outerHTML",
        "insertAdjacentHTML",
        "eval(",
        ".style.",
        "cssText",
    ):
        assert forbidden not in source
