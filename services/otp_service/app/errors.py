class ApiError(Exception):
    """Lỗi nghiệp vụ -> response JSON {status:error, error:{code,message,details}}."""

    def __init__(self, http_status: int, code: str, message: str, details: dict | None = None,
                 headers: dict | None = None):
        super().__init__(message)
        self.http_status = http_status
        self.code = code
        self.message = message
        self.details = details or {}
        self.headers = headers or {}
