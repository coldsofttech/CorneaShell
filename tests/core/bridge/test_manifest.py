"""The permission manifest: ``Bridge(allowed=...)`` limits which actions a page may call."""

import asyncio
import logging
from pathlib import Path

import pytest

from cornea import Bridge, Shell, Static
from cornea.core.bridge.bridge import ActionRegistry, UnknownAction


def registry(**kwargs: object) -> ActionRegistry:
    actions = ActionRegistry(**kwargs)  # type: ignore[arg-type]
    actions.register("greet", lambda: "hi")
    actions.register("wipe", lambda: "gone")
    return actions


def test_without_a_manifest_every_action_is_on() -> None:
    assert {"greet", "wipe", "platform_info"} <= set(registry().names())


def test_only_listed_actions_are_offered() -> None:
    assert registry(allowed=("greet", "platform_info")).names() == ["platform_info", "greet"]


def test_an_empty_manifest_allows_nothing() -> None:
    assert registry(allowed=()).names() == []


def test_an_unlisted_action_is_refused_like_an_unknown_one() -> None:
    actions = registry(allowed=("greet",))

    with pytest.raises(UnknownAction):
        asyncio.run(actions.call("wipe", {}, None))
    with pytest.raises(UnknownAction):
        asyncio.run(actions.call("open_external", {"url": "https://x.org"}, None))
    status, body = asyncio.run(actions.invoke("wipe", {}, None))
    assert (status, body) == (404, {"error": "Unknown action"})


def test_a_listed_action_still_runs() -> None:
    status, body = asyncio.run(registry(allowed=("greet",)).invoke("greet", {}, None))

    assert (status, body["result"]) == (200, "hi")


def test_the_manifest_only_narrows() -> None:
    actions = registry(allowed=("open_file", "platform_info", "greet"), disabled=("platform_info",))

    assert actions.names() == ["greet"]


def test_names_must_look_like_actions() -> None:
    with pytest.raises(ValueError, match="action names"):
        ActionRegistry(allowed=("Not Valid",))


def test_a_name_that_matches_nothing_is_reported() -> None:
    assert registry(allowed=("greet", "gret")).unmatched() == ["gret"]
    assert registry().unmatched() == []


def test_the_shell_warns_about_a_misspelled_name(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (tmp_path / "index.html").write_text("x", encoding="utf-8")
    caplog.set_level(logging.WARNING)

    with Shell(Static(tmp_path), window=None, bridge=Bridge(allowed=("choose_fle",))):
        pass

    assert "choose_fle" in caplog.text


def test_the_setting_reaches_the_app(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("x", encoding="utf-8")

    shell = Shell(Static(tmp_path), window=None, bridge=Bridge(allowed=("platform_info",)))

    assert shell.actions.names() == ["platform_info"]
