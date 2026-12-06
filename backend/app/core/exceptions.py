
class NexaSalesException(Exception):
    def __init__(
        self,
        message: str,
        status_code: int = 400,
    ):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class ResourceNotFoundException(NexaSalesException):
    def __init__(self, message: str = "Resource not found"):
        super().__init__(message=message, status_code=404)


class UnauthorizedException(NexaSalesException):
    def __init__(self, message: str = "Unauthorized access"):
        super().__init__(message=message, status_code=401)


class ForbiddenException(NexaSalesException):
    def __init__(self, message: str = "Permission denied"):
        super().__init__(message=message, status_code=403)
