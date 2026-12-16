"""The run log: one JSON line for each request (C10, U3).

The file is ``runs-{YYYY-MM-DD}.jsonl`` in the log folder, by the UTC date on which the
request started (BR-U3-59). Every string is scrubbed of the configured secrets before it is
written (BR-U3-63). This module never imports ``Settings``: the caller passes the strings.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from collections.abc import Iterable, Mapping
from dataclasses import fields, is_dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import Enum
from pathlib import Path

from reporttrace.domain import RunRecord

logger = logging.getLogger(__name__)

MASK = "***"
_AUTHORIZATION_RE = re.compile(
    r"""(authorization["']?\s*[:=]\s*["']?)(?:bearer\s+|basic\s+)?[^\s"',;]+""", re.IGNORECASE
)
_BEARER_RE = re.compile(r"\b(bearer\s+)[A-Za-z0-9._~+/=-]+", re.IGNORECASE)


def encode(value: object) -> object:
    """Turn a value into what ``json`` can write (BR-U3-64): a dataclass as an object, an
    enum by its value, a ``Decimal`` as a string, a date as ISO 8601, dictionary keys as
    strings, and lists, tuples, and sets as lists."""
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    if isinstance(value, Enum):
        return encode(value.value)
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if is_dataclass(value) and not isinstance(value, type):
        return {item.name: encode(getattr(value, item.name)) for item in fields(value)}
    if isinstance(value, Mapping):
        return {str(encode(key)): encode(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [encode(item) for item in value]
    return str(value)


def scrub(text: str, secrets: Iterable[str] = ()) -> str:
    """Replace each secret, and any ``Authorization`` or ``Bearer`` value, by ``***``."""
    for secret in secrets:
        if secret:
            text = text.replace(secret, MASK)
    text = _AUTHORIZATION_RE.sub(rf"\g<1>{MASK}", text)
    return _BEARER_RE.sub(rf"\g<1>{MASK}", text)


class RunLogWriter:
    """Appends one line for each request. ``write`` never raises (BR-U3-60)."""

    def __init__(self, log_dir: Path, secrets: Iterable[str] = ()) -> None:
        self._log_dir = Path(log_dir)
        found = {secret.strip() for secret in secrets if isinstance(secret, str)}
        # Longer strings first, so that a secret inside another one is still replaced whole.
        self._secrets = sorted((secret for secret in found if secret), key=len, reverse=True)
        self._lock = threading.Lock()

    def path_for(self, day: date) -> Path:
        """The file of one UTC day."""
        return self._log_dir / f"runs-{day.isoformat()}.jsonl"

    def scrub(self, text: str) -> str:
        """Scrub a text of the secrets of this writer."""
        return scrub(text, self._secrets)

    def write(self, record: RunRecord) -> None:
        """Append the record as one JSON line. A failure is reported through Python
        logging with the type of the exception only, and never changes the question."""
        try:
            line = json.dumps(self._scrub_all(encode(record)), ensure_ascii=False)
            path = self.path_for(_utc_day(getattr(record, "started_at", "")))
            with self._lock:
                self._log_dir.mkdir(parents=True, exist_ok=True)
                with path.open("a", encoding="utf-8", newline="\n") as handle:
                    handle.write(line + "\n")
        except Exception as error:
            logger.error("a line of the run log could not be written: %s", type(error).__name__)

    def _scrub_all(self, value: object) -> object:
        if isinstance(value, str):
            return self.scrub(value)
        if isinstance(value, dict):
            return {self.scrub(str(key)): self._scrub_all(item) for key, item in value.items()}
        if isinstance(value, list):
            return [self._scrub_all(item) for item in value]
        return value


def _utc_day(started_at: object) -> date:
    """The UTC date of a start time; the current UTC day when it cannot be read."""
    try:
        moment = datetime.fromisoformat(str(started_at))
    except ValueError:
        return datetime.now(UTC).date()
    if moment.tzinfo is None:
        return moment.date()
    return moment.astimezone(UTC).date()
