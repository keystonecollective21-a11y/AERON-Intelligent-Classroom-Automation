import hmac
import time
from collections import defaultdict, deque

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import settings

_WINDOW_S = 300
_MAX_FAILS = 5
_fails: dict = defaultdict(deque)  # per client IP (behind a proxy, configure forwarded headers)
_bearer = HTTPBearer(auto_error=False)


def clear_login_failures(request: Request) -> None:
    ip = request.client.host if request.client else "unknown"
    _fails[ip].clear()


def reject_login(request: Request) -> None:
    """Record a failed login and enforce the same per-IP throttle as legacy login."""
    ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    q = _fails[ip]
    while q and now - q[0] > _WINDOW_S:
        q.popleft()
    if len(q) >= _MAX_FAILS:
        raise HTTPException(429, "Too many attempts. Try again in a few minutes.")
    q.append(now)
    raise HTTPException(401, "Incorrect username or password.")


def login(request: Request, password: str) -> str:
    ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    q = _fails[ip]
    while q and now - q[0] > _WINDOW_S:
        q.popleft()
    if len(q) >= _MAX_FAILS:
        raise HTTPException(429, "Too many attempts. Try again in a few minutes.")
    if not hmac.compare_digest(password.encode(), settings.admin_password.encode()):
        q.append(now)
        raise HTTPException(401, "Incorrect password.")
    q.clear()
    exp = int(time.time()) + settings.token_ttl_min * 60
    return jwt.encode({"sub": "admin", "exp": exp}, settings.jwt_secret, algorithm="HS256")


def require_auth(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> str:
    if not creds:
        raise HTTPException(401, "Sign in to continue.")
    try:
        payload = jwt.decode(creds.credentials, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Session expired. Sign in again.") from None
    return payload["sub"]
