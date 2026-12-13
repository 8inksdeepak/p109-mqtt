# Coating Monitor: code explained line by line

[Back to README](../README.md) | [Code categories](../README.md#3-code-by-category-frontend-backend-and-supporting-files) | [MQTT network guide](MQTT_NETWORK.md) | [Operator guide](../DASHBOARD.md)

This guide follows the current local station implementation, inspected on 13 December 2026. Each displayed source line is explained below its excerpt. It covers the core acquisition-to-display-and-recording path; it is not an annotation of every line in every module. Source line numbers refer to the local station revision, which is not yet fully published in this GitHub branch. Excerpts inside larger functions are not standalone programs.

## Execution flow

```mermaid
flowchart TD
    A[Start launcher] --> B[Start station and configured readers]
    B --> C[Read controller input]
    C --> D[Decode, scale and validate]
    D --> E[Build envelope and serialize JSON]
    E --> F[Publish to MQTT broker]
    F --> G[Station validates environment and trial]
    G --> H[Update bounded in-memory state]
    H --> I[Browser requests snapshot and renders]
    G --> J{Numeric recording enabled?}
    J -->|Yes| K[SQLite transaction]
    J -->|No| L[No recording]
```

## 1. Decode the controller input

File: `revpi_readonly.py`, source lines 96-97.

```python
    values = struct.unpack_from("<3h", image)
    statuses = image[8:11]
```

| Source line | Explanation |
| --- | --- |
| 96 | Read three signed 16-bit integers in little-endian order from the controller image. These offsets are specific to the verified configuration. |
| 97 | Take bytes 8, 9 and 10 as the three input-status bytes. |

## 2. Scale and package each configured signal

File: `revpi_readonly.py`, source lines 102-107.

```python
    for index, signal in enumerate(spec['signals']):
        scale = 1 if index == 0 else 0.001
        value = values[index] * scale if statuses[index] == 0 else None
        messages.append(envelope("live", spec['device'], signal, value, sequence, trial, epoch,
                                 sample["read_at"], quality="GOOD" if statuses[index] == 0 else "BAD",
                                 input_channel=index+1, input_status=statuses[index], raw_input=values[index], **source))
```

| Source line | Explanation |
| --- | --- |
| 102 | Visit each configured signal with its zero-based channel index. |
| 103 | Use the configured reader convention: the first value has scale 1; the subsequent pressure values have scale 0.001. Do not copy this scaling to an unverified sensor. |
| 104 | Convert a healthy input to its engineering value; represent a faulty input as None. |
| 105 | Call envelope with the live environment, device, signal, value, sequence, trial and publisher session; append the returned topic/payload pair. |
| 106 | Use the controller-read timestamp and report GOOD or BAD from the input status. |
| 107 | Include the input channel, raw value, status and source metadata for traceability. |

## 3. Receive one sample from the SSH stream

File: `revpi_readonly.py`, source lines 171-173.

```python
                    sample=json.loads(line)
                    sequence+=1
                    packets=measurements(sample,sequence,epoch,args.trial,station=args.station)
```

| Source line | Explanation |
| --- | --- |
| 171 | Parse a line of JSON returned by the remote reader into a Python object. |
| 172 | Increment the sequence for the next sampled group. |
| 173 | Convert the sample to validated topic/payload pairs using measurements(). |

## 4. Build the measurement envelope

File: `coating_monitor_mqtt.py`, source lines 137-162.

```python
def envelope(
    environment, device, signal, value, seq, trial, epoch, source_time, **extra
):
    channel = CATALOG[device, signal]
    ident = uuid.uuid5(
        uuid.NAMESPACE_URL,
        f"coating-monitor/{epoch}/{environment}/{trial}/{device}/{signal}/{seq}",
    )
    p = {
        "schema_version": "1.0",
        "project": "CoatingMonitor",
        "message_id": str(ident),
        "trial_id": trial,
        "device_id": device_id(device),
        "signal_id": signal,
        "value": value,
        "unit": channel.unit,
        "source_timestamp": source_time,
        "received_timestamp": stamp(),
        "sequence": seq,
        "publisher_epoch": epoch,
        "quality": "GOOD" if value is not None else "MISSING",
        "origin": ORIGINS[environment],
    }
    p.update(extra)
    return topic(environment, device, signal), p
```

| Source line | Explanation |
| --- | --- |
| 137 | Define the reusable packaging function. |
| 138 | Accept the source environment, device, signal, value, sequence, trial, publisher session, source timestamp and optional metadata. |
| 139 | Finish the function signature. |
| 140 | Look up this device/signal in the catalogue to get its unit and other metadata. |
| 141 | Begin creating a deterministic UUID for the message identity. |
| 142 | Use the standard URL UUID namespace. |
| 143 | Construct the identity input from publisher session, environment, trial, device, signal and sequence. |
| 144 | Finish UUID generation. The same identity inputs reproduce the same UUID. |
| 145 | Begin the Python payload dictionary. |
| 146 | Label the message contract version. |
| 147 | Label the application message contract. |
| 148 | Store the UUID as text. |
| 149 | Attach the acquisition trial ID. |
| 150 | Convert the logical device path to the device identifier used inside the payload. |
| 151 | Identify the measurement from this device. |
| 152 | Store the actual value, including None when unavailable. |
| 153 | Take the unit from the catalogue rather than guessing it from the number. |
| 154 | Preserve the supplied source observation/read timestamp. |
| 155 | Stamp envelope construction time. This is not the later SQLite commit time. |
| 156 | Store the source sequence number. |
| 157 | Store the publisher-session identifier, used to distinguish restarts. |
| 158 | Set the default quality based on whether a value is present; the reader may override this. |
| 159 | Map simulation/replay/live to the corresponding origin label. |
| 160 | Close the payload dictionary. |
| 161 | Merge optional metadata. This can also override defaults such as quality. |
| 162 | Return a pair: MQTT topic and payload dictionary. No network transmission occurs in this function. |

## 5. Convert the dictionary to JSON

File: `coating_monitor_mqtt.py`, source lines 133-134.

```python
def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
```

| Source line | Explanation |
| --- | --- |
| 133 | Define the JSON serialization helper. |
| 134 | Return compact JSON text, preserve Unicode, remove optional separator whitespace and reject NaN/Infinity. |

## 6. Publish the messages

File: `revpi_readonly.py`, source lines 178-181.

```python
                    if client.is_connected():
                        for route,payload in packets:
                            # QoS 0 and no retain: old measurements never queue for reconnect.
                            info=client.publish(route,compact(payload),qos=0,retain=False)
```

| Source line | Explanation |
| --- | --- |
| 178 | Attempt publication only while the client reports a broker connection. |
| 179 | Visit each topic and payload returned by the reader. |
| 180 | Explain the intention of the live-reader delivery policy. It does not provide durable outage recovery. |
| 181 | Serialize and publish with QoS 0 and retain disabled. The return status is not a storage acknowledgement. |

## 7. Validate before updating the display

File: `dashboard.py`, source lines 168-180.

```python
    def ingest(self, route, payload, retained=False):
        if retained:
            return False
        try:
            if validate(route, payload) != self.environment:
                return False
        except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
            return False
        _, _, _, system, address, _ = route.split("/")
        device = system + "/" + address
        signal = payload["signal_id"]
        if signal != "heartbeat" and signal not in VISIBLE.get(device, ()):
            return False
```

| Source line | Explanation |
| --- | --- |
| 168 | Define the ingest boundary for one message. |
| 169 | Test whether the broker marked the message as retained. |
| 170 | Reject retained messages from live display ingestion. |
| 171 | Begin guarded contract validation. |
| 172 | Validate the topic/payload and check its environment against this dashboard state. |
| 173 | Reject a different environment. |
| 174 | Catch expected validation and malformed-data exceptions. |
| 175 | Reject the malformed message without updating state. |
| 176 | Extract the system and device address from the six-part MQTT route. |
| 177 | Reconstruct the logical device path. |
| 178 | Read the signal name from the payload. |
| 179 | Allow heartbeats or explicitly visible signals for this device. |
| 180 | Reject signals outside that display selection. |

## 8. Keep the latest value and recent history

File: `dashboard.py`, source lines 211-218.

```python
            key = device + "/" + signal
            self.values[key] = (now, value, quality)
            if signal == "thickness_total":
                wet = wet_thickness(payload)
                self.values["wet"] = (now, wet, quality if wet is not None else "MISSING")
            instrument = INSTRUMENTS.get((device, signal))
            if instrument:
                self.series[instrument].append(now, value, quality)
```

| Source line | Explanation |
| --- | --- |
| 211 | Construct the display key from device path and signal name. |
| 212 | Save receipt-clock time, value and quality in the in-memory latest-value map. |
| 213 | Identify total-thickness readings that may support a derived wet-coating value. |
| 214 | Calculate wet thickness only if wet_thickness() accepts the supplied material and substrate reference. |
| 215 | Save the derived value; use MISSING if no qualified derivation is available. |
| 216 | Look up the trend-series identifier for this device/signal. |
| 217 | Only mapped instruments have a trend series. |
| 218 | Append this observation to its bounded chart history. |

## 9. Decide whether to record a value

File: `station_server.py`, source lines 208-220.

```python
    def observe(self, route, payload, retained):
        with self.lock:
            if not self.state.ingest(route, payload, retained):
                return
            if type(payload.get("value")) not in (int, float):
                return
            if self.recording:
                # The MQTT callback is the sole database writer.
                try:
                    if self.record_db is None:
                        self.record_db = open_archive(self.archive_path)
                    if archive_message(self.record_db, route, payload, station_session=self.recording_key):
                        self.samples_received = True
```

| Source line | Explanation |
| --- | --- |
| 208 | Define the station callback for a received measurement. |
| 209 | Lock station state while ingestion and recording selection are checked. |
| 210 | Ask the dashboard state to validate and accept the message. |
| 211 | Stop if it was not accepted. |
| 212 | Only Python int/float values pass this numeric-recording gate; booleans, None and profile arrays do not. |
| 213 | Return without writing a numeric record for other value types. |
| 214 | Continue only while the administrator has enabled recording. |
| 215 | Document that this MQTT callback owns database writes. |
| 216 | Begin the guarded storage operation. |
| 217 | Check whether the recorder has opened its database connection. |
| 218 | Open/create the configured SQLite archive when needed. |
| 219 | Insert the message and recording-session association. Check whether it was a new insert. |
| 220 | Mark that the active recording has received at least one stored sample. |

## 10. Commit the SQLite record

File: `coating_monitor_mqtt.py`, source lines 921-933.

```python
def archive_message(db, route, payload, *, station_session=None):
    with db:
        inserted = (
            db.execute(
                "INSERT OR IGNORE INTO messages VALUES (?,?,?,?)",
                (payload["message_id"], route, stamp(), compact(payload)),
            ).rowcount
            == 1
        )
        if inserted and station_session is not None:
            db.execute("INSERT INTO station_samples(session_id,message_id) VALUES(?,?)",
                       (station_session, payload["message_id"]))
        return inserted
```

| Source line | Explanation |
| --- | --- |
| 921 | Define the archive helper with an optional station recording session. |
| 922 | Enter a SQLite transaction context: commit on success, roll back on failure. |
| 923 | Begin calculating whether this operation inserted a new row. |
| 924 | Execute parameterized SQL. |
| 925 | Insert the four message fields; ignore a duplicate primary-key identity. |
| 926 | Bind message ID, topic, storage receipt time and serialized payload separately from SQL text. |
| 927 | Read the number of inserted rows. |
| 928 | Convert rowcount to a boolean indicating one new row. |
| 929 | Finish the inserted expression. |
| 930 | Associate the message with a station trial only if it was newly inserted and a session was supplied. |
| 931 | Prepare the parameterized trial/sample association insert. |
| 932 | Bind the recording-session key and message ID. |
| 933 | Return whether a row was inserted; leaving the transaction context completes the commit. |

## 11. Request JSON in the browser

File: `dashboard.js`, source lines 49-54.

```javascript
async function json(path, options = {}) {
  const response = await fetch(path, { cache: "no-store", ...options });
  if (response.status === 401) location.reload();
  if (!response.ok) throw Error(String(response.status));
  return response.json();
}
```

| Source line | Explanation |
| --- | --- |
| 49 | Define an asynchronous HTTP helper with optional request settings. |
| 50 | Fetch the endpoint without using cached responses; include supplied options such as cancellation. |
| 51 | Reload on an unauthorized response so the station can present sign-in. |
| 52 | Throw an error for other unsuccessful HTTP responses. |
| 53 | Parse the response JSON and return the resulting JavaScript object. |
| 54 | Close the helper. |

## 12. Send a setting change

File: `dashboard.js`, source lines 681-687.

```javascript
async function setting(key, value) {
  try {
    session = await json("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CoatingMonitor-Request": "1" },
      body: JSON.stringify({ [key]: value }),
    });
```

| Source line | Explanation |
| --- | --- |
| 681 | Define an asynchronous setting-change function. |
| 682 | Begin error handling for the request. |
| 683 | Send the change to the station settings endpoint using the JSON helper. |
| 684 | Use POST because this changes station settings. |
| 685 | Declare JSON and include the application request header checked by the server. |
| 686 | Serialize the selected setting name and value as a one-property object. |
| 687 | Complete the request and store the returned session preferences. Server-side role checks still apply. |

## 13. Select the MQTT protocol and connection behaviour

Category: messaging/backend. File: `coating_monitor_mqtt.py`, source lines 724-732.

```python
def mqtt_client(publisher, client_id=None):
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=client_id or "coating-monitor-" + uuid.uuid4().hex,
        clean_session=client_id is None,
        protocol=mqtt.MQTTv311,
        manual_ack=not publisher,
    )
    client.reconnect_delay_set(1, 10)
```

| Source line | Explanation |
| --- | --- |
| 724 | Define a factory used by publishers and subscribers, with an optional stable client ID. |
| 725 | Begin constructing the Paho client. |
| 726 | Select Paho's version 2 callback signatures. This does not select MQTT 5. |
| 727 | Use the supplied ID or create a unique ID for this client instance. |
| 728 | Use a clean session for a generated ID; a supplied ID selects a persistent-session request. This alone does not provide durable acquisition storage. |
| 729 | Explicitly select MQTT 3.1.1. |
| 730 | Subscribers use manual MQTT acknowledgement; this does not add acknowledgements to QoS 0 publications. |
| 731 | Finish construction. No transport argument is passed, so Paho uses its TCP default. |
| 732 | Configure reconnect backoff between 1 and 10 seconds. |

The remaining function configures queue limits, authentication and optional TLS. The live reader subsequently reduces its client queue limit to one. The browser uses HTTP to reach the backend; it does not call this Python function. [Paho client reference](https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html).

## 14. Configure MQTT TLS

Category: messaging/configuration. File: `coating_monitor_mqtt.py`, source lines 748-756.

```python
    ca = os.environ.get("COATING_MONITOR_MQTT_CA")
    cert = os.environ.get("COATING_MONITOR_MQTT_CERT")
    key = os.environ.get("COATING_MONITOR_MQTT_KEY")
    if bool(cert) != bool(key):
        raise ValueError(
            "Supply both COATING_MONITOR_MQTT_CERT and COATING_MONITOR_MQTT_KEY for client authentication"
        )
    if ca or cert or os.environ.get("COATING_MONITOR_MQTT_TLS") == "1":
        client.tls_set(ca_certs=ca, certfile=cert, keyfile=key)
```

| Source line | Explanation |
| --- | --- |
| 748 | Read the optional CA certificate path used for server trust. |
| 749 | Read the optional client certificate path. |
| 750 | Read the matching private-key path. |
| 751 | Detect whether only one half of the client certificate/key pair was supplied. |
| 752 | Raise a configuration error for an incomplete pair. |
| 753 | Explain which environment variables must be supplied together. |
| 754 | Finish the exception construction. |
| 755 | Enable the TLS configuration path when a CA, client certificate or explicit TLS switch is present. |
| 756 | Configure Paho TLS before connecting. The broker port remains controlled separately. |

Keep private key contents out of source control. The TLS version negotiated by an actual connection depends on the client TLS library and broker; this code does not pin a specific TLS version. The [network guide](MQTT_NETWORK.md) explains ports, live versus simulator QoS and bandwidth without changing the deployed connection.

## How the remaining pieces connect

- `station_server.py` subscribes to the selected environment; its MQTT callback parses JSON and calls `Station.observe()`. Invalid JSON is discarded. `/api/snapshot` checks permissions and asks the station for the selected view and time window.
- `dashboard.py` also checks connection state and trial identity. Its current freshness clock measures arrival age; it does not yet reject all old or reordered source observations. Do not mistake the schema checks above for a complete ordering/freshness policy.
- `dashboard.js` refreshes the selected page, then `views.js` supplies cards and labels and `charts.js` draws the selected series. A 750 ms delay is scheduled after a live refresh completes; archive mode uses 3 seconds. There is not yet an explicit request deadline.
- `station_trials.py` rebuilds recorded numeric state from the SQLite messages linked to a trial. `station_archive.py` supplies separate fixed reference datasets. These are different readback paths.
- `station_camera.py` and `phone-camera.js` handle the camera separately. A camera preview is not a recorded numeric sensor stream.
- `team_gateway.py` provides restricted team access. Its presence does not change the acquisition source or manufacture readings.
- The code table in the README identifies the launchers, assets, schema, tests and other files.

## What must be tested

Use synthetic input to check schema rejection, correct unit scaling, source time, duplicates, reordered messages, trial isolation, disconnection, storage errors, database reopening and role restrictions. Then compare a real acquired value with the original instrument. A passing software test does not qualify the physical sensor. Preserve scan exports separately because the station numeric recorder excludes profile arrays.
