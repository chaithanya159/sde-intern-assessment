"""The four error codes the API is allowed to return, and one exception to carry them."""

FORBIDDEN = "forbidden"
NOT_FOUND = "not_found"
INVALID_REQUEST = "invalid_request"
NEEDS_CLARIFICATION = "needs_clarification"

ERROR_CODES = (FORBIDDEN, NOT_FOUND, INVALID_REQUEST, NEEDS_CLARIFICATION)


class ToolError(Exception):
    """Raised anywhere in the tool layer; the HTTP layer turns it into {ok: false, error: {...}}."""

    def __init__(self, code: str, message: str):
        if code not in ERROR_CODES:
            raise ValueError(f"unknown error code: {code}")
        super().__init__(message)
        self.code = code
        self.message = message
