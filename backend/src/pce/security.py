"""Web hardening: the login gate on /api/*, CSRF and Origin checks, security headers, request size cap.

One middleware so the order is explicit: size cap, then authentication, then CSRF, then the route,
then headers on every response (errors included). Routes still take the session through ``pce.api.ctx``;
the middleware is defence in depth for routes that forget it.
"""

from __future__ import annotations

import hmac
import os
import re
import time
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Cookie, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from . import audit, auth, monitor, permissions

COOKIE_SECURE = os.environ.get("PCE_COOKIE_SECURE", "1") != "0"
# __Host- pins the cookie to this exact host over HTTPS, Path=/ and no Domain: subdomains cannot set it.
SESSION_COOKIE = "__Host-feelens_session" if COOKIE_SECURE else "feelens_session"
CSRF_HEADER = "X-CSRF-Token"
PUBLIC_API = {"/api/health", "/api/health/ready", "/api/auth/login", "/api/auth/me", "/api/auth/logout"}
# Signed in but still on a one-time password: only these, so the first thing done is choosing a password.
FIRST_SIGN_IN_API = {"/api/auth/password", "/api/auth/mfa"}
MFA_REQUIRED = "authenticator code required"  # the frontend matches it: show the code field
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
# Uploads: 20 files of at most 25 MB each (pce.api.MAX_UPLOAD_BYTES), plus multipart overhead.
MAX_BODY_BYTES = int(os.environ.get("PCE_MAX_REQUEST_MB", "100")) * 1024 * 1024
DEV_ORIGINS = {"http://localhost:5173", "http://127.0.0.1:5173"}

# Request budgets (SC-11.19), per minute unless noted. Normal work stays far below them; a script, a stuck
# client or a stolen session does not. PCE_RATE_LIMIT_SCALE multiplies all of them; 0 turns them off
# (load tests only). Kept in this process: a restart resets them, a second API process needs a shared store.
RATE_SCALE = float(os.environ.get("PCE_RATE_LIMIT_SCALE", "1"))
_MIN, _HOUR = 60.0, 3600.0
RATE_LIMITS: dict[str, tuple[int, float]] = {
    "address": (600, _MIN),  # every /api/ request from one address, signed in or not
    "person": (300, _MIN),  # every request of one signed-in person
    "write": (60, _MIN),  # POST/PUT/PATCH/DELETE of one person
    "upload": (60, _HOUR),  # uploads and re-reads: each one starts OCR work
    "scan": (300, _HOUR),  # photographed pages checked while scanning: each one is read once
    "pdf": (30, 10 * _MIN),  # client report and request letter PDFs
    "expert": (20, _HOUR),  # expert passes: each one runs a language model
}
_BUCKETS: dict[str, auth.Throttle] = {}
# all of them start OCR work
_UPLOAD = re.compile(r"/api/(prospects/\d+/documents|documents/\d+/(reread|pages/\d+/columns))$")


def _bucket(name: str) -> auth.Throttle | None:
    limit, window = RATE_LIMITS[name]
    if RATE_SCALE <= 0:
        return None
    if name not in _BUCKETS:
        _BUCKETS[name] = auth.Throttle(limit=max(1, int(limit * RATE_SCALE)), window_s=window)
    return _BUCKETS[name]


def _budgets(method: str, path: str) -> list[str]:
    """The per-person budgets a request spends, most specific last."""
    names = ["person"]
    if method not in SAFE_METHODS:
        names.append("write")
    if method in ("POST", "PUT") and _UPLOAD.search(path):
        names.append("upload")
    if path == "/api/scan/page":
        names.append("scan")
    if path.endswith((".pdf", "/export")):
        names.append("pdf")
    if path.endswith("/expert"):
        names.append("expert")
    return names


def _over(keys: list[tuple[str, str]]) -> float:
    """Spend one unit of each budget; the longest wait if any is used up."""
    wait = 0.0
    for name, key in keys:
        b = _bucket(name)
        if b is not None:
            wait = max(wait, b.take(f"{name}:{key}"))
    return wait


def _too_many(wait: float) -> JSONResponse:
    return JSONResponse(
        {"detail": "too many requests, try again shortly"},
        status_code=429,
        headers={"Retry-After": str(int(wait) + 1)},
    )


CSP = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        # React and Recharts set style attributes; no inline <script> is ever allowed.
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: blob:",
        "font-src 'self' data:",
        "worker-src 'self' blob:",  # PDF.js worker
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)
HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}
if COOKIE_SECURE:
    HEADERS["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"


def client_key(request: Request) -> str:
    # Behind Render's proxy uvicorn runs with --proxy-headers, so this is the forwarded client address.
    return request.client.host if request.client else "unknown"


def _origin_ok(request: Request) -> bool:
    """Reject cross-site writes. Browsers send Origin on every POST/PUT/PATCH/DELETE."""
    origin = request.headers.get("origin") or request.headers.get("referer")
    if not origin:
        return True  # non-browser clients; they still need the session cookie and the CSRF token
    o = urlsplit(origin)
    here = request.headers.get("host", "")
    return o.netloc == here or f"{o.scheme}://{o.netloc}" in DEV_ORIGINS


def _deny(status: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status)


class SecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        start = time.perf_counter()
        resp = await self._guard(request, call_next)
        route = request.scope.get("route")
        if route and request.url.path.startswith("/api/"):
            monitor.answered(f"{request.method} {route.path}", time.perf_counter() - start)
        for k, v in HEADERS.items():
            resp.headers.setdefault(k, v)
        if request.url.path.startswith("/api/"):
            resp.headers.setdefault("Cache-Control", "no-store")
        return resp

    async def _guard(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        path = request.url.path
        try:
            if int(request.headers.get("content-length", "0")) > MAX_BODY_BYTES:
                return _deny(413, "request too large")
        except ValueError:
            return _deny(400, "bad content-length")
        if not path.startswith("/api/") and path not in ("/docs", "/redoc", "/openapi.json"):
            return await call_next(request)  # the built UI: public, it holds no data
        if wait := _over([("address", client_key(request))]):
            return _too_many(wait)
        unsafe = request.method not in SAFE_METHODS
        if unsafe and not _origin_ok(request):
            return _deny(403, "cross-site request refused")
        if path in PUBLIC_API:
            return await call_next(request)
        token = request.cookies.get(SESSION_COOKIE)
        acc = auth.read_session(token)
        if not acc or not token:
            return _deny(401, "sign in required")
        if unsafe and not auth.check_csrf(token, request.headers.get(CSRF_HEADER)):
            return _deny(403, "missing or invalid CSRF token")
        if acc.must_change_password and path not in FIRST_SIGN_IN_API:
            return _deny(403, "choose a new password first")
        if auth.mfa_setup_needed(acc) and path not in FIRST_SIGN_IN_API:
            return _deny(403, "set up your authenticator app first")
        if path not in FIRST_SIGN_IN_API:
            role = permissions.active_role(acc.roles, request.headers.get("x-role"))
            if role is None:
                return _deny(403, "role not allowed for this account")
            need = permissions.required(request.method, path)
            if not permissions.can(role, need):
                return _deny(403, f"your role ({role}) does not allow this ({need})")
        if wait := _over([(n, f"{acc.tenant}/{acc.username}") for n in _budgets(request.method, path)]):
            return _too_many(wait)
        request.state.account = acc
        return await call_next(request)


# ------------------------------------------------------------------ routes
router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=12)


def _me(acc: auth.Account, token: str) -> dict:
    return {
        "username": acc.username,
        "display_name": acc.display_name,
        "tenant": acc.tenant,
        "roles": list(acc.roles),
        "permissions": {r: permissions.of(r) for r in acc.roles},
        "admin": acc.admin,
        "must_change_password": acc.must_change_password,
        "mfa": bool(acc.totp_secret),
        # env accounts keep their key in the environment and have no recovery codes
        "recovery_codes_left": auth.recovery_codes_left(acc.username) if acc.totp_secret else 0,
        "mfa_setup_needed": auth.mfa_setup_needed(acc),
        "csrf_token": auth.csrf_token(token),
    }


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response) -> dict:
    ck, uk = f"ip:{client_key(request)}", f"user:{body.username.strip().lower()}"
    wait = max(auth.PER_CLIENT.blocked(ck), auth.PER_USER.blocked(uk))
    if wait:
        raise HTTPException(
            429, "too many failed sign-ins, try again later", headers={"Retry-After": str(int(wait) + 1)}
        )
    acc = auth.authenticate(body.username, body.password)
    if not acc:
        auth.PER_CLIENT.fail(ck)
        auth.PER_USER.fail(uk)
        known = auth.get_account(body.username)
        if known:  # an unknown name has no firm to file it under; the throttle still counts it
            audit.log(known.tenant, known.username, "auth.login_failed")
        raise HTTPException(401, "wrong username or password")
    if acc.totp_secret:
        # Counted as a failure too: otherwise "code required" would confirm a password for free.
        ok = bool(body.code) and auth.verify_totp(acc.totp_secret, body.code or "", acc.username)
        left = None
        if not ok and body.code and len(body.code) > 6:  # longer than a TOTP code: a recovery code (SC-11.24)
            left = auth.use_recovery_code(acc.username, body.code)
            ok = left is not None
        if not ok:
            auth.PER_CLIENT.fail(ck)
            auth.PER_USER.fail(uk)
            if body.code:
                audit.log(acc.tenant, acc.username, "auth.mfa_failed")
            raise HTTPException(401, MFA_REQUIRED if not body.code else "wrong authenticator code")
        if left is not None:
            audit.log(acc.tenant, acc.username, "auth.mfa_recovery_used", codes_left=left)
    auth.PER_CLIENT.reset(ck)
    token = _start_session(response, acc)
    audit.log(
        acc.tenant,
        acc.username,
        "auth.login",
        session=(auth.session_id(token) or "")[:8],
        mfa=bool(acc.totp_secret),
    )
    return _me(acc, token)


def _start_session(response: Response, acc: auth.Account) -> str:
    token = auth.issue_session(acc)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=auth.SESSION_TTL_S,
        path="/",
        secure=COOKIE_SECURE,
        httponly=True,
        samesite="strict",
    )
    return token


@router.get("/me")
def me(session: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None) -> dict:
    acc = auth.read_session(session)
    if not acc or not session:
        raise HTTPException(401, "sign in required")
    return _me(acc, session)


@router.post("/logout")
def logout(response: Response, session: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None) -> dict:
    if session:
        acc = auth.read_session(session)
        if acc:
            audit.log(acc.tenant, acc.username, "auth.logout")
        auth.revoke(session)  # the session ends on the server, not only in this browser
    response.delete_cookie(SESSION_COOKIE, path="/", secure=COOKIE_SECURE, httponly=True, samesite="strict")
    return {"ok": True}


class PasswordIn(BaseModel):
    current: str = Field(min_length=1, max_length=200)
    new: str = Field(min_length=auth.MIN_PASSWORD_LEN, max_length=200)


@router.post("/password")
def change_password(
    body: PasswordIn,
    request: Request,
    response: Response,
) -> dict:
    """A named person changes their own password. Every other session of theirs ends; this one is renewed."""
    acc: auth.Account = request.state.account
    if acc.admin or acc.username in auth._accounts:
        raise HTTPException(400, "this account's password is set in the server environment")
    if not auth.verify_password(body.current, acc.password_hash):
        raise HTTPException(403, "current password is wrong")
    if body.new == body.current:
        raise HTTPException(400, "choose a different password")
    auth.set_password(acc.username, body.new)
    audit.log(acc.tenant, acc.username, "auth.password_changed")
    fresh = auth.get_account(acc.username)
    assert fresh is not None
    token = _start_session(response, fresh)
    return _me(fresh, token)


# ------------------------------------------------------------------ authenticator app (SC-11.7)
def _mfa_proof(username: str, secret: str) -> str:
    """Binds a proposed key to this person, so the browser cannot swap in a key of its own choosing."""
    return auth.csrf_token(f"totp-setup:{username}:{secret}")


@router.get("/mfa")
def mfa_start(request: Request) -> dict:
    """A new key to add to the authenticator app. Nothing is stored until a code from it is confirmed."""
    acc: auth.Account = request.state.account
    secret = auth.new_totp_secret()
    proof = _mfa_proof(acc.username, secret)
    uri = auth.totp_uri(secret, acc.username)
    return {"secret": secret, "uri": uri, "proof": proof, "qr": auth.qr_path(uri)}


class MfaIn(BaseModel):
    secret: str = Field(min_length=16, max_length=64)
    proof: str = Field(min_length=1, max_length=100)
    code: str = Field(min_length=6, max_length=12)


@router.post("/mfa")
def mfa_finish(body: MfaIn, request: Request, response: Response) -> dict:
    """Turn the second factor on. Every other session of this person ends; this one is renewed."""
    acc: auth.Account = request.state.account
    if acc.username in auth._accounts:
        raise HTTPException(400, "this account's authenticator is set in the server environment")
    if not hmac.compare_digest(_mfa_proof(acc.username, body.secret), body.proof):
        raise HTTPException(400, "this setup key expired, reload the page")
    if not auth.verify_totp(body.secret, body.code, acc.username):
        raise HTTPException(400, "the code does not match, check the phone's clock and try again")
    auth.set_mfa(acc.username, body.secret)
    codes = auth.new_recovery_codes(acc.username)
    audit.log(acc.tenant, acc.username, "auth.mfa_enabled")
    fresh = auth.get_account(acc.username)
    assert fresh is not None
    return {**_me(fresh, _start_session(response, fresh)), "recovery_codes": codes}


class RecoveryIn(BaseModel):
    code: str = Field(min_length=6, max_length=12)


@router.post("/mfa/recovery-codes")
def mfa_recovery_codes(body: RecoveryIn, request: Request) -> dict:
    """Ten new recovery codes, shown once; the old ones stop working. Needs a current authenticator code, so
    a stolen session alone cannot mint a way back in."""
    acc: auth.Account = request.state.account
    if not acc.totp_secret or acc.username in auth._accounts:
        raise HTTPException(400, "turn on the authenticator app first")
    if not auth.verify_totp(acc.totp_secret, body.code, acc.username):
        audit.log(acc.tenant, acc.username, "auth.mfa_failed")
        raise HTTPException(403, "wrong authenticator code")
    codes = auth.new_recovery_codes(acc.username)
    audit.log(acc.tenant, acc.username, "auth.mfa_recovery_codes_renewed")
    return {"recovery_codes": codes}
