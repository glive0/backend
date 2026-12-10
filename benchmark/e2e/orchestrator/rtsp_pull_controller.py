"""Viewer-demand-driven RTSP/RTSPS On-Demand Pull lifecycle controller (MED-22)."""
from __future__ import annotations


class RtspPullController:
    """Coordinates viewer demand, MediaMTX pull/RTMP-forwarder start, and grace-period stop."""

    def __init__(self, grace_period_sec: float = 10.0) -> None:
        self.grace_period_sec = grace_period_sec
        self.active_viewers: set[str] = set()
        self.pull_active: bool = False
        self.grace_deadline: float | None = None

    def viewer_joined(self, viewer_id: str, now: float) -> str:
        self.active_viewers.add(viewer_id)
        self.grace_deadline = None
        if not self.pull_active:
            self.pull_active = True
            return "start_pull_and_forward"
        return "noop_already_pulling"

    def viewer_left(self, viewer_id: str, now: float) -> str:
        self.active_viewers.discard(viewer_id)
        if not self.active_viewers and self.pull_active:
            self.grace_deadline = now + self.grace_period_sec
            return "start_grace_period"
        return "noop_viewers_remaining"

    def tick(self, now: float) -> str:
        if self.pull_active and not self.active_viewers and self.grace_deadline is not None:
            if now >= self.grace_deadline:
                self.pull_active = False
                self.grace_deadline = None
                return "stop_pull_and_forward"
        return "noop"
