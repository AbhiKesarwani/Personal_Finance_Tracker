"""EXPERIMENTAL SP-05/06 app. Schema and serialization probe only, NOT production code."""

import logging
import os
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from common import (BEGIN_MODE, Duplicate, Txn, create_atomic, init_db, is_busy_error,
                    make_engine)
from money_spike import (AMOUNT_PATTERN, format_paise, from_real, parse_amount,
                         signed_paise)

MAX_ID = 2**63 - 1
MONTH_PATTERN = r"^[0-9]{4}-(0[1-9]|1[0-2])$"
TransactionType = Literal["income", "expense"]


def _to_string(value: Any) -> Any:
    """Compatibility: JSON numbers become canonical strings; the schema stays 'string'."""
    if isinstance(value, (int, float)):
        return format_paise(parse_amount(value))  # rejects bool, NaN, extra decimals
    return value


def _positive(value: str) -> str:
    return format_paise(parse_amount(value))


# ORDER MATTERS: Field(pattern=...) must precede BeforeValidator, else it vanishes from the schema.
AmountInput = Annotated[
    str,
    Field(pattern=AMOUNT_PATTERN, examples=["12.50"],
          description="Positive amount, max 999999999.99. JSON numbers are also accepted."),
    BeforeValidator(_to_string),
    AfterValidator(_positive),
]
Money = Annotated[str, Field(pattern=r"^[0-9]+\.[0-9]{2}$")]
SignedMoney = Annotated[str, Field(pattern=r"^-?[0-9]+\.[0-9]{2}$")]


def _not_blank(value: str) -> str:
    if not value.strip():
        raise ValueError("must not be blank")
    return value


class TransactionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: Annotated[str, Field(min_length=1), AfterValidator(_not_blank)]
    amount: AmountInput
    transaction_type: TransactionType


class ReclassifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: Annotated[str, Field(min_length=1)]


class TransactionRecord(BaseModel):
    id: int
    description: str
    amount: Money = Field(description="Absolute value; direction is transaction_type.")
    transaction_type: TransactionType
    category: str | None
    auto_tagged: bool
    timestamp: datetime


class CategoryTotal(BaseModel):
    category: str
    transaction_type: TransactionType
    total: Money
    count: int


class MonthSummary(BaseModel):
    month: str
    total_income: Money
    total_expenses: Money
    net_balance: SignedMoney
    categories: list[CategoryTotal]


class MonthlySummaryResponse(BaseModel):
    months: list[MonthSummary]


class ErrorResponse(BaseModel):
    code: str
    message: str
    details: dict[str, Any]


def errors(*codes: int) -> dict:
    return {code: {"model": ErrorResponse} for code in codes}


engine = make_engine(os.environ.get("SPIKE_DB", ":memory:"),
                     int(os.environ.get("SPIKE_BUSY_MS", "5000")))
if "SPIKE_DB" in os.environ:
    init_db(engine)

app = FastAPI(title="FinTrack SDK spike", version="0.0.1",
              servers=[{"url": "http://localhost:8000"}])


def error(status: int, code: str, message: str, details: dict | None = None, headers=None):
    body = ErrorResponse(code=code, message=message, details=details or {})
    return JSONResponse(body.model_dump(), status_code=status, headers=headers)


@app.exception_handler(RequestValidationError)
def on_invalid(_: Request, exc: RequestValidationError):
    # Never echo 'input' or 'ctx': NaN, Infinity or exceptions there are not JSON serializable.
    items = [{"field": ".".join(str(p) for p in e["loc"]), "message": e["msg"]} for e in exc.errors()]
    return error(422, "VALIDATION_ERROR", "Request validation failed", {"errors": items})


@app.exception_handler(StarletteHTTPException)
def on_http(_: Request, exc: StarletteHTTPException):
    status = 422 if exc.status_code == 400 else exc.status_code  # 400 = unparseable body
    code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED", 422: "VALIDATION_ERROR"}.get(status, "HTTP_ERROR")
    return error(status, code, str(exc.detail))


@app.exception_handler(OperationalError)
def on_db(_: Request, exc: OperationalError):
    if is_busy_error(exc):
        return error(503, "DATABASE_BUSY", "Database is busy, retry shortly", headers={"Retry-After": "1"})
    logging.error("database error", exc_info=exc)
    return error(500, "INTERNAL_ERROR", "Unexpected internal error")


@app.exception_handler(Exception)
def on_unexpected(_: Request, exc: Exception):
    return error(500, "INTERNAL_ERROR", "Unexpected internal error")


def get_session():
    with Session(engine) as session:
        yield session


def record(row: Txn) -> TransactionRecord:
    return TransactionRecord(
        id=row.id, description=row.description, amount=format_paise(abs(from_real(row.amount))),
        transaction_type=row.transaction_type, category=row.category,
        auto_tagged=row.auto_tagged, timestamp=row.timestamp)


TAGS = ["transactions"]
TxnId = Annotated[int, Path(ge=1, le=MAX_ID)]  # larger ints would crash sqlite with a 500


@app.post("/transactions/", status_code=201, response_model=TransactionRecord, tags=TAGS,
          operation_id="create_transaction", responses=errors(409, 422, 503, 500))
def create_transaction(body: TransactionCreateRequest):
    paise = signed_paise(parse_amount(body.amount), body.transaction_type)
    try:
        new_id = create_atomic(engine, body.description, paise)
    except Duplicate:
        return error(409, "DUPLICATE_TRANSACTION", "A matching transaction was just created")
    with Session(engine) as session:
        return record(session.get(Txn, new_id))


@app.get("/transactions/", response_model=list[TransactionRecord], tags=TAGS,
         operation_id="list_transactions", responses=errors(422, 503, 500))
def list_transactions(
    month: Annotated[str | None, Query(pattern=MONTH_PATTERN)] = None,  # filter not implemented
    transaction_type: TransactionType | None = None,
    category: str | None = None,
    session: Session = Depends(get_session),
):
    query = select(Txn).order_by(Txn.id)
    if transaction_type:
        query = query.where(Txn.transaction_type == transaction_type)
    if category:
        query = query.where(Txn.category == category)
    return [record(r) for r in session.scalars(query)]


@app.get("/transactions/summary", response_model=MonthlySummaryResponse, tags=TAGS,
         operation_id="get_summary", responses=errors(422, 503, 500))
def get_summary(month: Annotated[str | None, Query(pattern=MONTH_PATTERN)] = None):
    # Fixed stub: probes nested-model generation only.
    return {"months": [{"month": month or "2026-12", "total_income": "0.00",
                        "total_expenses": "12.50", "net_balance": "-12.50",
                        "categories": [{"category": "Food", "transaction_type": "expense",
                                        "total": "12.50", "count": 1}]}]}


@app.delete("/transactions/{transaction_id}", status_code=204, tags=TAGS,
            operation_id="delete_transaction", responses=errors(404, 422, 503, 500))
def delete_transaction(transaction_id: TxnId, session: Session = Depends(get_session)):
    session.connection(execution_options={BEGIN_MODE: "IMMEDIATE"})
    row = session.get(Txn, transaction_id)
    if row is None:
        return error(404, "TRANSACTION_NOT_FOUND", "Transaction not found", {"id": transaction_id})
    session.delete(row)
    session.commit()
    return Response(status_code=204)


@app.patch("/transactions/{transaction_id}/reclassify", response_model=TransactionRecord, tags=TAGS,
           operation_id="reclassify_transaction", responses=errors(404, 422, 503, 500))
def reclassify_transaction(transaction_id: TxnId, body: ReclassifyRequest,
                           session: Session = Depends(get_session)):
    session.connection(execution_options={BEGIN_MODE: "IMMEDIATE"})
    row = session.get(Txn, transaction_id)
    if row is None:
        return error(404, "TRANSACTION_NOT_FOUND", "Transaction not found", {"id": transaction_id})
    row.category, row.auto_tagged = body.category, False
    session.commit()
    return record(row)
