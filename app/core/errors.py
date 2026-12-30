"""Domain exceptions. No HTTP concepts here; the API layer maps codes to statuses."""


class DomainError(Exception):
    code = "INVALID_INPUT"

    def __init__(self, message: str, *, code: str | None = None, details: dict | None = None):
        super().__init__(message)
        self.code = code or type(self).code
        self.message = message
        self.details = details or {}  # JSON-safe values only; never echo raw input


class ValidationError(DomainError):
    """INVALID_INPUT, INVALID_AMOUNT, INVALID_TRANSACTION_TYPE, INVALID_DESCRIPTION,
    INVALID_CATEGORY or INVALID_MONTH."""


class SemanticValidationError(ValidationError):
    code = "SEMANTIC_VALIDATION_ERROR"


class DuplicateTransactionError(DomainError):
    code = "DUPLICATE_TRANSACTION"


class TransactionNotFoundError(DomainError):
    code = "TRANSACTION_NOT_FOUND"


class DatabaseBusyError(DomainError):
    code = "DATABASE_BUSY"
