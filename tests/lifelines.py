"""Whether a program that a test had started is still there, known by a connection that ends with it. Its number doesn't
say so: Windows gives a number away again at once, and one that was gone is there again a moment later."""

from __future__ import annotations

import socket
import time


class Lifelines:
    """`line` is the line of Python that a program holds its connection with; it needs no other."""

    def __init__(self) -> None:
        self._listener = socket.create_server(("127.0.0.1", 0))
        self.line = f"import socket; lifeline = socket.create_connection({self._listener.getsockname()!r})"

    def told(self, programs: int, seconds: float = 10) -> str:
        """How many of so many programs took hold and how many of them have ended, waiting `seconds` for it at most: a
        program that never took hold is a machine that was too slow for the test, one that hasn't ended was missed."""
        until, began, ended = time.monotonic() + seconds, 0, 0
        with self._listener:
            for _ in range(programs):
                try:
                    self._listener.settimeout(max(0.01, until - time.monotonic()))
                    held = self._listener.accept()[0]
                except TimeoutError:
                    break
                began += 1
                with held:
                    try:
                        held.settimeout(max(0.01, until - time.monotonic()))
                        held.recv(1)
                        ended += 1
                    except ConnectionResetError:
                        ended += 1  # platform: how Windows tells that a program was ended
                    except TimeoutError:
                        continue
        return f"{began} began, {ended} ended"
