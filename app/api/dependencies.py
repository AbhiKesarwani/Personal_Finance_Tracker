from collections.abc import Iterator

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.db.session import session_scope
from app.services.transactions import TransactionService


def get_session(request: Request) -> Iterator[Session]:
    yield from session_scope(request.app.state.session_factory)


def get_service(request: Request, session: Session = Depends(get_session)) -> TransactionService:
    return TransactionService(session, clock=request.app.state.clock,
                              duplicate_window_seconds=request.app.state.settings.duplicate_window_seconds)
