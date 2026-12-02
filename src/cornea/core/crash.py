"""Reporting unhandled errors: a hook for your own crash reporter, and a safe summary of each.

Cornea reports an error it sees and cannot handle: a native action that crashed, a route of yours
that raised, the server stopping, the window failing, or the app failing to start. It is reported
to every function registered with ``shell.on_error`` and kept (the last few) for the diagnostic
bundle. Errors Cornea handles itself, such as a page calling an action with wrong arguments, are
not reports.

An :class:`ErrorReport` has two views. The report your hook gets holds the exception's message and
traceback, because your reporter needs them, so treat it as private. :meth:`ErrorReport.public`
leaves out the message, the source lines and everything that came from the page, and is what goes
in a diagnostic bundle to be attached to a bug report.
"""

import logging
import re
import threading
import time
import traceback
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

logger = logging.getLogger(__name__)

ErrorKind = Literal["action", "route", "server", "window", "start"]
"""Where the error happened."""

RECENT = 20
"""How many reports are kept for the diagnostic bundle."""

_TOKEN = re.compile(r"(cornea_token=)[^&\s'\"]+")
_COOKIE = re.compile(r"(?i)\b((?:set-)?cookie\b[\"']?\s*[:=]\s*)[^\r\n]*")
_SESSION = re.compile(r"\b(cornea(?:_[\w.-]+)?_session(?:_\d+)?=)[^;\s'\"]+")


def redact(text: str) -> str:
    """Hide start-up tokens and session cookies in ``text``, and your home folder's name.

    Example:
        >>> redact("GET /?cornea_token=abc123&x=1")
        'GET /?cornea_token=<hidden>&x=1'
        >>> redact("Cookie: cornea_session_8765=secret")
        'Cookie: <hidden>'
    """
    text = _TOKEN.sub(r"\1<hidden>", text)
    text = _COOKIE.sub(r"\1<hidden>", text)
    text = _SESSION.sub(r"\1<hidden>", text)
    home = str(Path.home())
    if len(home) > 3:
        text = text.replace(home, "~").replace(home.replace("\\", "/"), "~")
    return text


@dataclass(frozen=True)
class ErrorReport:
    """One unhandled error."""

    kind: ErrorKind
    exception_type: str
    """The exception's class, such as ``ValueError``."""
    message: str
    """The exception's message. It can hold anything the code put in it, so it stays private."""
    traceback: str
    """The full traceback, source lines included. Private, like the message."""
    frames: tuple[str, ...]
    """Where it happened as ``file:line in function``, outermost first. No source lines."""
    timestamp: float = field(default_factory=time.time)
    context: dict[str, str] = field(default_factory=dict)
    """What was running, such as ``{"action": "pick_report"}`` or ``{"path": "/api/items"}``."""

    def public(self) -> dict[str, Any]:
        """The parts that are safe to share: kind, type, when, where, and the action's name.

        The message, the source lines, route paths and anything from the page are left out.
        """
        public: dict[str, Any] = {
            "kind": self.kind,
            "type": self.exception_type,
            "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.timestamp)),
            "frames": [redact(frame) for frame in self.frames],
        }
        if "action" in self.context:
            public["action"] = self.context["action"]
        return public

    @staticmethod
    def from_exception(
        kind: ErrorKind, error: BaseException, context: dict[str, str] | None = None
    ) -> "ErrorReport":
        """Describe ``error``. Tokens and cookies are removed from the private parts too."""
        frames = tuple(
            f"{_short(frame.filename)}:{frame.lineno} in {frame.name}"
            for frame in traceback.extract_tb(error.__traceback__)
        )
        return ErrorReport(
            kind=kind,
            exception_type=type(error).__name__,
            message=redact(str(error)),
            traceback=redact("".join(traceback.format_exception(error))),
            frames=frames,
            context=dict(context or {}),
        )


def _short(filename: str) -> str:
    """A file name without the folders above the package: ``cornea/core/shell.py``."""
    parts = Path(filename).parts
    for marker in ("cornea", "site-packages"):
        if marker in parts:
            index = len(parts) - 1 - parts[::-1].index(marker)
            return "/".join(parts[index + (marker == "site-packages") :])
    return Path(filename).name


class ErrorReporter:
    """Keeps the hooks and the recent reports. Safe to use from any thread.

    Example:
        >>> reporter = ErrorReporter()
        >>> seen = []
        >>> hook = reporter.add(seen.append)
        >>> try:
        ...     raise ValueError("boom")
        ... except ValueError as error:
        ...     _ = reporter.report("action", error, action="pick")
        >>> seen[0].exception_type, reporter.recent[0].context
        ('ValueError', {'action': 'pick'})
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hooks: list[Callable[[ErrorReport], None]] = []
        self._recent: deque[ErrorReport] = deque(maxlen=RECENT)

    def add(self, hook: Callable[[ErrorReport], None]) -> Callable[[ErrorReport], None]:
        """Call ``hook(report)`` for every unhandled error. Returns the hook."""
        with self._lock:
            self._hooks.append(hook)
        return hook

    def remove(self, hook: Callable[[ErrorReport], None]) -> None:
        with self._lock:
            if hook in self._hooks:
                self._hooks.remove(hook)

    @property
    def recent(self) -> list[ErrorReport]:
        """The last few reports, oldest first."""
        with self._lock:
            return list(self._recent)

    def report(self, kind: ErrorKind, error: BaseException, **context: str) -> ErrorReport:
        """Record ``error`` and tell the hooks. A hook that raises is logged and skipped."""
        report = ErrorReport.from_exception(kind, error, context)
        with self._lock:
            self._recent.append(report)
            hooks = list(self._hooks)
        for hook in hooks:
            try:
                hook(report)
            except Exception:
                logger.exception("An error hook failed")
        return report


class ErrorReportMiddleware:
    """Reports an exception that a route (or a mounted app) raises, then lets it carry on.

    It only sees errors nothing handled: an ``HTTPException`` or a validation error is answered by
    the framework and never reaches it.
    """

    def __init__(self, app: Any, reporter: ErrorReporter) -> None:
        self.app = app
        self.reporter = reporter

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        try:
            await self.app(scope, receive, send)
        except Exception as exc:
            # The path only: a query string can hold the start-up token or the page's data.
            self.reporter.report("route", exc, path=str(scope.get("path", "")))
            raise
