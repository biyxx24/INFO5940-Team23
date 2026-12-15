"""The errors that a tool raises (BR-U2-3)."""

from __future__ import annotations


class ToolError(Exception):
    """A tool error with a code and a message written for the model."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


class LibraryFault(ToolError):
    """The library cannot serve the call, although the arguments are valid (BR-U2-55).

    The code is ``LIBRARY_FAULT``. It is not a gap in the reports: U3 ends the question with
    an error instead of "Not found in the reports". ``anomalies`` lists what the tool found.
    """

    def __init__(self, message: str, anomalies: list[str] | None = None) -> None:
        super().__init__("LIBRARY_FAULT", message)
        self.anomalies = list(anomalies or [])
