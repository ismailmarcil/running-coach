"""Unit tests for the CLI: what is printed and the exit code.

The CLI is a thin layer, so the code it calls (login, resume_session, sync) is replaced
by fakes with `monkeypatch`: these tests check only the CLI's own job, with no network.
"""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from coach import cli
from coach.domain.models import ParsedActivity, Record
from coach.ingestion.sync import SyncReport
from coach.parsing.fit_parser import parse_fit
from coach.sources.errors import SourceAuthError

runner = CliRunner()  # runs a command in-process and captures its output and exit code
FIXTURES_DIR = Path(__file__).parent.parent / "fixtures"


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Point the settings at tmp_path, so no test touches the real data/ or tokens."""
    monkeypatch.setenv("COACH_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("GARMINTOKENS", str(tmp_path / "tokens"))
    monkeypatch.setenv("COACH_SYNC_DELAY_S", "0")


def fake_sync_returning(report: SyncReport, calls: list[dict[str, Any]] | None = None):
    """Build a replacement for `sync` that returns `report` and records its arguments."""

    def fake_sync(source: Any, store: Any, since: datetime, delay_s: float) -> SyncReport:
        if calls is not None:
            calls.append({"since": since, "delay_s": delay_s})
        return report

    return fake_sync


def use_fake_garmin(monkeypatch: pytest.MonkeyPatch) -> None:
    """Skip the real Garmin session and source: `sync` is faked anyway."""
    monkeypatch.setattr(cli, "resume_session", lambda tokenstore: object())
    monkeypatch.setattr(cli, "GarminConnectSource", lambda garmin: object())


# ---- coach sync ----


def test_sync_without_session_suggests_login_and_exits_with_1(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Spec: missing or invalid tokens -> message pointing to `coach login`, exit code != 0."""

    def no_session(tokenstore: Path) -> None:
        raise SourceAuthError("No valid Garmin session, run `coach login`")

    monkeypatch.setattr(cli, "resume_session", no_session)

    result = runner.invoke(cli.app, ["sync"])

    assert result.exit_code == 1
    assert "coach login" in result.output


def test_sync_prints_the_report_and_exits_with_0(monkeypatch: pytest.MonkeyPatch) -> None:
    use_fake_garmin(monkeypatch)
    report = SyncReport(imported=3, already_present=5, failed=(), rate_limited=False)
    monkeypatch.setattr(cli, "sync", fake_sync_returning(report))

    result = runner.invoke(cli.app, ["sync"])

    assert result.exit_code == 0
    assert "Imported: 3" in result.output
    assert "Already present: 5" in result.output
    assert "Failed: 0" in result.output


def test_sync_stopped_by_rate_limit_prints_partial_report_and_exits_with_1(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_fake_garmin(monkeypatch)
    report = SyncReport(imported=1, already_present=0, failed=(), rate_limited=True)
    monkeypatch.setattr(cli, "sync", fake_sync_returning(report))

    result = runner.invoke(cli.app, ["sync"])

    assert result.exit_code == 1
    assert "Imported: 1" in result.output
    assert "rate limit" in result.output


def test_sync_with_failed_activities_lists_their_ids_and_exits_with_1(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_fake_garmin(monkeypatch)
    report = SyncReport(imported=2, already_present=0, failed=("42",), rate_limited=False)
    monkeypatch.setattr(cli, "sync", fake_sync_returning(report))

    result = runner.invoke(cli.app, ["sync"])

    assert result.exit_code == 1
    assert "Failed: 1" in result.output
    assert "42" in result.output


def test_sync_passes_since_option_and_delay_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    use_fake_garmin(monkeypatch)
    calls: list[dict[str, Any]] = []
    report = SyncReport(imported=0, already_present=0, failed=(), rate_limited=False)
    monkeypatch.setattr(cli, "sync", fake_sync_returning(report, calls))

    runner.invoke(cli.app, ["sync", "--since", "2026-03-15"])

    assert calls == [{"since": datetime(2026, 3, 15, tzinfo=UTC), "delay_s": 0.0}]


def test_sync_rejects_a_badly_formatted_date() -> None:
    result = runner.invoke(cli.app, ["sync", "--since", "15/03/2026"])

    assert result.exit_code != 0


# ---- coach login ----


def test_login_success_never_prints_the_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "login", lambda email, password, prompt_mfa, tokenstore: None)

    result = runner.invoke(cli.app, ["login"], input="me@example.com\nsecret-password\n")

    assert result.exit_code == 0
    assert "Logged in" in result.output
    assert "secret-password" not in result.output  # typed with hide_input, never echoed


def test_login_rejected_exits_with_1(monkeypatch: pytest.MonkeyPatch) -> None:
    def rejected_login(email: str, password: str, prompt_mfa: Any, tokenstore: Path) -> None:
        raise SourceAuthError("Garmin rejected the credentials or MFA code")

    monkeypatch.setattr(cli, "login", rejected_login)

    result = runner.invoke(cli.app, ["login"], input="me@example.com\nwrong\n")

    assert result.exit_code == 1
    assert "rejected" in result.output


# ---- coach inspect ----


def test_inspect_prints_activity_fields_and_laps() -> None:
    result = runner.invoke(cli.app, ["inspect", str(FIXTURES_DIR / "23012624490.fit")])

    assert result.exit_code == 0
    assert "distance_m" in result.output
    assert "4999.09" in result.output
    assert "2026-05-25 22:10:27" in result.output  # local start time (Morocco, UTC+1)
    assert "Laps (5)" in result.output


def test_inspect_prints_point_counts_never_the_points() -> None:
    """Spec (step 3a): counts of points, segments and skipped points; no list of points."""
    result = runner.invoke(cli.app, ["inspect", str(FIXTURES_DIR / "24725700236.fit")])

    assert result.exit_code == 0
    lines = [" ".join(line.split()) for line in result.output.splitlines()]  # spaces squeezed
    assert "Records (1756)" in lines
    assert "timer segments 7" in lines
    assert "no heart_rate 0" in lines
    assert "skipped_records 0" in lines
    assert "Record(" not in result.output
    assert len(lines) < 60  # summary + 17 laps + counts, not 1756 points


def test_inspect_counts_the_missing_values(monkeypatch: pytest.MonkeyPatch) -> None:
    """No fixture has a missing value: the parser is wrapped to return such points."""
    fit_file = FIXTURES_DIR / "23012624490.fit"
    real = parse_fit(fit_file.read_bytes())
    start = real.start_time_utc
    points = (
        Record(1, 1, start, 1, heart_rate=None, speed_mps=3.0, distance_m=None),
        Record(2, 1, start, 2, heart_rate=None, speed_mps=None, distance_m=10.0),
        Record(3, 1, start, 2, heart_rate=150, speed_mps=3.0, distance_m=20.0),
    )

    def parse_fit_with_gaps(data: bytes) -> ParsedActivity:
        return replace(real, records=points, skipped_records=4)

    monkeypatch.setattr(cli, "parse_fit", parse_fit_with_gaps)

    result = runner.invoke(cli.app, ["inspect", str(fit_file)])

    lines = [" ".join(line.split()) for line in result.output.splitlines()]
    assert "Records (3)" in lines
    assert "timer segments 2" in lines
    assert "no heart_rate 2" in lines
    assert "no speed_mps 1" in lines
    assert "no distance_m 1" in lines
    assert "skipped_records 4" in lines


def test_inspect_invalid_file_exits_with_1(tmp_path: Path) -> None:
    bad_file = tmp_path / "bad.fit"
    bad_file.write_bytes(b"not a FIT file")

    result = runner.invoke(cli.app, ["inspect", str(bad_file)])

    assert result.exit_code == 1
    assert "Cannot parse bad.fit" in result.output


def test_inspect_missing_file_is_rejected(tmp_path: Path) -> None:
    result = runner.invoke(cli.app, ["inspect", str(tmp_path / "missing.fit")])

    assert result.exit_code != 0


# ---- coach process ----


def copy_fixture_to_raw(tmp_path: Path, activity_id: str) -> None:
    """Put a real fixture in the raw zone pointed at by COACH_DATA_DIR (see isolated_settings)."""
    fit_dir = tmp_path / "data" / "raw" / "garmin" / "fit"
    fit_dir.mkdir(parents=True, exist_ok=True)
    (fit_dir / f"{activity_id}.fit").write_bytes((FIXTURES_DIR / f"{activity_id}.fit").read_bytes())


def test_process_creates_the_database_and_prints_the_report(tmp_path: Path) -> None:
    """Real run, no fake: also checks that the Alembic migrations create the tables."""
    copy_fixture_to_raw(tmp_path, "21405677361")
    copy_fixture_to_raw(tmp_path, "23012624490")

    result = runner.invoke(cli.app, ["process"])

    assert result.exit_code == 0
    assert "Processed: 2" in result.output
    assert "Failed: 0" in result.output
    assert "Deleted" not in result.output  # only shown with --rebuild
    assert (tmp_path / "data" / "coach.db").exists()


def test_second_process_reports_already_present(tmp_path: Path) -> None:
    copy_fixture_to_raw(tmp_path, "21405677361")
    runner.invoke(cli.app, ["process"])

    result = runner.invoke(cli.app, ["process"])

    assert result.exit_code == 0
    assert "Processed: 0" in result.output
    assert "Already present: 1" in result.output


def test_process_rebuild_processes_every_file_again(tmp_path: Path) -> None:
    copy_fixture_to_raw(tmp_path, "21405677361")
    runner.invoke(cli.app, ["process"])

    result = runner.invoke(cli.app, ["process", "--rebuild"])

    assert result.exit_code == 0
    assert "Deleted before rebuild: 1" in result.output
    assert "Processed: 1" in result.output
    assert "Already present: 0" in result.output


def test_process_with_unreadable_file_lists_it_and_exits_with_1(tmp_path: Path) -> None:
    copy_fixture_to_raw(tmp_path, "21405677361")
    (tmp_path / "data" / "raw" / "garmin" / "fit" / "broken.fit").write_bytes(b"not a FIT")

    result = runner.invoke(cli.app, ["process"])

    assert result.exit_code == 1
    assert "Processed: 1" in result.output
    assert "garmin/broken" in result.output


# ---- coach profile ----


def test_profile_without_anything_entered_or_processed() -> None:
    result = runner.invoke(cli.app, ["profile"])

    assert result.exit_code == 0
    assert "not entered, and no run has a watch HR max" in result.output


def test_profile_without_entered_value_shows_the_latest_watch_value(tmp_path: Path) -> None:
    copy_fixture_to_raw(tmp_path, "23012624490")
    runner.invoke(cli.app, ["process"])

    result = runner.invoke(cli.app, ["profile"])

    assert result.exit_code == 0
    assert "not entered" in result.output
    assert "latest:" in result.output
    assert "2026-05-25" in result.output  # local date of the fixture run


def test_profile_hr_max_is_stored_and_shown_as_entered() -> None:
    result = runner.invoke(cli.app, ["profile", "--hr-max", "182"])

    assert result.exit_code == 0
    assert "HR max: 182 bpm (entered)" in result.output
    assert "182 bpm (entered)" in runner.invoke(cli.app, ["profile"]).output  # persisted


def test_profile_clear_hr_max_forgets_the_value() -> None:
    runner.invoke(cli.app, ["profile", "--hr-max", "182"])

    result = runner.invoke(cli.app, ["profile", "--clear-hr-max"])

    assert result.exit_code == 0
    assert "not entered" in result.output


@pytest.mark.parametrize("value", ["99", "231", "abc"])
def test_profile_refuses_an_invalid_hr_max(value: str) -> None:
    result = runner.invoke(cli.app, ["profile", "--hr-max", value])

    assert result.exit_code != 0
    assert "not entered" in runner.invoke(cli.app, ["profile"]).output  # nothing stored


def test_profile_refuses_hr_max_and_clear_together() -> None:
    result = runner.invoke(cli.app, ["profile", "--hr-max", "182", "--clear-hr-max"])

    assert result.exit_code == 1
    assert "not both" in result.output


# ---- coach serve ----


def test_serve_listens_on_localhost_only_and_creates_the_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """uvicorn is replaced by a fake: no real server, we only check what it receives."""
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(cli.uvicorn, "run", lambda app, **kwargs: calls.append(kwargs))

    result = runner.invoke(cli.app, ["serve", "--port", "8765"])

    assert result.exit_code == 0
    assert calls == [{"host": "127.0.0.1", "port": 8765}]
    assert (tmp_path / "data" / "coach.db").exists()


def test_serve_passes_the_host_option_to_uvicorn(monkeypatch: pytest.MonkeyPatch) -> None:
    """--host 0.0.0.0 is what the Docker container uses (its port is not published)."""
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(cli.uvicorn, "run", lambda app, **kwargs: calls.append(kwargs))

    result = runner.invoke(cli.app, ["serve", "--host", "0.0.0.0"])

    assert result.exit_code == 0
    assert calls == [{"host": "0.0.0.0", "port": 8000}]
