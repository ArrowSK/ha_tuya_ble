"""Conservative estimated state for the unmodified TESLA laser firmware."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class LaserSession:
    """Only commands sent by HA establish an estimated play session.

    The device does not report its timeout. Unknown is represented by None,
    never by the stale physical datapoint cached across reconnects.
    """

    deadline: float | None = None
    explicit_off: bool = False

    def start(self, now: float) -> None:
        self.deadline = now + 300.0
        self.explicit_off = False

    def stop(self) -> None:
        self.deadline = None
        self.explicit_off = True

    def invalidate(self) -> None:
        self.deadline = None
        self.explicit_off = False

    def state(self, now: float) -> bool | None:
        if self.deadline is not None:
            return now < self.deadline
        return False if self.explicit_off else None

    def remaining(self, now: float) -> float | None:
        if self.deadline is None:
            return None
        return max(0.0, self.deadline - now)
