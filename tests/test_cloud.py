import json
import unittest
from datetime import date, datetime, time

from towerlights.cloud import look, run, tonight
from towerlights.feed import AUSTIN, Night
from towerlights.sync import Settings

S = Settings(lights_off=time(22, 0))
NIGHTS = {date(2026, 11, 27): Night("top", "Longhorns Best Aggies"),
          date(2026, 12, 31): Night("dark", "Dark for fireworks")}
API, STAGED = "uttower/api", "uttower/cloud/staged"
OFF = '{"on":false}'


def at(y, mo, d, h, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=AUSTIN)


def save(win):
    return json.dumps({"psave": 6, "o": True, "n": "Tonight", "win": win}, separators=(",", ":"))


class FakeBroker:
    def __init__(self, retained=None):
        self.store = dict(retained or {})
        self.sent = []

    def retained(self, topic):
        return self.store.get(topic)

    def send(self, topic, payload):
        self.sent.append((topic, payload))

    def publish(self, topic, payload):
        self.store[topic] = payload

    def clear(self, topic):
        self.store.pop(topic, None)


def go(broker, when, nights=NIGHTS):
    return run(when, nights, S, broker, "uttower", log=lambda _: None, pause=lambda _: None)


class CloudTest(unittest.TestCase):
    def test_looks(self):
        self.assertEqual(look(None), "T=0")
        self.assertEqual(look(2), "T=1&PL=2")

    def test_tonight_looks_ahead_in_the_daytime(self):
        self.assertEqual(tonight(at(2026, 11, 27, 9), NIGHTS, S)[:2], (False, 2))
        self.assertEqual(tonight(at(2026, 11, 27, 20), NIGHTS, S)[:2], (True, 2))
        self.assertEqual(tonight(at(2026, 11, 27, 23), NIGHTS, S)[:2], (False, 1))   # after lights-off: tomorrow
        self.assertEqual(tonight(at(2026, 12, 31, 12), NIGHTS, S)[:2], (False, None))

    def test_daytime_run_stages_the_look_then_switches_back_off(self):
        b = FakeBroker()
        self.assertTrue(go(b, at(2026, 11, 27, 9)))
        self.assertEqual(b.sent, [(API, save("T=1&PL=2")), (API, OFF)])
        self.assertEqual(b.store, {STAGED: "T=1&PL=2"})   # nothing retained where WLED listens

    def test_evening_run_leaves_the_new_look_showing(self):
        b = FakeBroker()
        self.assertTrue(go(b, at(2026, 11, 27, 20)))
        self.assertEqual(b.sent, [(API, save("T=1&PL=2"))])

    def test_same_look_sends_nothing(self):
        b = FakeBroker()
        go(b, at(2026, 11, 27, 9))
        for when in (at(2026, 11, 27, 12), at(2026, 11, 27, 20), at(2026, 11, 27, 21, 45)):
            self.assertFalse(go(b, when))
        self.assertEqual(len(b.sent), 2)

    def test_next_day_goes_back_to_white(self):
        b = FakeBroker()
        go(b, at(2026, 11, 27, 9))
        self.assertTrue(go(b, at(2026, 11, 28, 4, 53)))   # a run that arrives hours late still does the right thing
        self.assertEqual(b.sent[-2:], [(API, save("T=1&PL=1")), (API, OFF)])

    def test_a_late_run_never_switches_the_lights_on_outside_the_evening(self):
        b = FakeBroker()
        for when in (at(2026, 11, 27, 23), at(2026, 11, 28, 2), at(2026, 11, 28, 7)):
            go(b, when)
        self.assertEqual(b.sent[-1], (API, OFF))

    def test_new_announcement_mid_evening_changes_the_look(self):
        b = FakeBroker()
        go(b, at(2026, 11, 26, 20))
        later = dict(NIGHTS)
        later[date(2026, 11, 26)] = Night("full", "Late announcement")
        self.assertTrue(go(b, at(2026, 11, 26, 20, 15), later))
        self.assertEqual(b.sent[-1], (API, save("T=1&PL=3")))

    def test_dark_night_is_staged_as_off(self):
        b = FakeBroker()
        go(b, at(2026, 12, 31, 12))
        self.assertEqual(b.sent[0], (API, save("T=0")))

    def test_old_retained_command_is_cleared(self):
        b = FakeBroker({API: '{"on":true,"ps":1}', STAGED: "T=1&PL=1"})
        self.assertFalse(go(b, at(2026, 12, 21, 9)))
        self.assertNotIn(API, b.store)


if __name__ == "__main__":
    unittest.main()
