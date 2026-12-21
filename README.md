# Model UT Tower lights, cloud edition

Lights a 3D-printed model of the UT Tower the way the real one is lit tonight, with nothing running at home
except the model itself.

- Every 15 minutes in the evening (about 4 pm to midnight Austin time) a GitHub Actions job reads UT's official "Why is it lit?" feed (tower.utexas.edu).
- At Austin sunset it tells the model's WLED controller which preset to show. Lights go off at 10 pm.
  - No post for tonight: **white** (preset 1)
  - "The top of the Tower will shine burnt orange": **orange top** (preset 2)
  - "The Tower will shine burnt orange": **all orange** (preset 3)
  - A "No. 1" in the windows: **preset 4**
  - "The Tower will go dark": **off**
- The command travels over MQTT: the job publishes it to a broker, and WLED listens to that broker.
- If you change the lights yourself in the WLED app, they stay that way until the plan next changes
  (sunset, lights-off, or a new announcement).

## Setup

1. **Broker.** Create a free account at flespi.io and make a token limited to MQTT on the topic `uttower/#`.
2. **WLED.** In Config -> Sync Interfaces -> MQTT: enable it, broker `mqtt.flespi.io`, port `1883`,
   the token as the password, device topic `uttower`. WLED's MQTT link is not encrypted, which is why the
   token should be limited to this one topic.
3. **GitHub.** In this repository's Settings -> Secrets and variables -> Actions, add a secret named
   `MQTT_TOKEN` holding the token. Optional variables: `MQTT_TOPIC` (default `uttower`) and
   `LIGHTS_OFF` (the workflow uses `22:00` when it isn't set).
4. Run the "Tower lights" workflow once by hand from the Actions tab to check it.

## Try it locally

    python3 -m towerlights.cloud --show     # prints tonight's plan, sends nothing
    python3 -m unittest discover -s tests -t .

GitHub's scheduler can run a few minutes late, so "sunset" means sunset give or take.
The source is UT's posts, so an unannounced change to the real Tower won't show up.
