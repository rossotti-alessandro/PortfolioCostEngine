"""How this server is configured, in terms a person at the firm can check (SC-11.27).

Read-only: these choices belong to whoever runs the server and live in the environment (docs/app/SECURITY.md).
The answer names a state per item and never a secret, a path or a host name.
"""

from __future__ import annotations

import os
from typing import Literal

from pydantic import BaseModel

from . import __version__, alerts, antivirus, auth, monitor
from .extraction import columnmodel, layout, linker, regions, tablemodel, toolchain, trust, vlm_context
from .finance import fx
from .instruments import registry
from .retrieval import hybrid

State = Literal["on", "off", "attention"]


class Item(BaseModel):
    """``attention``: works, but someone should look at it before real client documents are loaded."""

    key: str
    state: State
    value: str | None = None


class Status(BaseModel):
    version: str
    health: list[Item]
    protection: list[Item]
    privacy: list[Item]
    reading: list[Item]


def external_ai() -> bool:
    """The switch every caller of an outside model checks (ADR 0004)."""
    return os.environ.get("PCE_ALLOW_EXTERNAL_AI", "false").lower() == "true"


def _on(key: str, on: bool, value: str | None = None) -> Item:
    return Item(key=key, state="on" if on else "off", value=value)


def _wanted(key: str, on: bool, value: str | None = None) -> Item:
    return Item(key=key, state="on" if on else "attention", value=value)


def _numbers(n: monitor.Numbers | None) -> list[Item]:
    if n is None:
        return []
    fast = n.response_s is None or n.response_s <= monitor.SLOW_S
    return [
        _wanted("response_time", fast, None if n.response_s is None else f"{n.response_s:.2f}"),
        _wanted("errors_24h", n.errors_24h == 0, str(n.errors_24h)),
        _on("reading_time", n.reading_s is not None, None if n.reading_s is None else f"{n.reading_s:.0f}"),
        _wanted("last_backup", not monitor.backup_late(), n.backup_at),
    ]


def report(checks: dict[str, bool], numbers: monitor.Numbers | None = None) -> Status:
    """``checks``: the readiness flags of ``/api/health/ready``."""
    languages = [x for x in toolchain.tesseract_languages() if x != "osd"]
    retention = os.environ.get("PCE_RETENTION_DAYS", "").strip()
    return Status(
        version=__version__,
        health=[*(_wanted(k, ok) for k, ok in checks.items()), *_numbers(numbers)],
        protection=[
            _wanted("two_step_required", auth.require_mfa()),
            Item(key="idle_sign_out", state="on", value=str(auth.IDLE_TIMEOUT_S // 60)),
            _wanted("virus_scan", antivirus.configured() is not None),
            _wanted("error_alerts", alerts.webhook() is not None),
            _wanted("retention", retention.isdigit(), retention if retention.isdigit() else None),
        ],
        privacy=[
            Item(key="external_ai", state="attention" if external_ai() else "off"),
            _on("isin_lookup", registry.enabled()),
            _on("fx_lookup", fx.enabled()),
        ],
        reading=[
            Item(key="scan_reader", state="on", value=layout.ocr_engine()),
            _wanted("scan_languages", bool(languages), ", ".join(languages) or None),
            _on("table_model", tablemodel.available()),
            _on("layout_model", regions.available()),
            _on("linker", linker.available()),
            _on("column_model", columnmodel.available()),
            _on("trust_score", trust.available()),
            _on("vision_model", vlm_context.mode() == "on"),
            _on("meaning_search", hybrid.available()),
        ],
    )
