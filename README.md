# Model UT Tower lights, cloud edition

Lights a 3D-printed model of the UT Tower the way the real one is lit tonight, with nothing running at home
except the model itself.

- The model's WLED controller keeps its own clock: a timer loads its **Tonight** preset at Austin sunset,
  and another switches the lights off at 10 pm. Neither depends on the internet job below.
- A GitHub Actions job reads UT's official "Why is it lit?" feed (tower.utexas.edu) and rewrites the
  Tonight preset whenever tonight's look changes:
  - No post for tonight: **white** (preset 1)
  - "The top of the Tower will shine burnt orange": **orange top** (preset 2)
  - "The Tower will shine burnt orange": **all orange** (preset 3)
  - A "No. 1" in the windows: **preset 4**
  - "The Tower will go dark": **off**
- The job is scheduled every 15 minutes, but GitHub runs it late (hours, at times) and skips runs. So a
  special lighting shows up once a run has happened after UT's post; until then the model shows the last
  look it was given.
- WLED shows a preset as it saves it, so when the look changes in the daytime the model blinks on for a
  few seconds and goes off again.
- The command travels over MQTT: the job publishes it to a broker, and WLED listens to that broker.
- If you change the lights yourself in the WLED app, they stay that way until the next timer or change of look.

## Setup

1. **Broker.** Create a free account at flespi.io and make a token limited to MQTT on the topic `uttower/#`.
2. **WLED.** In Config -> Sync Interfaces -> MQTT: enable it, broker `mqtt.flespi.io`, port `1883`,
   the token as the password, device topic `uttower`. WLED's MQTT link is not encrypted, which is why the
   token should be limited to this one topic.
   In Config -> Time & Macros: turn on NTP, set the time zone and Austin's latitude and longitude, and add
   two timers: sunset -> preset 6 ("Tonight"), and 22:00 -> preset 5 ("Off", which holds `T=0`).
3. **GitHub.** In this repository's Settings -> Secrets and variables -> Actions, add a secret named
   `MQTT_TOKEN` holding the token. Optional variables: `MQTT_TOPIC` (default `uttower`) and
   `LIGHTS_OFF` (the workflow uses `22:00` when it isn't set; keep it the same as WLED's off timer).
4. Run the "Tower lights" workflow once by hand from the Actions tab to check it.

## Try it locally

    python3 -m towerlights.cloud --show     # prints tonight's plan, sends nothing
    python3 -m unittest discover -s tests -t .

The source is UT's posts, so an unannounced change to the real Tower won't show up.
