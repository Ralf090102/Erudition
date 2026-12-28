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

    def end(self, programs: int, seconds: float = 10) -> bool:
        """Whether so many programs took hold and every one of them has ended, waiting `seconds` for it at most."""
        until = time.monotonic() + seconds
        with self._listener:
            for _ in range(programs):
                try:
                    self._listener.settimeout(max(0.01, until - time.monotonic()))
                    held = self._listener.accept()[0]
                    with held:
                        held.settimeout(max(0.01, until - time.monotonic()))
                        held.recv(1)
                except ConnectionResetError:
                    continue  # platform: how Windows tells that a program was ended
                except TimeoutError:
                    return False
        return True
