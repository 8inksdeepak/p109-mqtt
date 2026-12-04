"""Contract checks and local Mosquitto integration tests using synthetic gauge inputs."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import queue
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from collections import defaultdict
from contextlib import ExitStack, closing
from pathlib import Path
from unittest.mock import patch

import p109_mqtt as app

ROOT = Path(app.__file__).resolve().parent
MOSQUITTO = os.environ.get("MOSQUITTO") or shutil.which("mosquitto")
P086 = """Zeitstempel [ms];01DIST1 [mm];02DIST1 [mm];Thick [mm]
0;1,001;1,002;-0,0125
10;1,003;1,004;invalid
"""
P089 = """# sensorTOOL
# SensorTypeName:thicknessSENSOR
# Separator:Comma, DecimalComma:Comma
2000-01-01, 00:00:00, 946684800000, 1,111, 2,222, 0,018
"""


def gauge_sample(sequence=1):
    return app.envelope(
        "simulation",
        "thickness/me01",
        "thickness_total",
        23.5,
        sequence,
        "demo",
        "test-epoch",
        app.stamp(0),
    )


class Contract(unittest.TestCase):
    def test_schema_matches_all_catalog_channels(self):
        schema = json.loads((ROOT / "schema.json").read_text(encoding="utf-8"))
        branches = {
            (p["device_id"]["const"], p["signal_id"]["const"]): p
            for branch in schema["oneOf"]
            for p in (branch["properties"],)
        }
        self.assertEqual(len(branches), 112)
        self.assertEqual(len(app.CATALOG), len(branches))
        for (device, signal), channel in app.CATALOG.items():
            shape = branches[app.device_id(device), signal]
            self.assertEqual(shape["unit"]["const"], channel.unit)
            self.assertIn(app.value_type(device, signal), shape["value"]["type"])

    def test_topic_and_payload_validation(self):
        topic, payload = gauge_sample()
        self.assertEqual(app.validate(topic, payload), "simulation")
        self.assertEqual(gauge_sample()[1]["message_id"], payload["message_id"])
        self.assertNotEqual(gauge_sample(2)[1]["message_id"], payload["message_id"])
        for update in (
            {"origin": "REAL"},
            {"device_id": "axis_01"},
            {"unit": "mm"},
            {"source_timestamp": "2026-01-01T10:30:00"},
            {"value": True},
            {"value": None},
            {"value": float("nan")},
            {"sequence": 0},
            {"quality": "MISSING"},
        ):
            with self.subTest(update=update), self.assertRaises(ValueError):
                app.validate(topic, {**payload, **update})
        for bad in (topic.replace("/simulation/", "/live/"), topic + "/extra"):
            with self.assertRaises(ValueError):
                app.validate(bad, payload)

    def test_whole_simulated_scan(self):
        model = app.Process(seed=109, scenario="static_scan")
        seq = defaultdict(int)
        profiles = []
        for _ in range(600):
            for topic, payload in app.generate(model, "epoch", "test", seq, 0):
                self.assertEqual(app.validate(topic, payload), "simulation")
                if payload["signal_id"] == "profile":
                    profiles.append(payload)
        self.assertEqual(len(profiles), 1)
        points = profiles[0]["value"]
        self.assertEqual((points[0]["x_mm"], points[-1]["x_mm"]), (0, 300))
        self.assertTrue(all(p["web_m"] == 0 for p in points))

    def test_replay_signed_and_invalid_measurements(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fixture.csv"
            path.write_text(P086, encoding="utf-8")
            checksum = hashlib.sha256(path.read_bytes()).hexdigest()
            with self.assertRaises(ValueError):
                list(app.replay_records(path, "p086", "trial", "epoch", "0" * 64))
            entries = list(app.replay_records(path, "p086", "trial", "epoch", checksum))
        self.assertEqual([app.validate(t, p) for t, p in entries], ["replay", "replay"])
        one, two = (p for _, p in entries)
        self.assertEqual(
            (one["value"], one["quality"], one["raw_value"]),
            (-12.5, "UNCERTAIN", "-0,0125"),
        )
        self.assertEqual((two["value"], two["quality"]), (None, "BAD"))
        self.assertEqual(one["raw_head_mm"], ["1,001", "1,002"])
        self.assertIsNone(one["source_timestamp"])
        self.assertIsNone(one["x_mm"])
        self.assertEqual(two["source_sha256"], checksum)

    def test_gzip_and_epoch_timestamp(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fixture.csv.gz"
            path.write_bytes(gzip.compress(P089.encode()))
            [(t, p)] = list(app.replay_records(path, "p089", "trial", "epoch"))
            self.assertEqual(
                p["source_sha256"], hashlib.sha256(path.read_bytes()).hexdigest()
            )
        self.assertEqual(app.validate(t, p), "replay")
        self.assertEqual(
            (p["value"], p["source_timestamp"]), (18, "2000-01-01T00:00:00.000000Z")
        )

    def test_archive_ignores_duplicate_message_ids(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            closing(app.open_archive(Path(folder) / "capture.db")) as db,
        ):
            topic, payload = gauge_sample()
            self.assertTrue(app.archive_message(db, topic, payload))
            self.assertFalse(app.archive_message(db, topic, payload))
            self.assertEqual(
                db.execute("select count(*) from messages").fetchone()[0], 1
            )

    def test_node_red_example_subscribes_to_the_gauge(self):
        nodes = json.loads(
            (ROOT / "examples/node-red-mqtt-in.json").read_text(encoding="utf-8")
        )
        gauge = next(n for n in nodes if n["type"] == "mqtt in")
        viewer = next(n for n in nodes if n["type"] == "debug")
        self.assertEqual(gauge["topic"], gauge_sample()[0])
        self.assertEqual(gauge["datatype"], "json")
        self.assertEqual(gauge["wires"], [[viewer["id"]]])
        self.assertNotIn("mqtt out", [n["type"] for n in nodes])


def free_port():
    with socket.socket() as test_socket:
        test_socket.bind(("127.0.0.1", 0))
        return test_socket.getsockname()[1]


def cli(*args):
    return [sys.executable, "-B", str(ROOT / "p109_mqtt.py"), *map(str, args)]


def wait_for_line(pipe, timeout=10):
    result = queue.Queue()
    thread = threading.Thread(target=lambda: result.put(pipe.readline()), daemon=True)
    thread.start()
    return result.get(timeout=timeout).strip()


@unittest.skipUnless(
    MOSQUITTO, "Set MOSQUITTO or place it on PATH to run broker integration"
)
class LocalBroker(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.state = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.port = free_port()
        # Isolate tests from shell credentials, TLS settings and site endpoints.
        env = {k: v for k, v in os.environ.items() if not k.startswith("P109_MQTT_")}
        env.update(
            P109_MQTT_STATE=str(self.state),
            P109_MQTT_HOST="127.0.0.1",
            P109_MQTT_PORT=str(self.port),
            PYTHONDONTWRITEBYTECODE="1",
        )
        self.stack.enter_context(patch.dict(os.environ, env, clear=True))

    def start_broker(self):
        process = self.stack.enter_context(
            app.local_broker(self.state, self.port, MOSQUITTO)
        )
        until = time.monotonic() + 10
        while time.monotonic() < until:
            if process.poll() is not None:
                self.fail(f"Mosquitto exited with {process.returncode}")
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=0.25):
                    return
            except OSError:
                time.sleep(0.05)
        self.fail("Broker did not open its test port")

    def capture(self, environment, trial, count):
        db = self.state / "capture.sqlite3"
        process = subprocess.Popen(
            cli(
                "subscribe",
                "--quiet",
                "--environment",
                environment,
                "--trial",
                trial,
                "--count",
                count,
                "--seconds",
                12,
                "--sqlite",
                db,
            ),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.addCleanup(process.stderr.close)
        self.addCleanup(
            lambda: (process.kill(), process.wait()) if process.poll() is None else None
        )
        self.assertIn("Subscribed to", wait_for_line(process.stderr))
        return process, db

    def read_capture(self, process, path):
        self.assertEqual(process.wait(15), 0, process.stderr.read())
        with closing(sqlite3.connect(path)) as db:
            return [
                (t, json.loads(body))
                for t, body in db.execute(
                    "SELECT topic,payload FROM messages ORDER BY rowid"
                )
            ]

    def test_simulation_through_broker_and_sqlite(self):
        self.start_broker()
        model = app.Process()
        expected = sum(len(model.step()) for _ in range(10))
        reader, path = self.capture("simulation", "run-1", expected)
        subprocess.run(
            cli("simulate", "--seconds", ".10", "--trial", "run-1"),
            check=True,
            timeout=15,
        )
        records = self.read_capture(reader, path)
        self.assertEqual(len(records), expected)
        self.assertTrue(all(app.validate(t, p) == "simulation" for t, p in records))
        self.assertEqual(
            sum(p["signal_id"] == "thickness_total" for _, p in records), 10
        )

    def test_offline_outbox_flushes_same_ids(self):
        result = subprocess.run(
            cli(
                "simulate", "--seconds", ".01", "--trial", "outage", "--timeout", ".20"
            ),
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("pending simulation messages", result.stderr)
        spool = next(self.state.glob("outbox-*.sqlite3"))
        with closing(sqlite3.connect(spool)) as db:
            queued = {
                json.loads(row[0])["message_id"]
                for row in db.execute("SELECT body FROM pending")
            }
        self.assertGreater(len(queued), 100)
        self.start_broker()
        reader, path = self.capture("simulation", "outage", len(queued))
        subprocess.run(
            cli("flush", "--environment", "simulation"), check=True, timeout=15
        )
        records = self.read_capture(reader, path)
        self.assertEqual(queued, {p["message_id"] for _, p in records})
        with closing(sqlite3.connect(spool)) as db:
            self.assertEqual(
                db.execute("SELECT count(*) FROM pending").fetchone()[0], 0
            )

    def test_broker_applies_reader_and_publisher_roles(self):
        self.start_broker()
        reader, writer = app.mqtt_client(False), app.mqtt_client(True)
        listening, online, delivered = (threading.Event() for _ in range(3))
        observed = []
        routes = [("8inks/p109/simulation/+/+/+", 1), ("8inks/p109/replay/+/+/+", 1)]
        reader.on_connect = lambda client, *args: client.subscribe(routes)
        reader.on_subscribe = lambda *args: listening.set()
        writer.on_connect = lambda *args: online.set()

        def receive(client, userdata, message):
            observed.append(message.payload)
            client.ack(message.mid, message.qos)
            if message.payload == b"allowed":
                delivered.set()

        reader.on_message = receive
        route, _ = gauge_sample()
        with app.network(reader), app.network(writer):
            self.assertTrue(listening.wait(5) and online.wait(5))
            reader.publish(route, b"reader-write", qos=1).wait_for_publish(3)
            writer.publish(
                "8inks/p109/replay/axis/01/telemetry", b"unmapped", qos=1
            ).wait_for_publish(3)
            writer.publish(route, b"allowed", qos=1).wait_for_publish(3)
            self.assertTrue(delivered.wait(5))
        self.assertEqual(observed, [b"allowed"])

    def test_replay_through_broker(self):
        self.start_broker()
        path = self.state / "input.csv"
        path.write_text(P086, encoding="utf-8")
        reader, captured = self.capture("replay", "gauge-test", 2)
        subprocess.run(
            cli("replay", "--format", "p086", "--input", path, "--trial", "gauge-test"),
            check=True,
            timeout=15,
        )
        records = self.read_capture(reader, captured)
        self.assertTrue(all(app.validate(t, p) == "replay" for t, p in records))
        self.assertEqual([p["value"] for _, p in records], [-12.5, None])


if __name__ == "__main__":
    unittest.main()
