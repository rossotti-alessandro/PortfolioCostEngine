"""Virus scan of uploads through a local ClamAV daemon (SC-11.23).

``PCE_CLAMD=host:port`` (the compose ``clamav`` service listens on ``clamav:3310``) turns scanning on. The
file goes to the daemon with clamd's INSTREAM command over a local socket: no new Python dependency, and the
bytes never leave the machine. Unset, nothing is scanned. Set but unreachable, ``ScannerUnavailable`` is
raised so the caller refuses the upload rather than storing it unscanned.
"""

from __future__ import annotations

import os
import socket
import struct

from .errors import PceError

CHUNK = 64 * 1024
TIMEOUT_S = 60.0


class ScannerUnavailable(PceError):
    """Scanning is configured but the daemon did not answer."""


def configured() -> tuple[str, int] | None:
    raw = os.environ.get("PCE_CLAMD", "").strip()
    if not raw:
        return None
    host, _, port = raw.rpartition(":")
    return (host or "127.0.0.1", int(port))


def scan(data: bytes) -> str | None:
    """The signature name if the daemon finds something, ``None`` if clean or scanning is off."""
    addr = configured()
    if addr is None:
        return None
    try:
        with socket.create_connection(addr, timeout=TIMEOUT_S) as s:
            s.sendall(b"zINSTREAM\0")
            for i in range(0, len(data), CHUNK):
                part = data[i : i + CHUNK]
                s.sendall(struct.pack("!L", len(part)) + part)
            s.sendall(struct.pack("!L", 0))
            reply = b""
            while not reply.endswith(b"\0"):
                got = s.recv(4096)
                if not got:
                    break
                reply += got
    except OSError as exc:
        raise ScannerUnavailable("virus scanner unavailable") from exc
    text = reply.rstrip(b"\0").decode(
        "utf-8", "replace"
    )  # "stream: OK" | "stream: <name> FOUND" | "... ERROR"
    if text.endswith(" FOUND"):
        return text.removeprefix("stream:").removesuffix(" FOUND").strip()
    if text.endswith(": OK"):
        return None
    raise ScannerUnavailable(f"virus scanner error: {text[:80]}")
