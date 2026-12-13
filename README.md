# Coating Monitor

Coating Monitor displays and optionally records measurements from a coating line. It uses **Python, JavaScript, MQTT and SQLite**. The machine controller continues to operate the equipment; starting a recording does not start a pump, dryer or axis.

![Coating Monitor dashboard displaying a simulated coating trial](docs/images/overview-demo.png)

*Dashboard overview. These are software-generated demonstration readings, not a physical trial.*

[Code explained line by line](docs/CODE_GUIDE.md) ? [Operator guide](DASHBOARD.md)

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

## 3. What each file does

These are the **current local files**, not a claim that every file is already published on GitHub.

| File | Responsibility |
| --- | --- |
| `Open Coating Monitor.cmd` | Opens the configured station through its PowerShell launchers. |
| `Start-Station.ps1` | Starts or reuses the dashboard and launches configured readers. |
| `Start-MachineData.ps1` | Starts the read-only machine-reader processes. |
| `Start-TeamAccess.ps1` | Starts the optional HTTPS team gateway. |
| `revpi_readonly.py` | Reads configured Revolution Pi inputs, verifies their layout and packages measurements. |
| `coating_monitor_mqtt.py` | Signal catalogue, message construction, validation, MQTT utilities, replay and SQLite helpers. |
| `schema.json` | Describes the measurement contract. |
| `dashboard.py` | Keeps the selected trial's latest values, recent trends, profiles and connection information in memory. |
| `station_server.py` | Handles sign-in, permissions, browser requests and optional numeric recording. |
| `station_trials.py` | Associates saved samples with trials and reconstructs recorded numeric data. |
| `station_archive.py` | Loads fixed historical reference datasets and verifies their checksums. |
| `station_camera.py` | Prepares the optional phone-camera connection. |
| `station_tls.py` | Prepares HTTPS certificate paths. |
| `team_gateway.py` | Proxies permitted team requests to the local station. |
| `dashboard.html` | Browser page shell. |
| `dashboard.css` | Layout, colours and responsive styling. |
| `dashboard.js` | Requests snapshots and handles trial selection, refresh and settings. |
| `views.js` | Defines pages, labels and measurement bindings. |
| `charts.js` | Selects and draws chart series. |
| `phone-camera.js` | Handles phone-camera preview and browser capture. |
| `station-assets/` | Icons, fonts, sign-in files and process illustrations. |
| `station-data/` | Local historical reference files; review privacy before sharing. |
| `tests/` | Contract, backend, integration, chart and browser checks. |

These modules share responsibilities within the application. They are not all separate servers.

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

## 6. Time and position

Keep source observation time and receipt time distinct. The `received_timestamp` field is stamped while constructing the envelope; SQLite also records its own ingestion time. Neither automatically proves when the physical sensor sampled the material.

Compare flow, pressure, temperature and thickness using qualified timing. Different stations see the same material at different times. Cross-web profiles need actual gauge position; the loop also needs direction, lap and material travel. A shared time axis alone cannot establish spatial alignment.

## 7. Open and test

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

## 8. Current limits and development direction

- Keep the existing dashboard. FlowFuse, Grafana and alternative databases were evaluated separately; they are not embedded in this application.
- SQLite is the implemented recorder. A different database needs a measured workload and migration plan; time-series data alone does not require TimescaleDB.
- Fix old/reordered messages being accepted as fresh, add an explicit browser request timeout, and make historical reference dependencies optional. The naming change did not fix these review findings.
- Full side-by-side trial comparison and integrated trial notes are not established in the current station. Verify a complete physical trial, export, backup and reopen.
- The current live reader uses QoS 0; readings can be lost during outages. Do not equate simulator outbox behaviour with live acquisition guarantees.
- Docker and deployment pipelines are optional. CI may run checks but is not needed for local operation.
- A future `frontend/`, `backend/`, `scripts/`, `config/`, `docs/` and `tests/` layout remains a proposal. Moving files requires coordinated import, asset-path and launcher changes.
- Keep credentials, private keys, internal deployment configuration, raw measurements, camera files and runtime output outside the public repository.
