"""The TypeScript types: the copy in the package, and that they describe the real client."""

import re
from importlib import resources
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "packages" / "cornea-client" / "cornea.d.ts"


def client_source() -> str:
    return resources.files("cornea.core").joinpath("client.js").read_text(encoding="utf-8")


def packaged_types() -> str:
    return resources.files("cornea.core").joinpath("cornea.d.ts").read_text(encoding="utf-8")


def test_the_package_ships_the_same_types_as_npm() -> None:
    """Run `uv run python scripts/gen_types.py` after changing the types."""
    assert packaged_types() == SOURCE.read_text(encoding="utf-8")


def test_the_types_name_everything_the_client_defines() -> None:
    client, types = client_source(), packaged_types()
    window_methods = re.findall(r"^    (\w+): function", client.split("var cornea")[0], re.M)
    top_level = re.findall(r"^    (\w+): function", client.split("var cornea")[1], re.M)

    assert window_methods == ["state", "minimize", "maximize", "restore", "close", "setTitle"]
    for name in window_methods:
        assert re.search(rf"^  {name}\(", types, re.M), f"cornea.window.{name} is not typed"
    for name in top_level:
        assert re.search(rf"^  {name}[<(]", types, re.M), f"cornea.{name} is not typed"
    assert "CorneaError" in types


def test_every_builtin_action_is_typed() -> None:
    from cornea.core.bridge.bridge import BUILTINS

    types = packaged_types()

    for name in BUILTINS:
        assert re.search(rf"^  {name}: ", types, re.M), f"the action {name} is not typed"


def test_the_events_cornea_sends_are_typed() -> None:
    types = packaged_types()

    for event in ("close-blocked", "drop", "notification-click"):
        assert re.search(rf'^  "?{event}"?: ', types, re.M), f"the event {event} is not typed"


def test_the_npm_package_lists_the_files_it_needs() -> None:
    import json

    package = json.loads((ROOT / "packages" / "cornea-client" / "package.json").read_text("utf-8"))

    for name in package["files"]:
        assert (ROOT / "packages" / "cornea-client" / name).is_file(), name
