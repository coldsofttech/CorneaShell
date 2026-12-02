"""The diagnostic bundle: what to attach to a bug report.

A zip with the versions Cornea runs on, the ``cornea doctor`` results, the recent log and the
recent unhandled errors (without their messages). It is made to be shared, so it leaves out
everything private: start-up tokens, session cookies, the text of error messages, route paths,
settings values and anything the page sent or showed. Your home folder's name is replaced with
``~``. Read it before you send it; it is plain text.
"""

import importlib.metadata
import json
import platform
import time
import zipfile
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from cornea.core.crash import ErrorReport, redact
from cornea.core.logs import LOG_FILE_BACKUPS, Logs

MAX_LOG_BYTES = 200_000
"""How much of the end of the log goes in the bundle."""

README = """Cornea Shell diagnostic bundle

report.json  versions, the machine, and the `cornea doctor` results
errors.json  recent unhandled errors: kind, type, time and where, never the message
logs/        the end of the Cornea log

Left out on purpose: start-up tokens, session cookies, error messages, route paths,
settings values and page data. Your home folder's name is replaced with "~".
Read the files before you send them.
"""


def _version(package: str) -> str | None:
    try:
        return importlib.metadata.version(package)
    except importlib.metadata.PackageNotFoundError:
        return None


def _checks() -> list[dict[str, str]]:
    """The doctor's results, or nothing if they cannot be run (they never fail the bundle)."""
    try:
        from cornea.cli.doctor.checks import run_checks

        return [
            {"name": check.name, "status": check.status, "detail": redact(check.detail)}
            for check in run_checks()
        ]
    except Exception as exc:
        return [{"name": "doctor", "status": "warn", "detail": f"could not run: {exc!r}"}]


def collect() -> dict[str, Any]:
    """The versions and the machine, as a dictionary."""
    from cornea import __version__

    return {
        "cornea": __version__,
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "packages": {
            name: _version(name)
            for name in ("pywebview", "fastapi", "starlette", "uvicorn", "pydantic", "httpx")
        },
        "doctor": _checks(),
    }


def recent_log(file: Path | str | None = None, max_bytes: int = MAX_LOG_BYTES) -> str:
    """The end of the Cornea log (``file``, or the default one), redacted. Empty if there is none.

    The log's older, rotated files are read when the newest is shorter than ``max_bytes``.
    """
    base = Path(file) if file is not None else Logs.default_log_file()
    chunks: list[str] = []
    remaining = max_bytes
    for path in [
        base,
        *(base.with_name(f"{base.name}.{n}") for n in range(1, LOG_FILE_BACKUPS + 1)),
    ]:
        if remaining <= 0 or not path.is_file():
            continue
        try:
            data = path.read_bytes()[-remaining:]
        except OSError:
            continue
        remaining -= len(data)
        chunks.insert(0, data.decode("utf-8", errors="replace"))
    text = "".join(chunks)
    if len(text.encode("utf-8")) >= max_bytes:
        text = text.split("\n", 1)[-1]  # the first line is probably cut in half
    return redact(text)


def default_bundle_path() -> Path:
    """``cornea-diagnostics-<date>.zip`` in the log folder."""
    return Logs.default_log_file().parent / time.strftime("cornea-diagnostics-%Y%m%d-%H%M%S.zip")


def write_bundle(
    path: Path | str | None = None,
    *,
    log_file: Path | str | None = None,
    errors: Iterable[ErrorReport] = (),
) -> Path:
    """Write the bundle and return where it is. ``path`` defaults to the log folder.

    ``errors`` are the reports to include (``shell.errors.recent``), as :meth:`ErrorReport.public`.

    Raises:
        OSError: If the file cannot be written.
    """
    target = Path(path) if path is not None else default_bundle_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    error_list = [report.public() for report in errors]
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr("README.txt", README)
        bundle.writestr("report.json", json.dumps(collect(), indent=2) + "\n")
        bundle.writestr("errors.json", json.dumps(error_list, indent=2) + "\n")
        log = recent_log(log_file)
        if log:
            bundle.writestr("logs/cornea.log", log)
    return target


__all__ = ["collect", "default_bundle_path", "recent_log", "write_bundle"]
