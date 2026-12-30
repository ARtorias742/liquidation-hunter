"""
Clock protocol for time management.

Provides a unified interface for time access, enabling deterministic replay
by injecting a ReplayClock instead of using wall-clock time.
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass


class Clock(ABC):
    """Abstract clock protocol for time operations."""

    @abstractmethod
    def now_ns(self) -> int:
        """Return current time in nanoseconds (monotonic)."""
        ...

    @abstractmethod
    def now_ms(self) -> int:
        """Return current time in milliseconds (monotonic)."""
        ...

    @abstractmethod
    def now_sec(self) -> float:
        """Return current time in seconds (monotonic)."""
        ...

    @abstractmethod
    def wall_now_ns(self) -> int:
        """Return current wall-clock time in nanoseconds."""
        ...

    @abstractmethod
    def wall_now_ms(self) -> int:
        """Return current wall-clock time in milliseconds."""
        ...

    @abstractmethod
    async def sleep(self, seconds: float) -> None:
        """Sleep for the given number of seconds."""
        ...


class LiveClock(Clock):
    """Live clock using system time (perf_counter_ns for monotonic, time_ns for wall)."""

    def now_ns(self) -> int:
        return time.perf_counter_ns()

    def now_ms(self) -> int:
        return self.now_ns() // 1_000_000

    def now_sec(self) -> float:
        return self.now_ns() / 1e9

    def wall_now_ns(self) -> int:
        return time.time_ns()

    def wall_now_ms(self) -> int:
        return self.wall_now_ns() // 1_000_000

    async def sleep(self, seconds: float) -> None:
        import asyncio
        await asyncio.sleep(seconds)


@dataclass
class ReplayClock(Clock):
    """
    Deterministic clock for replay mode.

    Advances time based on event timestamps, enabling exact reproduction
    of historical runs without real-time delays.
    """
    start_ns: int = 0
    current_ns: int = 0
    wall_start_ns: int = 0
    wall_current_ns: int = 0
    _speed_factor: float = 1.0  # >1 = faster than real-time

    def __post_init__(self) -> None:
        if self.start_ns == 0:
            self.start_ns = time.perf_counter_ns()
        if self.current_ns == 0:
            self.current_ns = self.start_ns
        if self.wall_start_ns == 0:
            self.wall_start_ns = time.time_ns()
        if self.wall_current_ns == 0:
            self.wall_current_ns = self.wall_start_ns

    def set_time(self, timestamp_ns: int, wall_timestamp_ns: int | None = None) -> None:
        """Advance clock to the given timestamp (must be >= current)."""
        if timestamp_ns < self.current_ns:
            # Allow small backward jumps (e.g., due to timestamp precision issues)
            # by clamping to current time instead of raising
            if self.current_ns - timestamp_ns < 1_000_000:  # Less than 1ms difference
                timestamp_ns = self.current_ns
            else:
                raise ValueError(f"Cannot go back in time: {timestamp_ns} < {self.current_ns}")
        self.current_ns = timestamp_ns
        if wall_timestamp_ns is not None:
            self.wall_current_ns = wall_timestamp_ns
        else:
            # If no wall time provided, advance wall time at same rate
            if self.current_ns > self.start_ns:
                (timestamp_ns - self.start_ns) / (self.current_ns - self.start_ns)
                self.wall_current_ns = self.wall_start_ns + int(
                    (timestamp_ns - self.start_ns) / self._speed_factor
                )

    def advance_ns(self, delta_ns: int) -> None:
        """Advance clock by delta nanoseconds."""
        self.set_time(self.current_ns + delta_ns)

    def set_speed(self, factor: float) -> None:
        """Set replay speed factor (1.0 = real-time, >1 = faster)."""
        if factor <= 0:
            raise ValueError("Speed factor must be positive")
        self._speed_factor = factor

    def now_ns(self) -> int:
        return self.current_ns

    def now_ms(self) -> int:
        return self.current_ns // 1_000_000

    def now_sec(self) -> float:
        return self.current_ns / 1e9

    def wall_now_ns(self) -> int:
        return self.wall_current_ns

    def wall_now_ms(self) -> int:
        return self.wall_current_ns // 1_000_000

    async def sleep(self, seconds: float) -> None:
        import asyncio
        # In replay mode, sleep advances the clock
        delta_ns = int(seconds * 1e9 * self._speed_factor)
        self.advance_ns(delta_ns)
        # Still yield control to event loop
        await asyncio.sleep(0)


def create_clock(mode: str = "live", **kwargs) -> Clock:
    """Factory function to create appropriate clock."""
    if mode == "live":
        return LiveClock()
    elif mode == "replay":
        return ReplayClock(**kwargs)
    else:
        raise ValueError(f"Unknown clock mode: {mode}")