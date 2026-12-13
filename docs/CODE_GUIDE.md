# P109 code guide | From a thickness reading to the screen

[Project overview](../README.md) · [Follow one reading](#follow-one-reading) · [File map](#file-map) · [Recording](#what-gets-saved) · [Node-RED and FlowFuse](#where-do-node-red-and-flowfuse-fit) · [Repeat the check](#repeat-the-check)

## What runs the dashboard?

**Python reads the messages and prepares the numbers. JavaScript draws the graphs in the browser.** The computer can run the published dashboard with Python, the Paho MQTT library, a message broker and a browser. Node-RED and FlowFuse are optional. The example in this repository sends simulated gauge data to a Debug panel.

When I look at a coating trial, I want to answer three questions. How thick was the sample? Where across the foil did the thickness change? Can I open the original readings later? The screen answers the first two when the source provides the required measurements. A separate recorder takes care of the third.

![Published read-only P109 dashboard in simulation mode showing the thickness profile, a seven-second trend and three pump rows](images/browser-demo.png)

*The published [operator dashboard](https://github.com/8inksdeepak/p109-mqtt/tree/ui/operator-dashboard) during a seven-second simulation. The left graph covers 300 mm of foil. The right graph covers 60 seconds, so the short run occupies only its right end. The screenshots in the [main README](../README.md) show a separate, expanded station preview.*

### How to read this example

- **Total thickness is 66.49 µm** at the moment shown. A micrometre is one thousandth of a millimetre. This value includes the base material. We need a matching bare-foil reference to report just the coating.
- **The left graph** shows the last complete pass across the width. The line drops near 100 mm and rises again. I would check the next pass to see whether the dip repeats in the same place.
- **The right graph** shows how the reading changed with time. The latest number can differ from the last point on the left because the gauge has already started another pass.
- **Pump 1** shows 81.7 mL/min against a requested 82.0 mL/min. Its pressure before the filter is 1.56 bar and after the filter it is 1.30 bar. Subtracting them gives the 0.26 bar difference shown in the table. These values come from the simulator.

## Follow one reading

The diagram shows the published demonstration. The broker is a program that forwards each message to the readers interested in it. MQTT is the set of rules those programs use to exchange messages.

```mermaid
flowchart TD
    A["Simulate a coating trial"] --> C["Python prepares a measurement"]
    B["Replay a supported gauge file"] --> C
    C --> D["Local queue for readings waiting to be sent"]
    D --> E["MQTT broker · Mosquitto"]
    E --> F["Recorder · validate and filter"]
    F --> G["SQLite file if recording is enabled"]
    E --> H["Dashboard · validate and filter"]
    H --> I["Browser · latest values and graphs"]
    E -. "Simulated thickness only" .-> J["Optional Node-RED example · Debug panel"]
```

**The recorder and dashboard listen independently.** Closing the dashboard does not stop a separately running recorder. Opening the dashboard does not start a recording. With only the recorder running, you can still save the incoming measurements.

### Step 1. Create a measurement

In [`Process.step()`](../p109_mqtt.py#L287-L535), the simulator advances by 0.01 seconds. The [channel catalogue](../p109_mqtt.py#L32-L87) tells it which signals are due. For example, it produces a total thickness value every step, a pump pressure every tenth step and a pump flow every twentieth step.

In the seven-second example the first thickness reading was **69.668811 µm**. The first point on the completed profile shows **69.6688 µm**, rounded to four decimal places. The number in the screenshot is a later measurement.

### Step 2. Give the reading an address and a description

[`generate()`](../p109_mqtt.py#L538-L545) counts readings separately for each trial, device and signal. [`envelope()`](../p109_mqtt.py#L136-L161) puts each reading into a structured message. The topic tells the broker where to send it.

```text
8inks/p109/simulation/thickness/me01/telemetry
```

Read this as the P109 simulation, thickness instrument number 1, individual readings. The trial number is inside the message. Two trials can share the same topic.

This is an excerpt from the first simulated measurement. The full message also carries identifiers and times.

```json
{
  "trial_id": "demo",
  "origin": "SIMULATED",
  "device_id": "thickness_me01",
  "signal_id": "thickness_total",
  "value": 69.668811,
  "unit": "µm",
  "quality": "GOOD",
  "sequence": 1,
  "x_mm": 0.0,
  "web_m": 0.0005,
  "scan_id": "S000000"
}
```

| Field | What it means | Why I check it |
| --- | --- | --- |
| `trial_id`, `origin` | Which run produced it and whether the source is simulated, replayed or live | To avoid mixing a demonstration with an actual run. |
| `device_id`, `signal_id` | Which instrument sent which quantity | One pump can report both pressure and flow. |
| `value`, `unit`, `quality` | The number, its unit and the source’s assessment | A number without its unit or quality can be misleading. |
| `x_mm`, `web_m`, `scan_id` | Position across the foil, distance travelled along the line and scan number | The foil can move while the gauge crosses it. Both positions matter. |
| `source_timestamp` | When the source measured the value, if known | Use this when comparing instruments with verified clocks. |
| `received_timestamp` | When the publisher prepared the message | This can be much later than the original measurement during replay. |
| `sequence`, `publisher_epoch`, `message_id` | A counter, the publisher session and the identity of this message | A retry can carry the same identity. A new replay session normally gets new identities. |

### Step 3. Send it and check it

The [publisher](../p109_mqtt.py#L858-L905) puts the prepared batch into a local SQLite queue before sending it. The broker forwards the message. Each Python reader checks the message independently.

[`validate()`](../p109_mqtt.py#L164-L263) checks the topic, source, device, unit, value type, quality, timestamps and required fields. A thickness value labelled in bar fails. A valid reading for a different trial can pass validation and still be filtered out. Those are two separate decisions.

| Quality | Example | What the published browser does |
| --- | --- | --- |
| `GOOD` | A numeric value supplied as usable | Shows a fresh value. A good flag alone cannot establish calibration. |
| `UNCERTAIN` | A numeric reading from a historical gauge file | Shows the value with an uncertainty indication. |
| `MISSING` | No measurement was available | Leaves the value empty. An actual zero would be displayed. |
| `BAD` | A gauge row contained invalid measurement text | Suppresses the number. The archive can still retain the marked record. |

### Step 4. Show the reading

The [dashboard Python code](https://github.com/8inksdeepak/p109-mqtt/blob/ui/operator-dashboard/dashboard.py#L29-L105) keeps the latest values for a single source environment and trial. It ignores retained messages and fields outside its display list. When no trial is specified, the first eligible measurement selects the trial. A connection change clears the display state.

The browser requests `/api/snapshot`. Python replies with a small set of values, their age and the recent thickness trend. The [JavaScript in the page](https://github.com/8inksdeepak/p109-mqtt/blob/ui/operator-dashboard/dashboard.html#L69-L135) updates the cards, pump rows and graphs, then schedules the next request after half a second.

The screen uses **time since receipt**. When the reported age of a current value exceeds four seconds, the page displays a dash and marks the value stale. It labels a completed profile older than 15 seconds as historical. A delayed packet can arrive today with an older source time, so arrival age alone cannot establish when the instrument measured it.

## Why did 700 readings produce one profile?

In the checked example the simulator ran for seven seconds at 100 steps per second. It finished one six-second pass, then started the next. The simulator selects every tenth step of a pass and includes the end point.

| Output of this demonstration | Count | How to interpret it |
| --- | ---: | --- |
| Individual total thickness readings | 700 | 100 readings per second for seven seconds. |
| Pump 1 upstream pressure readings | 70 | 10 readings per second. |
| Pump 1 actual flow readings | 35 | 5 readings per second. |
| Complete thickness profiles | 1 | One message containing 61 position and thickness pairs from 0 to 300 mm. |
| All recorded messages across all channels | 3,243 | Includes the rows above plus other signals, status and events. |

The browser trend keeps at most one thickness sample every half second and shows the latest 60 seconds. The profile uses positions in millimetres. The recorder can keep all accepted messages. Counting dots on a graph will give a different answer from counting database rows.

These are results of the default-width **steady simulation**. The simulator's update rates and scan speed do not establish the performance of a physical instrument.

## What gets saved?

There are two SQLite files with different jobs. SQLite stores the data in a file on the computer.

| File | Written by | What happens to a reading |
| --- | --- | --- |
| Outbox | [`Outbox.add()` and `send()`](../p109_mqtt.py#L768-L821) | Holds messages waiting for delivery. The sender removes a row when the publishing library reports success. |
| Trial archive | [`subscribe()` and `archive_message()`](../p109_mqtt.py#L908-L1015) with `--sqlite` | Saves accepted messages for later review. The message ID is the primary key, so retrying the same ID does not create another row. |

The archive table is called `messages`. Each row contains the message ID, topic, the recorder’s UTC time in `received_utc` and the complete message in `payload`. The recorder time is separate from the source and publisher times.

**What happens if the connection drops?** The publisher can hold up to 50,000 pending messages per broker address and environment. The `flush` command retries the remaining messages using their original IDs. Normal measurement messages request delivery acknowledgement. Routine status messages use a different delivery mode and can be missed. An empty outbox only tells us the sender has finished. Check the archive before concluding that a trial was saved.

**Can I close the broker and recover the trial from it later?** The demonstration broker has persistence switched off. Keep the recorder running during the trial, use a separate archive for each check and verify a backup afterwards.

### What changes when I replay a file?

[`replay_records()`](../p109_mqtt.py#L548-L631) recognises two gauge export layouts. It records the input file fingerprint and the data row number so I can trace a reading back to the file.

- **P086** keeps the relative millisecond counter. Without an absolute source time the field stays empty.
- **P089** converts the instrument's timestamp in milliseconds to a date and time and preserves its original text.
- Both preserve the signed head readings. A total of `0.018 mm` becomes `18 µm`. A signed value of `-0.0125 mm` stays negative and becomes `-12.5 µm`. These examples come from the [synthetic test files](../tests/test_mqtt.py#L28-L36).

The replay labels a usable historical number `UNCERTAIN`. Invalid thickness text produces a `BAD` record with no numeric value. A missing file header or incomplete row can stop the replay. The importer leaves unavailable position and substrate information empty. A list of times alone cannot establish the position across the foil.

## Where do Node-RED and FlowFuse fit?

**You can skip both when running the Python dashboard.** The [example flow](../examples/node-red-mqtt-in.json) lets someone inspect the simulated gauge messages in Node-RED. It contains one input connected to one Debug node, plus the tab and broker configuration.

```text
Simulated gauge readings  →  Gauge measurement envelope
       MQTT input                     Debug panel
```

The input subscribes to `8inks/p109/simulation/thickness/me01/telemetry`. It reads the JSON message into `msg.payload`. In the first example, `msg.payload.value` is 69.668811 and `msg.payload.unit` is µm. Check `trial_id`, `signal_id` and `quality` before using the number.

The example listens only to simulated gauge telemetry. A completed profile uses a different topic. There is no FlowFuse chart, recorder or command output in the file. A separate FlowFuse Dashboard view would need its own display nodes and rules for missing or stale data.

## File map

Start with the part that answers your question. The shared files below are on both branches. The final three rows link to the browser branch.

| File | What it does | When to open it |
| --- | --- | --- |
| [`p109_mqtt.py`](../p109_mqtt.py#L1031-L1107) | Defines the five commands and their arguments. The simulator, replay, publisher and recorder are in the same file. | To trace a reading, start at the command name and follow the functions above. |
| [`schema.json`](../schema.json) | Describes the expected message structure and supported channels. The Python validator performs the runtime checks. | To look up the unit or type of a signal. |
| [`requirements.txt`](../requirements.txt) | Lists Paho, the Python library used to send and receive MQTT messages. Mosquitto runs separately. | When preparing a computer for the demonstration. |
| [`broker/mosquitto.conf`](../broker/mosquitto.conf) and [`broker/acl`](../broker/acl) | Configure the local demonstration broker and which topics readers and publishers may use. | When checking the local example setup. |
| [`examples/node-red-mqtt-in.json`](../examples/node-red-mqtt-in.json) | Provides the optional gauge viewer described above. | To inspect individual simulated messages. |
| [`tests/test_mqtt.py`](../tests/test_mqtt.py) | Checks message structure, signed conversion, profiles, repeat deliveries, broker operation and the example flow. | Before changing how data is transferred or recorded. |
| [`dashboard.py`](https://github.com/8inksdeepak/p109-mqtt/blob/ui/operator-dashboard/dashboard.py) | Subscribes to one environment, selects a trial and serves the display values to the local browser. | When a saved reading is absent from the screen. |
| [`dashboard.html`](https://github.com/8inksdeepak/p109-mqtt/blob/ui/operator-dashboard/dashboard.html) | Contains the page layout, styling and JavaScript for the graphs. | To understand the display labels, time window and rounding. |
| [`tests/test_dashboard.py`](https://github.com/8inksdeepak/p109-mqtt/blob/ui/operator-dashboard/tests/test_dashboard.py) | Checks trial filtering, disconnection, missing data and the history window. | Before changing the display rules. |

## Repeat the check

1. Use the [operator dashboard branch](https://github.com/8inksdeepak/p109-mqtt/tree/ui/operator-dashboard) if you want to see the browser. The main branch is enough for the recorder. Follow the [environment setup](../README.md#run-a-local-measurement-stream) and use separate terminals in the same project folder.
2. Start the broker, then start the recorder with a **new archive filename**. Wait for `Subscribed to` before starting the simulator.
3. On the dashboard branch, start the browser service. Open the address it prints and wait for the page to connect.
4. Start the simulator last. When the run finishes, allow the recorder to catch up, then stop the recorder with Ctrl+C. Keep the database for the check below.

| Terminal | Command with the Python environment active |
| --- | --- |
| 1 · Broker | `python p109_mqtt.py broker` |
| 2 · Recorder | `python p109_mqtt.py subscribe --environment simulation --trial demo --sqlite .p109-mqtt/guide-demo.sqlite3 --quiet` |
| 3 · Browser branch only | `python dashboard.py --environment simulation --trial demo` |
| 4 · Simulator | `python p109_mqtt.py simulate --scenario steady --trial demo --seconds 7` |

### Check the file independently

Save this example beside `p109_mqtt.py` as `check_demo.py` and run `python check_demo.py`. It opens the example database in read-only mode. Adjust the filename if you used a different one.

```python
import json
import sqlite3
from collections import Counter
from contextlib import closing

counts = Counter()
with closing(sqlite3.connect("file:.p109-mqtt/guide-demo.sqlite3?mode=ro", uri=True)) as db:
    for (raw,) in db.execute("SELECT payload FROM messages"):
        reading = json.loads(raw)
        if reading["trial_id"] != "demo" or reading["origin"] != "SIMULATED":
            continue
        counts["messages"] += 1
        if reading["signal_id"] == "thickness_total":
            counts["thickness"] += 1
        if reading["signal_id"] == "profile":
            counts["profiles"] += 1
            counts["points"] += len(reading["value"] or [])

for name in ("messages", "thickness", "profiles", "points"):
    print(name, counts[name])
```

For the isolated run on 13 December 2026, the output was as follows.

```text
messages 3243
thickness 700
profiles 1
points 61
```

If the counts differ, first check whether the recorder was listening before the first message, whether you reused the database or whether another publisher was sending the same trial. The browser can show a complete-looking graph even if recording started late.

### What was tested?

With Mosquitto available, `python -m unittest discover -s tests -v` passed **11 tests on main** and **16 on the operator dashboard branch**. The second count includes the 11 shared tests. The browser check separately confirmed the simulation label, a completed scan and stale readings after the simulator stopped.

The test for the optional Node-RED file checks its input topic, JSON format and connection to Debug. It does not start Node-RED or create a FlowFuse dashboard. All measurements in this guide are simulated. No physical coating trial was run for these checks.
