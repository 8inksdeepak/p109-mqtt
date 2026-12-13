# Coating Monitor

Coating Monitor displays and optionally records measurements from a coating line. It uses **Python, JavaScript, MQTT and SQLite**. The machine controller continues to operate the equipment; starting a recording does not start a pump, dryer or axis.

![Current Coating Monitor Overview in the light theme, showing no connection and unavailable measurements](docs/images/dashboard-light-current.png)

*Actual capture of the running local dashboard in Light mode on 13 December 2026. The screen clock reads 21:05:10, the selected trial is LIVE-SWISS and the link reports NOT CONNECTED. No simulated measurements were supplied for this picture.*

[Code explained line by line](docs/CODE_GUIDE.md) | [MQTT, TCP and bandwidth](docs/MQTT_NETWORK.md) | [Timestamps, video and barcodes](docs/TIMESTAMPS_AND_BARCODES.md) | [Operator guide](DASHBOARD.md)

## Read the current dashboard picture

**This screenshot shows the interface while measurement data is unavailable.** A dash (`—`) or **No data** is not a measured zero. The screen alone cannot tell us whether the machine is off, the network is unavailable or a particular source is not integrated.

Read the picture from top to bottom:

| Area in the picture | What it means |
| --- | --- |
| **Top information bar** | Shows the connection, alarm information, selected trial, date, line speed, display clock, signed-in role and theme. Here the role is Admin and the theme is Light. The trial field selects the data context; it is not a barcode reader. |
| **Status strip** | `ALARM STATUS UNAVAILABLE · NO CONNECTION` means the dashboard lacks current connection/alarm information. It does not mean there are zero machine alarms. |
| **Process flow** | Illustrates the path from three dosing pumps to coating at Module 1, the dryer at Module 2, web handling at Module 4 and the return path. The right-hand inset illustrates a thickness scan across the web width. The drawing explains the arrangement; it does not verify installed or connected hardware. |
| **Four main reading cards** | Wet coating thickness in µm, line speed in m/min, reported total coating flow in mL/min and dryer temperature in °C. All four show unavailable data in this capture. Total flow is a separate source signal; the screen does not automatically add the three pump readings. |
| **Machine state** | Displays reported web length/tension, remaining time, dryer stage, heater/fan, coating-head state and vacuum. `— / NO DATA` means a usable machine-state message is unavailable. |
| **Layer dosing** | Displays each coating layer's flow, ratio and valve state when supplied. Rows 1–3 are display positions, not evidence that all three layers are currently operating. |
| **Dosing pumps** | Groups each pump's flow, upstream pressure, downstream pressure, filter pressure difference (`Δp`) and motor temperature. The existing readers supply only their verified subset; some fields have no live mapping yet. |
| **Temperatures** | Groups three infrared readings, two Pt100 readings and an additional probe. Empty cards do not establish that the sensors are physically present, connected or calibrated. |
| **Device footer** | Lists the expected devices and their communication indicators. The grey indicators in this capture provide no current online evidence. A future online/reporting indication describes recent data or heartbeat evidence, not proof that a motor is running. |
| **Start recording** | Starts optional numeric recording for the selected trial when permitted. It does not start the machine or video capture. The button was not activated while taking this picture. |

**Wet thickness needs more than a gauge number.** It requires an explicitly wet sample and a valid matching bare-substrate reference. The physical Micro-Epsilon acquisition connection is still pending; the thickness illustration and card do not establish a working live gauge connection.

The header's **CLOCK** is the current display clock. The field labelled **TRIAL DATE currently shows today's Zurich-calendar date**, not a verified acquisition date. Neither field timestamps each measurement. See [timestamps, video and barcodes](docs/TIMESTAMPS_AND_BARCODES.md) for the actual measurement and video time fields.

### What the tabs open

| Tab | Purpose |
| --- | --- |
| **Overview** | The process drawing and grouped readings shown in this picture. |
| **Thickness Profile** | Completed thickness scans or the selected historical reference profile. A chart requires appropriate source data. |
| **Trends** | Graphs how the available measurements change over time. The current chart/export timeline has the limits described in the timestamp guide. |
| **Camera** | The separate camera view and available recording controls. Video and numeric recording remain separate. |
| **Drive** | Displays available axis/drive information; the dashboard has no machine-control endpoints. |
| **Diagnostics** | Helps inspect data availability, messages and connection status. |
| **Settings** | Provides the station's display and data-view preferences for permitted roles. |

## Which code does this guide describe?

This guide explains the expanded **local station application**. The current GitHub branch still contains the earlier public MQTT examples and a smaller dashboard example. Publishing this guide does not publish the expanded application.

| Identifier | Published example | Current local station |
| --- | --- | --- |
| MQTT module | `p109_mqtt.py` | `coating_monitor_mqtt.py` |
| Environment variables | `P109_MQTT_*` | `COATING_MONITOR_MQTT_*` |
| Topic prefix | `8inks/p109/` | `8inks/coating-monitor/` |
| Payload project | `P109` | `CoatingMonitor` |
| Development state directory | `.p109-mqtt` | `.coating-monitor-mqtt` |

**P109 is the engineering project reference. Coating Monitor is the application name.** Keep historical trial IDs and real device identities unchanged. Use matching publishers, subscribers and schemas; do not mix the two contracts above.

## Micro-Epsilon measurement status

**Live Micro-Epsilon integration is still pending.** The current local dashboard can display thickness messages, but its configured machine readers do not yet acquire measurements from the physical Micro-Epsilon gauge.

| Part | Status |
| --- | --- |
| Total-thickness value and trend | Display support exists for `thickness/me01/thickness_total`, in µm. |
| Completed cross-web profiles | Display support exists for messages containing measured positions and thickness points. |
| Demonstration and historical readings | Synthetic data and supported Micro-Epsilon CSV/CSV.GZ replay exist. These do not establish a live gauge connection. |
| Physical gauge → reader → MQTT | **Pending:** add and verify the live acquisition adapter. The current RevPi reader covers configured pump/coating-controller inputs, not the gauge. |
| Live measurement verification | **Pending:** confirm units, scaling, quality, timestamps and actual scan-position association against the instrument. |

Total thickness includes the substrate. The dashboard calculates **wet coating thickness** only when a reading explicitly identifies a wet sample and includes a matching valid substrate reference. An available total-thickness value is not automatically a coating-only measurement. The catalogue's 100 Hz thickness rate belongs to simulation; it is not evidence of live gauge acquisition at 100 samples per second.

## 1. Follow one value from the machine to the screen

Imagine a pump reports a flow of **42 mL/min**. The reader packages that value, Mosquitto forwards it, Python prepares the display data and the browser draws it.

```mermaid
flowchart TD
    A[Machine controller input] --> B[revpi_readonly.py reads the sample]
    B --> C[envelope builds a measurement dictionary]
    C --> D[compact converts it to JSON text]
    D --> E[MQTT client publishes to Mosquitto]
    E --> F[station_server.py receives the message]
    F --> G[dashboard.py validates and updates memory]
    G --> H[GET /api/snapshot returns JSON]
    H --> I[dashboard.js updates the browser]
    I --> J[views.js and charts.js display values]
    G --> K{Numeric recording enabled?}
    K -->|Yes, accepted numeric value| L[(SQLite recording)]
    K -->|No| M[Live display only]
```

The arrows between Python files represent function calls, not transferred files. JSON is message text: this live path does not need a `.json` file on disk. The browser requests data from Python; it does not subscribe directly to MQTT. Camera video has a separate path.

## 2. What is an envelope?

An envelope is a measurement plus the information needed to interpret it. A value of `42` alone does not identify a pump, unit or trial.

This **illustrative fragment** shows its meaning. A valid message also includes the schema, message ID, timestamps, sequence, publisher session and origin.

```json
{
  "device_id": "pump_01",
  "signal_id": "flow_actual",
  "value": 42,
  "unit": "mL/min",
  "trial_id": "TRIAL-001",
  "quality": "GOOD"
}
```

| Field | Explanation |
| --- | --- |
| `device_id` | Which device supplied the value. |
| `signal_id` | Which measurement from that device. |
| `value` | The measured number; missing readings use null, not an invented zero. |
| `unit` | What the number means physically. |
| `trial_id` | Which experiment owns the reading. |
| `quality` | The reported validity of the reading; not proof of physical calibration. |

The reader imports the packaging functions:

```python
from coating_monitor_mqtt import envelope, compact
```

`from coating_monitor_mqtt` selects the module. `import envelope, compact` makes those functions callable in the reader. The reader does not launch a second Python server to use them.

It then sends a prepared packet:

```python
info = client.publish(route, compact(payload), qos=0, retain=False)
```

| Part of the line | Explanation |
| --- | --- |
| `client` | The configured MQTT client connected to the broker. |
| `publish(...)` | Sends a message to the selected topic. |
| `route` | The topic, for example `8inks/coating-monitor/live/pump/01/telemetry`. |
| `compact(payload)` | Converts the Python measurement dictionary to JSON text. |
| `qos=0` | No MQTT delivery acknowledgement is requested for this live-reader message. |
| `retain=False` | Does not ask the broker to keep this as the topic's retained last message. |
| `info` | Publication status returned by the client; it is not proof of a database commit. |

The [line-by-line guide](docs/CODE_GUIDE.md) continues through input conversion, packaging, validation, browser requests and the database transaction using actual source excerpts.

## 3. Code by category: frontend, backend and supporting files

All paths below are relative to the current local application folder, `P109_prototype/industrial_rev_b/p109-mqtt/`. Most source files currently sit together in that folder. **Frontend and backend are responsibility categories here; they are not existing directory names.** This documentation update does not move the code or publish the expanded local source.

### Start here: what does a Python file do?

A `.py` file is a text file containing Python instructions. Think of it as one chapter of the application's instruction book. A **function** is a named task inside that chapter, such as converting a reading to JSON or saving a sample. Another part of the application can call that task when needed.

| Coding word | Meaning in this dashboard |
| --- | --- |
| Module | An importable Python file, such as `station_trials.py`. |
| Function | A reusable task, such as `compact()` turning a measurement dictionary into JSON text. The parentheses mean the function can be called. |
| Input / argument | Information supplied to a function: a value, trial ID or requested time window. |
| Return value | The result a function gives back to the code that called it. |
| Variable | A name holding information while the program runs, such as `payload` for a prepared measurement. |
| Dictionary | Named fields kept together, such as a measurement's value, unit and trial. |
| Class / object | A class defines a component's data and tasks. An object is a working instance: `DashboardState` defines the component that holds current readings and trends. |
| Method | A function belonging to an object, such as `state.ingest(...)` accepting a measurement. |
| Import | Makes code from another module available to this program. It does not start a separate server for that file. |
| API | The agreed requests the browser can make to Python, such as asking `/api/snapshot` for current display data. |

### Why do we have so many `.py` files?

The current application has **nine Python files in its main folder**. They divide the work: reading instruments, preparing messages, managing display data, answering the browser, saving trials and handling optional access/camera features. This lets a change to one job be reviewed and checked separately. For example, changing a chart label should not require editing the machine reader, and changing trial storage should not require rewriting the MQTT connection.

The number of files does not determine how many servers run or how much bandwidth is used. Combining everything into one file is possible, but it would still contain the same jobs. Some responsibilities are already combined: `coating_monitor_mqtt.py` contains message handling, simulation, replay and storage utilities. The useful question is whether each piece has an understandable responsibility, not whether there are more or fewer files.

Here is the purpose of **each application Python file**, with the main function names translated into everyday language:

| Python file | Main functions or classes | What they do in plain language |
| --- | --- | --- |
| `revpi_readonly.py` | `measurements()`, `main()` | Turn checked controller inputs into readings with units; maintain the reader connection and send prepared messages. This is the current pump/coating-controller reader, not a Micro-Epsilon reader. |
| `coating_monitor_mqtt.py` | `envelope()`, `compact()`, `validate()`, `mqtt_client()`, `replay_records()`, `archive_message()` | Label a reading, convert it to message text, check it, configure its MQTT connection, replay supported old files or save a message. The caller chooses which jobs to use. |
| `dashboard.py` | `DashboardState.ingest()`, `snapshot()` | Accept a reading, keep the latest values and recent chart history, then prepare a view of that information. |
| `station_server.py` | `Station.observe()`, `snapshot()`, `handler()`, `main()` | Coordinate incoming messages, optional recording and browser requests; check who may see or change station settings. |
| `station_trials.py` | `TrialRecordings.start()`, `_replay()` | Select a recording's trial/day and rebuild saved numeric readings when that trial is reopened. |
| `station_archive.py` | `checked()`, `ReferenceLibrary` | Check and load the fixed historical reference files used by reference mode. This is different from reopening newly recorded trials. |
| `station_camera.py` | `connection()`, `pairing_png()` | Prepare camera connection details and a pairing QR image. Browser camera recording is handled by JavaScript separately. |
| `station_tls.py` | `main()` | Prepare certificates for the station's optional HTTPS browser access. This is a setup helper, not the instrument reader. |
| `team_gateway.py` | `application()`, `main()` | Provide the optional team-access service that forwards permitted requests to the station. |

The `tests/` folder contains additional Python files that check these behaviours; they are not started as part of normal dashboard operation. `.venv/` contains the Python environment and installed libraries, not extra application features to upload to GitHub.

### Which files run together?

Normally, `dashboard.py` starts **one station Python process**. That process uses `station_server.py` and the imported helper modules. The launcher can also start a separate `revpi_readonly.py` process for each configured controller. The existing MQTT broker and the web browser are separate programs. Team access is an optional additional process; certificate preparation is a setup step.

The actual final lines of `dashboard.py` show how one file uses another:

```python
if __name__ == "__main__":
    from station_server import main
    main(DashboardState)
```

| Line | Plain-language explanation |
| --- | --- |
| `if __name__ == "__main__":` | Run this startup block when Python launches this file directly. Importing the file for a test does not run this block. |
| `from station_server import main` | Make the server's startup function available in the same Python process. |
| `main(DashboardState)` | Start the station server and tell it which component to use for holding dashboard readings. |

### Read a small function without being a programmer

This is the actual JSON conversion function from `coating_monitor_mqtt.py`:

```python
def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
```

| Part | Meaning |
| --- | --- |
| `def compact(value):` | Define a task called `compact`. `value` is the information the caller supplies. |
| `json.dumps(value, ...)` | Convert that information into JSON text. It does not create a file or send a network message. |
| `ensure_ascii=False` | Keep characters such as `µ` directly in the text. |
| `separators=(",", ":")` | Omit unnecessary spaces to make the message smaller. |
| `allow_nan=False` | Reject special non-JSON numbers such as “not a number” or infinity. |
| `return` | Give the JSON text back to the caller. |

In `client.publish(route, compact(payload), qos=0, retain=False)`, Python first calls `compact` with the prepared measurement. It then supplies the returned text to `publish`, which sends it to the MQTT topic. This is how two small tasks work together. The [line-by-line guide](docs/CODE_GUIDE.md) follows the rest of the path through validation, storage and browser display.

### 3.1 Frontend: what runs in the browser

| File | What its code does | Change it when you need to... |
| --- | --- | --- |
| `dashboard.html` | Provides the page shell and loads browser assets. | Change the document shell or asset imports. |
| `dashboard.css` | Defines layout, colours, spacing and responsive styles. | Change appearance or phone/tablet layout. |
| `dashboard.js` | Starts the page, requests sessions and snapshots, handles selections and refreshes the display. | Change browser behaviour, trial selection or refresh handling. |
| `views.js` | Builds the pages, cards, labels and signal bindings. | Add a measurement card or page field. |
| `charts.js` | Selects series and renders charts from the snapshot. | Change plotted values, axes or chart behaviour. |
| `phone-camera.js` | Handles phone-camera preview and browser recording. | Change camera capture behaviour. |
| `station-assets/` | Holds sign-in HTML/CSS/JavaScript, fonts, icons and other browser resources. | Change sign-in or shared visual assets. |

For example, this function in `dashboard.js` requests JSON from the backend:

```javascript
async function json(path, options = {}) {
  const response = await fetch(path, { cache: "no-store", ...options });
  if (response.status === 401) location.reload();
  if (!response.ok) throw Error(String(response.status));
  return response.json();
}
```

`fetch` makes the HTTP request. The next two lines handle an expired session or an unsuccessful response. `response.json()` converts the response text into a JavaScript object. The refresh code uses this helper for `/api/snapshot`, then updates the cards and charts. The [code guide](docs/CODE_GUIDE.md#11-request-json-in-the-browser) explains each line.

### 3.2 Backend: Python state, API and access

| File | Main code | Responsibility |
| --- | --- | --- |
| `dashboard.py` | `DashboardState`, `TrendSeries`, `TrendBucket` | Validates accepted signals and keeps current values, bounded trends and profiles in memory. Its main entry point starts the station server. |
| `station_server.py` | `Station`, `handler()`, `main()` | Runs the HTTP API, subscribes to MQTT, checks sign-in/roles and coordinates snapshots and numeric recording. |
| `team_gateway.py` | `application()`, `main()` | Provides optional restricted team access through a separate proxy process. |
| `station_camera.py` | `connection()`, `pairing_png()` | Supplies the optional camera connection and pairing information. |
| `station_tls.py` | `main()` | Prepares the station's HTTPS certificate setup. MQTT TLS has separate settings. |

This excerpt from the request handler in `station_server.py` answers the frontend request:

```python
if path == "/api/snapshot":
    if role == "Viewer" and query.get("view") in PAGES[4:]:
        return self.reply(status=403)
    return self.json(station.snapshot(role, query, window))
```

The first line selects the endpoint. The next two deny restricted views to a Viewer. The last line builds the permitted snapshot and serializes it as the HTTP JSON response. This is an excerpt from an authenticated request handler, not a standalone server.

The normal station shares these Python modules in one backend process. The machine collectors and optional team gateway run separately; each `.py` file does not require its own server.

### 3.3 Acquisition: reading the machine

| File / code | Responsibility |
| --- | --- |
| `revpi_readonly.py` / `STATIONS` | Defines the verified controller input mappings. |
| `REMOTE_READER` | Runs over SSH and opens the controller process image read-only. Returns a sample as JSON text. |
| `measurements()` | Checks identity, configuration, timestamp and input status; decodes and scales values, derives pressure difference and adds heartbeats. |
| `main()` | Maintains the SSH connection and publishes the prepared messages to MQTT. |

The reader is where a raw controller input becomes a physical value. Adding a display label alone does not read another sensor. Follow [Add a Printum reading](#5-add-a-printum-reading) when extending this path.

### 3.4 Messaging and the data contract

| File / code | Responsibility |
| --- | --- |
| `coating_monitor_mqtt.py` / `CATALOG` | Defines devices, signals, units and simulator rates. |
| `envelope()`, `compact()`, `validate()` | Builds the measurement dictionary, serializes JSON and checks the topic/payload contract. |
| `mqtt_client()`, `network()` | Configures Paho, credentials, optional TLS, connection and network-loop lifetime. |
| `schema.json` | Declares the JSON measurement contract. |
| `broker/mosquitto.conf`, `broker/acl` | Supplies local broker configuration and topic access rules; these are not the live site's configuration. |
| `examples/node-red-mqtt-in.json` | Contains an optional Node-RED import example. The current dashboard does not depend on Node-RED. |

`coating_monitor_mqtt.py` also contains the simulator, replay and SQLite utilities. These are functions/subcommands in a shared module, not additional components that must all run. See [MQTT, TCP and bandwidth](#7-mqtt-tcp-and-bandwidth) below.

### 3.5 Storage, recorded trials and reference data

| File / location | Responsibility |
| --- | --- |
| `station_trials.py` / `TrialRecordings` | Associates numeric samples with trials and rebuilds a saved trial for display. |
| `coating_monitor_mqtt.py` / `archive_message()` | Stores the message and optional trial association in one SQLite transaction. |
| `station_archive.py` | Loads fixed historical reference datasets and checks their hashes. |
| `station-data/` | Contains local reference inputs; these are separate from newly recorded live data. |
| `%USERPROFILE%\.coating-monitor-station\measurements.sqlite` | Stores the station's optional numeric recordings outside the source checkout. |

The backend owns SQLite access. The frontend receives JSON from the API and does not open the database directly. [Recording and reopening a trial](#4-recording-and-reopening-a-trial) explains the tables and recording limits.

### 3.6 Startup, dependencies, tests and documentation

| File / folder | Responsibility |
| --- | --- |
| `Open Coating Monitor.cmd` | Operator entry point for the configured local station. |
| `Start-Station.ps1` | Starts or reuses `dashboard.py` and starts readers when configured. |
| `Start-MachineData.ps1` | Starts the separate read-only machine collectors. |
| `Start-TeamAccess.ps1` | Starts the optional team gateway. |
| `requirements.txt` | Lists the core Python dependencies. |
| `requirements-readonly.txt`, `requirements-team.txt` | List additional reader and team-access dependencies. |
| `tests/test_mqtt.py`, `tests/test_revpi_readonly.py` | Check message contracts and machine-input conversion. |
| `tests/test_dashboard.py`, `tests/test_station.py` | Check dashboard state, API and recording behaviour. |
| `tests/test_team_gateway.py`, `tests/test_phone_camera.py` | Check optional gateway and camera services. |
| `tests/chart_contract.test.mjs`, `tests/browser_*.py` | Check chart contracts and browser interactions. |
| `README.md`, `DASHBOARD.md`, `docs/` | Explain the architecture, operator workflow and code. |

Startup follows `Open Coating Monitor.cmd` → `Start-Station.ps1` → `dashboard.py` → `station_server.main(DashboardState)`. The browser then loads its frontend files and requests the API. Docker, Kubernetes, Terraform and CI/CD are not prerequisites for this local startup.

## 4. Recording and reopening a trial

```mermaid
flowchart TD
    A[Administrator selects a trial] --> B[Start numeric recording]
    B --> C[Receive MQTT message]
    C --> D{Valid for the selected trial?}
    D -->|No| E[Do not record]
    D -->|Yes| F[Update display state]
    F --> G{Numeric value and recording active?}
    G -->|No| H[No numeric database row]
    G -->|Yes| I[Insert message and trial association]
    I --> J[Commit SQLite transaction]
    J --> K[Stop recording when trial ends]
    K --> L[Select saved trial and reconstruct numeric history]
```

The station database is `%USERPROFILE%\.coating-monitor-station\measurements.sqlite`.

| Table | Contents |
| --- | --- |
| `messages` | Message ID, MQTT topic, storage receipt time and JSON payload. |
| `station_trials` | Environment, trial identifier and recording day. |
| `station_samples` | Association between a recording session and saved message IDs. |

The browser need not stay open for an active backend recording to continue. The backend and data source must remain running. Completed profile arrays, camera video and nonnumeric messages are not saved by this numeric-recording path. Keep profile exports and original files separately. The Trends CSV can contain display-downsampled values; it is not necessarily a raw database dump.

## 5. Add a Printum reading

```mermaid
flowchart LR
    A[Verify Printum protocol and variable] --> B[Read and scale actual value]
    B --> C[Publish validated envelope]
    C --> D[Allow signal in dashboard state]
    D --> E[Add display or trend binding]
    E --> F[Check against source and test missing data]
```

1. Verify the controller protocol, readable variable/register, units, scaling and timestamps. The current Revolution Pi station map does not include Printum.
2. Add or reuse a signal in `CATALOG` in `coating_monitor_mqtt.py`. `web_speed`, `web_tension` and `dryer_pressure` already exist. A new signal also needs a matching schema and tests.
3. Publish the real reading from its acquisition adapter. For line speed use device `printum/cc300`, signal `web_speed`, unit `m/min` and the matching trial.
4. Allow the signal in `VISIBLE` in `dashboard.py`. Add it to `INSTRUMENTS` if trend history is required.
5. Add the page binding in `views.js` and chart behaviour where needed. Verify good, missing, stale and disconnected cases.

The existing line-speed binding is:

```javascript
["LINE SPEED", "printum/cc300/web_speed", "m/min"],
```

The first item is the visible label, the second is the dashboard value key, and the third is the displayed unit. This defines a screen field; it does not connect to Printum. Accepted numeric readings need no new SQLite column because the current storage keeps the message as JSON.

## 6. Timestamps, video, barcodes and sample identity

Every saved record needs two answers: **what does it belong to, and when did the recorded event happen?** A barcode identifies a physical sample or roll. A timestamp identifies an event's time. A trial/run association connects the measurements and video to that sample. None of these replaces the others.

### Which timestamps exist today?

| Record / field | What the time actually means | Current limit |
| --- | --- | --- |
| Measurement `source_timestamp` | Time supplied by its source adapter. The RevPi reader stamps the controller process-image read. | May be null for sources without known absolute time; process-image read time is not verified physical sensor acquisition time. |
| Measurement `received_timestamp` | Time the publisher builds the JSON envelope. | Despite the name, it is not the dashboard's MQTT receipt time. |
| SQLite `messages.received_utc` | Station time when preparing the database insert. | Separate from source time and transaction completion. Saved-trial playback currently uses this ingestion timeline. |
| Dashboard age / trend time | Elapsed time since the station accepted the message. | A newly arrived old source reading can appear fresh; full source ordering/freshness checks remain pending. |
| Video timing log | Laptop UTC events, elapsed times, recording ID and trial references. | Records start/stop requests and acknowledgements, not camera exposure time for each frame. |
| Barcode-scan event | Should identify when the station received a scan and which sample it resolved to. | **Not implemented.** There is no sample register or barcode-event storage yet. |

For new records, use UTC timestamps with an explicit timezone, for example `2026-12-13T10:00:00.123Z`, and convert to the named local timezone for display. Keep the original source clock/counter and timestamp meaning. Decimal places describe the stored format, not proven timing accuracy. The `Z` suffix denotes UTC in [RFC 3339](https://www.rfc-editor.org/rfc/rfc3339).

### How should video connect to measurements?

The current phone-camera feature saves video separately from numeric recordings. **Save timing log** downloads its companion JSON. Keep that log with the actual video and verify the download. The log records `selected_trial` and `numeric_recording_trial`; a selected historical trial does not turn a current video into historical footage.

Frame-by-frame sensor alignment is **not yet verified**. At a requested 30 frames/second, one frame interval is about 33.33 ms. The current controller reader supplies roughly one sample group per second, so it cannot supply 30 independent observations per second. Matching filenames, pressing Start together, or drawing timestamps over video does not establish exposure-to-sensor alignment.

The completed integration needs actual frame identity/timing, a validated relationship between the camera and sensor clocks, and an error bound measured over a representative recording. Keep missing frames, delayed readings and unknown times explicit. Camera capture time, measurement time and file-save time must stay distinct.

### What should the barcode do?

**Proposed workflow — still to implement:**

1. Put a stable sample/roll identifier on the physical label. The code identifies the item; the database holds its measurements, video references and history.
2. Scan it before recording. Resolve it in a sample register and show the sample, batch and trial for the operator to check. Unknown or conflicting labels need registration/correction before association.
3. Create a distinct run ID for that recording interval. Save a scan event with its own ID, sample/trial/run IDs, observation time and timestamp meaning.
4. Link accepted measurements, video recordings and any bare-substrate reference to that same run and sample. Keep start/stop events and the original source timestamps.
5. Scan the label later to reopen the sample's runs, readings, video and timing logs. A new scan must not silently relabel earlier data.

**The current camera-pairing QR code only connects the phone camera. It is not a sample barcode.** Also, typing or scanning a barcode into the trial field does not change the readers' `trial_id`: publishers and the selected station trial must agree. The current numeric recorder excludes string-only barcode events, so they need their own defined storage path.

Today's recording groups are identified by environment, trial and day; stopping and restarting the same trial on the same day reuses that group. A separate run ID and persistent start/stop history are still needed for the workflow above.

For a moving web, record actual travel position, direction and lap where available. A barcode scan tells us which material was selected, not when that material passed every sensor. Cross-web thickness profiles also need measured gauge positions. See the [detailed timestamp and barcode guide](docs/TIMESTAMPS_AND_BARCODES.md) for the field definitions, flowchart, code examples and implementation checklist.

## 7. MQTT, TCP and bandwidth

**This application uses MQTT 3.1.1 over TCP.** MQTT defines topics, publishing and subscriptions; TCP carries the connection. JSON is the payload format. Mosquitto is the broker that forwards messages to matching subscribers. See the [MQTT 3.1.1 standard](https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html).

| Connection / setting | Current local implementation |
| --- | --- |
| Machine → reader | SSH over TCP, normally port 22; the controller process image is opened read-only. |
| Reader → broker → backend | Paho MQTT 3.1.1 using its TCP transport. No MQTT WebSocket connection is configured. |
| Live broker port | Launchers select 1883. This does not by itself establish whether encryption is enabled. |
| Local development broker | Core default `127.0.0.1:18884`, a project-specific local port. |
| MQTT TLS | Optional through `COATING_MONITOR_MQTT_TLS=1`, a CA file, or a client certificate/key pair. The port must also match the broker. |
| Live delivery | QoS 0, `retain=False`. The station requests subscription QoS 1, but that does not upgrade the reader's QoS 0 messages. |
| Simulator/replay | Non-retained outbox messages use QoS 1. Its delivery/recovery behaviour differs from the live reader. |
| Timing | Reader: roughly one sample group per station per second. MQTT keepalive: 30 seconds; reconnect backoff: 1–10 seconds. |
| Backend → browser | HTTP JSON snapshots, optionally through HTTPS. Live refresh schedules its next request 750 ms after the previous refresh finishes. |

The registered TCP ports are **1883 for MQTT** and **8883 for secure MQTT**. Changing the port to 8883 does not turn on TLS; the client and broker must both be configured for it. [IANA port registry](https://www.iana.org/assignments/service-names-port-numbers/service-names-port-numbers.xhtml?search=mqtt).

### How much bandwidth does the current reader need?

With all four collectors healthy, the current mappings produce approximately **12 messages/second: eight numeric measurements and four heartbeats**. The coating collector currently contributes only a heartbeat. Catalogue rates such as 5 Hz or 10 Hz do not set this live reader's rate.

An offline calculation using the current serializer and synthetic inputs produced **8,858 MQTT bytes/second**, or approximately **71 kbit/s in one direction**, including topics and MQTT PUBLISH headers. This is a calculated example, not measured VPN or machine traffic. The same messages forwarded to one station subscriber add approximately another 71 kbit/s on the broker's outgoing link.

TCP/IP, TLS, VPN, SSH input traffic, browser snapshots, retransmissions and camera traffic are additional. For larger scalar-only examples, using a rounded 740 bytes/message gives about **0.59 Mbit/s for 100 signals at 1 Hz**, or **5.92 Mbit/s at 10 Hz**, per MQTT delivery leg. Profiles and video need separate sizing.

The [network guide](docs/MQTT_NETWORK.md) includes the flowchart, per-collector calculation, exact fixture, TLS settings, QoS explanation and how to measure total traffic. Latency and source timestamp quality still need checking independently of bandwidth.

## 8. Open and test

**Configured local station:** open `Open Coating Monitor.cmd`, then sign in at `http://127.0.0.1:8080/` using the private station access files. The full station is not yet a portable source-only installation: reference mode needs private datasets and some HTTPS setup uses a sibling environment.

**Published MQTT example:** from this Git checkout, create a Python environment, install requirements and provide Mosquitto plus `mosquitto_passwd` on PATH. The following commands intentionally use the published names.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Run these in three separate terminals:

```powershell
.\.venv\Scripts\python.exe p109_mqtt.py broker
```

```powershell
.\.venv\Scripts\python.exe p109_mqtt.py subscribe --environment simulation --trial demo --sqlite .p109-mqtt/demo.sqlite3 --quiet
```

```powershell
.\.venv\Scripts\python.exe p109_mqtt.py simulate --trial demo --scenario steady --seconds 7
```

`broker` starts the local development broker; `subscribe` listens and records the selected trial; `simulate` supplies synthetic readings. For the renamed local source use `coating_monitor_mqtt.py` and its matching configuration instead. Keep simulated traffic separate from live data.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

These tests verify software behaviour. They do not establish physical calibration or machine qualification. Broker tests need Mosquitto; optional browser and gateway tests need their additional dependencies.

## 9. Current limits and development direction

- **Live Micro-Epsilon integration is pending.** Add and verify a physical gauge reader; existing thickness fields, simulation and historical replay do not establish a live connection. See [measurement status](#micro-epsilon-measurement-status).
- **Traceability work remains:** barcode/sample registration, distinct run IDs, persistent scan/start/stop events, automatic video-file association and verified frame-to-measurement timing. Existing timestamps and video timing logs are a starting point, not completed synchronization. See [timestamps, video and barcodes](docs/TIMESTAMPS_AND_BARCODES.md).
- Keep the existing dashboard. FlowFuse, Grafana and alternative databases were evaluated separately; they are not embedded in this application.
- SQLite is the implemented recorder. A different database needs a measured workload and migration plan; time-series data alone does not require TimescaleDB.
- Fix old/reordered messages being accepted as fresh, add an explicit browser request timeout, and make historical reference dependencies optional. The naming change did not fix these review findings.
- Full side-by-side trial comparison and integrated trial notes are not established in the current station. Verify a complete physical trial, export, backup and reopen.
- The current live reader uses QoS 0; readings can be lost during outages. Do not equate simulator outbox behaviour with live acquisition guarantees.
- Docker and deployment pipelines are optional. CI may run checks but is not needed for local operation.
- A future `frontend/`, `backend/`, `scripts/`, `config/`, `docs/` and `tests/` layout remains a proposal. Moving files requires coordinated import, asset-path and launcher changes.
- Keep credentials, private keys, internal deployment configuration, raw measurements, camera files and runtime output outside the public repository.
