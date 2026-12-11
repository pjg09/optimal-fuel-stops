"""Fixtures for the whole suite."""

import socket

import pytest


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Tests never reach the network (CLAUDE.md): routing responses are recorded fixtures.

    Python sockets are blocked. PostgreSQL is not affected: psycopg connects through libpq, in C.
    """

    def refuse(*args, **kwargs):
        raise RuntimeError("A test tried to open a network connection.")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
