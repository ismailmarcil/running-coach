"""HTTP API (FastAPI): composes the analytics services and returns their results as JSON.

No business logic here: parse the request, call `analytics/`, map "not found" to 404.
"""

from collections.abc import Iterator
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from coach.analytics.activities import (
    default_week_period,
    get_activity_detail,
    list_activity_cards,
    list_week_summaries,
)
from coach.analytics.models import ActivityCard, ActivityDetail, WeekList

router = APIRouter(prefix="/api")


def create_app(engine: Engine) -> FastAPI:
    """Build the app around a database engine (a real file for `coach serve`, a test one)."""
    app = FastAPI(title="garmin-coach")
    app.state.engine = engine
    app.include_router(router)
    return app


def get_session(request: Request) -> Iterator[Session]:
    """One Session per request, closed when the response is sent."""
    with Session(request.app.state.engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


@router.get("/activities")
def list_activities(
    session: SessionDep,
    # `from` is a Python keyword: the parameter gets another name, the URL keeps `from`.
    date_from: Annotated[date, Query(alias="from")],
    date_to: Annotated[date, Query(alias="to")],
) -> list[ActivityCard]:
    """Cards of the runs between two local dates (both included), newest first."""
    if date_from > date_to:
        raise HTTPException(status_code=422, detail="'from' must not be after 'to'")
    return list_activity_cards(session, date_from, date_to)


@router.get("/activities/{activity_id}")
def get_activity(activity_id: int, session: SessionDep) -> ActivityDetail:
    """One run with its laps."""
    detail = get_activity_detail(session, activity_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Activity not found")
    return detail


@router.get("/weeks")
def list_weeks(
    session: SessionDep,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
) -> WeekList:
    """Weekly totals with their runs, whole ISO weeks, newest first.

    Without dates: the last 12 weeks. Only `to`: the 12 weeks ending with it.
    """
    today = date.today()  # the machine's local date: the app runs where the user is
    date_to = date_to or today
    date_from = date_from or default_week_period(date_to)[0]
    if date_from > date_to:
        raise HTTPException(status_code=422, detail="'from' must not be after 'to'")
    return list_week_summaries(session, date_from, date_to, today)
