"""Stream data from Python to the page: a typed event bus served as Server-Sent Events.

Your code publishes to a *topic* from any thread; every page connected to
``GET {api_prefix}/events`` hears it. The page listens with ``cornea.stream(...)`` and
``cornea.on(...)`` (see ``/api/client.js``). Server-Sent Events fit this one-way flow: the browser
reconnects by itself, the session cookie goes with the request, and nothing extra is opened on the
local server.

A topic can carry a type, which every published value is checked against and turned into JSON:

    >>> from dataclasses import dataclass
    >>> @dataclass
    ... class Progress:
    ...     done: int
    ...     total: int
    >>> bus = EventBus()
    >>> progress = bus.topic("progress", Progress)
    >>> progress.publish(Progress(done=1, total=4))
    0
"""

import asyncio
import threading
from typing import Any, Generic, TypeVar

from pydantic import TypeAdapter

from cornea.core.window.window import check_event_name

T = TypeVar("T")

QUEUE_SIZE = 256
"""How many events a slow page may fall behind before its oldest ones are dropped."""


class Subscription:
    """One connected page: a queue of ``(topic, json)`` pairs, filled from any thread."""

    def __init__(self, bus: "EventBus", topics: frozenset[str] | None) -> None:
        self._bus = bus
        self.topics = topics
        self._loop = asyncio.get_running_loop()
        self._queue: asyncio.Queue[tuple[str, bytes]] = asyncio.Queue(QUEUE_SIZE)

    def wants(self, topic: str) -> bool:
        return self.topics is None or topic in self.topics

    def deliver(self, topic: str, payload: bytes) -> bool:
        """Queue an event from any thread. ``False`` means the page is gone."""
        try:
            self._loop.call_soon_threadsafe(self._put, topic, payload)
        except RuntimeError:  # its event loop has closed
            return False
        return True

    def _put(self, topic: str, payload: bytes) -> None:
        if self._queue.full():
            self._queue.get_nowait()  # a page that cannot keep up loses the oldest event
        self._queue.put_nowait((topic, payload))

    async def get(self) -> tuple[str, bytes]:
        return await self._queue.get()

    def close(self) -> None:
        self._bus.unsubscribe(self)


class Topic(Generic[T]):
    """A named stream of values of one type. Get one from :meth:`EventBus.topic`."""

    def __init__(self, bus: "EventBus", name: str, type_: Any = Any) -> None:
        check_event_name(name)
        self._bus = bus
        self.name = name
        self._adapter: TypeAdapter[T] = TypeAdapter(type_)

    def publish(self, value: T) -> int:
        """Send ``value`` to every page listening. Returns how many pages that was.

        Raises:
            ValueError: If the value is not of the topic's type, or cannot be made into JSON.
        """
        try:
            payload = self._adapter.dump_json(self._adapter.validate_python(value))
        except Exception as exc:  # pydantic's errors are ValueErrors; others are wrapped
            raise ValueError(f"not a valid value for the topic {self.name!r}: {exc}") from exc
        return self._bus.send(self.name, payload)


class EventBus:
    """Delivers published values to the pages that listen. Safe to use from any thread."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: set[Subscription] = set()
        self._topics: dict[str, Topic[Any]] = {}

    def topic(self, name: str, type_: Any = Any) -> Topic[Any]:
        """The topic called ``name``, with its type. Asking again for the same name and type
        returns the same topic.

        Raises:
            ValueError: If the name is not allowed (lowercase words, like ``export-progress``),
                or the topic exists with another type.
        """
        with self._lock:
            known = self._topics.get(name)
            if known is not None:
                if (
                    type_ is not Any
                    and known._adapter.core_schema != TypeAdapter(type_).core_schema
                ):
                    raise ValueError(f"the topic {name!r} already exists with another type")
                return known
            created: Topic[Any] = Topic(self, name, type_)
            self._topics[name] = created
            return created

    def publish(self, name: str, value: Any) -> int:
        """Publish to a topic by name; it is checked against the topic's type if it has one."""
        with self._lock:
            known = self._topics.get(name)
        topic = known if known is not None else self.topic(name)
        return topic.publish(value)

    def send(self, name: str, payload: bytes) -> int:
        with self._lock:
            listeners = [s for s in self._subscribers if s.wants(name)]
        gone = [s for s in listeners if not s.deliver(name, payload)]
        for subscription in gone:
            self.unsubscribe(subscription)
        return len(listeners) - len(gone)

    def subscribe(self, topics: frozenset[str] | None = None) -> Subscription:
        """Listen from inside the server's event loop. ``None`` means every topic."""
        subscription = Subscription(self, topics)
        with self._lock:
            self._subscribers.add(subscription)
        return subscription

    def unsubscribe(self, subscription: Subscription) -> None:
        with self._lock:
            self._subscribers.discard(subscription)

    @property
    def listeners(self) -> int:
        """How many pages are connected."""
        with self._lock:
            return len(self._subscribers)
