# P109 operator dashboard

A dedicated, read-only browser interface for the MQTT measurement stream. No raw JSON, MQTT topics, schema metadata or debug panels appear in the operator view. The existing MQTT recorder and Node-RED example are unchanged.

## Start

Use the same Python environment as the MQTT project and start the broker as documented in [README.md](README.md). In a separate terminal:

    python dashboard.py --environment simulation --trial demo

Open **http://127.0.0.1:8080/** in a browser. Start a test stream in another terminal:

    python p109_mqtt.py simulate --trial demo --scenario steady --seconds 60

On Windows, use the project's venv Python executable instead of python if necessary. Use --port 8081 if 8080 is already occupied. For an existing broker, set the P109_MQTT_* reader credentials and TLS settings as described in README.md; do not use publisher credentials.

## Behavior

- Shows total flow, measured thickness, web speed, dryer temperature, pump flow and pressures, recent thickness trend, and the last completed cross-web scan.
- Additional temperatures, tension, web length and scan information are collapsed by default.
- Source mode is always labeled. Choose simulation, replay or live explicitly using --environment. Do not mix trial data: use --trial, or the first observed measurement trial is selected until reconnect/restart. For a new trial restart with its ID.
- Invalid, missing, stale or disconnected measurements are not presented as current readings. Scalar freshness is four seconds since receipt; this is not a guarantee of instrument timestamp freshness. Uncertain readings are labeled; the last completed profile is labeled by age. Event information is the latest received event, not an independently verified alarm state.
- The display is sampled; the MQTT recorder is still responsible for full-rate data and archival. No machine commands, setpoint writes, camera feeds or invented alarm limits are included.
- The HTTP interface binds only to 127.0.0.1, uses no third-party browser services, and does not expose MQTT credentials. It does not provide web authentication; do not expose it through a network proxy without appropriate authentication and access controls.

## Verify

    python -m unittest discover -s tests -v

For a browser smoke test, open the dashboard before starting the simulator, observe the cards and pump values, wait at least six seconds for a complete profile, then stop the simulator and confirm that stale values become unavailable. Stop the broker to verify the disconnected state.

