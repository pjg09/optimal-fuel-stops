"""The guard of tests/conftest.py."""

import socket

import pytest


def test_a_socket_cannot_connect():
    with (
        socket.socket() as sock,
        pytest.raises(RuntimeError, match="network connection"),
    ):
        sock.connect(("192.0.2.1", 80))
