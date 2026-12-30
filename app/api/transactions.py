"""HTTP routes. Synchronous, so FastAPI runs them in its threadpool."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.orm import Session

from app.api.dependencies import get_service, get_session
from app.api.errors import errors
from app.core.validation import MAX_ID
from app.schemas.summary import MonthlySummaryResponse
from app.schemas.transactions import (ReclassifyRequest, TransactionCreateRequest,
                                      TransactionResponse, TransactionType)
from app.services.summary import get_summary as build_summary
from app.services.transactions import TransactionService

router = APIRouter(prefix="/transactions", tags=["transactions"])

Service = Annotated[TransactionService, Depends(get_service)]
TransactionId = Annotated[int, Path(ge=1, le=MAX_ID)]
Month = Annotated[str | None, Query(pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$",
                                    description="UTC month, YYYY-MM", examples=["2026-12"])]


def _response(result) -> TransactionResponse:
    return TransactionResponse.model_validate(result, from_attributes=True)


@router.post("/", status_code=201, operation_id="create_transaction",
             summary="Record a transaction", responses=errors(409, 422, 500, 503))
def create_transaction(body: TransactionCreateRequest, service: Service) -> TransactionResponse:
    return _response(service.create_transaction(body.description, body.amount, body.transaction_type))


@router.get("/", operation_id="list_transactions", summary="List transactions, newest first",
            responses=errors(422, 500, 503))
def list_transactions(service: Service, month: Month = None,
                      transaction_type: TransactionType | None = None,
                      category: str | None = None) -> list[TransactionResponse]:
    return [_response(r) for r in service.list_transactions(
        month=month, transaction_type=transaction_type, category=category)]


@router.get("/summary", operation_id="get_summary", summary="Monthly totals per category",
            responses=errors(422, 500, 503))
def get_summary(session: Annotated[Session, Depends(get_session)],
                month: Month = None) -> MonthlySummaryResponse:
    return MonthlySummaryResponse.model_validate(build_summary(session, month), from_attributes=True)


@router.patch("/{transaction_id}/reclassify", operation_id="reclassify_transaction",
              summary="Correct the category", responses=errors(404, 422, 500, 503))
def reclassify_transaction(transaction_id: TransactionId, body: ReclassifyRequest,
                           service: Service) -> TransactionResponse:
    return _response(service.reclassify_transaction(transaction_id, body.category))


@router.delete("/{transaction_id}", status_code=204, operation_id="delete_transaction",
               summary="Delete a transaction", response_class=Response,
               responses=errors(404, 422, 500, 503))
def delete_transaction(transaction_id: TransactionId, service: Service) -> Response:
    service.delete_transaction(transaction_id)
    return Response(status_code=204)
