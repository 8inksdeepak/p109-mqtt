# MQTT, TCP and bandwidth in Coating Monitor

[Back to README](../README.md) | [Code explained line by line](CODE_GUIDE.md)

This guide describes the expanded local station code inspected on 13 December 2026. The published branch still has the earlier `p109_mqtt.py` example; the local application uses `coating_monitor_mqtt.py`. The settings and calculations below refer to that local application. They do not establish the running machine's network state.

## 1. Which protocol carries a reading?

The current path is **JSON inside MQTT 3.1.1 over TCP**. MQTT provides topics and subscriptions. TCP carries an ordered byte stream. TLS can protect that connection. These are complementary layers; the current client does not use UDP or MQTT over WebSockets. The [MQTT standard](https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html) describes its connection requirements, and [Paho documents TCP as its default transport](https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html).

```mermaid
flowchart LR
    A[Controller process image] -->|SSH over TCP 22| B[Python reader]
    B -->|JSON in MQTT 3.1.1 over TCP| C[Mosquitto broker]
    C -->|MQTT subscription over TCP| D[Python station backend]
    D -->|HTTP or HTTPS JSON snapshot| E[Browser frontend]
    D -->|Optional numeric recording| F[(SQLite)]
```

The SSH hop reads the machine; the MQTT hop distributes the readings; the HTTP hop supplies the dashboard. The browser does not open an MQTT connection. Phone-camera media follows a separate path.

| Layer / component | Its role in this application |
| --- | --- |
| JSON | Represents a value, unit, trial, quality, timestamps and source metadata. |
| MQTT / Paho | Publishes that JSON under a topic and receives subscribed messages. |
| Mosquitto | Forwards matching messages between publishers and subscribers. |
| TCP | Carries the MQTT connection. |
| TLS, when enabled | Protects the MQTT connection using configured trust/certificate settings. |
| VPN | Supplies the separate site network connection; it does not select MQTT's version, QoS or TLS settings. |

## 2. Current configuration and where to change it

`mqtt_client()` in `coating_monitor_mqtt.py` explicitly selects `protocol=mqtt.MQTTv311`. `CallbackAPIVersion.VERSION2` selects the Python callback interface; it does not mean MQTT version 2 or 5. The code leaves Paho's transport at its TCP default. See the [Paho client parameter reference](https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html).

| Setting | Code / configuration | Current behaviour |
| --- | --- | --- |
| Protocol | `mqtt_client()` | MQTT 3.1.1. |
| Broker address | `COATING_MONITOR_MQTT_HOST` | Core fallback is loopback `127.0.0.1`; machine launchers supply site configuration. |
| Broker port | `COATING_MONITOR_MQTT_PORT` | Core fallback is 18884; live launchers select 1883. |
| Login | `COATING_MONITOR_MQTT_USER`, `COATING_MONITOR_MQTT_PASSWORD` | Supplies MQTT credentials; loopback development can load its private credentials file. |
| TLS switch | `COATING_MONITOR_MQTT_TLS=1` | Calls Paho's TLS configuration. A CA or client certificate also enables that code path. |
| Server trust | `COATING_MONITOR_MQTT_CA` | Path to the configured CA file; when omitted, Paho uses its default trust configuration. |
| Client identity | `COATING_MONITOR_MQTT_CERT`, `COATING_MONITOR_MQTT_KEY` | Must be supplied together when using client certificates. |
| Keepalive | `network()` | 30 seconds; this is not the sensor sampling interval. |
| Reconnect delay | `mqtt_client()` | Backoff between 1 and 10 seconds. |

IANA registers TCP **1883 for MQTT** and **8883 for secure MQTT**. This application's 18884 is a local development choice. A port number alone does not configure encryption. [IANA registry](https://www.iana.org/assignments/service-names-port-numbers/service-names-port-numbers.xhtml?search=mqtt).

For MQTT over TLS, the broker listener, trust configuration and port must agree. `tls_set()` does not change this application's broker port. The source supports TLS; inspecting that source does not prove an active connection negotiated TLS. HTTPS for team/browser access is configured separately. [Paho TLS configuration](https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html#paho.mqtt.client.Client.tls_set).

Two launcher details matter when changing an endpoint:

- `Start-MachineData.ps1` currently assigns both broker host and port, overriding those two caller environment settings.
- `Start-Station.ps1` applies its site defaults only when both host and port are unset. Configure them as a pair to avoid mixing a supplied value with a core fallback.

Keep actual deployment addresses, credentials and private keys in the private configuration. This documentation update changes no connection settings.

## 3. Delivery behaviour: QoS, retention and outages

| MQTT QoS | Protocol meaning | Use in this application |
| --- | --- | --- |
| 0 | At most once; no MQTT acknowledgement. | Current live reader. |
| 1 | At least once; duplicates can occur. | Non-retained simulator/replay outbox publications. |
| 2 | Exactly once for the MQTT delivery exchange. | Not selected by the current publishers. |

These are MQTT delivery semantics, not guarantees of a sensor sample being committed to SQLite. See [MQTT delivery rules](https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html).

The live reader publishes with `qos=0, retain=False`, checks `client.is_connected()` and sets the client queue limit to one. Its current path has no durable acquisition outbox to recover missed samples after an outage. A station subscription requesting QoS 1 does not upgrade a QoS 0 publication.

`retain=False` leaves no retained last-value update for this publication. Retained messages are not a trial-history database. SQLite recording remains a separate backend action. The simulator/replay outbox must not be used as evidence that the live reader can recover every sample.

## 4. Bandwidth calculation for the current reader

The remote reader sleeps for one second after each group. Processing and network delays make this approximately 1 Hz, not a guaranteed acquisition clock. The current station mappings generate:

| Collector | Numeric messages/group | Heartbeats/group | Total messages/group | Example JSON bytes/group | Example MQTT bytes/group |
| --- | ---: | ---: | ---: | ---: | ---: |
| Dosing 1 | 2 | 1 | 3 | 2,080 | 2,224 |
| Dosing 2 | 2 | 1 | 3 | 2,080 | 2,224 |
| Coating cart | 0 | 1 | 1 | 661 | 714 |
| Pump cart 3 | 4, including derived pressure difference | 1 | 5 | 3,454 | 3,696 |
| **Total** | **8** | **4** | **12** | **8,275** | **8,858** |

**These are offline synthetic-fixture calculations, not captured machine traffic.** The current `measurements()`, `envelope()` and `compact()` functions generated the payloads. The fixture uses healthy input statuses, raw values 42/2500/1500, a six-digit sequence, ten-character trial ID, 32-character publisher epoch and generic controller identities. Individual payloads are 654–718 UTF-8 bytes; complete MQTT PUBLISH packets are 700–767 bytes. Identifier lengths, values and optional fields change these sizes.

For MQTT 3.1.1 QoS 0, count the packet as:

```text
remaining_length = 2 + topic_UTF8_bytes + payload_UTF8_bytes
packet_bytes = 1 + encoded_remaining_length_bytes + remaining_length
```

QoS 1 adds a two-byte packet identifier and a four-byte PUBACK in the opposite direction. These examples need two bytes to encode Remaining Length. [MQTT packet format](https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html).

```text
MQTT bytes/second = sum(packet_bytes × publication_rate) for all messages
kbit/second      = bytes/second × 8 / 1,000
MB/hour          = bytes/second × 3,600 / 1,000,000

Current fixture: 8,858 bytes/s = 70.864 kbit/s ≈ 31.89 MB/hour
```

These figures describe the combined publishers-to-broker direction. With one matching station subscriber, forwarding adds approximately the same MQTT traffic on the broker-to-station direction: about 141.7 kbit/s combined ingress and egress. Each additional matching subscriber adds another delivery. Browser users normally share the backend subscription; each browser adds HTTP traffic instead.

For illustrative growth estimates, round the average scalar envelope to 740 bytes including its topic and MQTT header:

| Hypothetical workload | Messages/s | MQTT bandwidth per delivery leg |
| --- | ---: | ---: |
| 100 scalar signals at 1 Hz | 100 | 0.592 Mbit/s |
| 100 scalar signals at 10 Hz | 1,000 | 5.92 Mbit/s |

These are not current acquisition rates or validated system capacity. The catalogue's 5 Hz/10 Hz values schedule simulation; they do not increase the current RevPi reader's 1 Hz sampling. Profile arrays can be much larger than scalar messages.

<details>
<summary>Reproduce the offline fixture with the current local source</summary>

Run this Python code from the expanded local application folder using its configured environment. It imports the reader but does not call `main()`, open SSH/MQTT connections or write a database. Generic controller identities replace the imported mapping only in this Python process. The earlier published example alone does not contain `revpi_readonly.py`.

```python
import struct
from datetime import datetime
import revpi_readonly as reader
from coating_monitor_mqtt import compact

def packet_size(topic, payload):
    remaining = 2 + len(topic.encode("utf-8")) + len(compact(payload).encode("utf-8"))
    width, value = 1, remaining
    while value >= 128:
        width += 1
        value //= 128
    return 1 + width + remaining  # QoS 0 PUBLISH

when = "2026-12-13T12:00:00.000000+00:00"
image = bytearray(20)
struct.pack_into("<3h", image, 0, 42, 2500, 1500)
core = bytes([1, 1, 0, 0, 0, 0])
total = 0
for index, station in enumerate(reader.STATIONS, 1):
    hostname = f"controller{index}"
    reader.STATIONS[station] = {**reader.STATIONS[station], "hostname": hostname}
    sample = dict(hostname=hostname, read_at=when, raw_hex=image.hex(),
                  core_hex=core.hex(), config_sha256="0" * 64)
    packets = reader.measurements(
        sample, 123456, "f" * 32, trial="TEST-LOCAL",
        now=datetime.fromisoformat(when).timestamp(), station=station,
    )
    size = sum(packet_size(topic, payload) for topic, payload in packets)
    total += size
    print(station, len(packets), size)
print("MQTT bytes/s at one group/s:", total)
print("kbit/s:", total * 8 / 1000)
```

</details>

## 5. What the calculation excludes, and how to measure it

Actual network usage includes TCP/IP headers and acknowledgements, TLS records and handshakes when enabled, VPN encapsulation, retransmissions, SSH samples, HTTP requests/responses and camera media. TCP can combine messages or split them across packets, so do not simply add one fixed network overhead to every JSON message. SQLite file growth also differs from MQTT traffic because recording filters messages and stores tables/indexes.

For a representative measurement:

1. Observe the configured network interface with the current reader and one dashboard open. Record duration, collector availability, message count and bytes in each direction.
2. Separate MQTT, SSH and HTTP/HTTPS traffic by their configured endpoints/ports. A packet capture on the VPN interface and one on the physical interface count different encapsulation layers; do not sum overlapping observations.
3. Measure a separate interval with camera preview/recording active. Do not extrapolate video load from the scalar-envelope table.
4. Repeat with the intended number of dashboard viewers and record refresh response sizes, reconnects and packet loss. Keep captures private because unencrypted payloads may contain measurements or credentials.

Bandwidth is the amount of data carried per second. Latency is how long a particular reading takes to reach the screen. Here, source sampling, MQTT delivery, backend work and browser polling each contribute delay. The 30-second keepalive does not make readings arrive every 30 seconds. Verify source clock quality and observed source-to-display delay separately; a connection with spare bandwidth can still display delayed data.
