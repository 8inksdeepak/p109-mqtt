"""Read-only, local P109 operator dashboard. No machine-control endpoints."""
from __future__ import annotations

import argparse
import json
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from p109_mqtt import ORIGINS, PROJECT_TOPIC, mqtt_client, network, validate

ROOT = Path(__file__).resolve().parent
PUMPS = ("pump/01", "pump/02", "pump/03")
VISIBLE = {
    "coating/cart01": {"total_flow", "head_state"},
    "printum/cc300": {"web_speed", "dryer_temperature", "web_tension", "web_length"},
    "thickness/me01": {"thickness_total", "profile"},
    "axis/01": {"position", "scan_progress"},
    "alarms/engine01": {"measurement_alarm"},
    **{p: {"flow_actual", "flow_setpoint", "pressure_upstream",
           "pressure_downstream", "filter_dp", "running", "fault"} for p in PUMPS},
    **{f"temperature/{name}": {"temperature"}
       for name in ("ir01", "ir02", "ir03", "pt10001", "pt10002")},
}


class DashboardState:
    """Bounded, thread-safe presentation data, scoped to one environment/trial."""

    def __init__(self, environment, trial=None, clock=time.monotonic):
        self.environment = environment
        self.requested_trial = trial
        self.trial = trial
        self.clock = clock
        self.connected = False
        self.values = {}
        self.history = deque(maxlen=121)
        self.lock = threading.Lock()
        self.last_sample = float("-inf")

    def connection(self, online):
        with self.lock:
            if self.connected != online:
                self.values.clear()
                self.history.clear()
                self.last_sample = float("-inf")
                self.trial = self.requested_trial
            self.connected = online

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
        if signal not in VISIBLE.get(device, ()):
            return False
        with self.lock:
            if not self.connected:
                return False
            if self.trial is None:
                if signal == "measurement_alarm":
                    # An event alone must not select a trial.
                    return False
                self.trial = payload["trial_id"]
            if self.trial != payload["trial_id"]:
                return False
            now = self.clock()
            value, quality = payload["value"], payload["quality"]
            key = device + "/" + signal
            self.values[key] = (now, value, quality)
            if signal == "thickness_total" and now - self.last_sample >= 0.5:
                self.history.append(
                    (now, value if quality in ("GOOD", "UNCERTAIN") else None, quality)
                )
                self.last_sample = now
            return True

    def snapshot(self):
        with self.lock:
            now = self.clock()
            return {
                "connected": self.connected,
                "environment": self.environment,
                "trial": self.trial,
                "values": {
                    key: {"value": value, "quality": quality,
                          "age": round(max(0, now - received), 1)}
                    for key, (received, value, quality) in self.values.items()
                },
                "trend": [
                    {"seconds": round(received - now, 2), "value": value, "quality": quality}
                    for received, value, quality in self.history
                    if now - received <= 60
                ],
            }


def handler(state, page, port):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get("Host", "").lower() not in {
                f"127.0.0.1:{port}", f"localhost:{port}"
            }:
                self.send_error(403)
                return
            if self.path == "/":
                body, content_type = page, "text/html; charset=utf-8"
            elif self.path == "/api/snapshot":
                body = json.dumps(state.snapshot(), allow_nan=False).encode("utf-8")
                content_type = "application/json; charset=utf-8"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; script-src 'unsafe-inline'; "
                             "style-src 'unsafe-inline'; connect-src 'self'; "
                             "base-uri 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt, *args):
            # Polling the snapshot twice per second should not flood the terminal.
            pass

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--environment", choices=tuple(ORIGINS), default="simulation")
    parser.add_argument("--trial", help="Only show this trial; otherwise use first observed trial.")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("--port must be between 1024 and 65535")

    state = DashboardState(args.environment, args.trial)
    client = mqtt_client(False)
    route = f"{PROJECT_TOPIC}/{args.environment}/+/+/+"

    def connected(client, userdata, flags, reason, properties):
        state.connection(False)
        if not reason.is_failure:
            client.subscribe(route, qos=1)

    def subscribed(client, userdata, mid, reasons, properties):
        state.connection(bool(reasons) and not any(r.is_failure for r in reasons))

    def disconnected(client, userdata, flags, reason, properties):
        state.connection(False)

    def received(client, userdata, message):
        try:
            try:
                payload = json.loads(message.payload)
            except (ValueError, UnicodeError, RecursionError):
                return
            state.ingest(message.topic, payload, message.retain)
        finally:
            # This dashboard is not an archive; acknowledge even ignored messages.
            if message.qos:
                client.ack(message.mid, message.qos)

    client.on_connect = connected
    client.on_subscribe = subscribed
    client.on_disconnect = disconnected
    client.on_message = received
    page = (ROOT / "dashboard.html").read_bytes()
    with ThreadingHTTPServer(("127.0.0.1", args.port),
                             handler(state, page, args.port)) as server:
        print(f"Dashboard: http://127.0.0.1:{args.port}/ ({args.environment})", flush=True)
        try:
            with network(client):
                server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
