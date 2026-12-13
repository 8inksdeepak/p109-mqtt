# P109 | Coating Monitor

**Measurement system prototype · Project update · 13 December 2026**

[Code guide](docs/CODE_GUIDE.md) · [What we can show](#what-can-we-show-today) · [Reading the dashboard](#how-do-i-read-the-dashboard) · [First trial](#what-would-we-check-during-a-trial) · [Run the example](#run-a-local-measurement-stream) · [Browser setup](https://github.com/8inksdeepak/p109-mqtt/blob/ui/operator-dashboard/DASHBOARD.md)

## Why are we doing this?

If I see a thin area on the foil after a coating trial, my first question is **what changed at that point?** I want to check how much material each pump supplied, how fast the foil moved and what happened in the dryer.

P109 brings these measurements together under one trial number. The aim is to review the result while the setup is still available, so we can decide what to check before the next run. The dashboard reads measurements. The existing machine controls operate the line.

## What can we show today?

We can generate a test run, record the readings and replay supported thickness files. The browser dashboard shows how readings change over time. The expanded local station adds a phone layout, trial selection and a camera preview. We still need to verify a complete coating trial with the instruments, machine readings and video aligned.

| Where to look | What is available |
| --- | --- |
| [Main branch](https://github.com/8inksdeepak/p109-mqtt/tree/main) | The measurement tools, simulator, recorder, file replay, data format and tests. Start here to try the example below. |
| [Operator dashboard branch](https://github.com/8inksdeepak/p109-mqtt/tree/ui/operator-dashboard) | The same tools and a read-only browser dashboard. Follow the [start instructions](https://github.com/8inksdeepak/p109-mqtt/blob/ui/operator-dashboard/DASHBOARD.md) on that branch. |
| Local station preview | The two screenshots below show the expanded station with simulated data. The expanded application and private trial files are outside this repository. |

![Desktop preview of the simulated DEMO trial showing the path of the foil, pump flow and temperature readings](docs/images/overview-demo.png)

*Figure 1. Follow the gold line from the coating roll, through the dryer and back along the return path. The heading says SIMULATION. Every value on this screen was generated for the demonstration.*

## How do I read the dashboard?

1. **Check the trial and the source.** Simulation uses generated values. Replay uses earlier measurements. For a live source, check when each reading arrived and compare it with the machine display.
2. **Look at the flow and line speed together.** Flow tells us how much material we supply per minute. At the same flow, a faster line spreads that material over a longer piece of foil.
3. **Check the thickness across the foil.** A scan shows the thickness at different positions from one side to the other. The average can hide a thin area or a thick edge. A coating-only result also needs the thickness of the base foil.
4. **Review the temperature curve.** A final reading can look normal even if the temperature was higher during drying. The graph shows when to look more closely.
5. **Leave missing readings empty.** A dash means that the dashboard has no usable value for the field. A measured zero has a different meaning.

### What can we see on a phone?

<img src="docs/images/trends-phone-demo.png" alt="Phone preview of the simulated flow and pressure trends for Dosing 1" width="300">

*Figure 2. In the local station preview, the green line shows how the flow changed. The displayed value is 81.94 millilitres per minute. The pressure below it is 1,578 millibar, which is 1.578 bar. These are sample values for reading the screen.*

## What would we check during a trial?

| Step | What I would check | Why it matters |
| --- | --- | --- |
| Before recording | Confirm the trial number, foil reference, units and required sensors. | The recorder and each measurement source need to refer to the same run. |
| During coating | Check that the readings are changing and being saved. Note the time of any adjustment. | Seeing a value on screen alone cannot confirm that it was saved. |
| After coating | Reopen the recording and compare the time range, original values and any gaps. | Another person should be able to review the run without looking for separate files. |
| Before comparing runs | Check the sensor positions, foil movement and device clocks. | Two sensors can see different parts of the foil at the same time. |

### Can I import my own readings?

The [replay command](#replay-a-local-gauge-export) reads supported P086 and P089 gauge exports from a local file. The browser has no general CSV or Excel upload button. Keep original files in private storage and check the units and timestamps before comparing results.

### What is still open?

- Compare each sensor with a known reference and repeat the thickness measurement across the foil.
- Check that delayed or missing readings and complete scans survive recording and reopening.
- Match a visible change on the foil to the correct measurement time and position.
- Ask a second person to reopen the trial and verify the backup against the original data.

For now, use the original instrument files for analysis. A chart shows a selection of points and can leave out short changes.

## How do the readings reach the screen?

A small message carries the trial number, measurement, unit, time and quality. MQTT passes those messages from the source to the recorder and the dashboard. The recorder saves them locally. We can test that path with generated data without connecting to a machine.

**What runs the screen?** Python supplies the latest readings. JavaScript in the browser draws the charts. The recorder saves messages independently. Node-RED and FlowFuse are optional.

The [illustrated code guide](docs/CODE_GUIDE.md) follows one simulated thickness reading through the program. It shows the [published dashboard](docs/images/browser-demo.png), explains each file and walks through a seven-second run with 3,243 saved messages. The guide also shows why the recorder saved 700 thickness readings while the screen showed one complete scan.

The commands below apply to the code published on GitHub. Start with the simulator, then follow the browser setup on the operator dashboard branch if you want to view the readings.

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

## Optional Node-RED example

**The dashboard runs with Python and browser JavaScript. You can skip this section.** The [Node-RED example](examples/node-red-mqtt-in.json) lets you see one stream of simulated thickness messages in the Debug panel. It has no FlowFuse Dashboard widgets.

1. With the local demonstration broker running, import the example into Node-RED on the same host and network namespace.
2. Open **Simulated gauge readings** and edit its MQTT broker configuration. In **Security**, use the local `p109-reader` account and its generated password from `~/.p109-mqtt/credentials.json`. Keep that file private.
3. Deploy the flow and start the simulator. The Debug panel shows the message. Check `msg.payload.value`, `msg.payload.unit` and `msg.payload.quality` together.

A FlowFuse Dashboard chart would be a separate addition. See [where Node-RED and FlowFuse fit](docs/CODE_GUIDE.md#where-do-node-red-and-flowfuse-fit) for the exact data path.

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

Tests check the schema against the channel catalog, complete scan generation, signed conversion, missing measurements and duplicate handling. With `mosquitto` on `PATH` or the `MOSQUITTO` environment variable set to its executable, the suite also starts disposable loopback brokers and exercises publishing, recording, replay and recovery after an outage. Test gauge rows are synthetic. [Measurement entry point](p109_mqtt.py)
