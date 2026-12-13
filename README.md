# P109 | Coating Monitor

**Project update · 13 December 2026 · Measurement system prototype**

[The coating process](#how-do-we-coat-the-foil) · [Three trial examples](#what-can-go-wrong-even-when-the-pump-looks-normal) · [Dashboard](DASHBOARD.md) · [How the code works](docs/CODE_GUIDE.md) · [Run the example](#run-a-local-measurement-stream)

## Why are we doing this?

Suppose we finish a trial and see a thin strip along one side of the foil. Did less material reach the coating head? Did the foil move faster? Did we measure over the edge of the coating? **Which reading would help us decide what to check on the next run?**

I want the person coating the foil and the person taking the measurements to review that strip together, while the setup is still available. They need the trial number, the section of foil, the original readings and a note of what changed. P109 is the work to bring that information together.

## What can we show today?

The current **Coating Monitor** can show incoming measurements, a thickness profile, trends and a camera preview. An administrator at the station can record numbers and reopen a trial. The controls on the machine still operate the line. Pressing **Start recording** starts saving readings on the computer.

We have demonstrated the software with generated data. The remaining test is to follow one physical trial all the way from a reference measurement to a backup someone else can reopen. In particular, we need to check which part of the foil each reading belongs to.

![The current Overview page for the simulated DEMO run with dosing pumps, coating roll, dryer and return path](docs/images/overview-demo.png)

*Figure 1. Start at the coating roll and follow the gold line through the dryer and back. The screen says SIMULATION. All three pictures in this guide come from the same 14-second demonstration on the current station.*

**What is included here?** This repository contains the public measurement examples, the [operator guide](DASHBOARD.md) and a [walkthrough of the code](docs/CODE_GUIDE.md). The installed station provides the complete dashboard shown in the pictures. The commands below run the measurement examples independently.

## How do we coat the foil?

There are two paths to follow. The first is the liquid going to the coating head. The second is the foil carrying the coating through the machine.

```mermaid
flowchart LR
    A["Material vessel"] --> B["Pump and filter"]
    B --> C{"Where is the liquid going?"}
    C -->|Return| A
    C -->|Dose| D["Layer at the coating head"]
    D --> E["Foil over the coating roll"]
    E --> F["Wet coating"]
    F --> G["Dryer"]
    G --> H["Return path on the loop"]
    H --> E
```

*This is a simplified process drawing. A return pass tells us where the foil travels. Whether more material is applied on that pass depends on the trial.*

### 1. Identify the foil and the pass

The moving strip of foil is called the **web**. On a loop coater the ends are joined. The join, or splice, can pass a sensor several times. A mark that comes back at the same place on every lap can be one mark seen several times. Before comparing runs I would record which face we coated, which edge we call zero, where the reference mark is and which lap we are reviewing.

I would also keep a bare sample from the same foil. The gauge measures everything between its measuring surfaces. We need a reference to work out how much thickness the coating added.

### 2. Follow the material from the vessel to the head

Each pump has a requested flow and a measured flow. We also need to know where the liquid goes. In **dosing**, it goes towards the head. In **recirculation**, it returns to the supply. A running pump can show a large flow while adding nothing to its layer.

Pressure before and after the filter helps us investigate a change in flow. Subtract the downstream reading from the upstream reading in the same unit. Compare the difference at similar flow, material and temperature. A larger difference gives us something to investigate. The two pressure readings alone cannot identify the cause.

### 3. Apply the layers to the moving foil

The head distributes material across the width of the foil as it passes over the coating roll. A change affecting one layer can be hidden in the total, so we compare the contribution of each layer. If the centre looks good and only one edge changes, I would check the width, the position of the foil, the head and the edge liquid and suction on that side.

Flow is a volume per minute. Speed is a length per minute. Dividing the flow reaching the head by the speed gives the **volume supplied per metre** while moving. For example, 180 mL/min at 3 m/min gives 60 mL per metre. At 4 m/min the same supply gives 45 mL per metre. To estimate how much remains on the foil, we also need the coated width and the actual losses. For dry mass per area, we need material information and a check against a weighed sample of known area.

### 4. Follow the wet coating through the dryer

The dryer setting, the air temperature and the surface temperature of the foil answer different questions. Label each sensor by its location and what it sees. An infrared sensor can give a steady number while looking beside the foil. A contact probe measures where it touches. Check the target and the reference before trusting the curve.

For each pass I would record when that section entered and left the dryer, its temperature history and the result of the agreed drying check. A high peak on its own cannot tell us whether the coating was ready to handle.

### 5. Measure the result across the width

Start by comparing repeated scans of a stationary sample. This helps separate movement of the gauge from variation along the foil. During a moving scan, the gauge moves sideways while the foil moves forwards. The two ends of the graph can come from different lengths along the web.

![Selected return scan S000001 on the current Thickness Profile page showing the profile mean and both edges](docs/images/browser-demo.png)

*Figure 2. Read left to right for position across the foil in millimetres. Read up and down for total thickness in micrometres. The selected scan began on the right at 300 mm. Its first point was 68.53 µm. The mean of the 61 plotted points was 67.07 µm. The low point near 95 mm is worth comparing with the next pass.*

A micrometre (µm) is one thousandth of a millimetre. If the total is 85 µm and the matching bare foil is 15 µm, the added thickness is 70 µm. If both faces were coated, that difference includes both faces. To describe it as wet or dry we also need to know when and where we measured it. The simulated scan above has no matching bare foil reference, so **Wet thickness** stays empty.

### 6. Match the same piece of foil

Suppose the camera is 1.5 m downstream of the head. At a constant 3 m/min the foil travels 0.05 m each second. A mark passing the head at 10:00:00 would reach the camera at 10:00:30. Looking up the pump at 10:00:30 would put us half a minute late.

Those distances and times are an illustration. On the machine we need the measured path length, direction, lap, actual movement through any slowdown or stop, and a common time reference. If a change can be seen in both the video and the readings, use it to check the match. Until then, keep the time difference as an open question.

## What can go wrong even when the pump looks normal?

I ran the same 14-second model three times. Pump 2 had a request of **58 mL/min** in all three. I changed the scenario and kept the same simulated width, speed sequence and random seed.

| Simulation | Pump 2 reading | Pump 2 sent to the head | All layers at the head | Pressure drop across filter 2 |
| --- | ---: | ---: | ---: | ---: |
| A · Normal dosing | 58.66 mL/min | 58.66 mL/min | 181.11 mL/min | 0.188 bar |
| B · Pump 2 returning liquid | 58.66 mL/min | 0.00 mL/min | 122.46 mL/min | 0.188 bar |
| C · Restricted filter in the model | 39.30 mL/min | 39.30 mL/min | 161.76 mL/min | 0.708 bar |

**A and B look identical if I only check the pump.** The deciding information is the flow path. In C, the measured flow falls and the pressure difference rises. On a real trial I would check the route, both pressure readings and a separate measurement of the coating before concluding what happened.

These are the last available values for each signal. They can update at different times. The model calculates thickness partly from the supplied flow, so its thickness curve cannot independently prove a physical effect. [Run these three cases and see how the program calculates them](docs/CODE_GUIDE.md#run-the-three-coating-cases).

## How do I read the dashboard?

1. **Overview** gives the trial number, source, line speed, pump readings and dryer information. Check which readings are fresh. A dash means there is no usable value. Zero is a measurement.
2. **Thickness Profile** lets me choose a completed scan and compare the edges and centre. Save the selected profile before leaving the session.
3. **Trends** lets me look before and after an event. Use the same time range and units for both trials.
4. **Camera** shows the current picture. Pairing uses a private QR code. Video and its timing record are separate files. Reopening a saved trial does not turn the preview into the old recording.
5. **Diagnostics** helps identify a missing source. A connection indicator alone cannot tell me whether the foil was in view or a reading was calibrated.

<img src="docs/images/trends-phone-demo.png" alt="Phone view of the current Dosing 1 flow and pressure trends" width="300">

*Figure 3. On the phone, Dosing 1 shows 81.94 mL/min and 1,578 millibar. The same pressure is 1.578 bar. The Overview page rounds it to 1.58 bar.*

## What would we check during a trial?

| When | Person running the coating trial | Person recording the measurements |
| --- | --- | --- |
| Before the run | Identify the sample, coating side, reference, setup and intended change. | Agree one trial ID with the sources. Check units, locations, timing, missing channels and free storage. |
| At the start | Confirm which pass and material route we are using. | Select the correct source, start numeric recording and confirm the first saved reading. Check video separately if needed. |
| During the run | Note what changed, when it changed and which section of foil we marked. | Watch the original instrument and screen together. Record gaps, export the required scans and keep the original measurements. |
| At the end | Label the sample and record the drying and surface observations. | Stop the recordings. Reopen the trial, confirm the first and last times, check counts, units and missing values, then copy the originals and notes to backup. |
| At the review | Explain what stayed the same between runs. | Have a second person reopen the backup and find the marked change. Report what we can establish and what is still uncertain. |

For a comparison I would put the two profiles on the same position scale, use the same definition of centre and edge, and record the difference alongside the repeat measurement. If the change is no larger than the spread of repeated scans, I would repeat the check before recommending a process change.

### Can I import my own readings?

The [replay command](#replay-a-local-gauge-export) reads supported P086 and P089 gauge exports from a local file. The browser has no general CSV or Excel upload button. Keep original files in private storage. A time column on its own cannot tell us the position across the foil.

## How do the readings reach the screen?

A reader prepares a small message for each signal. Python checks the trial, unit, value and quality. MQTT carries messages between programs. The station keeps a current view for the browser. JavaScript draws the graphs. When recording is active, the station saves matching numeric readings in a local SQLite database. Node-RED and FlowFuse are optional.

**The distinction matters when we close the trial.** In the demonstration, two complete profiles were available on screen. The numeric recording contained 1,400 individual thickness readings. Reopening it did not bring back the two profile lists. Keep the scan exports, the original source files and any video with the trial.

The [code guide](docs/CODE_GUIDE.md) walks through the model, file replay, message delivery, the displayed numbers and the two ways of recording. It includes a check you can run without connecting to a machine.

## Run a local measurement stream

The commands below run the public measurement tools independently of the dashboard. They demonstrate message transfer and recording. For the current screen and trial workflow, see [Using Coating Monitor](DASHBOARD.md).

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

The public example defines 112 device/signal pairs. This count describes the example data format only. Each envelope identifies its trial, signal, unit, source and receipt times, quality, publisher epoch, sequence and message ID. Source time may be null. Quality is `GOOD`, `UNCERTAIN`, `BAD` or `MISSING`. A scan profile contains transverse position and thickness for each point. [JSON Schema](schema.json)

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
