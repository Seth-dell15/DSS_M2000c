"""Local UDP receiver for DCS JSON telemetry datagrams."""

import logging
import math
import socket
from collections.abc import Callable
from typing import Self

from dss.models import FlightSnapshot

from .frame_parser import TelemetryFrameError, parse_dcs_frame

LOGGER = logging.getLogger(__name__)


class DcsUdpReceiver:
    """Bind a UDP socket and normalize each received DCS datagram."""

    def __init__(
        self,
        host: str,
        port: int,
        *,
        timeout: float | None = None,
        on_error: Callable[[TelemetryFrameError], None] | None = None,
    ) -> None:
        if isinstance(port, bool) or not isinstance(port, int) or not 0 <= port <= 65535:
            raise ValueError("port must be an integer between 0 and 65535")
        if timeout is not None and (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not math.isfinite(timeout)
            or timeout <= 0
        ):
            raise ValueError("timeout must be a finite positive number or None")
        self._host = host
        self._port = port
        self._timeout = timeout
        self._on_error = on_error
        self._socket: socket.socket | None = None

    def __enter__(self) -> Self:
        if self._socket is not None:
            raise RuntimeError("receiver is already open")

        datagram_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            datagram_socket.bind((self._host, self._port))
            datagram_socket.settimeout(self._timeout)
        except OSError:
            datagram_socket.close()
            raise
        self._socket = datagram_socket
        return self

    def __exit__(self, *_: object) -> None:
        if self._socket is not None:
            self._socket.close()
            self._socket = None

    @property
    def local_address(self) -> tuple[str, int]:
        if self._socket is None:
            raise RuntimeError("receiver is not open")
        host, port = self._socket.getsockname()[:2]
        return str(host), int(port)

    def receive(self) -> FlightSnapshot | None:
        """Receive a single datagram; report and skip invalid frames."""
        if self._socket is None:
            raise RuntimeError("receiver is not open")
        payload, _ = self._socket.recvfrom(65535)
        try:
            return parse_dcs_frame(payload)
        except TelemetryFrameError as error:
            if self._on_error is not None:
                self._on_error(error)
            else:
                LOGGER.warning("Discarding invalid DCS telemetry datagram: %s", error)
            return None
