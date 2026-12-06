"""Command line entry point (`coach ...`).

Thin layer: read the input, call the code, print the result. No business logic here.
"""

from dataclasses import fields
from datetime import datetime
from pathlib import Path
from typing import Annotated

import typer
import uvicorn
from sqlalchemy.orm import Session

from coach.aero.client import OpenAIChatClient
from coach.analytics.services import profile
from coach.api.main import create_app
from coach.config import Settings
from coach.db.engine import make_engine, upgrade_schema
from coach.domain.models import Lap
from coach.ingestion.process import process
from coach.ingestion.sync import compute_since, sync
from coach.parsing.errors import FitParseError
from coach.parsing.fit_parser import parse_fit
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

    typer.echo("Sync report:")
    typer.echo(f"Imported: {report.imported}")
    typer.echo(f"Already present: {report.already_present}")
    typer.echo(f"Failed: {len(report.failed)} {list(report.failed) if report.failed else ''}")
    if report.rate_limited:
        typer.echo("Stopped by Garmin rate limit: run `coach sync` again later.", err=True)
    if report.rate_limited or report.failed:
        raise typer.Exit(code=1)


@app.command("process")
def process_command(
    rebuild: Annotated[
        bool,
        typer.Option(
            "--rebuild",
            help="Delete the stored runs and process every raw file again (user data is kept).",
        ),
    ] = False,
) -> None:
    """Parse the FIT files of data/raw/ and store the runs in the database (data/coach.db)."""
    settings = Settings()
    engine = make_engine(settings.db_path)
    upgrade_schema(engine)  # creates or updates the tables: no separate setup command
    report = process(RawStore(settings.data_dir / "raw"), engine, rebuild=rebuild)

    typer.echo("Process report:")
    if rebuild:
        typer.echo(f"Deleted before rebuild: {report.deleted}")
    typer.echo(f"Processed: {report.processed}")
    typer.echo(f"Already present: {report.already_present}")
    typer.echo(f"Duplicates: {len(report.duplicates)}")
    for label, original in report.duplicates:
        typer.echo(f"  {label} (same run as {original})")
    typer.echo(f"Failed: {len(report.failed)}")
    for label, reason in report.failed:
        typer.echo(f"  {label}: {reason}")
    if report.failed:
        raise typer.Exit(code=1)


@app.command("profile")
def profile_command(
    hr_max: Annotated[
        int | None,
        typer.Option(
            "--hr-max",
            min=profile.HR_MAX_MIN_BPM,
            max=profile.HR_MAX_MAX_BPM,
            help="Enter your HR max in bpm (it takes priority over the watch value).",
        ),
    ] = None,
    clear_hr_max: Annotated[
        bool,
        typer.Option("--clear-hr-max", help="Forget the entered HR max (watch value again)."),
    ] = False,
) -> None:
    """Show the runner's profile, or change the entered HR max (kept by --rebuild)."""
    if hr_max is not None and clear_hr_max:
        typer.echo("Use either --hr-max or --clear-hr-max, not both.", err=True)
        raise typer.Exit(code=1)

    settings = Settings()
    engine = make_engine(settings.db_path)
    upgrade_schema(engine)  # the profile can be entered before the first process
    with Session(engine) as session, session.begin():  # one transaction, committed on exit
        if hr_max is not None:
            profile.set_hr_max(session, hr_max)
        elif clear_hr_max:
            profile.clear_hr_max(session)
        current = profile.get_hr_max_profile(session)  # state after the change

    if current.entered_bpm is not None:
        typer.echo(f"HR max: {current.entered_bpm} bpm (entered)")
    elif current.latest_watch_bpm is not None:
        typer.echo(
            "HR max: not entered. Each run uses the HR max set in its watch "
            f"(latest: {current.latest_watch_bpm} bpm, on {current.latest_watch_date})."
        )
    else:
        typer.echo("HR max: not entered, and no run has a watch HR max.")


@app.command("serve")
def serve_command(
    port: Annotated[int, typer.Option(help="Port to listen on.")] = 8000,
    host: Annotated[
        str, typer.Option(help="Address to listen on. 0.0.0.0 only inside a Docker container.")
    ] = "127.0.0.1",
) -> None:
    """Start the API for the dashboard, on this machine only (127.0.0.1 by default)."""
    settings = Settings()
    engine = make_engine(settings.db_path)
    upgrade_schema(engine)  # same as process: the API can start before the first process
    # 127.0.0.1 by default: health data must not be reachable from the local network.
    # In Docker, 0.0.0.0 lets the front container reach it; the port is not published.
    aero_client = None
    if settings.aero_enabled:
        aero_client = OpenAIChatClient(
            settings.aero_base_url,
            settings.aero_api_key.get_secret_value(),
            settings.aero_model,
            settings.aero_reasoning_effort,
        )
    uvicorn.run(create_app(engine, aero_client), host=host, port=port)


@app.command("inspect")
def inspect_command(
    fit_file: Annotated[Path, typer.Argument(exists=True, dir_okay=False, help="FIT file.")],
) -> None:
    """Show what the parser extracts from a FIT file (raw SI values; nothing is stored)."""
    try:
        activity = parse_fit(fit_file.read_bytes())
    except FitParseError as e:
        typer.echo(f"Cannot parse {fit_file.name}: {e}", err=True)
        raise typer.Exit(code=1) from e

    # Every field of the dataclass, so a field added to the domain shows up here too.
    # Laps and points have their own sections below.
    typer.echo("ParsedActivity")
    for field in fields(activity):
        if field.name not in ("laps", "records"):
            typer.echo(f"  {field.name:<18} {getattr(activity, field.name)}")
    for name in ("has_hr", "local_date", "iso_year", "iso_week"):
        typer.echo(f"  {name:<18} {getattr(activity, name)}  (computed)")

    typer.echo(f"\nLaps ({len(activity.laps)})")
    names = [field.name for field in fields(Lap)]
    rows = [[str(getattr(lap, name)) for name in names] for lap in activity.laps]
    widths = [len(name) for name in names]  # each column as wide as its longest text
    for row in rows:
        for i, text in enumerate(row):
            widths[i] = max(widths[i], len(text))
    for line in [names, *rows]:
        cells = [text.ljust(width) for text, width in zip(line, widths, strict=True)]
        typer.echo("  " + "  ".join(cells))

    # Counts only, never the points themselves: thousands of lines of health data.
    records = activity.records
    typer.echo(f"\nRecords ({len(records)})")
    typer.echo(f"  {'timer segments':<18} {len({record.timer_segment for record in records})}")
    for name in ("heart_rate", "speed_mps", "distance_m"):
        missing = sum(1 for record in records if getattr(record, name) is None)
        typer.echo(f"  {'no ' + name:<18} {missing}")
