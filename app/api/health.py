from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_session
from app.api.errors import error_response, errors
from app.db.session import is_busy_error

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok"]


@router.get("/health", operation_id="health_check", summary="Database connectivity",
            response_model=HealthResponse, responses=errors(500, 503))
def health_check(request: Request, session: Session = Depends(get_session)):
    try:
        # SQLite would silently create a missing file, so check before connecting.
        if request.app.state.settings.database_path.is_file():
            session.execute(text("SELECT id FROM transactions LIMIT 1"))  # deferred read
            return HealthResponse(status="ok")
    except SQLAlchemyError as exc:
        if is_busy_error(exc):
            return error_response(503, "DATABASE_BUSY", "The database is busy; please retry",
                                  headers={"Retry-After": "1"})
    return error_response(503, "DATABASE_UNAVAILABLE", "The database is unavailable")
