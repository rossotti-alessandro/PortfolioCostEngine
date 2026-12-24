"""Small JSON files that keep answers of public registers (exchange rates, cash rates, instrument types).

One reader and one writer for all of them: a file is replaced in one step, so a power cut never leaves half a
file, and a damaged file counts as empty (the answers are public and are asked again).
"""

from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path

log = logging.getLogger(__name__)
_LOCK = threading.Lock()


def load(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return {}
    except ValueError:
        log.warning("%s is damaged and is rebuilt", path.name)
        return {}


def save(path: Path, known: dict) -> None:
    """Add ``known`` to the file, keeping what another thread stored meanwhile. No change, no write."""
    with _LOCK:
        before = load(path)
        merged = before | known
        if merged == before:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(merged, indent=1, sort_keys=True))
        os.replace(tmp, path)
