"""No-op Chroma telemetry so no events are captured or sent."""

from __future__ import annotations

from overrides import override

from chromadb.telemetry import Telemetry, TelemetryEvent


class NoOpTelemetry(Telemetry):
    """Drop all Chroma telemetry events without calling posthog."""

    @override
    def capture(self, event: TelemetryEvent) -> None:
        return
