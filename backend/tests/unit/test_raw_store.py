"""Unit tests for RawStore: layout on disk, write order, immutability, atomic writes.

Every test writes into pytest's `tmp_path` (a fresh empty directory), never into data/.
"""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from coach.sources.contract import ActivityRef
from coach.storage.raw_store import RawStore

FAKE_FIT_BYTES = b".FIT fake content"  # RawStore never parses, any bytes will do


def make_ref(summary: dict | None = None) -> ActivityRef:
    """Build a Garmin-like ActivityRef with a fixed id and start time."""
    return ActivityRef(
        source="garmin",
        external_id="12345",
        start_time=datetime(2026, 10, 20, 7, 30, tzinfo=UTC),
        summary=summary,
    )


def test_save_writes_fit_and_json_at_expected_paths(tmp_path: Path) -> None:
    store = RawStore(tmp_path)
    summary = {"activityId": 12345, "activityName": "Séance fractionné"}

    store.save(make_ref(summary), FAKE_FIT_BYTES)

    assert (tmp_path / "garmin" / "fit" / "12345.fit").read_bytes() == FAKE_FIT_BYTES
    saved_json = (tmp_path / "garmin" / "json" / "12345.json").read_text(encoding="utf-8")
    assert json.loads(saved_json) == summary


def test_exists_is_false_before_save_and_true_after(tmp_path: Path) -> None:
    store = RawStore(tmp_path)
    ref = make_ref()

    assert not store.exists(ref)
    store.save(ref, FAKE_FIT_BYTES)
    assert store.exists(ref)


def test_save_without_summary_writes_no_json(tmp_path: Path) -> None:
    store = RawStore(tmp_path)

    store.save(make_ref(summary=None), FAKE_FIT_BYTES)

    assert not (tmp_path / "garmin" / "json").exists()


def test_save_refuses_to_overwrite_an_existing_fit(tmp_path: Path) -> None:
    store = RawStore(tmp_path)
    ref = make_ref()
    store.save(ref, FAKE_FIT_BYTES)

    with pytest.raises(FileExistsError):
        store.save(ref, b"other content")

    # The raw zone is immutable: the original bytes are untouched.
    assert (tmp_path / "garmin" / "fit" / "12345.fit").read_bytes() == FAKE_FIT_BYTES


def test_failed_fit_write_leaves_no_fit_and_no_temp_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulates a crash (or Ctrl+C) during the final rename of the FIT."""
    store = RawStore(tmp_path)
    ref = make_ref(summary={"activityId": 12345})
    real_replace = os.replace

    def replace_failing_on_fit(src: Path, dst: Path) -> None:
        if str(dst).endswith(".fit"):
            raise OSError("simulated crash")
        real_replace(src, dst)

    # monkeypatch swaps os.replace for this test only, and restores it afterwards.
    monkeypatch.setattr(os, "replace", replace_failing_on_fit)

    with pytest.raises(OSError, match="simulated crash"):
        store.save(ref, FAKE_FIT_BYTES)

    assert not store.exists(ref)  # the activity will be downloaded again next sync
    assert list(tmp_path.rglob("*.tmp")) == []


# ---- read side (coach process) ----


def test_list_fit_files_returns_every_source_sorted_and_ignores_temp_files(
    tmp_path: Path,
) -> None:
    store = RawStore(tmp_path)
    store.save(make_ref(), FAKE_FIT_BYTES)  # garmin/12345
    other = ActivityRef(source="demo", external_id="7", start_time=datetime(2026, 1, 1, tzinfo=UTC))
    store.save(other, FAKE_FIT_BYTES)
    (tmp_path / "garmin" / "fit" / "999.fit.tmp").write_bytes(b"interrupted write")

    assert store.list_fit_files() == [("demo", "7"), ("garmin", "12345")]


def test_list_fit_files_on_missing_root_is_empty(tmp_path: Path) -> None:
    assert RawStore(tmp_path / "does_not_exist").list_fit_files() == []


def test_read_fit_returns_the_saved_bytes(tmp_path: Path) -> None:
    store = RawStore(tmp_path)
    store.save(make_ref(), FAKE_FIT_BYTES)

    assert store.read_fit("garmin", "12345") == FAKE_FIT_BYTES


def test_read_summary_returns_the_saved_json(tmp_path: Path) -> None:
    store = RawStore(tmp_path)
    store.save(make_ref(summary={"activityName": "Séance fractionné"}), FAKE_FIT_BYTES)

    assert store.read_summary("garmin", "12345") == {"activityName": "Séance fractionné"}


def test_read_summary_without_json_is_none(tmp_path: Path) -> None:
    store = RawStore(tmp_path)
    store.save(make_ref(summary=None), FAKE_FIT_BYTES)

    assert store.read_summary("garmin", "12345") is None
