"""Raw zone on disk (data/raw/): the immutable source of truth.

Layout: <root>/<source>/fit/<external_id>.fit and <root>/<source>/json/<external_id>.json.
"""

import json
import os
from pathlib import Path
from typing import Any

from coach.sources.contract import ActivityRef


class RawStore:
    """Reads and writes raw activity files (.fit) under a root directory."""

    def __init__(self, root: Path) -> None:
        self._root = root

    # ---- write side (coach sync) ----

    def exists(self, ref: ActivityRef) -> bool:
        """True if the activity is fully synced: the FIT is always written last."""
        return self._fit_path(ref.source, ref.external_id).exists()

    def save(self, ref: ActivityRef, fit_bytes: bytes) -> None:
        """Write the summary JSON (if any), then the FIT. Never overwrites a FIT."""
        if self.exists(ref):
            raise FileExistsError(f"Raw FIT already stored for {ref.source}/{ref.external_id}")
        if ref.summary is not None:
            summary_bytes = json.dumps(ref.summary, ensure_ascii=False, indent=2).encode("utf-8")
            _write_atomic(self._json_path(ref.source, ref.external_id), summary_bytes)
        _write_atomic(self._fit_path(ref.source, ref.external_id), fit_bytes)

    # ---- read side (coach process) ----

    def list_fit_files(self) -> list[tuple[str, str]]:
        """(source, external_id) of every stored FIT, all sources together, sorted."""
        fit_paths = self._root.glob("*/fit/*.fit")  # <root>/<source>/fit/<external_id>.fit
        return sorted((path.parent.parent.name, path.stem) for path in fit_paths)

    def read_fit(self, source: str, external_id: str) -> bytes:
        return self._fit_path(source, external_id).read_bytes()

    def read_summary(self, source: str, external_id: str) -> dict[str, Any] | None:
        """The summary JSON saved next to the FIT, or None (only Garmin provides one)."""
        path = self._json_path(source, external_id)
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    # ---- layout ----

    def _fit_path(self, source: str, external_id: str) -> Path:
        """Where the FIT of an activity is (or will be) stored."""
        return self._root / source / "fit" / f"{external_id}.fit"

    def _json_path(self, source: str, external_id: str) -> Path:
        return self._root / source / "json" / f"{external_id}.json"


def _write_atomic(path: Path, data: bytes) -> None:
    """Write to a temp file in the same directory, then rename: the target is never partial."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(path.name + ".tmp")
    try:
        with open(tmp_path, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise
