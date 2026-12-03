"""High-fidelity BridgeSession test harness preserving real safety invariants."""
from __future__ import annotations

import threading
from typing import Callable, Iterable

from ninja_daily.bridge_controller import BridgeSession


class FakeAndroidBridge:
    """Minimal Android accessibility bridge stub backed by real BridgeSession checks."""

    def __init__(
        self,
        frames: Iterable[bytes] = (),
        *,
        ready: bool = True,
        foreground: bool = True,
        stopped: bool = False,
        tap_result: bool = True,
        swipe_result: bool = True,
        back_result: bool = True,
        on_tap: Callable[[int, int], bool] | None = None,
        on_swipe: Callable[[int, int, int, int, int], bool] | None = None,
    ) -> None:
        self._frames = list(frames)
        self._frame_index = 0
        self.ready = ready
        self.foreground = foreground
        self.stopped = stopped
        self.tap_result = tap_result
        self.swipe_result = swipe_result
        self.back_result = back_result
        self.on_tap = on_tap
        self.on_swipe = on_swipe
        self.taps: list[tuple[int, int]] = []
        self.swipes: list[tuple[int, int, int, int, int]] = []
        self.backs: int = 0
        self.captures: int = 0

    def isReady(self) -> bool:
        return self.ready

    def isGameForeground(self) -> bool:
        return self.foreground

    def isStopped(self) -> bool:
        return self.stopped

    def capturePng(self) -> bytes:
        self.captures += 1
        if not self._frames:
            return b""
        idx = min(self._frame_index, len(self._frames) - 1)
        self._frame_index += 1
        return self._frames[idx]

    def tap(self, x: int, y: int) -> bool:
        self.taps.append((x, y))
        if self.on_tap is not None:
            return bool(self.on_tap(x, y))
        return self.tap_result

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int) -> bool:
        self.swipes.append((x1, y1, x2, y2, duration_ms))
        if self.on_swipe is not None:
            return bool(self.on_swipe(x1, y1, x2, y2, duration_ms))
        return self.swipe_result

    def back(self) -> bool:
        self.backs += 1
        return self.back_result


def make_verified_session(
    *,
    frames: Iterable[bytes] = (),
    viewport: tuple[int, int, int, int] | None = None,
    deadline: float | None = None,
    day: str | None = None,
    day_provider: Callable[[], str] | None = None,
    clock: Callable[[], float] | None = None,
    stop_event: threading.Event | None = None,
    bridge: FakeAndroidBridge | None = None,
) -> tuple[BridgeSession, FakeAndroidBridge]:
    """Build a real ``BridgeSession`` wired to ``FakeAndroidBridge``."""
    active_bridge = bridge if bridge is not None else FakeAndroidBridge(frames=frames)
    session = BridgeSession(
        active_bridge,
        viewport=viewport,
        stop_event=stop_event,
        deadline=deadline,
        day=day,
        day_provider=day_provider,
        clock=clock,
    )
    return session, active_bridge
