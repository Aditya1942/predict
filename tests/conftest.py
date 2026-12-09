import socket

import pytest


@pytest.fixture(autouse=True)
def _no_network(request, monkeypatch):
    """pytest never touches the network, except tests marked `live` (run with `pytest -m live`)."""
    if request.node.get_closest_marker("live"):
        return

    def refuse(*args, **kwargs):
        raise RuntimeError("network access in a non-live test")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
