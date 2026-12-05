"""Connection probe fault. The message stays a status word, never a response body."""

from __future__ import annotations


class ProbeFault(Exception):
    def __init__(self, status: str) -> None:
        self.status = status
        super().__init__(status)
