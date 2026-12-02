"""Error reporting and the diagnostic bundle."""

import json
import zipfile
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from asgi_client import AsgiClient
from cornea import ErrorReport, Shell, Static
from cornea.cli import app as cli_app
from cornea.core.app.app import AppFactory
from cornea.core.crash import ErrorReporter, redact
from cornea.core.diagnostics import recent_log, write_bundle

SECRET = "tok_SECRET_value_123"  # noqa: S105 - a fake value the tests look for
HOST = "127.0.0.1:8000"


def boom(message: str = "boom") -> ErrorReport:
    reporter = ErrorReporter()
    try:
        raise ValueError(message)
    except ValueError as error:
        return reporter.report("action", error, action="pick", path="/users/42")


# ----- redaction ----------------------------------------------------------------------------


def test_tokens_and_cookies_are_hidden() -> None:
    text = (
        f"GET /?cornea_token={SECRET}&a=1\nCookie: cornea_notes_session_8765={SECRET}\n"
        f"Set-Cookie: cornea_session_1={SECRET}; HttpOnly\nraw cornea_session_9={SECRET}"
    )

    cleaned = redact(text)

    assert SECRET not in cleaned
    assert "cornea_token=<hidden>&a=1" in cleaned


def test_the_home_folder_is_replaced() -> None:
    assert redact(f"File {Path.home()}/app/x.py") == "File ~/app/x.py"


# ----- reports ------------------------------------------------------------------------------


def test_a_report_describes_the_error() -> None:
    report = boom(f"bad value {SECRET}")

    assert report.kind == "action"
    assert report.exception_type == "ValueError"
    assert SECRET in report.message or "bad value" in report.message
    assert "ValueError" in report.traceback
    assert report.context == {"action": "pick", "path": "/users/42"}
    assert any("boom" in frame for frame in report.frames)


def test_the_public_view_has_no_message_source_or_path() -> None:
    report = boom(f"user typed {SECRET}")

    public = json.dumps(report.public())

    assert SECRET not in public
    assert "user typed" not in public
    assert "/users/42" not in public
    assert "raise ValueError" not in public
    assert report.public()["action"] == "pick"
    assert report.public()["type"] == "ValueError"


def test_hooks_are_told_and_a_failing_hook_is_skipped(caplog: pytest.LogCaptureFixture) -> None:
    reporter = ErrorReporter()
    seen: list[ErrorReport] = []

    def broken(report: ErrorReport) -> None:
        raise RuntimeError("hook bug")

    reporter.add(broken)
    reporter.add(seen.append)
    try:
        raise KeyError("k")
    except KeyError as error:
        reporter.report("server", error)

    assert [r.exception_type for r in seen] == ["KeyError"]
    assert "An error hook failed" in caplog.text


def test_only_the_last_reports_are_kept() -> None:
    reporter = ErrorReporter()
    for number in range(30):
        reporter.report("route", ValueError(str(number)))

    assert len(reporter.recent) == 20
    assert reporter.recent[-1].message == "29"


# ----- where errors come from ---------------------------------------------------------------


@pytest.fixture
def shell(tmp_path: Path) -> Shell:
    (tmp_path / "index.html").write_text("x", encoding="utf-8")
    return Shell(Static(tmp_path), window=None)


def test_a_crashing_action_is_reported_and_the_page_learns_little(shell: Shell) -> None:
    import asyncio

    seen: list[ErrorReport] = []
    shell.on_error(seen.append)

    @shell.action("crash")
    def crash() -> None:
        raise RuntimeError(f"secret detail {SECRET}")

    status, body = asyncio.run(shell.actions.invoke("crash", {}, None))

    assert (status, body) == (500, {"error": "The action failed"})
    assert seen[0].kind == "action"
    assert seen[0].context == {"action": "crash"}


def test_a_bad_call_is_not_a_crash(shell: Shell) -> None:
    import asyncio

    seen: list[ErrorReport] = []
    shell.on_error(seen.append)

    asyncio.run(shell.actions.invoke("open_external", {"url": "ftp://x"}, None))

    assert seen == []


def test_a_route_that_raises_is_reported_without_its_query(tmp_path: Path) -> None:
    from fastapi import APIRouter

    router = APIRouter()

    @router.get("/fail")
    def fail() -> None:
        raise RuntimeError("route broke")

    (tmp_path / "index.html").write_text("x", encoding="utf-8")
    app = AppFactory.create(Static(tmp_path), routers=[router])
    AppFactory.allow_host(app, HOST)
    seen: list[ErrorReport] = []
    app.state.errors.add(seen.append)
    client = AsgiClient(app)
    cookie = client.request("/", query=f"cornea_token={app.state.bootstrap_token}")
    session = (cookie.header("set-cookie") or "").split(";")[0]

    with pytest.raises(RuntimeError, match="route broke"):
        client.request("/api/fail", query="secret=1", headers={"cookie": session})

    assert seen[0].kind == "route"
    assert seen[0].context == {"path": "/api/fail"}


def test_a_server_that_crashes_is_reported(shell: Shell) -> None:
    seen: list[ErrorReport] = []
    shell.on_error(seen.append)

    class Server:
        def run(self, sockets: Any) -> None:
            raise OSError("socket gone")

    shell._serve(Server(), None)  # type: ignore[arg-type]

    assert [(r.kind, r.exception_type) for r in seen] == [("server", "OSError")]


def test_stopping_the_program_is_not_an_error(shell: Shell) -> None:
    seen: list[ErrorReport] = []
    shell.on_error(seen.append)

    shell._report("start", KeyboardInterrupt())

    assert seen == []


# ----- the bundle ---------------------------------------------------------------------------


def make_log(tmp_path: Path) -> Path:
    log = tmp_path / "cornea.log"
    log.write_text(
        f"line one\nGET /?cornea_token={SECRET}\nCookie: cornea_session_1={SECRET}\nlast line\n",
        encoding="utf-8",
    )
    return log


def test_the_log_is_redacted_and_cut_to_its_end(tmp_path: Path) -> None:
    log = make_log(tmp_path)

    text = recent_log(log)

    assert SECRET not in text
    assert "last line" in text
    assert "last line" in recent_log(log, max_bytes=30)
    assert recent_log(tmp_path / "missing.log") == ""


def test_the_bundle_holds_versions_checks_errors_and_log_but_no_secrets(tmp_path: Path) -> None:
    report = boom(f"page said {SECRET}")
    target = write_bundle(
        tmp_path / "out" / "bundle.zip", log_file=make_log(tmp_path), errors=[report]
    )

    with zipfile.ZipFile(target) as bundle:
        names = set(bundle.namelist())
        everything = "".join(bundle.read(name).decode() for name in names)
        info = json.loads(bundle.read("report.json"))
        errors = json.loads(bundle.read("errors.json"))

    assert names == {"README.txt", "report.json", "errors.json", "logs/cornea.log"}
    assert SECRET not in everything
    assert "page said" not in everything
    assert "/users/42" not in everything
    assert info["cornea"]
    assert info["doctor"]
    assert errors[0]["type"] == "ValueError"


def test_the_shell_writes_its_own_recent_errors(shell: Shell, tmp_path: Path) -> None:
    shell.errors.report("start", RuntimeError("private"))

    target = shell.write_diagnostics(tmp_path / "d.zip", log_file=tmp_path / "none.log")

    with zipfile.ZipFile(target) as bundle:
        assert json.loads(bundle.read("errors.json"))[0]["kind"] == "start"
        assert "logs/cornea.log" not in bundle.namelist()
        assert "private" not in bundle.read("errors.json").decode()


def test_the_command_writes_a_bundle(tmp_path: Path) -> None:
    target = tmp_path / "bug.zip"

    result = CliRunner().invoke(
        cli_app, ["diagnostics", "--output", str(target), "--log-file", str(make_log(tmp_path))]
    )

    assert result.exit_code == 0
    assert target.is_file()
    assert SECRET not in zipfile.ZipFile(target).read("logs/cornea.log").decode()


def test_the_command_reports_a_file_it_cannot_write(tmp_path: Path) -> None:
    blocked = tmp_path / "file"
    blocked.write_text("x", encoding="utf-8")

    result = CliRunner().invoke(cli_app, ["diagnostics", "--output", str(blocked / "x.zip")])

    assert result.exit_code == 1
    assert "Could not write" in result.output
