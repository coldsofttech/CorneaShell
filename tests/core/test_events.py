"""The event bus and its Server-Sent Events route."""

import asyncio
import http.client
import json
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from cornea import EventBus, Shell, Static


@dataclass
class Progress:
    done: int
    total: int


# ----- the bus ------------------------------------------------------------------------------


def test_publishing_with_no_listener_reaches_nobody() -> None:
    assert EventBus().topic("progress", Progress).publish(Progress(1, 2)) == 0


def test_a_value_is_checked_against_the_topic_type() -> None:
    topic = EventBus().topic("count", int)

    with pytest.raises(ValueError, match="count"):
        topic.publish("many")


def test_a_topic_is_reused_and_its_type_is_kept() -> None:
    bus = EventBus()
    first = bus.topic("count", int)

    assert bus.topic("count", int) is first
    assert bus.topic("count") is first
    with pytest.raises(ValueError, match="another type"):
        bus.topic("count", str)


def test_topic_names_look_like_event_names() -> None:
    with pytest.raises(ValueError, match="event names"):
        EventBus().topic("Not Valid")


def test_delivery_from_a_thread_and_drop_of_the_oldest() -> None:
    async def scenario() -> list[tuple[str, bytes]]:
        bus = EventBus()
        subscription = bus.subscribe(frozenset({"n"}))
        topic = bus.topic("n", int)
        other = bus.topic("other", int)
        worker = threading.Thread(
            target=lambda: [topic.publish(i) for i in range(300)] and other.publish(1)
        )
        worker.start()
        worker.join()
        await asyncio.sleep(0.1)
        return [await subscription.get() for _ in range(256)]

    received = asyncio.run(scenario())

    assert received[0] == ("n", b"44")  # 300 sent, 256 kept: the oldest 44 were dropped
    assert received[-1] == ("n", b"299")
    assert {name for name, _ in received} == {"n"}


# ----- the route ----------------------------------------------------------------------------


@pytest.fixture
def shell(tmp_path: Path) -> Any:
    (tmp_path / "index.html").write_text("x", encoding="utf-8")
    with Shell(Static(tmp_path), window=None) as running:
        yield running


def open_stream(shell: Shell, path: str = "/api/events") -> http.client.HTTPResponse:
    connection = http.client.HTTPConnection("127.0.0.1", shell.port, timeout=5)
    connection.request("GET", f"/?cornea_token={shell.app.state.bootstrap_token}")
    cookie = connection.getresponse()
    cookie.read()
    session = cookie.getheader("set-cookie", "").split(";")[0]
    connection.request("GET", path, headers={"Cookie": session})
    return connection.getresponse()


def wait_for_listener(shell: Shell) -> None:
    deadline = time.monotonic() + 3
    while shell.events.listeners == 0 and time.monotonic() < deadline:
        time.sleep(0.02)
    assert shell.events.listeners == 1


def test_published_values_stream_to_the_page(shell: Shell) -> None:
    response = open_stream(shell)
    assert response.status == 200
    assert response.getheader("content-type", "").startswith("text/event-stream")
    wait_for_listener(shell)

    progress = shell.topic("progress", Progress)
    assert progress.publish(Progress(done=1, total=4)) == 1
    assert shell.publish("note", "hi") == 1

    seen = b""
    while seen.count(b"\n\n") < 3:  # the connected comment, then two events
        seen += response.fp.readline() or b""
    text = seen.decode()
    assert "event: progress\ndata: " + json.dumps({"done": 1, "total": 4}, separators=(",", ":"))
    assert 'event: note\ndata: "hi"' in text


def test_a_page_can_ask_for_some_topics_only(shell: Shell) -> None:
    response = open_stream(shell, "/api/events?topic=wanted")
    wait_for_listener(shell)

    assert shell.publish("ignored", 1) == 0
    assert shell.publish("wanted", 2) == 1
    seen = b""
    while b"data: 2" not in seen:
        seen += response.fp.readline() or b""
    assert b"ignored" not in seen


def test_a_bad_topic_name_is_refused(shell: Shell) -> None:
    assert open_stream(shell, "/api/events?topic=Bad%20Name").status == 422


def test_the_stream_needs_a_session(shell: Shell) -> None:
    connection = http.client.HTTPConnection("127.0.0.1", shell.port, timeout=5)
    connection.request("GET", "/api/events")

    assert connection.getresponse().status == 401


def test_a_closed_page_stops_being_a_listener(shell: Shell) -> None:
    response = open_stream(shell)
    wait_for_listener(shell)

    response.close()
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        shell.publish("ping", 1)  # sending is what notices a closed connection
        if shell.events.listeners == 0:
            break
        time.sleep(0.05)

    assert shell.events.listeners == 0


def test_stopping_is_not_held_up_by_an_open_stream(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("x", encoding="utf-8")
    running = Shell(Static(tmp_path), window=None).start()
    held = open_stream(running)  # kept, so the connection stays open
    wait_for_listener(running)

    began = time.monotonic()
    running.stop()

    assert time.monotonic() - began < 8
    assert held.status == 200


def test_the_client_offers_stream() -> None:
    from importlib import resources

    source = resources.files("cornea.core").joinpath("client.js").read_text(encoding="utf-8")

    assert "stream: function (topics, handler)" in source
    assert "new EventSource(PREFIX" in source
