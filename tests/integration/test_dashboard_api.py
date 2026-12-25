"""Integration tests for all 9 RDMS Dashboard API tabs, safety interlocks, and config generation."""
from __future__ import annotations

import hashlib
import os
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class TestDashboardAPIIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        try:
            from fastapi.testclient import TestClient  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("fastapi/httpx not installed in current host Python (runs on Ubuntu RDMS venv)")

        cls._tmp = tempfile.TemporaryDirectory()
        os.environ["RDMS_WORKSPACE_DIR"] = str(Path(cls._tmp.name) / "RDMS_Workspace")
        os.environ["RDMS_APP_ROOT"] = str(PROJECT_ROOT)
        cls._test_admin_pw = "unit-test-supervisor-pw"
        salt = b"\x01\x02\x03\x04\x05\x06\x07\x08"
        dk = hashlib.pbkdf2_hmac("sha256", cls._test_admin_pw.encode("utf-8"), salt, 10000)
        cls._prev_admin_hash = os.environ.get("RDMS_ADMIN_PASSWORD_HASH")
        os.environ["RDMS_ADMIN_PASSWORD_HASH"] = f"pbkdf2_sha256$10000${salt.hex()}${dk.hex()}"
        cls.admin_headers = {"X-RDMS-Admin-Password": cls._test_admin_pw}

        from fastapi.testclient import TestClient
        from dashboard.backend.app import app

        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        if getattr(cls, "_prev_admin_hash", None) is None:
            os.environ.pop("RDMS_ADMIN_PASSWORD_HASH", None)
        else:
            os.environ["RDMS_ADMIN_PASSWORD_HASH"] = cls._prev_admin_hash
        if hasattr(cls, "_tmp"):
            cls._tmp.cleanup()

    def test_root_serves_offline_html_with_all_nine_tabs(self) -> None:
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        for label in [
            "1. Setup",
            "2. Robot Status",
            "3. Motor &amp; Mechanical",
            "4. RC Controller",
            "5. GPIO &amp; Actuators",
            "6. Sensors &amp; Positioning",
            "7. SLAM &amp; Navigation",
            "8. VSLAM",
            "9. Diagnostics &amp; ROS 2",
        ]:
            self.assertIn(label, r.text)

    def test_health_and_estop_safety_interlock(self) -> None:
        h = self.client.get("/api/v1/health").json()
        self.assertTrue(h["ok"])
        self.assertIn("active_network_profile", h)

        # Engage software-interlocked E-Stop
        es = self.client.post("/api/v1/estop/engage").json()
        self.assertTrue(es["estop_engaged"])
        self.assertIn("signal-only", es["safety_notice"].lower())

        # Power reboot/shutdown MUST reject unconfirmed requests (never execute accidentally)
        p1 = self.client.post("/api/v1/robot/power", json={"action": "reboot", "confirm": False}).json()
        self.assertFalse(p1["ok"])
        p2 = self.client.post("/api/v1/robot/power", json={"action": "shutdown", "confirm": False}).json()
        self.assertFalse(p2["ok"])

        # Motor test MUST be blocked while E-Stop engaged (and also without wheels elevated)
        mt1 = self.client.post(
            "/api/v1/motors/test",
            json={"channel": 0, "speed": 0.2, "duration_sec": 0.5, "confirm_wheels_elevated": False},
        ).json()
        self.assertFalse(mt1["ok"])

        mt2 = self.client.post(
            "/api/v1/motors/test",
            json={"channel": 0, "speed": 0.2, "duration_sec": 0.5, "confirm_wheels_elevated": True},
        ).json()
        self.assertFalse(mt2["ok"])
        self.assertIn("e-stop", mt2["error"].lower())

        # Reset E-Stop latch
        rst = self.client.post("/api/v1/estop/reset").json()
        self.assertTrue(rst["ok"])
        self.assertFalse(rst["estop_engaged"])

    def test_mechanical_and_sensor_separation_and_ros_generation(self) -> None:
        mech = self.client.get("/api/v1/mechanical").json()
        self.assertEqual(mech["config_type"], "mechanical_geometry")
        self.assertEqual(mech["drive_type"], "2wd_diff")

        # Overwrite without supervisor password must be blocked (403)
        mech["chassis"]["length_m"] = 0.38
        self.assertEqual(self.client.put("/api/v1/mechanical", json=mech).status_code, 403)
        self.assertEqual(
            self.client.put("/api/v1/mechanical", json=mech, headers={"X-RDMS-Admin-Password": "wrong"}).status_code,
            403,
        )

        # Save valid update with supervisor password
        put_m = self.client.put("/api/v1/mechanical", json=mech, headers=self.admin_headers)
        self.assertEqual(put_m.status_code, 200)

        # Invalid drive_type rejected with 422
        bad = dict(mech, drive_type="hovercraft")
        self.assertEqual(self.client.put("/api/v1/mechanical", json=bad, headers=self.admin_headers).status_code, 422)

        sens = self.client.get("/api/v1/sensors").json()["config"]
        self.assertEqual(sens["config_type"], "sensor_extrinsics")
        self.assertEqual(self.client.put("/api/v1/sensors", json=sens).status_code, 403)
        self.assertEqual(self.client.put("/api/v1/sensors", json=sens, headers=self.admin_headers).status_code, 200)

        self.assertEqual(self.client.post("/api/v1/config/generate-ros").status_code, 403)
        gen = self.client.post("/api/v1/config/generate-ros", headers=self.admin_headers).json()
        self.assertTrue(gen["ok"])
        for key in ("studica_params", "ydlidar_params", "slam_toolbox", "nav2_params", "robot_urdf"):
            self.assertTrue(Path(gen["generated_files"][key]).is_file())

    def test_network_profile_requires_confirmation_before_apply(self) -> None:
        prev = self.client.post(
            "/api/v1/setup/network-profiles/preview",
            json={"profile_name": "competition", "confirm": False},
        ).json()
        self.assertTrue(prev["ok"])
        self.assertIn("wlp0s20f3", prev["proposed_laptop_cyclonedds_xml"])
        self.assertIn("wlan0", prev["proposed_robot_cyclonedds_xml"])

        self.assertEqual(
            self.client.post(
                "/api/v1/setup/network-profiles/apply",
                json={"profile_name": "competition", "confirm": False},
            ).status_code,
            403,
        )
        blocked = self.client.post(
            "/api/v1/setup/network-profiles/apply",
            json={"profile_name": "competition", "confirm": False},
            headers=self.admin_headers,
        ).json()
        self.assertFalse(blocked["applied"])

    def test_supervisor_password_protects_setup_and_all_config_overwrites(self) -> None:
        # Verification endpoint
        self.assertFalse(
            self.client.post("/api/v1/security/verify-admin", headers={"X-RDMS-Admin-Password": "bad"}).json()["valid"]
        )
        self.assertTrue(
            self.client.post("/api/v1/security/verify-admin", headers=self.admin_headers).json()["valid"]
        )
        # All robot setup & config overwrite endpoints reject unauthenticated calls with 403
        for method, path, payload in [
            ("POST", "/api/v1/setup/install", {"mode": "offline", "target": "robot", "workspace_action": "preserve"}),
            ("POST", "/api/v1/setup/sync-clock", {"confirm": True}),
            ("POST", "/api/v1/setup/git-sync/pull", {}),
            ("POST", "/api/v1/mechanical/apply", {}),
            ("PUT", "/api/v1/controller/profile", {}),
            ("PUT", "/api/v1/gpio/config", {}),
            ("POST", "/api/v1/gpio/apply", {}),
        ]:
            resp = self.client.request(method, path, json=payload)
            self.assertEqual(resp.status_code, 403, f"Expected 403 for {method} {path}")

    def test_remaining_tabs_endpoints_respond_cleanly(self) -> None:
        self.assertEqual(self.client.get("/api/v1/setup/laptop").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/status/live").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/controller/state").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/gpio/config").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/slam/overview").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/vslam/overview").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/diagnostics/ros2").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/diagnostics/export").status_code, 200)

        gpio_test = self.client.post("/api/v1/gpio/test-all")
        self.assertEqual(gpio_test.status_code, 200)
        body = gpio_test.json()
        self.assertIn("outputs", body)
        self.assertIn("inputs", body)
        self.assertIn("summary", body)

    def test_beginner_simple_mode_default_and_missions(self) -> None:
        h = self.client.get("/api/v1/health").json()
        self.assertEqual(h["ui_mode"], "simple")
        r_adv = self.client.post("/api/v1/preferences/ui-mode", json={"ui_mode": "advanced"})
        self.assertEqual(r_adv.status_code, 200)
        self.assertEqual(r_adv.json()["ui_mode"], "advanced")
        r_sim = self.client.post("/api/v1/preferences/ui-mode", json={"ui_mode": "simple"})
        self.assertEqual(r_sim.status_code, 200)
        self.assertEqual(r_sim.json()["ui_mode"], "simple")

        m = self.client.get("/api/v1/missions").json()
        self.assertTrue(m["ok"])
        self.assertGreaterEqual(len(m["missions"]), 5)
        self.assertTrue(all(x["exists"] for x in m["missions"]))

        html = self.client.get("/").text
        self.assertIn('id="simple-cockpit"', html)
        self.assertIn('id="btn-mode-simple"', html)
        self.assertIn('id="btn-mode-advanced"', html)


if __name__ == "__main__":
    unittest.main()
