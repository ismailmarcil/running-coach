"""SQLite tables (SQLAlchemy ORM): the shape of what `coach process` stores.

The activities, laps and records tables are a derived view of data/raw/: rebuilt at any time.
user_profile and activity_annotations hold user data, labels the label catalogue,
aero_answers the texts of the coach: they survive a rebuild.
Each class is a table, each attribute a column, each instance a row.
"""

from datetime import UTC, date, datetime

from sqlalchemy import CheckConstraint, DateTime, Dialect, ForeignKey, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator


class UTCDateTime(TypeDecorator[datetime]):
    """Column type for aware UTC datetimes.

    SQLite has no timezone support: the standard DateTime would read back a naive datetime.
    Stored as naive UTC, tagged with UTC again when read.
    """

    impl = DateTime
    cache_ok = True  # stateless type: SQLAlchemy may cache the SQL that uses it

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        """Python -> database."""
        if value is None:
            return None
        if value.utcoffset() is None:
            raise ValueError("UTCDateTime only accepts timezone-aware datetimes")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        """Database -> Python."""
        return None if value is None else value.replace(tzinfo=UTC)


class Base(DeclarativeBase):
    """Parent of every table: Base.metadata lists them all (used by Alembic and the tests)."""


class ActivityRow(Base):
    """One run. Identified in a stable way by (source, external_id), which points to raw/."""

    __tablename__ = "activities"
    __table_args__ = (UniqueConstraint("source", "external_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)  # may change after a rebuild
    source: Mapped[str]
    external_id: Mapped[str]
    sha256: Mapped[str] = mapped_column(unique=True)  # dedup fallback when no serial number
    device_serial: Mapped[int | None]  # with time_created: same run arrived from two sources
    time_created: Mapped[datetime] = mapped_column(UTCDateTime)
    sport: Mapped[str]
    sub_sport: Mapped[str | None]
    name: Mapped[str | None]  # raw activityName from the Garmin JSON; display title is computed
    start_time_utc: Mapped[datetime] = mapped_column(UTCDateTime)
    start_time_local: Mapped[datetime]  # naive wall-clock time: standard DateTime on purpose

    # Aggregation keys, computed once at processing time from start_time_local.
    local_date: Mapped[date] = mapped_column(index=True)
    iso_year: Mapped[int]
    iso_week: Mapped[int]
    year: Mapped[int]
    month: Mapped[int]

    distance_m: Mapped[float]
    timer_time_s: Mapped[float]
    elapsed_time_s: Mapped[float]
    avg_speed_mps: Mapped[float | None]
    avg_hr: Mapped[int | None]
    max_hr: Mapped[int | None]
    watch_hr_max: Mapped[int | None]  # HR max set in the watch that day (not this run's max)
    # Elevation gain and loss of the whole run, corrected by Garmin (summary JSON). None
    # without a summary or without correction, never 0: an unknown grade is not a flat run.
    elevation_gain_m: Mapped[float | None]
    elevation_loss_m: Mapped[float | None]

    laps: Mapped[list["LapRow"]] = relationship(
        back_populates="activity", cascade="all, delete-orphan", order_by="LapRow.lap_index"
    )
    # Written with the activity; never loaded unless an analysis asks for them.
    records: Mapped[list["RecordRow"]] = relationship(
        cascade="all, delete-orphan", order_by="RecordRow.record_index"
    )


class LapRow(Base):
    """One lap of an activity, as recorded by the watch."""

    __tablename__ = "laps"
    __table_args__ = (UniqueConstraint("activity_id", "lap_index"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id", ondelete="CASCADE"))
    lap_index: Mapped[int]  # 1-based
    start_time_utc: Mapped[datetime] = mapped_column(UTCDateTime)
    end_time_utc: Mapped[datetime] = mapped_column(UTCDateTime)
    distance_m: Mapped[float]
    timer_time_s: Mapped[float]
    elapsed_time_s: Mapped[float]
    avg_speed_mps: Mapped[float | None]
    avg_hr: Mapped[int | None]
    max_hr: Mapped[int | None]
    trigger: Mapped[str | None]

    activity: Mapped[ActivityRow] = relationship(back_populates="laps")


class RecordRow(Base):
    """One point of an activity, as found in the FIT: no cleaning (done by the analyses).

    No id of its own: a point is identified by its activity and its rank. Deleted with its
    activity by the database itself (ON DELETE CASCADE), as a rebuild deletes in bulk.
    """

    __tablename__ = "records"

    activity_id: Mapped[int] = mapped_column(
        ForeignKey("activities.id", ondelete="CASCADE"), primary_key=True
    )
    record_index: Mapped[int] = mapped_column(primary_key=True)  # 1-based, in time order
    lap_index: Mapped[int | None]  # rank of the lap in the activity, not a foreign key
    time_utc: Mapped[datetime] = mapped_column(UTCDateTime)
    timer_segment: Mapped[int]  # 1-based: number of timer starts at or before the point
    heart_rate: Mapped[int | None]
    speed_mps: Mapped[float | None]
    distance_m: Mapped[float | None]  # cumulative from the start


class UserProfileRow(Base):
    """What the user entered about themselves (F9). User data: never emptied by a rebuild.

    A single row (id = 1): there is one runner. A missing row means nothing was entered.
    """

    __tablename__ = "user_profile"
    __table_args__ = (CheckConstraint("id = 1", name="single_row"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    hr_max: Mapped[int | None]  # bpm; None = not entered (the watch value of each run applies)


class LabelRow(Base):
    """One label of the catalogue (F10, science.md §3). Filled by migration 0004."""

    __tablename__ = "labels"

    code: Mapped[str] = mapped_column(primary_key=True)  # "easy", "intervals"...
    family: Mapped[str]  # a LabelFamily value, converted when read
    display_order: Mapped[int]  # order in the menus and in the labels of a run


class ActivityAnnotationRow(Base):
    """One label set on one run (F10). User data: never emptied by a rebuild.

    Linked to activities by (source, external_id), never by id: ids change after a
    rebuild. No foreign key to activities, which are deleted and recreated by a rebuild.
    """

    __tablename__ = "activity_annotations"

    # The three columns together are the primary key: a label is set at most once per run.
    source: Mapped[str] = mapped_column(primary_key=True)
    external_id: Mapped[str] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(ForeignKey("labels.code"), primary_key=True)


class AeroAnswerRow(Base):
    """One text of the coach (Aero), cached by the fingerprint of what produced it.

    The key is a hash of the context, the prompt version and the model: a new run, label
    or prompt changes the key, and the text is written again. Old rows are never read
    again and stay (no cleanup in V1). Not emptied by a rebuild: a context with the same
    content, ids included, gives the same key and still matches its text.
    """

    __tablename__ = "aero_answers"

    key: Mapped[str] = mapped_column(primary_key=True)  # sha256, 64 hex characters
    prompt_version: Mapped[str]  # also in the key; stored to see what wrote the text
    model: Mapped[str]
    headline: Mapped[str]
    answer: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
