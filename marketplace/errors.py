class AppError(Exception):
    status_code = 400
    code = "application_error"

    def __init__(self, message, field=None):
        super().__init__(message)
        self.message = message
        self.field = field

    def as_dict(self):
        result = {"message": self.message, "code": self.code}
        if self.field:
            result["field"] = self.field
        return result


class ValidationError(AppError):
    status_code = 400
    code = "validation_error"


class AuthenticationError(AppError):
    status_code = 401
    code = "authentication_error"


class AuthorizationError(AppError):
    status_code = 403
    code = "authorization_error"


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class BusinessRuleError(AppError):
    status_code = 409
    code = "business_rule_error"


class DataAccessError(AppError):
    status_code = 503
    code = "data_access_error"
