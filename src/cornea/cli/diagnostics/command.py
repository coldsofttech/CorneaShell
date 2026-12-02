"""``cornea diagnostics``: write a bundle of versions, checks and recent logs for a bug report."""

from pathlib import Path
from typing import Annotated

import typer

from cornea.cli import output
from cornea.cli.commands import app, epilog


@app.command(epilog=epilog("diagnostics"))
def diagnostics(
    output_path: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            help="Where to write the zip (default: the log folder).",
            dir_okay=False,
        ),
    ] = None,
    log_file: Annotated[
        Path | None,
        typer.Option("--log-file", help="The log to take the end of (default: debug mode's log)."),
    ] = None,
) -> None:
    """Write a bundle to attach to a bug report (versions, doctor results, recent log)."""
    from cornea.core.diagnostics import write_bundle

    try:
        written = write_bundle(output_path, log_file=log_file)
    except OSError as exc:
        output.console.print(f"[red]Could not write the bundle:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    output.console.print(f"Wrote {written}")
    output.console.print(
        "It holds no tokens, cookies, error messages or page data. Read it before you share it."
    )
