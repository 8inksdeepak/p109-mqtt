import unittest

from dashboard import DashboardState
from p109_mqtt import envelope, stamp


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.state = DashboardState("simulation", "demo", lambda: self.now)
        self.state.connection(True)

    def packet(self, device="pump/01", signal="flow_actual", value=42,
               trial="demo", env="simulation", **extra):
        return envelope(env, device, signal, value, 1, trial, "test-epoch", stamp(), **extra)

    def test_only_selected_fields_and_trial(self):
        self.assertTrue(self.state.ingest(*self.packet()))
        self.assertFalse(self.state.ingest(*self.packet(trial="other")))
        self.assertFalse(self.state.ingest(*self.packet(signal="pump_rpm")))
        self.assertFalse(self.state.ingest(*self.packet(env="live")))
        self.assertFalse(self.state.ingest(*self.packet(), retained=True))
        snapshot = self.state.snapshot()
        self.assertEqual(list(snapshot["values"]), ["pump/01/flow_actual"])
        self.assertEqual(snapshot["values"]["pump/01/flow_actual"]["value"], 42)
        self.assertNotIn("message_id", str(snapshot))

    def test_age_and_disconnect(self):
        self.state.ingest(*self.packet())
        self.now += 5
        self.assertEqual(self.state.snapshot()["values"]["pump/01/flow_actual"]["age"], 5)
        self.state.connection(False)
        self.assertFalse(self.state.snapshot()["connected"])
        self.assertEqual(self.state.snapshot()["values"], {})
        self.assertFalse(self.state.ingest(*self.packet()))

    def test_downsample_and_window(self):
        def thickness(v):
            return self.packet("thickness/me01", "thickness_total", v)
        self.state.ingest(*thickness(71))
        self.now += 0.1
        self.state.ingest(*thickness(72))
        self.now += 0.5
        self.state.ingest(*thickness(73))
        self.assertEqual([x["value"] for x in self.state.snapshot()["trend"]], [71, 73])
        self.assertEqual(self.state.snapshot()["values"]["thickness/me01/thickness_total"]["value"], 73)
        self.now += 61
        self.assertEqual(self.state.snapshot()["trend"], [])

    def test_missing_and_invalid(self):
        self.assertTrue(self.state.ingest(*self.packet(value=None)))
        self.assertEqual(self.state.snapshot()["values"]["pump/01/flow_actual"]["quality"], "MISSING")
        route, p = self.packet()
        del p["message_id"]
        self.assertFalse(self.state.ingest(route, p))

    def test_auto_trial_does_not_mix(self):
        state = DashboardState("simulation", clock=lambda: self.now)
        state.connection(True)
        self.assertTrue(state.ingest(*self.packet(trial="first")))
        self.assertFalse(state.ingest(*self.packet(trial="second")))
        self.assertEqual(state.snapshot()["trial"], "first")


if __name__ == "__main__":
    unittest.main()
