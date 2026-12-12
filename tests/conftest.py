"""Fixtures for the whole suite."""

import socket

import pytest
from django.core.management import call_command


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Tests never reach the network (CLAUDE.md): routing responses are recorded fixtures.

    Python sockets are blocked. PostgreSQL is not affected: psycopg connects through libpq, in C.
    """

    def refuse(*args, **kwargs):
        raise RuntimeError("A test tried to open a network connection.")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup, django_db_blocker):
    """The test database also gets the cache table, as docker/entrypoint.sh does for the server."""
    with django_db_blocker.unblock():
        call_command("createcachetable")
