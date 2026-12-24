"""Shared test infrastructure: network guard and feature-marker collection."""

from __future__ import annotations

import socket
from collections.abc import Iterator

import pytest

_LOOPBACK = {"127.0.0.1", "::1", "localhost"}
_real_connect = socket.socket.connect
_real_connect_ex = socket.socket.connect_ex


class NetworkAccessAttempted(AssertionError):
    pass


def _guarded(real):  # type: ignore[no-untyped-def]
    def connect(self, address):  # type: ignore[no-untyped-def]
        host = address[0] if isinstance(address, tuple) else address
        if host not in _LOOPBACK:
            raise NetworkAccessAttempted(f"non-loopback network access attempted: {host!r}")
        return real(self, address)

    return connect


@pytest.fixture(autouse=True)
def network_guard(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Every test runs with outbound non-loopback network access disabled (TD-09)."""
    monkeypatch.setattr(socket.socket, "connect", _guarded(_real_connect))
    monkeypatch.setattr(socket.socket, "connect_ex", _guarded(_real_connect_ex))
    monkeypatch.setattr(socket, "getaddrinfo", _blocked_getaddrinfo)
    yield


_real_getaddrinfo = socket.getaddrinfo


def _blocked_getaddrinfo(host, *args, **kwargs):  # type: ignore[no-untyped-def]
    if host not in _LOOPBACK and host is not None:
        raise NetworkAccessAttempted(f"DNS resolution attempted: {host!r}")
    return _real_getaddrinfo(host, *args, **kwargs)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Expose feature IDs as JUnit properties so evidence can be generated from results."""
    for item in items:
        for mark in item.iter_markers(name="feature"):
            for fid in mark.args:
                item.user_properties.append(("feature", fid))
