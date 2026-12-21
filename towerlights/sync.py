"""Decide how the model should be lit right now."""
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from .feed import AUSTIN
from .sun import sunset

DEFAULT_PRESETS = {"white": 1, "top": 2, "full": 3, "one": 4}


@dataclass(frozen=True)
class Settings:
    presets: dict = field(default_factory=lambda: dict(DEFAULT_PRESETS))
    lights_off: time = time(0, 0)


def evening(day: date, settings: Settings):
    """The lit window for one night: from sunset until the lights-off time (after midnight if earlier than sunset)."""
    start = sunset(day, AUSTIN)
    end = datetime.combine(day, settings.lights_off, AUSTIN)
    if end <= start:
        end = datetime.combine(day + timedelta(days=1), settings.lights_off, AUSTIN)
    return start, end


def plan(now: datetime, nights: dict, settings: Settings):
    """Return (window, preset, why). window names the stretch of time the choice holds for; preset None means off."""
    today = now.astimezone(AUSTIN).date()
    for day in (today, today - timedelta(days=1)):
        start, end = evening(day, settings)
        if start <= now < end:
            night = nights.get(day)
            state = night.state if night else "white"
            why = f"{day}: {night.title}" if night else f"{day}: no special lighting announced"
            preset = None if state == "dark" else settings.presets[state]
            return ("evening", day), preset, f"{state} ({why})"
    next_evening = today if now < evening(today, settings)[0] else today + timedelta(days=1)
    return ("off", next_evening), None, "off until sunset"
