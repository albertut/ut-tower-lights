"""Sunset time for a place and day (NOAA's solar equations), accurate to about a minute."""
import math
from datetime import date, datetime, timedelta, timezone

UT_TOWER = (30.2862, -97.7394)


def sunset(day: date, tz, lat=UT_TOWER[0], lon=UT_TOWER[1]) -> datetime:
    n = day.timetuple().tm_yday
    g = 2 * math.pi / 365 * (n - 1)  # fractional year at noon
    eqtime = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                       - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    phi = math.radians(lat)
    cos_ha = math.cos(math.radians(90.833)) / (math.cos(phi) * math.cos(decl)) - math.tan(phi) * math.tan(decl)
    ha = math.degrees(math.acos(max(-1.0, min(1.0, cos_ha))))
    minutes_utc = 720 - 4 * (lon - ha) - eqtime
    midnight = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    return (midnight + timedelta(minutes=minutes_utc)).astimezone(tz)
