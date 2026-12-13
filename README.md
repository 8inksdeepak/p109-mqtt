# Coating Monitor

**Project update · 13 December 2026 · Measurement system prototype**

Coating Monitor is the application name. **P109 is the engineering project reference**, not the product name. Machine identifiers and original trial numbers retain their meaning.

**Software direction:** keep the existing Python and JavaScript dashboard, the existing Mosquitto broker and optional SQLite recording. Node-RED, FlowFuse, Grafana and alternative databases have been considered separately; they are not required components of the current application. There is no agreed replacement of the dashboard.

This README describes the expanded working source. Earlier published snapshots use `p109_mqtt.py` and `P109_MQTT_*`; the current source uses `coating_monitor_mqtt.py` and `COATING_MONITOR_MQTT_*`. Documentation alone does not make an older checkout contain the full station application. The expanded station files and rename are still local; this publication updates documentation only. Follow the version mapping below before running commands from a GitHub checkout.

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

A reader prepares a small message for each signal. Python checks the trial, unit, value and quality. MQTT carries messages between programs. The station keeps a current view for the browser. JavaScript draws the graphs. When recording is active, the station saves matching numeric readings in a local SQLite database.

```mermaid
flowchart LR
    M[Machine inputs] --> R[Python reader]
    R -->|JSON messages| B[Existing Mosquitto broker]
    B --> S[Python station backend]
    S -->|HTTP snapshot JSON| U[Existing browser dashboard]
    S -->|When numeric recording is enabled| D[(SQLite)]
    D -->|Recorded trial readback| S
```

`revpi_readonly.py` imports `envelope()` and `compact()` from `coating_monitor_mqtt.py`. These are function calls within the reader process. `envelope()` packages a value with its device, signal, unit, timestamps, quality, sequence and trial ID, and returns the MQTT topic and a Python dictionary. `compact()` converts the dictionary to JSON text. The reader calls `client.publish()` to send it to the broker. No `.json` file needs to pass between the two Python modules.

`station_server.py` subscribes to MQTT and passes messages to `DashboardState` in `dashboard.py`. The browser's `dashboard.js` requests `/api/snapshot`; `views.js` and `charts.js` present the response. The browser does not connect directly to Mosquitto. Camera video follows a separate path.

**The distinction matters when we close the trial.** In the demonstration, two complete profiles were available on screen. The numeric recording contained 1,400 individual thickness readings. Reopening it did not bring back the two profile lists. Keep the scan exports, the original source files and any video with the trial.

The [code guide](docs/CODE_GUIDE.md) walks through the model, file replay, message delivery, the displayed numbers and the two ways of recording. It includes a check you can run without connecting to a machine.

## What is implemented, and what remains open?

| Area | Current implementation | Remaining work or boundary |
| --- | --- | --- |
| Live display | MQTT measurements, cards, trend windows and connection indicators | Verify the actual source mapping and units for every added signal. |
| Trials | Trial selection, optional numeric recording, readback and CSV export | A complete physical trial, backup and independent reopen remain to be demonstrated. |
| Comparison | Inspect individual trials and historical references | Full side-by-side trial comparison and integrated trial notes are not established in this station. |
| Access | Admin and Viewer roles; optional HTTPS team gateway | Reachability depends on the configured station interface, network and certificate. |
| Camera | Separate camera preview and browser capture support | A timestamp alone does not establish synchronization with material at the gauge. |
| Editor | Application code defines pages and signals | No Node-RED visual flow editor, drag-and-drop panel builder or Grafana query editor is embedded. |

The fresh review on 11 December reproduced three issues in the current implementation: old or reordered messages can appear fresh because display age is based on receipt; browser refresh requests have no explicit timeout; and the normal launcher requires historical reference files because it enables reference mode. The naming update did not fix these issues. They need regression tests and corrections before unattended operation is accepted.

The last connectivity check documented here was on **11 December**, not a current availability guarantee: the broker was connected, the coating controller sent a heartbeat, and three pump-controller connections timed out. A powered-off machine was suggested as the explanation but was not verified. Printum had no configured live reader. A catalogue entry is not evidence that a sensor is connected.

## Time, position and storage

Time is central to comparing flow, pressure, temperature and thickness. Preserve source observation time, receipt time, trial identity, device, units, quality and sequence. A shared chart time axis is useful only when source clock differences and transport delay are understood. Across-web profiles also need measured position; relating different stations on the loop needs material travel, lap and direction. Equal timestamps can refer to different sections of foil.

Live values are held in memory. When recording is enabled, accepted numeric samples go to `%USERPROFILE%\.coating-monitor-station\measurements.sqlite`. The `messages` table holds JSON payloads; `station_trials` and `station_samples` associate recorded values with trials. The private directory also holds station settings and access files. It does not belong in Git.

SQLite is the current storage choice. PostgreSQL, TimescaleDB, InfluxDB, DuckDB and ClickHouse are alternatives discussed for different workloads, **not installed parts of this application's architecture**. A move requires measured sample rates, recording duration, retention, concurrent writers and historical query requirements. A time-based signal alone is not a reason to migrate. The browser interface can remain while the backend storage changes.

Node-RED/FlowFuse may simplify future integration or operator-screen construction; Grafana may provide an additional historical analysis view. Neither benefit has justified replacing this existing dashboard. The independent Node-RED pilot was separate software testing, not a production migration or proof of platform superiority.

## Add a value, for example from Printum

1. Establish the controller protocol, readable variable/register, type, unit, scaling and timestamps. Do not invent a Printum address or assume that a general-purpose connector can identify its signals.
2. Read the value in an appropriate acquisition adapter and publish a validated envelope. The present `revpi_readonly.py` station map does not include Printum.
3. Check `CATALOG` in `coating_monitor_mqtt.py`. Several Printum signals, including `web_speed`, `web_tension` and `dryer_pressure`, are already defined. For a new signal, update the catalogue, generated schema and contract tests together.
4. Allow the signal in `VISIBLE` in `dashboard.py`. Add an `INSTRUMENTS` entry if trend history is required.
5. Add its label and binding in `views.js`; update `dashboard.js` or `charts.js` where needed. Check good, missing, stale and disconnected behaviour.

For example, `printum/cc300` with signal `web_speed` and unit `m/min` uses topic `8inks/coating-monitor/live/printum/cc300/telemetry`. The signal name is in the JSON envelope. The existing display already recognises this signal; obtaining the verified live value is the missing interface. An accepted numeric signal needs no additional SQLite column in the current JSON-payload storage model.

## Repository structure

The current working layout is flat. The local `GIT_STRUCTURE.md` identifies every module and distinguishes published snapshots from local working files; that guide is not included in this documentation-only publication. The agreed direction for a future reorganisation is:

```text
coating-monitor/
├── frontend/       # HTML, styles, JavaScript and interface assets
├── backend/        # MQTT contract, station server, recording and adapters
├── scripts/        # Windows launchers
├── config/         # Sanitized configuration templates
├── docs/           # Architecture, API, operator and deployment guides
├── examples/       # Approved sample integrations and fixtures
├── tests/          # Unit, integration and browser checks
├── .github/workflows/ci.yml  # Optional automated checks
├── .gitignore
└── README.md
```

**This is a proposed layout, not the current filesystem.** Moving files requires changes to imports, static-asset paths, launchers and tests together. Keep raw trial files, recordings, credentials, private keys, internal deployment settings, virtual environments and generated runtime output outside the public source package. Review image files too; ignoring CSV and SQLite files does not exclude private plots.

Docker is optional. CI can run tests when code is pushed but is not needed to launch locally. A deployment pipeline is unnecessary for the present manually operated station. No Kubernetes or Terraform setup is required for this arrangement.

## Open the installed station

On the configured Windows PC, use `Open Coating Monitor.cmd` from the installed station folder. The local dashboard is served at `http://127.0.0.1:8080/`. Sign in with the private station access files. Use `requirements-readonly.txt` for the controller reader dependencies and `requirements-team.txt` for the optional team gateway, in addition to the core requirements.

A fresh checkout is not yet a complete portable installation: the normal launcher enables private historical references and some HTTPS/gateway setup uses the sibling evaluation environment. Supply the intended references or use an explicit dashboard CLI environment without reference mode; resolve the gateway environment and certificate setup before offering remote access. The commands below demonstrate MQTT independently of these station-specific prerequisites.

After upgrading from the old application name, restart the station, gateway and readers together. Their topics, environment variables, cookies and private-folder paths must agree. Update any external MQTT subscriptions and permissions deliberately; the application rename does not modify the site broker. Keep original datasets and previous revisions intact.

## Run a local measurement stream

The commands below use the renamed **local working source** and run its measurement tools independently of the dashboard. For a checkout of the currently published code, use the matching legacy names throughout; do not mix the two message contracts.

| Identifier | Published code in this branch | Expanded local station |
| --- | --- | --- |
| Python module | `p109_mqtt.py` | `coating_monitor_mqtt.py` |
| Environment prefix | `P109_MQTT_*` | `COATING_MONITOR_MQTT_*` |
| MQTT topic prefix | `8inks/p109/` | `8inks/coating-monitor/` |
| Payload project | `P109` | `CoatingMonitor` |
| Development storage | `.p109-mqtt` | `.coating-monitor-mqtt` |
| Development reader account | `p109-reader` | `coating-monitor-reader` |

The linked schema, broker ACL and Node-RED example describe the published contract until their corresponding source migration is committed. They demonstrate message transfer and recording. For the current screen and trial workflow, see [Using Coating Monitor](DASHBOARD.md).

Use Python 3.11 or newer. For the local demonstration, install Eclipse Mosquitto with its `mosquitto_passwd` utility and add both to `PATH`. An existing MQTT 3.1.1 broker can also supply the connection. [Mosquitto downloads](https://mosquitto.org/download/)

From the repository root on Windows, create the Python environment once.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Open three terminals in the repository root and run one command in each, in order.

| Terminal | Command | Expected result |
| --- | --- | --- |
| 1 · Broker | `.\.venv\Scripts\python.exe coating_monitor_mqtt.py broker` | Mosquitto listens on `127.0.0.1:18884` |
| 2 · Recorder | `.\.venv\Scripts\python.exe coating_monitor_mqtt.py subscribe --environment simulation --trial demo --sqlite .coating-monitor-mqtt/demo.sqlite3 --quiet` | Prints `Subscribed to` when ready and writes accepted messages to SQLite |
| 3 · Publisher | `.\.venv\Scripts\python.exe coating_monitor_mqtt.py simulate --trial demo --scenario steady --seconds 7` | Publishes a seven-second coating run with one complete thickness profile |

Use Ctrl+C to stop the recorder and broker. Omit `--quiet` to print each accepted topic and JSON envelope. On Linux or macOS, use `python3 -m venv .venv` and `.venv/bin/python` for the same commands. If Mosquitto is outside `PATH`, pass its executable path to `broker --mosquitto`. Run the demonstration broker under your regular user account.

## Optional Node-RED example

**The dashboard runs with Python and browser JavaScript. You can skip this section.** The [Node-RED example](examples/node-red-mqtt-in.json) lets you see one stream of simulated thickness messages in the Debug panel. It has no FlowFuse Dashboard widgets.

1. With the local demonstration broker running, import the example into Node-RED on the same host and network namespace.
2. Open **Simulated gauge readings** and edit its MQTT broker configuration. In **Security**, use the local `coating-monitor-reader` account and its generated password from `~/.coating-monitor-mqtt/credentials.json`. Keep that file private.
3. Deploy the flow and start the simulator. The Debug panel shows the message. Check `msg.payload.value`, `msg.payload.unit` and `msg.payload.quality` together.

A FlowFuse Dashboard chart would be a separate addition. See [where Node-RED and FlowFuse fit](docs/CODE_GUIDE.md#where-do-node-red-and-flowfuse-fit) for the exact data path.

## Topics and payloads

```text
8inks/coating-monitor/<environment>/<system>/<device>/<kind>
8inks/coating-monitor/simulation/thickness/me01/telemetry
8inks/coating-monitor/replay/thickness/me01/telemetry
```

| Environment | Envelope origin | Source |
| --- | --- | --- |
| `simulation` | `SIMULATED` | Coupled coating model with a seed and selectable operating scenarios |
| `replay` | `REPLAY` | A local gauge export supplied to the replay command |
| `live` | `REAL` | An independently mapped, authorized measurement source on the configured broker |

The current catalogue defines 114 device/signal pairs. This describes supported message types, not 114 connected or verified measurements. Each envelope identifies its trial, signal, unit, source and receipt times, quality, publisher epoch, sequence and message ID. Source time may be null. Quality is `GOOD`, `UNCERTAIN`, `BAD` or `MISSING`. A scan profile contains transverse position and thickness for each point. [JSON Schema](schema.json)

In the simulation/replay tooling, telemetry, profiles, events and camera metadata use QoS 1. Periodic heartbeats use QoS 0 and are retained as last-known observations. On unexpected disconnection the simulator’s retained QoS 1 last will marks its system heartbeat offline. The publisher queues up to 50,000 pending messages in SQLite per broker address and source environment. If delivery is interrupted, reconnect to the same broker and run `python coating_monitor_mqtt.py flush --environment simulation` or select `replay`. Message IDs survive retries. The recorder uses each ID as a primary key and acknowledges QoS 1 after validation and, when selected, database commit.

The live Revolution Pi reader uses QoS 0 and non-retained messages to avoid replaying queued readings as current values. Those readings can be lost during an outage. Do not apply the simulator outbox guarantees to the live reader.

## Replay a local gauge export

With the Python environment active, start a subscriber for `--environment replay`. Then run the publisher with your local file.

```console
python coating_monitor_mqtt.py replay --format p086 --input gauge.csv --trial gauge-check
python coating_monitor_mqtt.py replay --format p089 --input gauge.csv.gz --trial sensor-tool --limit 100
```

P086 semicolon exports preserve the relative millisecond counter. P089 sensorTOOL exports preserve the instrument epoch time. Replay keeps the signed head readings, converts signed total thickness from mm to µm and records the input SHA-256 and row number. Historical numeric readings carry `UNCERTAIN` quality. Missing position and substrate references remain null. Use `--sha256` to require an expected file digest before any rows from that file are sent. Playback rate defaults to 100 rows/s.

## Use an existing broker

Configure the environment of the running command. Choose a reader account for `subscribe` and a publisher account scoped to the simulation or replay topics for the publishing commands.

| Setting | Meaning |
| --- | --- |
| `COATING_MONITOR_MQTT_HOST`, `COATING_MONITOR_MQTT_PORT` | Broker hostname and port. The local demo defaults to `127.0.0.1` and `18884`. |
| `COATING_MONITOR_MQTT_USER`, `COATING_MONITOR_MQTT_PASSWORD` | Credentials for this client connection |
| `COATING_MONITOR_MQTT_TLS=1` | Enable TLS with system trust and hostname verification |
| `COATING_MONITOR_MQTT_CA` | PEM CA file for private trust. Supplying it enables TLS. |
| `COATING_MONITOR_MQTT_CERT`, `COATING_MONITOR_MQTT_KEY` | Optional client certificate and key for mutual TLS |
| `COATING_MONITOR_MQTT_STATE` | Local outbox and development credential directory. Defaults to `~/.coating-monitor-mqtt`. |

For a persistent subscriber session, use a unique `--client-id` and reopen the same SQLite archive after a disconnect. Broker retention and session settings determine what can be recovered. The local broker permits the reader to subscribe to measurement streams and restricts the publisher to simulator output and historical gauge telemetry. [Broker access rules](broker/acl)

## Verify

```console
python -m unittest discover -s tests -v
```

Tests check the schema against the channel catalog, complete scan generation, signed conversion, missing measurements and duplicate handling. With `mosquitto` on `PATH` or the `MOSQUITTO` environment variable set to its executable, the suite also starts disposable loopback brokers and exercises publishing, recording, replay and recovery after an outage. Test gauge rows are synthetic. Current local entry point: `coating_monitor_mqtt.py`. [Published legacy entry point](p109_mqtt.py)
