# P109 MQTT

Publish, validate and record P109 industrial measurements over MQTT. The same version 1.0 JSON envelope carries simulated process measurements, historical Micro-Epsilon readings and approved live telemetry. CODESYS and Printum operate the equipment. This package handles measurements only.

## Run a local measurement stream

Use Python 3.11 or newer. For the local demonstration, install Eclipse Mosquitto with its `mosquitto_passwd` utility and add both to `PATH`. An existing MQTT 3.1.1 broker can also supply the connection. [Mosquitto downloads](https://mosquitto.org/download/)

From the repository root on Windows, create the Python environment once.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Open three terminals in the repository root and run one command in each, in order.

| Terminal | Command | Expected result |
| --- | --- | --- |
| 1 · Broker | `.\.venv\Scripts\python.exe p109_mqtt.py broker` | Mosquitto listens on `127.0.0.1:18884` |
| 2 · Recorder | `.\.venv\Scripts\python.exe p109_mqtt.py subscribe --environment simulation --trial demo --sqlite .p109-mqtt/demo.sqlite3 --quiet` | Prints `Subscribed to` when ready and writes accepted messages to SQLite |
| 3 · Publisher | `.\.venv\Scripts\python.exe p109_mqtt.py simulate --trial demo --scenario steady --seconds 7` | Publishes a seven-second coating run with one complete thickness profile |

Use Ctrl+C to stop the recorder and broker. Omit `--quiet` to print each accepted topic and JSON envelope. On Linux or macOS, use `python3 -m venv .venv` and `.venv/bin/python` for the same commands. If Mosquitto is outside `PATH`, pass its executable path to `broker --mosquitto`. Run the demonstration broker under your regular user account.

## Connect Node-RED or FlowFuse

Import the example flow into Node-RED, open **Simulated gauge readings**, then edit the MQTT broker configuration. In **Security**, enter the `p109-reader` username and its generated password from `~/.p109-mqtt/credentials.json` on the broker computer. Deploy the flow and start the simulator. The Debug sidebar displays each gauge envelope. For a FlowFuse Dashboard widget, `msg.payload.value` contains the thickness in µm and `msg.payload.quality` carries its quality. The loopback example assumes Node-RED and Mosquitto share a network namespace. [Importable subscriber flow](examples/node-red-mqtt-in.json)

## Topics and payloads

```text
8inks/p109/<environment>/<system>/<device>/<kind>
8inks/p109/simulation/thickness/me01/telemetry
8inks/p109/replay/thickness/me01/telemetry
```

| Environment | Envelope origin | Source |
| --- | --- | --- |
| `simulation` | `SIMULATED` | Coupled coating model with a seed and selectable operating scenarios |
| `replay` | `REPLAY` | A local gauge export supplied to the replay command |
| `live` | `REAL` | An independently mapped, authorized measurement source on the configured broker |

The contract defines 112 device/signal pairs. Each envelope identifies its trial, signal, unit, source and receipt times, quality, publisher epoch, sequence and message ID. Source time may be null. Quality is `GOOD`, `UNCERTAIN`, `BAD` or `MISSING`. A scan profile contains transverse position and thickness for each point. [JSON Schema](schema.json)

Telemetry, profiles, events and camera metadata use QoS 1. Periodic heartbeats use QoS 0 and are retained as last-known observations. On unexpected disconnection the simulator’s retained QoS 1 last will marks its system heartbeat offline. The publisher queues up to 50,000 pending messages in SQLite per broker address and source environment. If delivery is interrupted, reconnect to the same broker and run `python p109_mqtt.py flush --environment simulation` or select `replay`. Message IDs survive retries. The recorder uses each ID as a primary key and acknowledges QoS 1 after validation and, when selected, database commit.

## Replay a local gauge export

With the Python environment active, start a subscriber for `--environment replay`. Then run the publisher with your local file.

```console
python p109_mqtt.py replay --format p086 --input gauge.csv --trial gauge-check
python p109_mqtt.py replay --format p089 --input gauge.csv.gz --trial sensor-tool --limit 100
```

P086 semicolon exports preserve the relative millisecond counter. P089 sensorTOOL exports preserve the instrument epoch time. Replay keeps the signed head readings, converts signed total thickness from mm to µm and records the input SHA-256 and row number. Historical numeric readings carry `UNCERTAIN` quality. Missing position and substrate references remain null. Use `--sha256` to require an expected file digest before any rows from that file are sent. Playback rate defaults to 100 rows/s.

## Use an existing broker

Configure the environment of the running command. Choose a reader account for `subscribe` and a publisher account scoped to the simulation or replay topics for the publishing commands.

| Setting | Meaning |
| --- | --- |
| `P109_MQTT_HOST`, `P109_MQTT_PORT` | Broker hostname and port. The local demo defaults to `127.0.0.1` and `18884`. |
| `P109_MQTT_USER`, `P109_MQTT_PASSWORD` | Credentials for this client connection |
| `P109_MQTT_TLS=1` | Enable TLS with system trust and hostname verification |
| `P109_MQTT_CA` | PEM CA file for private trust. Supplying it enables TLS. |
| `P109_MQTT_CERT`, `P109_MQTT_KEY` | Optional client certificate and key for mutual TLS |
| `P109_MQTT_STATE` | Local outbox and development credential directory. Defaults to `~/.p109-mqtt`. |

For a persistent subscriber session, use a unique `--client-id` and reopen the same SQLite archive after a disconnect. Broker retention and session settings determine what can be recovered. The local broker permits the reader to subscribe to measurement streams and restricts the publisher to simulator output and historical gauge telemetry. [Broker access rules](broker/acl)

## Verify

```console
python -m unittest discover -s tests -v
```

Tests check the schema against the channel catalog, complete scan generation, signed conversion, missing measurements and duplicate handling. With `mosquitto` on `PATH` or the `MOSQUITTO` environment variable set to its executable, the suite also starts disposable loopback brokers and exercises publishing, recording, replay and recovery after an outage. Test gauge rows are synthetic. All executable project logic is in one file. [Python entry point](p109_mqtt.py)
