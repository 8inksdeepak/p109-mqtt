# Timestamps, video and barcodes: following one physical sample

[Back to README](../README.md) | [Code explained line by line](CODE_GUIDE.md)

This guide explains the current local station, inspected on 13 December 2026, and the work still needed. **The barcode workflow and complete sensor/video alignment below are proposed, not implemented features.** The expanded local application is also separate from the earlier source published in this branch.

## 1. Three questions every record must answer

1. **Which item?** The physical roll, batch or cut sample has a stable identity.
2. **Which experiment and recording?** A trial identifies the experiment; a run identifies one particular recording interval.
3. **Which time, measured where?** A timestamp must say whether it describes sensor acquisition, reading a controller, receiving a message, observing a barcode scan or recording a video event.

A barcode is a machine-readable label for an identity. It does not contain the whole experiment, synchronize clocks or measure thickness. For example, scanning `SAMPLE-DEMO-001` should look up that sample and its associated records. This is an illustrative ID, not an agreed production label format.

## 2. What is implemented now?

| Capability | Current local implementation | Still missing |
| --- | --- | --- |
| Measurement timestamps | Envelope carries `source_timestamp` and `received_timestamp`; source time can be null. | Verified physical sampling times and clock relationships for every live device. |
| Measurement identity | `trial_id`, `device_id`, `signal_id`, `message_id`, `publisher_epoch` and `sequence`. | General physical-sample registration and a unique run ID for each start/stop interval. |
| Numeric recording | SQLite stores accepted numeric messages and their trial/day association. | Separate persistent run lifecycle and barcode-event records. |
| Video timing | `phone-camera.js` offers a separate JSON timing log with recording ID, trial references, UTC events and elapsed times. | Per-frame exposure timestamps, calibrated sensor-clock mapping and verified download/file association. |
| Barcode handling | No scanner interface, lookup or sample register. | Validate/register labels, record scan events and link the resolved identity to data and video. |
| Profile timing | A completed profile can have one source timestamp and measured positions. | No required timestamp for each individual profile point in the current contract. |
| Reopening data | Recorded numeric trials and fixed historical references can be viewed. | One barcode lookup that retrieves the complete sample/run, numeric data, video and timing evidence. |

The camera-pairing QR shown by the station is a camera-access feature. It is not a specimen barcode or sample register.

## 3. Measurement timestamps: which clock are we reading?

| Current field | Where it is created | What it means |
| --- | --- | --- |
| `source_timestamp` | Supplied to `envelope()` by the adapter. | The adapter's source observation time. For RevPi it is controller process-image read time, stamped after reading the bytes. It is not automatically the sensor's acquisition instant. |
| `timestamp_basis` | Added by the RevPi reader as `controller_process_image_read`. | Explains what the source timestamp refers to. Other adapters need their own truthful basis. |
| `received_timestamp` | `envelope()` calls `stamp()` on the publisher. | Message-construction time, despite the field's name. Do not treat it as the backend's MQTT arrival time. |
| `messages.received_utc` | `archive_message()` calls `stamp()` for the SQLite insert. | Station storage-ingestion time. It does not measure transaction completion. |
| Snapshot `as_of` | Backend creates a browser snapshot. | When the display response was prepared, not when every value was sampled. |
| Dashboard age / trend time | `DashboardState` observes arrival using a monotonic clock. | Age since acceptance by the dashboard. The implementation does not yet reject every old/reordered source reading. |

All signals derived from one RevPi input group share its source timestamp. The reader's `sequence` increments per group; it is not a verified sensor hardware sample counter. `publisher_epoch` separates reader sessions. Preserve these meanings when comparing channels.

The live reader rejects controller-read times more than five seconds ahead of or behind the collector clock. That is a stale-clock check; passing it does not demonstrate millisecond alignment. The current reader samples roughly once per second.

Historical inputs also differ: supported P089 replay derives an absolute timestamp from the exported epoch milliseconds; P086 replay preserves relative milliseconds but has no known absolute source timestamp. Unknown time must remain unknown. Do not replace it with today's time and label it as original acquisition time.

### How should time be stored and displayed?

Use an explicit UTC representation for new common-timeline records, such as `2026-12-13T10:00:00.123Z`. Preserve the original device time/counter and its clock identity separately. Convert for the operator's named local timezone at display time; the existing station recording day uses `Europe/Zurich`. A date alone is not enough to order readings. The `Z` suffix and numeric timezone offsets are defined by [RFC 3339](https://www.rfc-editor.org/rfc/rfc3339).

Use an elapsed-time clock for durations inside a running process and a UTC clock for calendar labels. A monotonic reading from one browser/process cannot be directly compared with another device's monotonic reading. Establish a recorded mapping before comparing them. JavaScript's `performance.now()` measures elapsed time and is not changed by wall-clock adjustments; `Date.now()` follows the system clock. [MDN clock explanation](https://developer.mozilla.org/en-US/docs/Web/API/Performance/now).

Keeping six decimal places does not prove microsecond accuracy. Record the timestamp basis, clock status, measured offset/drift and uncertainty when available. Retain the original observation if a later alignment applies a correction.

### Which timeline does the existing export use?

Saved numeric trials are reconstructed from SQLite `received_utc` in saved association order. Trends CSV uses `seconds_from_display` and can contain reduced chart data. It does not export each original message's full timestamp pair. Profile CSV has scan/position/thickness fields, not a required timestamp per point. For timing analysis, preserve original message payloads and acquisition evidence; the plotted curve alone is insufficient.

## 4. Video: a recording event is different from an exposure

Current phone-camera recording is received and saved through the laptop browser. The timing log includes:

| Field | Meaning |
| --- | --- |
| `recording_id` | Unique identity for this video-recording attempt. |
| `selected_trial` | Trial selected in the dashboard when recording began. |
| `numeric_recording_trial` | Active numeric recording's trial at that point, or null. |
| `started_utc` | Laptop time when the recording workflow was initiated. |
| Event `laptop_utc` | Laptop observation time for a request, acknowledgement, disconnect or receiver-statistics event. |
| Event `elapsed_ms` | Elapsed browser time since the recording workflow started. |
| Event `wall_clock_step_ms` | Difference between wall-clock elapsed time and the browser's monotonic elapsed time. It can reveal a clock change, but does not measure UTC accuracy. |
| `synchronization.qualified` | Currently false; no verified frame-to-sensor mapping is claimed. |

The current logger contains this excerpt:

```javascript
const utc = Date.now(), elapsed = performance.now() - this.recordLog.monotonic_start_ms;
this.recordLog.events.push({ event, laptop_utc: new Date(utc).toISOString(), elapsed_ms: elapsed,
  wall_clock_step_ms: utc - this.recordLog.start_utc_ms - elapsed, ...details });
```

The first line reads the laptop clock and elapsed timer. The next lines append an event to the log. They do not ask the camera when it exposed a frame. A start acknowledgement is also not proof of the first frame's time or a completed file on disk.

Keep the downloaded video and its **Save timing log** JSON together. Save the log before beginning another clip. Check that the video actually downloaded and can be opened. Automatic file verification, hashing and a permanent video-to-run index are future work. The current UTC labels are not burned into the video, and an overlay alone would not establish exposure timing.

### What must change for frame-by-frame comparison?

The recorded requirement is approximately one 30 fps frame interval, **33.33 ms**, for alignment. It is not currently verified. A nominal 30 fps setting also does not prove constant frame spacing or no dropped frames. One sensor observation per second cannot become 30 independent observations per second by attaching it to 30 video frames.

For a qualified comparison, the acquisition path must provide usable frame identity and timing, such as frame index and original media timebase/PTS, plus exposure timestamps or independently observed timing anchors where available. PTS is media presentation time and must not automatically be labelled exposure time. Record the mapping to the measurement clock and its error bound. If that evidence is absent, mark alignment unavailable; do not generate exposure times simply as `start + frame_index / 30`.

Check offset, drift, variable delay, clock steps, missing frames and missing samples across a representative run and after reconnect/restart. A common time service can support clock alignment, but actual timing error must still be measured. A shared physical timing event or qualified camera timestamps are needed when software event times cannot meet the required bound. Hardware triggering is a separate engineering decision, not an automatic consequence of this documentation.

## 5. Barcode workflow: what should happen when someone scans?

The following is a **proposed workflow**. The repository currently has none of the barcode lookup/event features described here.

```mermaid
flowchart TD
    A[Scan sample or roll label] --> B[Validate and look up identity]
    B --> C{Known and unambiguous?}
    C -->|No| D[Register or correct the label]
    D --> B
    C -->|Yes| E[Show sample, batch and trial for checking]
    E --> F[Create run and record sample association]
    F --> G[Record readings with matching context]
    F --> H[Record video and keep timing log]
    F --> I[Record scan, start, stop and change events]
    G --> J[Save linked run manifest]
    H --> J
    I --> J
    J --> K[Later scan retrieves sample and run history]
```

1. **Label the physical item.** Reuse the company's established sample/roll IDs where available. Keep a human-readable ID beside the barcode. The label should identify a registered item, not embed changing thickness values or full datasets. Barcode symbology and identifier format still need agreement with the existing labeling process.
2. **Resolve the scan.** Treat scanner input as an identifier, validate it and look up the item. Show the resolved sample, batch and trial before associating data. An unknown/ambiguous code must not silently become the active trial. A damaged label can use a checked manual-entry path with its input method recorded.
3. **Start a distinct run.** Allocate a unique `run_id` and record the selected sample/trial association. Confirm the publishers and backend agree on the context before recording. Scanning must never silently start pumps, motion or other machine controls.
4. **Record events.** Keep scan receipt time, ID, operator/session reference and event type. If the scanner has no source clock, describe the time as station scan-receipt time. It is not the sample's manufacturing time or the instant it crossed a sensor.
5. **Link the evidence.** Associate measurement records, video recording IDs/files, timing logs and applicable substrate references with the run. A trial can contain multiple physical samples; preserve the relevant sample/segment association instead of assuming one sample for the entire trial.
6. **Handle changes explicitly.** Repeated scans must not create duplicate runs or restart recording. A different sample during recording needs an explicit segment change or a new run, with an event marking the boundary. Never retroactively relabel earlier readings. Reject a conflicting association without overwriting the active context.
7. **Finish and reopen.** Store stop time, completion state, data gaps and links to the actual files. Scanning the item later should retrieve its associated runs, including their measured/unknown timing status, rather than automatically beginning another capture.

The backend must store barcode events separately from its numeric-only measurement recorder. Sending a barcode string to MQTT alone does not create a sample registry or a saved association. A keyboard-style scanner typing into the current trial box would not update the reader's startup `--trial`; the station rejects messages with a different `trial_id`.

## 6. IDs that should stay separate

| ID | Identifies | Current status |
| --- | --- | --- |
| `trial_id` | The experiment or trial grouping. | Present; supplied by the publisher and matched by the station. |
| `run_id` | One start-to-stop recording interval, including repeated runs of a trial. | Proposed; no separate persistent run lifecycle currently exists. |
| `sample_id` | A particular physical specimen. A roll/batch may have separate IDs and relationships. | Used by wet-thickness reference checking, but no general sample register exists. |
| `message_id` | One measurement message for deduplication. | Present; not a sample barcode. |
| `publisher_epoch` + `sequence` | Publisher session and order within that session. | Present; full ordering enforcement remains incomplete. |
| `scan_id` | One completed thickness profile. | Present; unrelated to a barcode-scan event ID. |
| `recording_id` | One video recording attempt. | Present in the phone timing log; permanent file association is pending. |
| Barcode event ID | One accepted scan/selection event. | Proposed; needed to preserve event history without duplicating associations. |

Currently, `station_trials` groups records by **environment + trial + recording day**. Two recording intervals for the same trial on the same day share that group. Calling this a unique per-run record would be misleading. A future run model needs start/stop events and compatibility with existing saved trials.

### Example of a proposed barcode event

This teaching example is a **new event design**, not a message accepted by the current numeric-recording workflow:

```json
{
  "event_type": "sample_selected",
  "event_id": "EVENT-DEMO-001",
  "trial_id": "TRIAL-DEMO-001",
  "run_id": "RUN-DEMO-001",
  "sample_id": "SAMPLE-DEMO-001",
  "barcode_value": "SAMPLE-DEMO-001",
  "observed_utc": "2026-12-13T10:00:00.123Z",
  "timestamp_basis": "station_scan_received",
  "clock_id": "station-pc",
  "clock_verified": false,
  "input_method": "barcode_scanner"
}
```

The barcode resolves **which item**. `observed_utc` records **when the station saw the scan**. The trial/run IDs explain **which recording it belongs to**. Keeping the clock unverified is more truthful than inventing timing accuracy.

## 7. What else connects a measurement to the actual coating?

- **Material position:** different instruments see the same material at different times. Preserve measured travel position, direction and lap where available. A common timestamp is not enough to identify the same location on a circulating web.
- **Cross-web position:** thickness-profile points need actual gauge positions and scan identity. Interpolated or unavailable position must be labelled accordingly.
- **Substrate reference:** wet coating thickness needs an explicitly wet sample and a valid bare-substrate reference for that sample. Selecting a barcode must not automatically invent that reference or classify a sample as wet.
- **Quality and gaps:** retain missing/invalid readings, source restarts and recording interruptions. Do not replace unavailable measurements with zero or hide gaps by joining chart points.
- **Original evidence:** retain original numeric payloads, video, timing logs and source/configuration references. A future run manifest should index file paths, sizes, checksums and completion status; verify actual saved files before marking them complete.

## 8. Where implementation work belongs

| Area | Files to extend | Required work, still pending |
| --- | --- | --- |
| Source timing | `revpi_readonly.py`, future Micro-Epsilon/camera adapters | Preserve actual device times/counters, timestamp meaning and quality; establish clock relationships. |
| Message/event contracts | `coating_monitor_mqtt.py`, `schema.json`, a separately defined event contract | Define run/sample associations and clock metadata without mislabelling existing timestamps or forcing barcode events into numeric signals. |
| Backend workflow | `station_server.py` | Add sample lookup/selection, context validation and explicit run/event lifecycle. Do not retag incoming messages silently. |
| Persistent associations | `station_trials.py` and a database migration | Add distinct runs, sample links, barcode events and video references while preserving existing trial/day recordings. |
| Barcode UI | `views.js`, `dashboard.js` | Provide scan/manual-entry, identity confirmation, conflicts and retrieval views. Keep scanner input separate from the current trial text box. |
| Video traceability | `phone-camera.js`, `station_camera.py`, backend media index | Associate the real saved file and timing log with the run; add qualified frame timing when the camera path supports it. |
| Time display/export | `dashboard.py`, `charts.js`, `station_server.py` | Offer a truthful source-time view/export, retain original timestamps and expose unknown clock quality, gaps and alignment uncertainty. |
| Verification | `tests/` plus physical acquisition evidence | Check wrong/duplicate labels, repeated runs, sample changes, restart/outage, conflicting trial IDs, clock jumps, frame gaps and reopening of linked evidence. |

This documentation does not add scanner software, change the database, reconfigure clocks or claim synchronized measurements. Those implementation and physical checks remain visible work items.
