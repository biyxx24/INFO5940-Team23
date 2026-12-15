"""The error that a tool raises when the model's arguments break a rule (BR-U2-3)."""

from __future__ import annotations


class ToolError(Exception):
    """A tool error with a code and a message written for the model."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
