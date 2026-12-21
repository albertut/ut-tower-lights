"""One cloud run: read UT's feed and tell the model what tonight's look is.

    python3 -m towerlights.cloud [--show]

The model keeps its own clock. WLED's timers switch the lights on at sunset (by loading its "Tonight"
preset) and off at lights-off, so the nightly on and off never wait for this job. That matters because
the scheduler that runs this job can be hours late.

This job only keeps the "Tonight" preset right. On each run it works out the look for this evening (or
the coming one) and, when that differs from what it last staged:
  - rewrites the "Tonight" preset over MQTT. WLED shows a preset as it saves it, so
  - outside the evening it switches the lights straight back off (a short blink),
  - during the evening it leaves the new look showing.
What was last staged is kept as a retained message on <topic>/cloud/staged, which WLED doesn't listen to.
A run that finds nothing to change sends nothing, so a change made by hand in the WLED app is left alone.

Settings come from the environment:
  MQTT_TOKEN   broker login (required unless --show)
  MQTT_HOST    default mqtt.flespi.io
  MQTT_PORT    default 8883 (TLS)
  MQTT_TOPIC   WLED's device topic, default "uttower"
  LIGHTS_OFF   "HH:MM", default "22:00"; only used to tell evening from daytime. The time the lights
               actually go off is the timer set in WLED.
"""
import json
import os
import sys
import threading
import time as time_module
from datetime import datetime, time

from .feed import AUSTIN, fetch_nights
from .sync import Settings, plan


TONIGHT_PRESET = 6   # the WLED preset the sunset timer loads
SETTLE_SECONDS = 3   # give WLED time to save a preset before the next command


def look(preset):
    """What the "Tonight" preset should do, as a WLED HTTP-API string; None means stay off."""
    return "T=0" if preset is None else f"T=1&PL={preset}"


def tonight(now, nights, settings):
    """Return (lit_now, preset, why) for this evening if it is under way, otherwise for the coming one."""
    (window, day), preset, why = plan(now, nights, settings)
    if window == "evening":
        return True, preset, why
    night = nights.get(day)
    state = night.state if night else "white"
    why = f"{day}: {night.title}" if night else f"{day}: no special lighting announced"
    return False, (None if state == "dark" else settings.presets[state]), f"{state} ({why})"


def run(now, nights, settings, broker, topic, log=print, pause=time_module.sleep):
    """Stage tonight's look if it differs from the one staged last. Returns True when it sent anything."""
    lit_now, preset, why = tonight(now, nights, settings)
    wanted = look(preset)
    api, staged = f"{topic}/api", f"{topic}/cloud/staged"
    name = "off" if preset is None else f"preset {preset}"
    if broker.retained(api) is not None:
        broker.clear(api)   # left by the first version of this job; WLED would replay it on every reconnect
    if broker.retained(staged) == wanted:
        log(f"No change: tonight is {name}: {why}")
        return False
    save = {"psave": TONIGHT_PRESET, "o": True, "n": "Tonight", "win": wanted}
    broker.send(api, json.dumps(save, separators=(",", ":")))
    if not lit_now:
        pause(SETTLE_SECONDS)
        broker.send(api, '{"on":false}')
    broker.publish(staged, wanted)
    log(f"Staged {name} for tonight{' and showing it now' if lit_now else ''}: {why}")
    return True


class Broker:
    """What a run needs from MQTT: read a topic's retained message, and send, keep or clear one."""

    def __init__(self, host, port, token, timeout=15):
        import paho.mqtt.client as mqtt

        self.timeout = timeout
        self._connected = threading.Event()
        self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="tower-lights-cloud")
        self._client.username_pw_set(token, "")
        if port != 1883:
            self._client.tls_set()
        self._client.on_connect = self._on_connect
        self._client.connect(host, port, keepalive=30)
        self._client.loop_start()
        if not self._connected.wait(timeout):
            raise OSError(f"Couldn't sign in to the MQTT broker at {host}:{port}")

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if not reason_code.is_failure:
            self._connected.set()

    def retained(self, topic, wait=4):
        """The retained message on a topic, or None when there isn't one."""
        got, done = [], threading.Event()

        def on_message(client, userdata, msg):
            if msg.topic == topic and msg.retain:
                got.append(msg.payload.decode("utf-8", "replace"))
                done.set()

        self._client.on_message = on_message
        self._client.subscribe(topic, qos=1)
        done.wait(wait)
        self._client.unsubscribe(topic)
        return got[0] if got else None

    def send(self, topic, payload):
        """A one-off message: delivered now, not kept by the broker."""
        self._publish(topic, payload, retain=False)

    def publish(self, topic, payload):
        """A retained message: the broker keeps it and hands it to later subscribers."""
        self._publish(topic, payload, retain=True)

    def clear(self, topic):
        """Remove a topic's retained message."""
        self._publish(topic, b"", retain=True)

    def _publish(self, topic, payload, retain):
        info = self._client.publish(topic, payload, qos=1, retain=retain)
        info.wait_for_publish(self.timeout)
        if not info.is_published():
            raise OSError("The MQTT broker didn't confirm the message")

    def close(self):
        self._client.loop_stop()
        self._client.disconnect()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv

    def log(msg):
        print(f"{datetime.now(AUSTIN):%Y-%m-%d %H:%M} {msg}", flush=True)

    h, m = (int(x) for x in (os.environ.get("LIGHTS_OFF") or "22:00").split(":"))
    settings = Settings(lights_off=time(h, m))
    nights = fetch_nights()
    now = datetime.now(AUSTIN)

    if "--show" in argv:
        lit_now, preset, why = tonight(now, nights, settings)
        print(f"{'This evening' if lit_now else 'The coming evening'}: "
              f"{'off' if preset is None else f'preset {preset}'}: {why}")
        print(f"Tonight preset would be: {look(preset)}")
        for day in sorted(nights)[-5:]:
            print(f"  {day} {nights[day].state:5} {nights[day].title}")
        return 0

    token = os.environ.get("MQTT_TOKEN")
    if not token:
        print("MQTT_TOKEN is not set.", file=sys.stderr)
        return 2
    broker = Broker(os.environ.get("MQTT_HOST") or "mqtt.flespi.io",
                    int(os.environ.get("MQTT_PORT") or 8883), token)
    try:
        run(now, nights, settings, broker, os.environ.get("MQTT_TOPIC") or "uttower", log)
    finally:
        broker.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
