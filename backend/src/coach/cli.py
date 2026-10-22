"""Command line entry point (`coach ...`).

Thin layer: read the input, call the code, print the result. No business logic here.
"""

from datetime import datetime
from typing import Annotated

import typer

from coach.config import Settings
from coach.ingestion.sync import compute_since, sync
from coach.sources.errors import SourceAuthError, SourceRateLimitError
from coach.sources.garmin_connect import GarminConnectSource, login, resume_session
from coach.storage.raw_store import RawStore

app = typer.Typer(help="Local running coach.", no_args_is_help=True)


@app.command("login")
def login_command() -> None:
    """Log in to Garmin Connect and save the tokens (the password is never stored)."""
    settings = Settings()
    email = typer.prompt("Email")
    password = typer.prompt("Password", hide_input=True)
    try:
        login(email, password, lambda: typer.prompt("MFA code"), settings.garmintokens)
    except SourceAuthError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(code=1) from e
    typer.echo(f"Logged in. Tokens saved in {settings.garmintokens}")


@app.command("sync")
def sync_command(
    since: Annotated[
        datetime | None,
        typer.Option(formats=["%Y-%m-%d"], help="Start date (YYYY-MM-DD)."),
    ] = None,
) -> None:
    """Download new running activities from Garmin Connect into data/raw/."""
    settings = Settings()
    try:
        source = GarminConnectSource(resume_session(settings.garmintokens))
        start = compute_since(since.date() if since else None, settings.sync_default_days)
        report = sync(source, RawStore(settings.data_dir / "raw"), start, settings.sync_delay_s)
    except (SourceAuthError, SourceRateLimitError) as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(code=1) from e

    typer.echo(f"Imported: {report.imported}")
    typer.echo(f"Already present: {report.already_present}")
    typer.echo(f"Failed: {len(report.failed)} {list(report.failed) if report.failed else ''}")
    if report.rate_limited:
        typer.echo("Stopped by Garmin rate limit: run `coach sync` again later.", err=True)
    if report.rate_limited or report.failed:
        raise typer.Exit(code=1)
