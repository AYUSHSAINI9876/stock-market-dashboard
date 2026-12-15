"""Domain errors, mapped to HTTP responses by one handler in main.py."""


class DomainError(Exception):
    status_code = 400

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class NotFoundError(DomainError):
    status_code = 404


class BusinessRuleError(DomainError):
    status_code = 422


class UpstreamError(DomainError):
    status_code = 503
