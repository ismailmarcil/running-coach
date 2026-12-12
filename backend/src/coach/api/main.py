"""HTTP API (FastAPI): composes the analytics services and returns their results as JSON.

No business logic here: parse the request, call `analytics/`, map "not found" to 404
and "invalid" to 422. A route that writes commits the transaction (services never do).
"""

from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from coach.aero.client import ChatClient
from coach.aero.service import AeroAnswer, get_activity_answer, get_progress_ef_answer
from coach.analytics.models import (
    ActivityAnalysis,
    ActivityCard,
    ActivityDetail,
    ActivityLabels,
    ActivityNeighbour,
    EfSeries,
    Label,
    NeighbourDirection,
    SpeedByHrBandResult,
    WeekList,
)
from coach.analytics.science.common.parameters import (
    DEFAULT_PARAMETERS,
    DEFAULT_SPEED_BY_HR_BAND_PARAMETERS,
)
from coach.analytics.services.activities import (
    ActivityNotFoundError,
    default_week_period,
    get_activity_detail,
    get_activity_neighbour,
    list_activity_cards,
    list_week_summaries,
)
from coach.analytics.services.analysis import get_activity_analysis
from coach.analytics.services.labels import UnknownLabelError, list_labels, set_activity_labels
from coach.analytics.services.progress import get_ef_series
from coach.analytics.services.speed_by_hr_band import get_speed_by_hr_band

router = APIRouter(prefix="/api")


def create_app(engine: Engine, aero_client: ChatClient | None = None) -> FastAPI:
    """Build the app around a database engine (a real file for `coach serve`, a test one)
    and the model client of Aero (None: Aero is not configured, its status is "disabled").
    """
    app = FastAPI(title="garmin-coach")
    app.state.engine = engine
    app.state.aero_client = aero_client
    app.include_router(router)
    return app


def get_session(request: Request) -> Iterator[Session]:
    """One Session per request, closed when the response is sent."""
    with Session(request.app.state.engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]

# Label filter (F10) of /activities, /weeks, /analysis/ef and /analysis/speed-by-hr-band:
# `?labels=easy&labels=long&unlabelled=true`.
# A list query parameter needs an explicit Query(); None stands for "no label asked".
LabelsQuery = Annotated[list[str] | None, Query()]


@router.get("/activities")
def list_activities(
    session: SessionDep,
    # `from` is a Python keyword: the parameter gets another name, the URL keeps `from`.
    date_from: Annotated[date, Query(alias="from")],
    date_to: Annotated[date, Query(alias="to")],
    labels: LabelsQuery = None,
    unlabelled: bool = False,
) -> list[ActivityCard]:
    """Cards of the runs between two local dates (both included), newest first.

    Label filter, "or" logic: runs with one of `labels`, or without any if `unlabelled`.
    """
    if date_from > date_to:
        raise HTTPException(status_code=422, detail="'from' must not be after 'to'")
    return list_activity_cards(session, date_from, date_to, labels or (), unlabelled)


@router.get("/activities/{activity_id}")
def get_activity(activity_id: int, session: SessionDep) -> ActivityDetail:
    """One run with its laps."""
    detail = get_activity_detail(session, activity_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Activity not found")
    return detail


@router.get("/activities/{activity_id}/neighbour")
def get_neighbour(
    activity_id: int, direction: NeighbourDirection, session: SessionDep
) -> ActivityNeighbour | None:
    """The run just before (previous) or after (next) a run, by start time; null at either end."""
    try:
        return get_activity_neighbour(session, activity_id, direction)
    except ActivityNotFoundError as e:
        raise HTTPException(status_code=404, detail="Activity not found") from e


@router.put("/activities/{activity_id}/labels")
def put_activity_labels(
    activity_id: int, body: ActivityLabels, session: SessionDep
) -> ActivityLabels:
    """Replace every label of a run (F10); returns the labels now set, in display order."""
    try:
        saved = set_activity_labels(session, activity_id, body.labels)
    except UnknownLabelError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    if saved is None:
        raise HTTPException(status_code=404, detail="Activity not found")
    session.commit()
    return saved


@router.get("/labels")
def get_labels(session: SessionDep) -> list[Label]:
    """The label catalogue (F10), in display order."""
    return list_labels(session)


@router.get("/activities/{activity_id}/analysis")
def get_analysis(activity_id: int, session: SessionDep) -> ActivityAnalysis:
    """EF and decoupling of one run (F9), analysable or not."""
    analysis = get_activity_analysis(session, activity_id, DEFAULT_PARAMETERS)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Activity not found")
    return analysis


@router.get("/analysis/ef")
def list_ef(
    session: SessionDep,
    date_from: Annotated[date, Query(alias="from")],
    date_to: Annotated[date, Query(alias="to")],
    labels: LabelsQuery = None,
    unlabelled: bool = False,
) -> EfSeries:
    """EF of the eligible runs between two local dates (both included), oldest first,
    with the 4-week average and the overall trend (Progress page).

    Label filter as in /activities; it also applies to the runs before the period that
    feed the 4-week average.
    """
    if date_from > date_to:
        raise HTTPException(status_code=422, detail="'from' must not be after 'to'")
    return get_ef_series(session, date_from, date_to, DEFAULT_PARAMETERS, labels or (), unlabelled)


@router.get("/analysis/speed-by-hr-band")
def get_speed_by_hr_band_profile(
    session: SessionDep,
    date_from: Annotated[date, Query(alias="from")],
    date_to: Annotated[date, Query(alias="to")],
    labels: LabelsQuery = None,
    unlabelled: bool = False,
) -> SpeedByHrBandResult:
    """Pace per heart-rate band of the runs between two local dates (both included),
    with one HR max for the whole period (Progress page, science.md §14).

    Label filter as in /activities; without one, every run of the period counts.
    """
    if date_from > date_to:
        raise HTTPException(status_code=422, detail="'from' must not be after 'to'")
    return get_speed_by_hr_band(
        session,
        date_from,
        date_to,
        DEFAULT_SPEED_BY_HR_BAND_PARAMETERS,
        labels or (),
        unlabelled,
    )


@router.get("/aero/progress-ef")
def get_aero_progress_ef(
    request: Request,
    session: SessionDep,
    date_from: Annotated[date, Query(alias="from")],
    date_to: Annotated[date, Query(alias="to")],
    labels: LabelsQuery = None,
    unlabelled: bool = False,
) -> AeroAnswer:
    """Aero's text for the EF card of Progress: same period and filter as /analysis/ef.

    The status is a code ("ok", "not_enough_data", "disabled", "error"); the text is
    given only with "ok". May call the model: a few seconds when the text is not cached.
    """
    if date_from > date_to:
        raise HTTPException(status_code=422, detail="'from' must not be after 'to'")
    answer = get_progress_ef_answer(
        session,
        request.app.state.aero_client,
        date_from,
        date_to,
        DEFAULT_PARAMETERS,
        datetime.now(UTC),
        labels or (),
        unlabelled,
    )
    session.commit()  # a new text was stored in the cache (nothing to write otherwise)
    return answer


@router.get("/aero/activity/{activity_id}")
def get_aero_activity(activity_id: int, request: Request, session: SessionDep) -> AeroAnswer:
    """Aero's text for the Activity page: the run read against the 8 weeks before it.

    The status is a code ("ok", "disabled", "error"); the text is given only with "ok".
    May call the model: a few seconds when the text is not cached.
    """
    answer = get_activity_answer(
        session,
        request.app.state.aero_client,
        activity_id,
        DEFAULT_PARAMETERS,
        datetime.now(UTC),
    )
    if answer is None:
        raise HTTPException(status_code=404, detail="Activity not found")
    session.commit()  # a new text was stored in the cache (nothing to write otherwise)
    return answer


@router.get("/weeks")
def list_weeks(
    session: SessionDep,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    labels: LabelsQuery = None,
    unlabelled: bool = False,
) -> WeekList:
    """Weekly totals with their runs, whole ISO weeks, newest first.

    Without dates: the last 12 weeks. Only `to`: the 12 weeks ending with it.
    Label filter as in /activities: the totals only count the filtered runs.
    """
    today = date.today()  # the machine's local date: the app runs where the user is
    date_to = date_to or today
    date_from = date_from or default_week_period(date_to)[0]
    if date_from > date_to:
        raise HTTPException(status_code=422, detail="'from' must not be after 'to'")
    return list_week_summaries(session, date_from, date_to, today, labels or (), unlabelled)
