"""Accounts, password hashing, server-side sessions, CSRF tokens and login throttling.

Why this shape (docs/app/SECURITY.md):
- Two kinds of account. The break-glass admin comes from the environment (``PCE_ADMIN_USERNAME`` plus
  ``PCE_ADMIN_PASSWORD`` or ``PCE_ADMIN_PASSWORD_HASH``) and holds every role, so a lost database never
  locks the firm out. Named people live in the ``user_account`` table and are managed by an admin
  (SC-11.12).
- The cookie is HMAC-signed and names a server-side session (``auth_session``). Sign-out, an idle timeout
  (``PCE_IDLE_TIMEOUT_MIN``, default 30), deactivating a person or "sign out everywhere" take effect on the
  next request. Changing a password also ends that account's sessions.
- Passwords use stdlib scrypt: no new dependency, memory-hard, constant-time comparison.
- Second factor (SC-11.7): a TOTP code from an authenticator app (RFC 6238, stdlib only). A person adds
  it after sign-in; ``PCE_REQUIRE_MFA=1`` (pilot and production) keeps an account without one in setup.
  The env admin's key is ``PCE_ADMIN_TOTP_SECRET``. An admin's password reset also removes the key
  (lost phone).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, field, replace

from reportlab.graphics.barcode.qrencoder import QRCode, QRErrorCorrectLevel
from sqlalchemy import delete, select, update

from .db import AuthSession, UserAccount, UserMfa, UserMfaRecovery, make_session_factory, now
from .permissions import ROLES

log = logging.getLogger("pce.auth")

SESSION_TTL_S = 12 * 3600
IDLE_TIMEOUT_S = int(os.environ.get("PCE_IDLE_TIMEOUT_MIN", "30")) * 60
LAST_SEEN_EVERY_S = 60  # write the activity time at most once a minute per session
MIN_PASSWORD_LEN = 12
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**15, 8, 1


# ------------------------------------------------------------------ passwords
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(
        password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, maxmem=64 * 1024 * 1024
    )
    b64 = base64.b64encode
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${b64(salt).decode()}${b64(dk).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, dk = stored.split("$")
        if algo != "scrypt":
            return False
        want = base64.b64decode(dk)
        got = hashlib.scrypt(
            password.encode(),
            salt=base64.b64decode(salt),
            n=int(n),
            r=int(r),
            p=int(p),
            maxmem=64 * 1024 * 1024,
            dklen=len(want),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(got, want)


# A real hash to burn the same time on unknown usernames (no user enumeration by timing).
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


# ------------------------------------------------------------------ accounts
@dataclass(frozen=True)
class Account:
    username: str
    password_hash: str
    tenant: str
    roles: tuple[str, ...]
    admin: bool = False  # the env break-glass account
    must_change_password: bool = False
    display_name: str = ""
    totp_secret: str | None = None


_accounts: dict[str, Account] = {}  # env break-glass admin (and test accounts)
_db = None


def db():
    """Session factory, made on first use so tests can point PCE_DATABASE_URL elsewhere first."""
    global _db
    if _db is None:
        _db = make_session_factory()
    return _db


def check_roles(roles: tuple[str, ...] | list[str]) -> tuple[str, ...]:
    if not roles or not set(roles) <= set(ROLES):
        raise ValueError("unknown role")
    return tuple(r for r in ROLES if r in roles)


def check_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LEN:
        raise ValueError(f"password must be at least {MIN_PASSWORD_LEN} characters")


def add_account(
    username: str, password: str, tenant: str, roles: tuple[str, ...] = ROLES, admin: bool = False
) -> Account:
    """Register an in-memory account (env seeding and tests). Enforces a minimum password length."""
    check_password(password)
    return _register(username, hash_password(password), tenant, roles, admin)


def _register(username: str, pw_hash: str, tenant: str, roles: tuple[str, ...], admin: bool) -> Account:
    acc = Account(username.strip().lower(), pw_hash, tenant, check_roles(roles), admin)
    _accounts[acc.username] = acc
    return acc


def _from_row(u: UserAccount, totp_secret: str | None) -> Account:
    return Account(
        u.username,
        u.password_hash,
        u.tenant_id,
        tuple(u.roles),
        False,
        u.must_change_password,
        u.display_name,
        totp_secret,
    )


def get_account(username: str) -> Account | None:
    """The env/in-memory account wins; otherwise an active named person from the database."""
    name = username.strip().lower()
    if name in _accounts:
        return _accounts[name]
    with db()() as s:
        u = s.scalar(select(UserAccount).where(UserAccount.username == name, UserAccount.active.is_(True)))
        if u is None:
            return None
        mfa = s.get(UserMfa, name)
        return _from_row(u, mfa.secret if mfa else None)


def set_password(username: str, password: str, must_change: bool = False) -> None:
    """Change a named person's password. Ends every session of that person."""
    check_password(password)
    with db()() as s:
        u = s.scalar(select(UserAccount).where(UserAccount.username == username))
        if u is None:
            raise ValueError("unknown user")
        u.password_hash = hash_password(password)
        u.must_change_password = must_change
        s.commit()
    revoke_all(username)


def set_mfa(username: str, secret: str | None) -> None:
    """Store (or with None remove) a named person's authenticator key. Ends every session of that person.
    Removing it also deletes the recovery codes: they belong to that authenticator."""
    with db()() as s:
        row = s.get(UserMfa, username)
        if secret is None:
            s.execute(delete(UserMfaRecovery).where(UserMfaRecovery.username == username))
            if row is not None:
                s.delete(row)
        elif row is None:
            s.add(UserMfa(username=username, secret=secret))
        else:
            row.secret = secret
        s.commit()
    revoke_all(username)


RECOVERY_CODES = 10


def _recovery_hash(username: str, code: str) -> str:
    """Keyed hash of a normalised code: the stored value is useless without the server key."""
    plain = "".join(ch for ch in code.lower() if ch.isalnum())
    return hashlib.sha256(_sign(f"recovery:{username}:{plain}".encode())).hexdigest()


def new_recovery_codes(username: str) -> list[str]:
    """Ten new single-use codes (shown once), replacing any earlier ones. 50 random bits each."""
    codes = [f"{x[:5]}-{x[5:]}" for x in (secrets.token_hex(5) for _ in range(RECOVERY_CODES))]
    with db()() as s:
        s.execute(delete(UserMfaRecovery).where(UserMfaRecovery.username == username))
        s.add_all(UserMfaRecovery(username=username, code_hash=_recovery_hash(username, c)) for c in codes)
        s.commit()
    return codes


def use_recovery_code(username: str, code: str) -> int | None:
    """Spend one unused code; returns how many are left, or None when the code is wrong or already used."""
    h = _recovery_hash(username, code)
    with db()() as s:
        rows = s.scalars(
            select(UserMfaRecovery).where(
                UserMfaRecovery.username == username, UserMfaRecovery.used_at.is_(None)
            )
        ).all()
        hit = next((r for r in rows if hmac.compare_digest(r.code_hash, h)), None)
        if hit is None:
            return None
        hit.used_at = now()
        s.commit()
        return len(rows) - 1


def recovery_codes_left(username: str) -> int:
    with db()() as s:
        rows = s.scalars(
            select(UserMfaRecovery.id).where(
                UserMfaRecovery.username == username, UserMfaRecovery.used_at.is_(None)
            )
        ).all()
        return len(rows)


def require_mfa() -> bool:
    return os.environ.get("PCE_REQUIRE_MFA", "0") == "1"


def mfa_setup_needed(acc: Account) -> bool:
    return require_mfa() and not acc.totp_secret


def load_env_accounts() -> None:
    """Seed the admin from the environment. Fails closed: no admin configured means nobody can log in."""
    user = os.environ.get("PCE_ADMIN_USERNAME", "").strip()
    pw = os.environ.get("PCE_ADMIN_PASSWORD", "")
    pw_hash = os.environ.get("PCE_ADMIN_PASSWORD_HASH", "").strip()
    tenant = os.environ.get("PCE_ADMIN_TENANT", "demo-firm")
    if not user or not (pw or pw_hash):
        log.warning("auth: no admin account configured (PCE_ADMIN_USERNAME/PASSWORD); login is disabled")
        return
    if pw_hash:
        acc = _register(user, pw_hash, tenant, ROLES, admin=True)
    else:
        try:
            acc = add_account(user, pw, tenant, ROLES, admin=True)
        except ValueError as exc:
            log.error("auth: admin account not created: %s", exc)
            return
    totp = os.environ.get("PCE_ADMIN_TOTP_SECRET", "").strip().upper().replace(" ", "")
    if totp:
        _accounts[acc.username] = replace(acc, totp_secret=totp)
    log.info("auth: admin account loaded")  # never log the username's password or hash


# ------------------------------------------------------------------ sessions
def _load_secret() -> bytes:
    key = os.environ.get("PCE_SECRET_KEY", "")
    if key:
        if len(key) < 32:
            raise RuntimeError("PCE_SECRET_KEY must be at least 32 characters")
        return key.encode()
    log.warning("auth: PCE_SECRET_KEY not set; using a random key, sessions end on restart")
    return secrets.token_bytes(32)


_SECRET = _load_secret()


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _sign(msg: bytes) -> bytes:
    return hmac.new(_SECRET, msg, hashlib.sha256).digest()


def _pw_version(acc: Account) -> str:
    # Changing the password invalidates every session issued before the change.
    # Adding or removing the authenticator does too.
    return _b64(_sign(f"pv:{acc.password_hash}|{acc.totp_secret or ''}".encode()))[:16]


def issue_session(acc: Account, now: float | None = None) -> str:
    now = time.time() if now is None else now
    sid = secrets.token_urlsafe(24)
    with db()() as s:
        s.add(
            AuthSession(
                sid=sid, username=acc.username, created_at=now, last_seen=now, expires_at=now + SESSION_TTL_S
            )
        )
        s.commit()
    body = json.dumps(
        {"u": acc.username, "sid": sid, "exp": int(now) + SESSION_TTL_S, "pv": _pw_version(acc)},
        separators=(",", ":"),
    ).encode()
    return f"{_b64(body)}.{_b64(_sign(b'session:' + body))}"


def _session_alive(sid: str, now: float) -> bool:
    with db()() as s:
        row = s.get(AuthSession, sid)
        if row is None or row.revoked or row.expires_at <= now or now - row.last_seen > IDLE_TIMEOUT_S:
            return False
        if now - row.last_seen >= LAST_SEEN_EVERY_S:
            row.last_seen = now
            s.commit()
        return True


def read_session(token: str | None, now: float | None = None) -> Account | None:
    if not token or token.count(".") != 1:
        return None
    body_b64, sig_b64 = token.split(".")
    try:
        body = _unb64(body_b64)
        sig = _unb64(sig_b64)
        if not hmac.compare_digest(sig, _sign(b"session:" + body)):
            return None
        data = json.loads(body)
    except (ValueError, TypeError):
        return None
    now = time.time() if now is None else now
    acc = get_account(str(data.get("u", "")))
    if not acc or int(data.get("exp", 0)) <= now or data.get("pv") != _pw_version(acc):
        return None
    if not _session_alive(str(data.get("sid", "")), now):
        return None
    return acc


def session_id(token: str) -> str | None:
    try:
        return json.loads(_unb64(token.split(".")[0])).get("sid")
    except (ValueError, TypeError, IndexError):
        return None


def revoke(token: str) -> None:
    """Sign-out: this session ends now, wherever the cookie was copied to."""
    sid = session_id(token)
    if sid:
        with db()() as s:
            s.execute(update(AuthSession).where(AuthSession.sid == sid).values(revoked=True))
            s.commit()


def revoke_all(username: str) -> int:
    """Sign a person out everywhere. Returns how many live sessions ended."""
    with db()() as s:
        n = s.execute(
            update(AuthSession)
            .where(AuthSession.username == username, AuthSession.revoked.is_(False))
            .values(revoked=True)
        ).rowcount
        s.commit()
        return n or 0


def csrf_token(session_token: str) -> str:
    """CSRF token bound to the session: a stolen token is useless with another session."""
    return _b64(_sign(b"csrf:" + session_token.encode()))


def check_csrf(session_token: str, sent: str | None) -> bool:
    return bool(sent) and hmac.compare_digest(csrf_token(session_token), sent or "")


# ------------------------------------------------------------------ second factor (TOTP, RFC 6238)
TOTP_STEP_S = 30
_last_step: dict[str, int] = {}  # per account: each code is accepted once (no replay within its window)


def new_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def totp_code(secret: str, step: int) -> str:
    key = base64.b32decode(secret.upper() + "=" * (-len(secret) % 8))
    mac = hmac.new(key, step.to_bytes(8, "big"), hashlib.sha1).digest()
    off = mac[-1] & 0x0F
    return f"{(int.from_bytes(mac[off : off + 4], 'big') & 0x7FFFFFFF) % 1_000_000:06d}"


def totp_uri(secret: str, username: str) -> str:
    """What authenticator apps open (a link on the phone); the key can also be typed in."""
    return f"otpauth://totp/FeeLens:{username}?secret={secret}&issuer=FeeLens&digits=6&period=30"


def qr_path(text: str) -> dict:
    """A QR code as one SVG path, drawn here so the key never goes to an outside service."""
    qr = QRCode(None, QRErrorCorrectLevel.M)
    qr.addData(text)
    qr.make()
    n = qr.getModuleCount()
    dark = (f"M{x} {y}h1v1h-1z" for y in range(n) for x in range(n) if qr.isDark(y, x))
    return {"size": n, "path": "".join(dark)}


def verify_totp(secret: str, code: str, key: str, now: float | None = None) -> bool:
    """Accept the current code or one step either side (clock drift), each code only once per key."""
    code = "".join(c for c in code if c.isdigit())
    if len(code) != 6:
        return False
    step = int((time.time() if now is None else now) // TOTP_STEP_S)
    for s in (step - 1, step, step + 1):
        if s > _last_step.get(key, -1) and hmac.compare_digest(totp_code(secret, s), code):
            _last_step[key] = s
            return True
    return False


# ------------------------------------------------------------------ throttling
@dataclass
class Throttle:
    """Counts events per key in a sliding window (failed logins, API requests). In memory only."""

    limit: int
    window_s: float
    _hits: dict[str, deque[float]] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def _recent(self, key: str, now: float) -> deque[float]:
        q = self._hits.setdefault(key, deque())
        while q and q[0] <= now - self.window_s:
            q.popleft()
        return q

    def blocked(self, key: str, now: float | None = None) -> float:
        """Seconds until the key may try again, 0 when allowed."""
        now = time.monotonic() if now is None else now
        with self._lock:
            q = self._recent(key, now)
            return max(0.0, q[0] + self.window_s - now) if len(q) >= self.limit else 0.0

    def fail(self, key: str, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        with self._lock:
            self._recent(key, now).append(now)
            if len(self._hits) > 10_000:  # bound memory under a spray of distinct keys
                self._hits = {k: v for k, v in self._hits.items() if v}

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def take(self, key: str, now: float | None = None) -> float:
        """Count one use if the budget allows it. Seconds until the key may try again, 0 when counted."""
        now = time.monotonic() if now is None else now
        with self._lock:
            q = self._recent(key, now)
            if len(q) >= self.limit:
                return max(0.0, q[0] + self.window_s - now)
            q.append(now)
            if len(self._hits) > 10_000:
                self._hits = {k: v for k, v in self._hits.items() if v}
            return 0.0


# Per client: 5 failures per 15 minutes. Per username: 20, a backstop when clients rotate addresses.
PER_CLIENT = Throttle(limit=5, window_s=15 * 60)
PER_USER = Throttle(limit=20, window_s=15 * 60)


def authenticate(username: str, password: str) -> Account | None:
    acc = get_account(username)
    ok = verify_password(password, acc.password_hash if acc else _DUMMY_HASH)
    return acc if acc and ok else None


load_env_accounts()


if __name__ == "__main__":  # python -m pce.auth hash   -> prompts, prints a hash for PCE_ADMIN_PASSWORD_HASH
    import getpass

    if sys.argv[1:] != ["hash"]:
        sys.exit("usage: python -m pce.auth hash")
    pw = getpass.getpass("Password: ")
    if len(pw) < MIN_PASSWORD_LEN or pw != getpass.getpass("Repeat: "):
        sys.exit(f"passwords differ or shorter than {MIN_PASSWORD_LEN} characters")
    print(hash_password(pw))
