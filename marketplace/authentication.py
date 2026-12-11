from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

from .errors import AuthenticationError
from .container import container


class BearerTokenAuthentication(BaseAuthentication):
    def authenticate(self, request):
        header = request.headers.get("Authorization", "")
        if not header:
            return None
        if not header.startswith("Bearer "):
            raise AuthenticationFailed("Use a Bearer access token.")
        try:
            return container().auth.authenticate(header[7:].strip()), None
        except AuthenticationError as exc:
            raise AuthenticationFailed(exc.message) from exc
