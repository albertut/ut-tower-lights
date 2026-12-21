import unittest
from datetime import date, datetime

from towerlights.cloud import command, run
from towerlights.feed import AUSTIN, Night
from towerlights.sync import Settings

S = Settings()
NIGHTS = {date(2026, 11, 27): Night("top", "Longhorns Best Aggies"),
          date(2026, 12, 31): Night("dark", "Dark for fireworks")}


def at(y, mo, d, h, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=AUSTIN)


class FakeBroker:
    def __init__(self, retained=None):
        self.store = dict(retained or {})
        self.sent = []

    def retained(self, topic):
        return self.store.get(topic)

    def publish(self, topic, payload):
        self.store[topic] = payload
        self.sent.append((topic, payload))


def quiet(_):
    pass


class CloudTest(unittest.TestCase):
    def test_commands(self):
        self.assertEqual(command(None), '{"on":false}')
        self.assertEqual(command(2), '{"on":true,"ps":2}')

    def test_first_run_in_the_evening_sends_the_look(self):
        b = FakeBroker()
        self.assertTrue(run(at(2026, 11, 27, 20), NIGHTS, S, b, "uttower", quiet))
        self.assertEqual(b.sent, [("uttower/api", '{"on":true,"ps":2}')])

    def test_same_plan_sends_nothing_again(self):
        b = FakeBroker()
        run(at(2026, 11, 27, 20), NIGHTS, S, b, "uttower", quiet)
        self.assertFalse(run(at(2026, 11, 27, 20, 15), NIGHTS, S, b, "uttower", quiet))
        self.assertEqual(len(b.sent), 1)

    def test_a_whole_night(self):
        b = FakeBroker()
        for when in (at(2026, 11, 27, 14), at(2026, 11, 27, 16), at(2026, 11, 27, 18), at(2026, 11, 27, 23),
                     at(2026, 11, 28, 0, 7), at(2026, 11, 28, 9), at(2026, 11, 28, 19)):
            run(when, NIGHTS, S, b, "uttower", quiet)
        self.assertEqual([p for _, p in b.sent],
                         ['{"on":false}', '{"on":true,"ps":2}', '{"on":false}', '{"on":true,"ps":1}'])

    def test_new_announcement_mid_evening_changes_the_look(self):
        b = FakeBroker()
        run(at(2026, 11, 26, 20), NIGHTS, S, b, "uttower", quiet)
        later = dict(NIGHTS)
        later[date(2026, 11, 26)] = Night("full", "Late announcement")
        self.assertTrue(run(at(2026, 11, 26, 20, 15), later, S, b, "uttower", quiet))
        self.assertEqual(b.sent[-1][1], '{"on":true,"ps":3}')

    def test_dark_night_stays_off(self):
        b = FakeBroker({"uttower/api": '{"on":false}'})
        self.assertFalse(run(at(2026, 12, 31, 21), NIGHTS, S, b, "uttower", quiet))


if __name__ == "__main__":
    unittest.main()
