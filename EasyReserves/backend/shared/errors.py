"""Errores de dominio. Un manejador global los traduce al formato del catalogo (seccion 10)."""


class DomainError(Exception):
    status = 400
    code = "BAD_REQUEST"

    def __init__(self, message: str = "", code: str | None = None, status: int | None = None):
        super().__init__(message or self.code)
        self.message = message or self.code
        if code:
            self.code = code
        if status:
            self.status = status


class ValidationError(DomainError):
    status, code = 422, "VALIDATION_ERROR"


class PromoInvalidError(DomainError):
    status, code = 422, "PROMO_INVALID"


class UnauthenticatedError(DomainError):
    status, code = 401, "UNAUTHENTICATED"


class ForbiddenError(DomainError):
    status, code = 403, "FORBIDDEN"


class NotFoundError(DomainError):
    status, code = 404, "NOT_FOUND"


class ConflictError(DomainError):
    status, code = 409, "INVALID_STATE"


class InvalidStateError(ConflictError):
    code = "INVALID_STATE"


class DuplicateError(ConflictError):
    code = "DUPLICATE"


class EmailExistsError(ConflictError):
    code = "EMAIL_EXISTS"


class CapacityExceededError(ConflictError):
    code = "CAPACITY_EXCEEDED"


class ThrottledError(DomainError):
    status, code = 429, "THROTTLED"
