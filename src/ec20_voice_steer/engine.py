"""Decide which preset the camera should be on, from position events and the passing of time.

The engine knows nothing about arrays or cameras. It takes events from any source, keeps time with each event's
own timestamp, and returns a `Decision` when the shot should change. Nothing here sends anything.
"""

from collections import deque
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel, Field

from ec20_voice_steer.events import PositionEvent
from ec20_voice_steer.regions import Region
from ec20_voice_steer.visca import MAX_PRESET


class EngineConfig(BaseModel):
    home_preset: int = Field(default=0, ge=0, le=MAX_PRESET)
    """The wide shot. The engine returns here on silence and when more than one talker is active."""
    go_home: bool = True
    """With this off, silence and more than one talker leave the camera where it is, for a camera that is tracking."""
    dwell_ms: int = Field(default=800, ge=0)
    """A talker must stay in a new region this long before the shot changes."""
    hysteresis_m: float = Field(default=0.3, ge=0)
    """A talker stays in their region until they are this far outside it. For boxes and polygons."""
    hysteresis_deg: float = Field(default=5.0, ge=0)
    """The same margin for angular sectors."""
    silence_ms: int = Field(default=5000, ge=0)
    """With no talker in any region for this long, go home."""
    crosstalk_ms: int = Field(default=1500, ge=0)
    """Talkers trading between regions inside this window count as more than one talker. 0 turns this off."""
    cooldown_ms: int = Field(default=0, ge=0)
    """After leaving a preset, wait this long before returning to it. Home is exempt."""
    min_interval_ms: int = Field(default=1000, ge=0)
    """The rate limit: at least this long between any two recalls."""
    min_level_db: float | None = None
    """Ignore events quieter than this. Events with no level always pass."""
    require_voice: bool = False
    """Ignore events the array marks as not speech. Events with no speech flag always pass."""


class Reason(StrEnum):
    TALKER = "talker in region"
    SILENCE = "silence"
    CROSSTALK = "more than one talker"
    PRIORITY = "more than one talker, priority region"


@dataclass(frozen=True)
class Decision:
    preset: int
    reason: Reason
    region: str | None
    at: float


class DecisionEngine:
    def __init__(self, cfg: EngineConfig, regions: list[Region]) -> None:
        self.cfg, self.regions = cfg, regions
        self.current: int | None = None
        """The preset of the last decision, or None before the first one."""
        self._observed: Region | None = None
        self._candidate: str | None = None
        self._candidate_since = 0.0
        self._last_matched: float | None = None
        self._last_switch: float | None = None
        self._left_at: dict[int, float] = {}
        self._history: deque[tuple[float, Region]] = deque()

    def accepts(self, ev: PositionEvent) -> bool:
        if not ev.active:
            return False
        if self.cfg.require_voice and ev.voice is False:
            return False
        return not (
            self.cfg.min_level_db is not None and ev.level_db is not None and ev.level_db < self.cfg.min_level_db
        )

    def region_at(self, ev: PositionEvent) -> Region | None:
        """The first region that contains this event, with no margin and no memory. For showing, not deciding."""
        return next((r for r in self.regions if r.contains(ev)), None)

    def feed(self, ev: PositionEvent) -> Decision | None:
        if not self.accepts(ev):
            return None
        now = ev.monotonic
        region = self._observe(ev)
        if region is None:
            self._candidate = None
            return None
        self._last_matched = now
        self._history.append((now, region))
        self._prune(now)
        if self._crosstalk():
            self._candidate = None
            first = self._priority_region()
            if first is not None:
                return self._switch(first.preset, Reason.PRIORITY, first.name, now)
            if not self.cfg.go_home:
                return None
            return self._switch(self.cfg.home_preset, Reason.CROSSTALK, None, now)
        if region.preset == self.current:
            self._candidate = None
            return None
        if self._candidate != region.name:
            self._candidate, self._candidate_since = region.name, now
        dwell_ms = self.cfg.dwell_ms if region.dwell_ms is None else region.dwell_ms
        if now - self._candidate_since < dwell_ms / 1000:
            return None
        left = self._left_at.get(region.preset)
        if left is not None and now - left < self.cfg.cooldown_ms / 1000:
            return None
        return self._switch(region.preset, Reason.TALKER, region.name, now)

    def tick(self, now: float) -> Decision | None:
        """Call this as time passes. Silence can only be noticed here, because silence sends no events."""
        if self._last_matched is None or now - self._last_matched < self.cfg.silence_ms / 1000:
            return None
        self._observed, self._candidate = None, None
        self._history.clear()
        if not self.cfg.go_home:
            return None
        return self._switch(self.cfg.home_preset, Reason.SILENCE, None, now)

    def _observe(self, ev: PositionEvent) -> Region | None:
        """The region this event counts for. The last region wins while the talker is within its margin."""
        m, deg = self.cfg.hysteresis_m, self.cfg.hysteresis_deg
        if self._observed is None or not self._observed.contains(ev, m, deg):
            self._observed = next((r for r in self.regions if r.contains(ev)), None)
        return self._observed

    def _prune(self, now: float) -> None:
        while self._history and now - self._history[0][0] > self.cfg.crosstalk_ms / 1000:
            self._history.popleft()

    def _crosstalk(self) -> bool:
        """Two presets in the same instant, or a trade such as A, B, A inside the window. A walk from A to B is
        one change and doesn't count."""
        if self.cfg.crosstalk_ms == 0:
            return False
        changes = 0
        for (t0, r0), (t1, r1) in zip(self._history, list(self._history)[1:], strict=False):
            if r0.preset != r1.preset:
                changes += 1
                if t0 == t1 or changes >= 2:
                    return True
        return False

    def _priority_region(self) -> Region | None:
        """Among the regions heard in the crosstalk window, the one that outranks all the others, if there is
        exactly one preset at the top priority."""
        heard = [region for _, region in self._history]
        top = max(region.priority for region in heard)
        at_top = {region.preset: region for region in heard if region.priority == top}
        if len(at_top) != 1 or all(region.priority == top for region in heard):
            return None
        return next(iter(at_top.values()))

    def _switch(self, preset: int, reason: Reason, region: str | None, now: float) -> Decision | None:
        if preset == self.current:
            return None
        if self._last_switch is not None and now - self._last_switch < self.cfg.min_interval_ms / 1000:
            return None
        if self.current is not None:
            self._left_at[self.current] = now
        self.current, self._last_switch, self._candidate = preset, now, None
        return Decision(preset, reason, region, now)
