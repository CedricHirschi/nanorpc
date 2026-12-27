# SPDX-FileCopyrightText: 2026 Cedric Hirschi <cedr02@live.com>
#
# SPDX-License-Identifier: Zlib

import socket
from typing import Protocol


class RPCInterface(Protocol):
    def request(self, payload: bytes) -> bytes:
        """Send one whole request and return the whole response."""
        ...


class TCPRPCInterface:
    def __init__(self, host: str, port: int) -> None:
        self.host = host
        self.port = port

    def request(self, payload: bytes) -> bytes:
        # The server closes the connection after one response, so connect each time
        with socket.create_connection((self.host, self.port)) as sock:
            sock.sendall(payload)
            # The server reads until EOF, so mark the end of the request
            sock.shutdown(socket.SHUT_WR)

            chunks = []
            while chunk := sock.recv(4096):
                chunks.append(chunk)
            return b"".join(chunks)
