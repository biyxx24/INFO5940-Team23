"""An ``httpx.MockTransport`` that answers SEC requests from a table (BR-U0-29)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field

import httpx

type Body = bytes | str | dict[str, object] | list[object]


@dataclass
class SecMock:
    """A mock transport and the requests it has received."""

    routes: dict[str, Body]
    requests: list[httpx.Request] = field(default_factory=list)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        url = str(request.url)
        if url not in self.routes:
            return httpx.Response(404, text="Not found")
        body = self.routes[url]
        if isinstance(body, dict | list):
            return httpx.Response(200, content=json.dumps(body).encode("utf-8"))
        if isinstance(body, str):
            return httpx.Response(200, content=body.encode("utf-8"))
        return httpx.Response(200, content=body)

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def client(self) -> httpx.Client:
        """Return an ``httpx.Client`` that uses this mock."""
        return httpx.Client(transport=self.transport)


def sec_mock_transport(routes: dict[str, Body]) -> SecMock:
    """Return a mock that answers from ``routes``; any other URL gets status 404."""
    return SecMock(routes=dict(routes))
