"""Raw zone on disk (data/raw/): the immutable source of truth.

Layout: <root>/<source>/fit/<external_id>.fit and <root>/<source>/json/<external_id>.json.
"""

import json
import os
from pathlib import Path

from coach.sources.contract import ActivityRef


class RawStore:
    """Reads and writes raw activity files (.fit) under a root directory."""

    def __init__(self, root: Path) -> None:
        self._root = root

    def exists(self, ref: ActivityRef) -> bool:
        """True if the activity is fully synced: the FIT is always written last."""
        return self._fit_path(ref).exists()

    def save(self, ref: ActivityRef, fit_bytes: bytes) -> None:
        """Write the summary JSON (if any), then the FIT. Never overwrites a FIT."""
        if self.exists(ref):
            raise FileExistsError(f"Raw FIT already stored for {ref.source}/{ref.external_id}")
        if ref.summary is not None:
            summary_bytes = json.dumps(ref.summary, ensure_ascii=False, indent=2).encode("utf-8")
            _write_atomic(self._json_path(ref), summary_bytes)
        _write_atomic(self._fit_path(ref), fit_bytes)

    def _fit_path(self, ref: ActivityRef) -> Path:
        """on lui donne un ActivityRef et il nous rend le path ou le fit doit etre stocké"""
        return self._root / ref.source / "fit" / f"{ref.external_id}.fit"

    def _json_path(self, ref: ActivityRef) -> Path:
        return self._root / ref.source / "json" / f"{ref.external_id}.json"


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
