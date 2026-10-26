"""Application settings, read from environment variables and the `.env` file.

Only entry points (cli, api) create a Settings object; they pass plain values
(paths, numbers) to the rest of the code, which never reads the config itself.
"""

from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings for the app, each field read from `COACH_<FIELD_NAME>` unless aliased."""

    model_config = SettingsConfigDict(env_prefix="COACH_", env_file=".env")

    data_dir: Path = Path("../data")  # raw zone (data_dir/raw) and databases
    sync_default_days: int = 365  # how far back `coach sync` looks without --since
    sync_delay_s: float = 1.0  # pause between two Garmin downloads
    # Same name as the garminconnect convention, hence no COACH_ prefix.
    garmintokens: Path = Field(default=Path("~/.garminconnect"), validation_alias="GARMINTOKENS")

    @property
    def db_path(self) -> Path:
        """SQLite database: a derived view of data_dir/raw, rebuilt by `coach process`."""
        return self.data_dir / "coach.db"

    @field_validator("data_dir", "garmintokens")
    @classmethod
    def _expand_home(cls, path: Path) -> Path:
        """Turn a leading `~` into the user's home directory (Path does not do it alone)."""
        return path.expanduser()
