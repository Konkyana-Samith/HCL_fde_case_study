import hmac
import json
from dataclasses import dataclass

ROLES = ("admin", "editor", "manager")
MIN_KEY_LENGTH = 16


@dataclass(frozen=True)
class User:
    name: str
    role: str


class AuthError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def parse_users(raw: str) -> dict[str, User]:
    if not raw or not raw.strip():
        return {}
    users = {}
    for key, info in json.loads(raw).items():
        if len(key) < MIN_KEY_LENGTH:
            raise ValueError(f"access key for {info.get('name')!r} must be at least {MIN_KEY_LENGTH} characters")
        if info.get("role") not in ROLES:
            raise ValueError(f"unknown role {info.get('role')!r} for {info.get('name')!r}")
        users[key] = User(name=str(info["name"]), role=info["role"])
    return users


class Authenticator:
    def __init__(self, users: dict[str, User]):
        self._users = users

    @property
    def configured(self) -> bool:
        return bool(self._users)

    def identify(self, authorization: str | None) -> User:
        if not self._users:
            raise AuthError(503, "Authentication is not configured")
        if not authorization or not authorization.startswith("Bearer "):
            raise AuthError(401, "Missing access key")
        given = authorization.removeprefix("Bearer ").strip().encode()
        match = None
        for key, user in self._users.items():
            if hmac.compare_digest(given, key.encode()):
                match = user
        if match is None:
            raise AuthError(401, "Invalid access key")
        return match

    def authorize(self, authorization: str | None, allowed_roles: tuple[str, ...]) -> User:
        user = self.identify(authorization)
        if user.role not in allowed_roles:
            raise AuthError(403, f"Role '{user.role}' is not allowed to do this")
        return user
