"""Publish and record P109 measurement envelopes over MQTT 3.1.1."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import math
import os
import queue
import random
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections import defaultdict, namedtuple
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import paho.mqtt.client as mqtt

ROOT = Path(__file__).resolve().parent
PROJECT_TOPIC = "8inks/p109"

Signal = namedtuple("Signal", "unit hz kind")
CATALOG = {}


def add(device, unit, hz, names, kind="telemetry"):
    for name in names.split():
        CATALOG[(device, name)] = Signal(unit, hz, kind)


for i in range(1, 4):
    dev = f"pump/{i:02d}"
    add(dev, "mL/min", 5, "flow_actual flow_setpoint flow_error")
    add(dev, "rpm", 5, "pump_rpm")
    add(dev, "bar", 10, "pressure_upstream pressure_downstream filter_dp")
    add(dev, "°C", 1, "motor_temperature")
    add(dev, "%", 1, "vessel_level")
    add(dev, "", 1, "dosing recirculating running fault")
    add(f"temperature/ir{i:02d}", "°C", 10, "temperature")
    add("coating/cart01", "mL/min", 5, f"layer_{i}_flow")
    add("coating/cart01", "%", 5, f"layer_{i}_ratio")
    add("coating/cart01", "", 1, f"layer_{i}_valve")
for i in (1, 2):
    add(f"temperature/pt100{i:02d}", "°C", 1, "temperature")
add("coating/cart01", "mL/min", 5, "total_flow edge_left_flow edge_right_flow")
add("coating/cart01", "mbar", 1, "vacuum_left vacuum_right")
add("coating/cart01", "", 1, "vacuum_running head_state flushing")
add("printum/cc300", "m/min", 5, "web_speed web_speed_setpoint")
add("printum/cc300", "m", 5, "web_length web_position")
add("printum/cc300", "N", 5, "web_tension")
add("printum/cc300", "mm", 5, "centering_deviation station_position")
add("printum/cc300", "°", 5, "coating_angle")
add("printum/cc300", "°C", 5, "dryer_temperature")
add("printum/cc300", "mbar", 5, "dryer_pressure")
add("printum/cc300", "s", 1, "remaining_time")
add("printum/cc300", "", 1, "dryer_stage heater_on fan_on machine_state")
add("axis/01", "mm", 20, "position")
add("axis/01", "mm", 1, "scan_width")
add("axis/01", "mm/s", 1, "scan_speed")
add("axis/01", "%", 5, "scan_progress")
add("axis/01", "", 1, "direction homed limit_left limit_right motor_on drive_connected")
add("thickness/me01", "µm", 100, "thickness_total")
add("thickness/me01", "µm", 0, "profile", "profile")
add("camera/01", "fps", 1, "frame_rate", "metadata")
add("camera/01", "frames", 1, "dropped_frames frame_index", "metadata")
add("camera/01", "s", 1, "duration", "metadata")
add("camera/01", "bytes", 1, "storage", "metadata")
add("camera/01", "", 1, "recording recording_reference", "metadata")
for dev in sorted({k[0] for k in CATALOG} | {"system/revpi01", "system/pc01"}):
    add(dev, "", 1, "heartbeat", "status")
add("alarms/engine01", "", 0, "measurement_alarm", "event")
add("measurement/recorder01", "", 0, "recording_event", "event")

ORIGINS = {"simulation": "SIMULATED", "replay": "REPLAY", "live": "REAL"}


def topic(environment, device, signal):
    return f"8inks/p109/{environment}/{device}/{CATALOG[device, signal].kind}"


def device_id(device):
    return device.replace("/", "_")


BOOL_SIGNALS = {
    "dosing",
    "recirculating",
    "running",
    "vacuum_running",
    "flushing",
    "heater_on",
    "fan_on",
    "homed",
    "limit_left",
    "limit_right",
    "motor_on",
    "drive_connected",
    "recording",
    "heartbeat",
}
INTEGER_SIGNALS = {"dropped_frames", "frame_index", "storage"}


def value_type(device, signal):
    if signal == "profile":
        return "array"
    if signal in BOOL_SIGNALS:
        return "boolean"
    if signal in INTEGER_SIGNALS:
        return "integer"
    return "number" if CATALOG[device, signal].unit else "string"


def stamp(seconds=None):
    dt = datetime.now(UTC) if seconds is None else datetime.fromtimestamp(seconds, UTC)
    return dt.isoformat(timespec="microseconds").replace("+00:00", "Z")


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def envelope(
    environment, device, signal, value, seq, trial, epoch, source_time, **extra
):
    channel = CATALOG[device, signal]
    ident = uuid.uuid5(
        uuid.NAMESPACE_URL,
        f"p109/{epoch}/{environment}/{trial}/{device}/{signal}/{seq}",
    )
    p = {
        "schema_version": "1.0",
        "project": "P109",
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


def validate(t, p):
    if not isinstance(p, dict):
        raise TypeError("Envelope must be a JSON object")
    required = {
        "schema_version",
        "project",
        "message_id",
        "trial_id",
        "device_id",
        "signal_id",
        "value",
        "unit",
        "sequence",
        "publisher_epoch",
        "origin",
        "source_timestamp",
        "received_timestamp",
        "quality",
    }
    if missing := required.difference(p):
        raise ValueError("Missing fields: " + ", ".join(sorted(missing)))
    root, project, env, system, address, _ = t.split("/")
    device = system + "/" + address
    sig = p["signal_id"]
    assert_keys = ("trial_id", "message_id", "publisher_epoch", "received_timestamp")
    if env not in ORIGINS or not isinstance(sig, str) or (device, sig) not in CATALOG:
        raise ValueError("Unknown environment, device or signal")
    if (
        (root, project) != ("8inks", "p109")
        or topic(env, device, sig) != t
        or p["origin"] != ORIGINS[env]
    ):
        raise ValueError("Topic and envelope disagree")
    if (
        p["project"] != "P109"
        or p["schema_version"] != "1.0"
        or p["device_id"] != device_id(device)
    ):
        raise ValueError("Unknown schema, project or device")
    if any(not isinstance(p[k], str) or not 0 < len(p[k]) <= 180 for k in assert_keys):
        raise ValueError("Invalid identity")
    if (
        type(p["sequence"]) is not int
        or p["sequence"] < 1
        or p["unit"] != CATALOG[device, sig].unit
    ):
        raise ValueError("Invalid sequence or unit")
    for k in ("source_timestamp", "received_timestamp"):
        if k == "source_timestamp" and p[k] is None:
            continue
        if (
            not isinstance(p[k], str)
            or "T" not in p[k].upper()
            or datetime.fromisoformat(p[k]).utcoffset() is None
        ):
            raise ValueError("Timestamp requires offset")
    if p["quality"] not in ("GOOD", "MISSING", "UNCERTAIN", "BAD") or (
        p["value"] is None and p["quality"] == "GOOD"
    ):
        raise ValueError("Invalid measurement quality")
    if p["quality"] == "MISSING" and p["value"] is not None:
        raise ValueError("A missing measurement must have a null value")
    val = p["value"]
    expected = value_type(device, sig)
    if val is not None:
        if expected == "number" and (
            type(val) not in (float, int) or not math.isfinite(val)
        ):
            raise ValueError("Numeric channel requires a finite number")
        if expected == "integer" and type(val) is not int:
            raise ValueError("Counter requires an integer")
        if expected == "boolean" and type(val) is not bool:
            raise ValueError("Discrete status requires a boolean")
        if expected == "string" and not isinstance(val, str):
            raise ValueError("State requires a string")
    if sig == "profile" and val is not None:
        if (
            not isinstance(p["value"], list)
            or not 2 <= len(p["value"]) <= 2000
            or not p.get("scan_id")
        ):
            raise ValueError("Invalid scan")
        for point in p["value"]:
            if (
                not isinstance(point, dict)
                or not all(
                    type(point.get(k)) in (float, int) and math.isfinite(point[k])
                    for k in ("x_mm", "thickness_um")
                )
                or (
                    point.get("web_m") is not None
                    and (
                        type(point["web_m"]) not in (float, int)
                        or not math.isfinite(point["web_m"])
                    )
                )
            ):
                raise ValueError("Invalid scan point")
    compact(p)
    return env


SCENARIOS = [
    "normal",
    "automatic",
    "startup",
    "steady",
    "shutdown",
    "flow_instability",
    "filter_blockage",
    "pressure_increase",
    "pump_overheating",
    "recirculation",
    "edge_thin",
    "edge_thick",
    "nonuniform",
    "temperature_change",
    "sensor_failure",
    "communication_failure",
    "static_scan",
]


class Process:
    def __init__(self, seed=109, width=300, scenario="automatic"):
        if not 0 < width <= 300 or scenario not in SCENARIOS:
            raise ValueError("Invalid simulation parameters")
        self.rng = random.Random(seed)
        self.width = width
        self.scenario = scenario
        self.web = 0.0
        self.tick = 0
        self.points = []
        self.last_alarm = None

    def step(self):
        t = self.tick / 100
        stage = self.scenario
        if stage == "automatic":
            phases = [
                "startup",
                "normal",
                "steady",
                "flow_instability",
                "filter_blockage",
                "edge_thin",
                "recirculation",
                "pump_overheating",
                "temperature_change",
                "sensor_failure",
                "communication_failure",
                "shutdown",
            ]
            stage = phases[int(t // 12) % len(phases)]
        phase = (t % 12) / 12
        factor = (
            phase if stage == "startup" else 1 - phase if stage == "shutdown" else 1
        )
        velocity = (
            0 if stage == "static_scan" else factor * (3 + 0.08 * math.sin(t / 11))
        )
        self.web += velocity / 6000
        n = self.tick % 600
        scan = int(self.tick // 600)
        advance = n / 599
        x = self.width * (advance if scan % 2 == 0 else 1 - advance)
        values = {}
        total = 0
        flows = []
        for i, setpoint in enumerate((82, 58, 40), 1):
            dev = f"pump/{i:02d}"
            ripple = (
                0.19 if i == 2 and stage == "flow_instability" else 0.014
            ) * math.sin(t * 2.2 + i)
            blocked = i == 2 and stage == "filter_blockage"
            flow = setpoint * factor * (1 + ripple) * (0.67 if blocked else 1)
            dosing = factor > 0.08 and not (i == 2 and stage == "recirculation")
            layer = flow if dosing else 0
            flows.append(layer)
            total += layer
            dp = flow * (0.018 if blocked else 0.0032)
            down = flow * 0.016 + (1 if stage == "pressure_increase" else 0)
            pump = {
                "flow_actual": flow,
                "flow_setpoint": setpoint,
                "flow_error": flow - setpoint,
                "pump_rpm": flow * 1.7,
                "pressure_upstream": down + dp,
                "pressure_downstream": down,
                "filter_dp": dp,
                "motor_temperature": 27
                + flow * 0.12
                + (43 if i == 2 and stage == "pump_overheating" else 0),
                "vessel_level": 84 - (t / 65 + i * 6) % 55,
                "dosing": dosing,
                "recirculating": not dosing,
                "running": factor > 0.02,
                "fault": "high_temperature"
                if i == 2 and stage == "pump_overheating"
                else "clear",
            }
            for k, v in pump.items():
                values[dev, k] = v
            values["coating/cart01", f"layer_{i}_flow"] = layer
            values["coating/cart01", f"layer_{i}_valve"] = (
                "dosing" if dosing else "recirculation"
            )
        for i, v in enumerate(flows, 1):
            values["coating/cart01", f"layer_{i}_ratio"] = (
                100 * v / total if total else None
            )
        different = 12 if stage == "temperature_change" else 0
        values.update(
            {
                ("coating/cart01", k): v
                for k, v in {
                    "total_flow": total,
                    "edge_left_flow": 3.1 * factor,
                    "edge_right_flow": 3.2 * factor,
                    "vacuum_left": -32 * factor,
                    "vacuum_right": -31 * factor,
                    "vacuum_running": factor > 0.05,
                    "head_state": "coating" if total else "idle",
                    "flushing": False,
                }.items()
            }
        )
        values.update(
            {
                ("printum/cc300", k): v
                for k, v in {
                    "web_speed": velocity,
                    "web_speed_setpoint": 3,
                    "web_length": self.web,
                    "web_position": self.web % 12,
                    "web_tension": 38 + factor * 2 + math.sin(t / 5),
                    "centering_deviation": 0.35 * math.sin(t / 6),
                    "station_position": 0,
                    "coating_angle": 8,
                    "dryer_stage": "drying" if factor > 0.1 else "idle",
                    "dryer_temperature": 69 + 10 * factor + different,
                    "dryer_pressure": 5.5 * factor,
                    "heater_on": factor > 0.1,
                    "fan_on": factor > 0.05,
                    "remaining_time": 144 - t % 144,
                    "machine_state": stage,
                }.items()
            }
        )
        for name, temp in [
            ("ir01", 31),
            ("ir02", 59),
            ("ir03", 46),
            ("pt10001", 83),
            ("pt10002", 74),
        ]:
            values[f"temperature/{name}", "temperature"] = (
                None
                if name == "ir02" and stage == "sensor_failure"
                else temp + different + 2 * math.sin(t / 7) + factor
            )
        values.update(
            {
                ("axis/01", k): v
                for k, v in {
                    "position": x,
                    "scan_width": self.width,
                    "scan_speed": self.width / 5.99,
                    "scan_progress": advance * 100,
                    "direction": "right" if scan % 2 == 0 else "left",
                    "homed": True,
                    "limit_left": n in (0, 599) and x == 0,
                    "limit_right": n in (0, 599) and x == self.width,
                    "motor_on": True,
                    "drive_connected": True,
                }.items()
            }
        )
        edge = math.exp(-min(x, self.width - x) / max(self.width * 0.075, 0.001))
        coating = total / max(velocity, 1) * 0.83
        thickness = (
            18
            + coating
            + edge * ({"edge_thin": -7, "edge_thick": 9}.get(stage, 1.4))
            + (0.5 if stage != "nonuniform" else 5)
            * math.sin(x / self.width * 11 + t / 7)
            + self.rng.gauss(0, 0.12)
        )
        values["thickness/me01", "thickness_total"] = thickness
        frame = self.tick * 12 // 100
        values.update(
            {
                ("camera/01", k): v
                for k, v in {
                    "frame_rate": 12,
                    "frame_index": frame,
                    "dropped_frames": 0,
                    "duration": 0.0,
                    "storage": None,
                    "recording": False,
                    "recording_reference": None,
                }.items()
            }
        )
        result = []
        for (dev, sig), meta in CATALOG.items():
            if not meta.hz or self.tick % (100 // meta.hz):
                continue
            if stage == "communication_failure" and dev == "pump/03":
                continue
            value = True if sig == "heartbeat" else values[dev, sig]
            extra = {}
            if (dev, sig) == ("thickness/me01", "thickness_total"):
                extra.update(
                    x_mm=round(x, 3),
                    web_m=round(self.web, 6),
                    scan_id=f"S{scan:06}",
                    substrate_reference=None,
                )
            if dev == "camera/01":
                extra["media_source"] = "simulated metadata"
            if value is None:
                extra["reason"] = (
                    "Injected sensor failure"
                    if stage == "sensor_failure"
                    else "Unavailable or undefined"
                )
            result.append(
                (dev, sig, round(value, 6) if type(value) is float else value, extra)
            )
        if n % 10 == 0 or n == 599:
            self.points.append(
                {
                    "x_mm": round(x, 3),
                    "web_m": round(self.web, 6),
                    "thickness_um": round(thickness, 4),
                }
            )
        if n == 599:
            result.append(
                (
                    "thickness/me01",
                    "profile",
                    sorted(self.points, key=lambda p: p["x_mm"]),
                    {
                        "scan_id": f"S{scan:06}",
                        "scan_mode": "static" if stage == "static_scan" else "moving",
                        "target_um": 68,
                        "substrate_reference": None,
                    },
                )
            )
            self.points = []
        alert = {
            "filter_blockage": "Elevated filter differential pressure · pump 02",
            "pump_overheating": "Elevated motor temperature · pump 02",
            "sensor_failure": "IR 02 missing",
            "communication_failure": "Pump 03 publisher unavailable",
            "flow_instability": "Layer 2 flow instability",
        }.get(stage, "clear")
        if alert != self.last_alarm:
            result.append(
                (
                    "alarms/engine01",
                    "measurement_alarm",
                    alert,
                    {"severity": "normal" if alert == "clear" else "warning"},
                )
            )
            self.last_alarm = alert
        self.tick += 1
        return result


def generate(model, epoch, trial, sequence, base_time):
    ts = stamp(base_time + model.tick / 100)
    for dev, sig, value, extra in model.step():
        key = (trial, dev, sig)
        sequence[key] += 1
        yield envelope(
            "simulation", dev, sig, value, sequence[key], trial, epoch, ts, **extra
        )


def replay_records(path, source_format, trial, epoch, expected_hash=None):
    """Stream signed vendor readings. Hash the exact input bytes, including gzip headers."""
    import io

    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
        if expected_hash is not None and digest != expected_hash.lower():
            raise ValueError("Input file does not match --sha256")
        source.seek(0)
        binary = (
            gzip.GzipFile(fileobj=source) if path.suffix.lower() == ".gz" else source
        )
        with io.TextIOWrapper(binary, encoding="utf-8-sig", newline="") as stream:
            if source_format == "p086":
                for line in stream:
                    if line.startswith("Zeitstempel [ms];") and "Thick [mm]" in line:
                        break
                else:
                    raise ValueError("Missing P086 gauge channel header")
                rows = (row for row in csv.reader(stream, delimiter=";") if any(row))
            else:
                for line in stream:
                    if (
                        line.lstrip().startswith("#")
                        and "SensorTypeName:thicknessSENSOR" in line
                    ):
                        break
                else:
                    raise ValueError("Missing sensorTOOL thicknessSENSOR header")
                rows = (
                    re.split(r",\s+", line.strip())
                    for line in stream
                    if line.strip() and not line.lstrip().startswith("#")
                )

            index = 0
            for index, row in enumerate(rows, 1):
                if len(row) < (4 if source_format == "p086" else 6):
                    raise ValueError(f"Incomplete gauge record at data row {index}")
                when = None
                if source_format == "p089":
                    try:
                        when = stamp(float(Decimal(row[2].replace(",", ".")) / 1000))
                    except (ArithmeticError, ValueError, OSError) as exc:
                        raise ValueError(
                            f"Invalid source timestamp at data row {index}"
                        ) from exc
                    raw = row[5].strip()
                    fields = {"source_epoch_ms_raw": row[2], "raw_head_mm": row[3:5]}
                else:
                    raw = row[3].strip()
                    fields = {"source_relative_ms_raw": row[0], "raw_head_mm": row[1:3]}
                try:
                    mm = Decimal(raw.replace(",", "."))
                    value = (
                        float(mm * 1000) if mm.is_finite() and abs(mm) < 1000 else None
                    )
                except InvalidOperation:
                    value = None
                yield envelope(
                    "replay",
                    "thickness/me01",
                    "thickness_total",
                    value,
                    index,
                    trial,
                    epoch,
                    when,
                    raw_value=raw,
                    raw_unit="mm",
                    source_dataset=source_format,
                    source_sha256=digest,
                    source_row=index,
                    quality="UNCERTAIN" if value is not None else "BAD",
                    reason="Historical source, calibration unverified"
                    if value is not None
                    else "Invalid gauge reading",
                    x_mm=None,
                    web_m=None,
                    substrate_reference=None,
                    **fields,
                )
            if not index:
                raise ValueError("Gauge export contains no data rows")


def state_dir():
    return Path(
        os.environ.get("P109_MQTT_STATE", Path.home() / ".p109-mqtt")
    ).expanduser()


def private_directory(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


def ensure_local_credentials(state):
    """Install both demo passwords as one complete file, including on concurrent first use."""
    target = state / "credentials.json"
    if not target.is_file():
        roles = {
            role: secrets.token_urlsafe(32)
            for role in ("p109-reader", "p109-publisher")
        }
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=state, delete=False
        ) as out:
            staged = Path(out.name)
            json.dump(roles, out)
        try:
            try:
                os.link(staged, target)
            except FileExistsError:
                pass
        finally:
            staged.unlink(missing_ok=True)
    return json.loads(target.read_text(encoding="utf-8"))


def broker_address():
    host = os.environ.get("P109_MQTT_HOST", "127.0.0.1")
    port = int(os.environ.get("P109_MQTT_PORT", "18884"))
    if not 0 < port < 65536:
        raise ValueError("MQTT port must be between 1 and 65535")
    return host, port


@contextmanager
def local_broker(state, port, executable=None):
    found = executable or os.environ.get("MOSQUITTO") or shutil.which("mosquitto")
    if not found:
        raise ValueError(
            "Install Eclipse Mosquitto or supply --mosquitto /path/to/mosquitto"
        )
    daemon = Path(shutil.which(str(found)) or found).resolve(strict=True)
    passwd = daemon.with_name("mosquitto_passwd" + daemon.suffix)
    if not passwd.is_file():
        installed = shutil.which("mosquitto_passwd")
        if not installed:
            raise ValueError("mosquitto_passwd is required alongside Mosquitto")
        passwd = Path(installed)
    roles = ensure_local_credentials(private_directory(state))
    with tempfile.TemporaryDirectory(prefix="broker-", dir=state) as directory:
        work = Path(directory)
        password_file = work / "passwords"
        with os.fdopen(
            os.open(password_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600),
            "w",
            encoding="utf-8",
            newline="\n",
        ) as out:
            for username, password in roles.items():
                out.write(f"{username}:{password}\n")
        subprocess.run([str(passwd), "-U", "passwords"], cwd=work, check=True)
        shutil.copyfile(ROOT / "broker" / "acl", work / "acl")
        config = (ROOT / "broker" / "mosquitto.conf").read_text(encoding="utf-8")
        (work / "mosquitto.conf").write_text(
            config.replace("@PORT@", str(port)), encoding="utf-8"
        )
        process = subprocess.Popen([str(daemon), "-c", "mosquitto.conf"], cwd=work)
        try:
            yield process
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def mqtt_client(publisher, client_id=None):
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=client_id or "p109-" + uuid.uuid4().hex,
        clean_session=client_id is None,
        protocol=mqtt.MQTTv311,
        manual_ack=not publisher,
    )
    client.reconnect_delay_set(1, 10)
    client.max_queued_messages_set(4096)
    host, _ = broker_address()
    username = os.environ.get("P109_MQTT_USER")
    password = os.environ.get("P109_MQTT_PASSWORD")
    if username:
        client.username_pw_set(username, password)
    elif password:
        raise ValueError("P109_MQTT_PASSWORD requires P109_MQTT_USER")
    elif host in {"127.0.0.1", "localhost", "::1"}:
        path = state_dir() / "credentials.json"
        if path.is_file():
            role = "p109-publisher" if publisher else "p109-reader"
            client.username_pw_set(
                role, json.loads(path.read_text(encoding="utf-8"))[role]
            )
    ca = os.environ.get("P109_MQTT_CA")
    cert = os.environ.get("P109_MQTT_CERT")
    key = os.environ.get("P109_MQTT_KEY")
    if bool(cert) != bool(key):
        raise ValueError(
            "Supply both P109_MQTT_CERT and P109_MQTT_KEY for client authentication"
        )
    if ca or cert or os.environ.get("P109_MQTT_TLS") == "1":
        client.tls_set(ca_certs=ca, certfile=cert, keyfile=key)
    return client


@contextmanager
def network(client):
    client.connect_async(*broker_address(), keepalive=30)
    client.loop_start()
    try:
        yield client
    finally:
        client.disconnect()
        client.loop_stop()


class Outbox:
    """One local queue per broker and source environment. QoS 1 redelivery keeps the message ID."""

    def __init__(self, environment):
        endpoint = compact(broker_address())
        suffix = hashlib.sha256(endpoint.encode()).hexdigest()[:16]
        path = private_directory(state_dir()) / f"outbox-{environment}-{suffix}.sqlite3"
        self.db = sqlite3.connect(path, timeout=10)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS pending (
                        id INTEGER PRIMARY KEY AUTOINCREMENT, topic TEXT NOT NULL,
                        body TEXT NOT NULL, retained INTEGER NOT NULL)""")

    def close(self):
        self.db.close()

    def count(self):
        return self.db.execute("SELECT COUNT(*) FROM pending").fetchone()[0]

    def add(self, messages):
        rows = [(t, compact(p), t.endswith("/status")) for t, p in messages]
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.count() + len(rows) > 50000:
                raise RuntimeError(
                    "Outbox reached 50,000 messages. Pending messages are available with flush."
                )
            self.db.executemany(
                "INSERT INTO pending(topic,body,retained) VALUES(?,?,?)", rows
            )

    def send(self, client):
        if not client.is_connected():
            return 0
        sent = []
        for key, route, body, retained in self.db.execute(
            "SELECT id,topic,body,retained FROM pending ORDER BY id LIMIT 512"
        ).fetchall():
            result = client.publish(
                route, body, qos=0 if retained else 1, retain=bool(retained)
            )
            if result.rc != mqtt.MQTT_ERR_SUCCESS:
                break
            sent.append((key, result))
        if not sent:
            return 0
        try:
            sent[-1][1].wait_for_publish(2)
        except (RuntimeError, ValueError):
            pass
        delivered = [(key,) for key, result in sent if result.is_published()]
        with self.db:
            self.db.executemany("DELETE FROM pending WHERE id=?", delivered)
        return len(delivered)


def paced_batches(args):
    trial = args.trial or "preview-" + uuid.uuid4().hex[:12]
    epoch = uuid.uuid4().hex
    start = time.monotonic()
    if args.command == "simulate":
        model = Process(args.seed, args.width, args.scenario)
        sequence = defaultdict(int)
        base = time.time()
        ticks = math.ceil(args.seconds * 100)
        while model.tick < ticks:
            batch = []
            for _ in range(min(5, ticks - model.tick)):
                batch.extend(generate(model, epoch, trial, sequence, base))
            yield batch
            time.sleep(
                max(0, start + model.tick / (100 * args.speed) - time.monotonic())
            )
    else:
        import itertools

        with closing(
            replay_records(args.input, args.format, trial, epoch, args.sha256)
        ) as records:
            if args.limit is not None:
                rows = itertools.islice(records, args.limit)
            else:
                rows = records
            sent = 0
            for batch in iter(lambda: list(itertools.islice(rows, 10)), []):
                yield batch
                sent += len(batch)
                time.sleep(max(0, start + sent / args.rate - time.monotonic()))


def publish(args):
    environment = (
        args.environment
        if args.command == "flush"
        else ("simulation" if args.command == "simulate" else "replay")
    )
    client = mqtt_client(True)
    if args.command == "simulate":
        route, status = envelope(
            "simulation",
            "system/revpi01",
            "heartbeat",
            False,
            1,
            "OFFLINE",
            uuid.uuid4().hex,
            None,
            quality="BAD",
            reason="Simulator disconnected unexpectedly",
        )
        client.will_set(route, compact(status), qos=1, retain=True)
    refused = threading.Event()

    def connected(client, userdata, flags, reason, properties):
        if reason.is_failure:
            refused.set()

    client.on_connect = connected
    with closing(Outbox(environment)) as spool, network(client):
        produced = 0
        if args.command != "flush":
            for batch in paced_batches(args):
                spool.add(batch)
                produced += len(batch)
                if refused.is_set():
                    raise RuntimeError(
                        f"Broker refused publisher login. {spool.count()} queued in {environment}."
                    )
                spool.send(client)
        deadline = time.monotonic() + args.timeout
        while spool.count() and not refused.is_set() and time.monotonic() < deadline:
            if not spool.send(client):
                time.sleep(0.03)
        if pending := spool.count():
            raise RuntimeError(
                f"{pending} pending {environment} messages. Check broker access and run flush."
            )
        print(f"{environment}: generated {produced} messages. Local outbox empty.")


def open_archive(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("""CREATE TABLE IF NOT EXISTS messages (
               message_id TEXT PRIMARY KEY, topic TEXT NOT NULL,
               received_utc TEXT NOT NULL, payload TEXT NOT NULL)""")
    return db


def archive_message(db, route, payload):
    with db:
        return (
            db.execute(
                "INSERT OR IGNORE INTO messages VALUES (?,?,?,?)",
                (payload["message_id"], route, stamp(), compact(payload)),
            ).rowcount
            == 1
        )


def subscribe(args):
    route = f"{PROJECT_TOPIC}/{args.environment}/+/+/+"
    client = mqtt_client(False, args.client_id)
    ready = threading.Event()
    incoming = queue.Queue(maxsize=4096)
    errors = queue.SimpleQueue()

    def connected(client, userdata, flags, reason, properties):
        if reason.is_failure:
            errors.put(f"Broker refused subscriber login: {reason}")
        elif client.subscribe(route, qos=1)[0] != mqtt.MQTT_ERR_SUCCESS:
            errors.put("Subscription request failed")

    def subscribed(client, userdata, mid, reasons, properties):
        if not reasons or any(r.is_failure for r in reasons):
            errors.put(f"Broker denied subscription to {route}")
        else:
            ready.set()

    def received(client, userdata, message):
        try:
            incoming.put_nowait(message)
        except queue.Full:
            errors.put(
                "Subscriber queue full. Use a persistent client ID for resumable QoS 1 logging."
            )

    client.on_connect, client.on_subscribe, client.on_message = (
        connected,
        subscribed,
        received,
    )
    db = open_archive(args.sqlite) if args.sqlite else None
    try:
        with network(client):
            deadline = time.monotonic() + args.timeout
            while not ready.wait(0.05):
                if not errors.empty():
                    raise RuntimeError(errors.get())
                if time.monotonic() >= deadline:
                    raise RuntimeError(f"Timed out subscribing to {route}")
            print(f"Subscribed to {route}", file=sys.stderr, flush=True)
            deadline = time.monotonic() + args.seconds if args.seconds else math.inf
            count = 0
            while time.monotonic() < deadline and (
                args.count is None or count < args.count
            ):
                if not errors.empty():
                    raise RuntimeError(errors.get())
                try:
                    message = incoming.get(timeout=0.1)
                except queue.Empty:
                    continue
                try:
                    p = json.loads(message.payload)
                    validate(message.topic, p)
                except (
                    ValueError,
                    KeyError,
                    TypeError,
                    RecursionError,
                    OverflowError,
                ) as exc:
                    print(
                        f"Rejected {message.topic}: {exc}", file=sys.stderr, flush=True
                    )
                else:
                    if (args.trial is None or args.trial == p["trial_id"]) and (
                        db is None or archive_message(db, message.topic, p)
                    ):
                        count += 1
                        if not args.quiet:
                            print(
                                compact({"topic": message.topic, "payload": p}),
                                flush=True,
                            )
                if message.qos:
                    client.ack(message.mid, message.qos)
            if args.count and count < args.count:
                raise RuntimeError(
                    f"Received {count} of {args.count} requested messages"
                )
            print(f"Accepted {count} messages", file=sys.stderr)
    finally:
        if db is not None:
            db.close()


def positive(text):
    number = float(text)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("must be finite and positive")
    return number


def positive_int(text):
    number = int(text)
    if number <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def build_cli():
    cli = argparse.ArgumentParser(description=__doc__)
    cmds = cli.add_subparsers(dest="command", required=True)
    broker = cmds.add_parser(
        "broker", help="start an authenticated, loopback-only test broker"
    )
    broker.add_argument(
        "--mosquitto", type=Path, help="path to the Mosquitto executable"
    )
    broker.add_argument(
        "--port", type=positive_int, help="defaults to P109_MQTT_PORT or 18884"
    )
    sim = cmds.add_parser("simulate", help="publish a synthetic coating trial")
    sim.add_argument(
        "--seconds", type=positive, default=10, help="simulated duration (default 10 s)"
    )
    sim.add_argument(
        "--speed", type=positive, default=1, help="wall-clock playback multiplier"
    )
    sim.add_argument(
        "--width", type=positive, default=300, help="scan width in mm, up to 300"
    )
    sim.add_argument("--seed", type=int, default=109)
    sim.add_argument("--scenario", choices=SCENARIOS, default="automatic")
    replay = cmds.add_parser(
        "replay", help="publish a local Micro-Epsilon CSV or CSV.GZ export"
    )
    replay.add_argument("--input", type=Path, required=True)
    replay.add_argument("--format", choices=("p086", "p089"), required=True)
    replay.add_argument(
        "--sha256", help="verify the exact input file bytes before publishing"
    )
    replay.add_argument(
        "--limit", type=positive_int, help="maximum number of source rows"
    )
    replay.add_argument(
        "--rate",
        type=positive,
        default=100,
        help="output rows per second (default 100)",
    )
    flush = cmds.add_parser("flush", help="deliver a pending publisher outbox")
    flush.add_argument("--environment", choices=("simulation", "replay"), required=True)
    sub = cmds.add_parser(
        "subscribe", help="validate and display or record measurements"
    )
    sub.add_argument("--environment", choices=tuple(ORIGINS), default="simulation")
    sub.add_argument(
        "--count", type=positive_int, help="stop after accepting this many messages"
    )
    sub.add_argument(
        "--seconds", type=positive, help="limit listening time after subscription"
    )
    sub.add_argument(
        "--sqlite",
        type=Path,
        help="write each unique message to a local SQLite database",
    )
    sub.add_argument(
        "--quiet", action="store_true", help="suppress per-message console output"
    )
    sub.add_argument(
        "--client-id", help="stable unique ID for a persistent MQTT session"
    )
    for parser in (sim, replay, sub):
        parser.add_argument("--trial", help="trial ID to publish or filter")
    for parser in (sim, replay, flush, sub):
        parser.add_argument(
            "--timeout",
            type=positive,
            default=15,
            help="connection or drain timeout (s)",
        )
    return cli


def main():
    cli = build_cli()
    args = cli.parse_args()
    trial = getattr(args, "trial", None)
    if trial is not None and not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", trial):
        cli.error("--trial accepts 1–100 letters, digits, dots, underscores or hyphens")
    try:
        if args.command == "broker":
            port = args.port or broker_address()[1]
            if port >= 65536:
                cli.error("port must be between 1 and 65535")
            with local_broker(state_dir(), port, args.mosquitto) as process:
                return process.wait()
        elif args.command == "subscribe":
            subscribe(args)
        else:
            publish(args)
    except KeyboardInterrupt:
        return 130
    except (
        OSError,
        ValueError,
        RuntimeError,
        sqlite3.Error,
        subprocess.SubprocessError,
    ) as exc:
        print(f"p109-mqtt: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
