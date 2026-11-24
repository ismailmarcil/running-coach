"""Application settings, read from environment variables and the `.env` file.

Only entry points (cli, api) create a Settings object; they pass plain values
(paths, numbers) to the rest of the code, which never reads the config itself.
"""

from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings for the app, each field read from `COACH_<FIELD_NAME>` unless aliased."""

    model_config = SettingsConfigDict(env_prefix="COACH_", env_file=".env")

    data_dir: Path = Path("../data")  # raw zone (data_dir/raw) and databases
    sync_default_days: int = 365  # how far back `coach sync` looks without --since
    sync_delay_s: float = 1.0  # pause between two Garmin downloads
    # Same name as the garminconnect convention, hence no COACH_ prefix.
    garmintokens: Path = Field(default=Path("~/.garminconnect"), validation_alias="GARMINTOKENS")
    # Aero, the coach: an OpenAI-format API (Ollama: http://localhost:11434/v1 and any key,
    # "ollama" for example). AERO_ names, without the COACH_ prefix: they are about the
    # model, not the app. SecretStr: the key is shown as "**********" if Settings is printed.
    aero_base_url: str = Field(
        default="https://api.groq.com/openai/v1", validation_alias="AERO_BASE_URL"
    )
    aero_api_key: SecretStr = Field(default=SecretStr(""), validation_alias="AERO_API_KEY")
    aero_model: str = Field(default="openai/gpt-oss-120b", validation_alias="AERO_MODEL")
    # How hard a reasoning model thinks before answering (low, medium, high). Empty: the
    # parameter is not sent, for providers or models that refuse it (Ollama for example).
    aero_reasoning_effort: str = Field(default="high", validation_alias="AERO_REASONING_EFFORT")

    @property
    def db_path(self) -> Path:
        """SQLite database: a derived view of data_dir/raw, rebuilt by `coach process`."""
        return self.data_dir / "coach.db"

    @property
    def aero_enabled(self) -> bool:
        """Aero is on only with both an address and a key; otherwise its status is "disabled"."""
        return bool(self.aero_base_url) and bool(self.aero_api_key.get_secret_value())

    @field_validator("data_dir", "garmintokens")
    @classmethod
    def _expand_home(cls, path: Path) -> Path:
        """Turn a leading `~` into the user's home directory (Path does not do it alone)."""
        return path.expanduser()
