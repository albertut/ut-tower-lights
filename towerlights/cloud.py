"""One cloud run: read UT's feed, decide tonight's look, and send it to the model over MQTT when it changes.

    python3 -m towerlights.cloud [--show]

There is nothing to keep running at home: a scheduled job runs this every few minutes, and the WLED
controller listens to an MQTT broker for commands.

The last command is published *retained* on <topic>/api. That one message does three jobs:
  - it is the memory between runs (a run only publishes when the command would change),
  - WLED gets it again whenever it reconnects, so a power or Wi-Fi blip heals itself,
  - a change made by hand in the WLED app is left alone until the next change of plan
    (sunset, lights-off, or a new announcement from UT).

Settings come from the environment:
  MQTT_TOKEN   broker login (required unless --show)
  MQTT_HOST    default mqtt.flespi.io
  MQTT_PORT    default 8883 (TLS)
  MQTT_TOPIC   WLED's device topic, default "uttower"
  LIGHTS_OFF   "HH:MM", default "00:00"
"""
import json
import os
import sys
import threading
from datetime import datetime, time

from .feed import AUSTIN, fetch_nights
from .sync import Settings, plan


def command(preset):
    """The WLED JSON API call for a preset; None means off."""
    body = {"on": False} if preset is None else {"on": True, "ps": preset}
    return json.dumps(body, separators=(",", ":"))


def run(now, nights, settings, broker, topic, log=print):
    """Send the planned look if it differs from the last command sent. Returns True when it published."""
    _, preset, why = plan(now, nights, settings)
    wanted = command(preset)
    api = f"{topic}/api"
    if broker.retained(api) == wanted:
        log(f"No change: {'off' if preset is None else f'preset {preset}'}: {why}")
        return False
    broker.publish(api, wanted)
    log(f"Set {'off' if preset is None else f'preset {preset}'}: {why}")
    return True


class Broker:
    """The two things a run needs from MQTT: read a topic's retained message, and publish one."""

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

    def publish(self, topic, payload):
        info = self._client.publish(topic, payload, qos=1, retain=True)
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

    h, m = (int(x) for x in (os.environ.get("LIGHTS_OFF") or "00:00").split(":"))
    settings = Settings(lights_off=time(h, m))
    nights = fetch_nights()
    now = datetime.now(AUSTIN)

    if "--show" in argv:
        _, preset, why = plan(now, nights, settings)
        print(f"Now: {'off' if preset is None else f'preset {preset}'}: {why}")
        print(f"Would send: {command(preset)}")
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
