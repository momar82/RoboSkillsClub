"""Comprehensive unit tests for RDMS v1.6 Python API (rdms_api) & safety interlocks."""
from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Any

import pytest

from rdms_api import (
    ConfigValidationError,
    EStopEngagedError,
    HardwareUnavailableError,
    MutualExclusionError,
    SafetyConfirmationError,
    StudicaRobot,
)


def _make_offline_robot(tmp_path: Path) -> StudicaRobot:
    return StudicaRobot(
        host="172.22.11.2",
        workspace_dir=tmp_path / "RDMS_Workspace",
        mode="http",
        dashboard_url="http://127.0.0.1:59999",  # intentionally unreachable for pure offline unit tests
    )


def test_config_mechanical_and_sensors_separation_and_generation(tmp_path: Path) -> None:
    with _make_offline_robot(tmp_path) as robot:
        assert robot.transport_mode == "offline"

        # Configure mechanical geometry (4WD Mecanum) and sensor extrinsics separately
        robot.config.set_drive_type(
            "4wd_mecanum",
            wheel_diameter_mm=100.0,
            track_width_mm=260.0,
            wheelbase_mm=280.0,
            gear_ratio=60.0,
            max_linear_speed_mps=0.50,
            max_angular_speed_radps=1.8,
        ).set_chassis(length_mm=360.0, width_mm=300.0, height_mm=240.0)

        robot.config.set_sensor_mount("lidar_main", x_m=0.10, y_m=0.0, z_m=0.20, yaw_deg=0.0)
        robot.config.set_sensor_mount("depth_camera_front", x_m=0.16, y_m=0.0, z_m=0.15, pitch_deg=5.0)
        robot.config.set_network_profile("competition")

        errs = robot.config.validate()
        assert errs["mechanical_errors"] == []
        assert errs["sensor_errors"] == []

        gen = robot.config.save_and_generate()
        assert gen["ok"] is True
        expected = {
            "studica_params",
            "ydlidar_params",
            "slam_toolbox",
            "nav2_params",
            "robot_urdf",
            "cyclonedds_laptop",
            "cyclonedds_robot",
        }
        assert expected.issubset(set(gen["generated_files"].keys()))
        for path_str in gen["generated_files"].values():
            assert Path(path_str).is_file()

        # Verify competition profile selected wlan0/wlp0s20f3 in CycloneDDS XML
        robot_xml = Path(gen["generated_files"]["cyclonedds_robot"]).read_text(encoding="utf-8")
        assert "wlan0" in robot_xml
        # Verify URDF contains both mounted sensors
        urdf = Path(gen["generated_files"]["robot_urdf"]).read_text(encoding="utf-8")
        assert "laser_frame" in urdf and "camera_link" in urdf


def test_config_rejects_invalid_drive_and_dimensions(tmp_path: Path) -> None:
    with _make_offline_robot(tmp_path) as robot:
        with pytest.raises(ConfigValidationError):
            robot.config.set_drive_type("hovercraft")  # type: ignore[arg-type]
        with pytest.raises(ConfigValidationError):
            robot.config.set_drive_type("2wd_diff", wheel_diameter_mm=-10.0)
        with pytest.raises(ConfigValidationError):
            robot.config.set_chassis(length_mm=0.0, width_mm=200.0, height_mm=100.0)


def test_context_manager_guarantees_stop_on_exception(tmp_path: Path) -> None:
    stopped = {"called": False}
    robot = _make_offline_robot(tmp_path)
    orig_stop = robot.drive.stop

    def _spy_stop() -> dict[str, Any]:
        stopped["called"] = True
        return orig_stop()

    robot.drive.stop = _spy_stop  # type: ignore[method-assign]
    with pytest.raises(RuntimeError, match="boom"):
        with robot:
            raise RuntimeError("boom")
    assert stopped["called"] is True


def test_safety_confirmations_and_estop_interlock(tmp_path: Path) -> None:
    with _make_offline_robot(tmp_path) as robot:
        # Must reject unconfirmed motion/motor/nav calls
        with pytest.raises(SafetyConfirmationError):
            robot.drive.move_distance(0.5, confirmed=False)
        with pytest.raises(SafetyConfirmationError):
            robot.drive.turn_angle(90.0, confirmed=False)
        with pytest.raises(SafetyConfirmationError):
            robot.motors.test_channel(0, 0.2, confirm_wheels_elevated=False)
        with pytest.raises(SafetyConfirmationError):
            robot.nav.go_to(1.0, 0.0, confirmed=False)
        with pytest.raises(SafetyConfirmationError):
            robot.nav.follow_waypoints([(1.0, 0.0, 0.0)], confirmed=False)

        # Engage E-Stop and confirm all motion paths raise EStopEngagedError
        res = robot.estop("Unit test E-Stop")
        assert res["estop_engaged"] is True
        assert robot.health().estop_engaged is True

        with pytest.raises(EStopEngagedError):
            robot.drive.set_velocity(vx=0.2)
        with pytest.raises(EStopEngagedError):
            robot.motors.test_channel(0, 0.2, confirm_wheels_elevated=True)
        with pytest.raises(EStopEngagedError):
            robot.nav.go_to(1.0, 0.0, confirmed=True)

        # Reset E-Stop cleanly
        rst = robot.reset_estop()
        assert rst["ok"] is True
        assert robot.health().estop_engaged is False


def test_velocity_clamping_and_holonomic_vs_differential(tmp_path: Path) -> None:
    captured: list[tuple[float, float, float]] = []
    with _make_offline_robot(tmp_path) as robot:
        robot._transport.publish_cmd_vel = lambda vx, vy, wz: (  # type: ignore[method-assign]
            captured.append((vx, vy, wz)) or {"ok": True, "vx": vx, "vy": vy, "wz": wz}
        )

        # 2WD differential drive MUST zero lateral vy and clamp vx/wz
        robot.config.set_drive_type("2wd_diff", max_linear_speed_mps=0.40, max_angular_speed_radps=1.5)
        robot.drive.set_velocity(vx=2.0, vy=0.5, wz=-5.0)
        assert captured[-1] == (0.40, 0.0, -1.5)

        # 4WD Mecanum drive preserves clamped lateral vy
        robot.config.set_drive_type("4wd_mecanum", max_linear_speed_mps=0.40, max_angular_speed_radps=1.5)
        robot.drive.set_velocity(vx=0.25, vy=0.90, wz=0.5)
        assert captured[-1] == (0.25, 0.40, 0.5)


def test_lidar_sector_clearance_and_unwired_dio_guard(tmp_path: Path) -> None:
    with _make_offline_robot(tmp_path) as robot:
        robot._transport.get_telemetry = lambda: {  # type: ignore[method-assign]
            "lidar": {
                "available": True,
                "points_count": 3,
                "min_range": 0.35,
                "scan_points": [
                    [0.80, 0.0],    # 0 deg (front): 0.80 m
                    [0.0, 0.35],    # +90 deg (left): 0.35 m
                    [-1.20, 0.0],   # 180 deg (rear): 1.20 m
                ],
                "updated_at": "2026-12-15T00:00:00Z",
            },
            "dio": {"estop_latched": False},
        }
        assert robot.lidar.min_distance(-30, 30) == pytest.approx(0.80, abs=1e-3)
        assert robot.lidar.is_path_clear(min_clearance_m=0.50, half_angle_deg=30.0) is True
        assert robot.lidar.is_path_clear(min_clearance_m=0.90, half_angle_deg=30.0) is False

        with pytest.raises(HardwareUnavailableError):
            robot.io.set_output("buzzer_unwired", True)


def test_slam_and_vslam_mutual_exclusion(tmp_path: Path) -> None:
    with _make_offline_robot(tmp_path) as robot:
        # Running RTAB-Map locally on 3.7 GiB Pi 4 must be blocked
        with pytest.raises(MutualExclusionError):
            robot.vslam.start(offload_on_laptop=False)

        # Starting 2D SLAM while laptop VSLAM is active must be blocked
        robot._transport.get_telemetry = lambda: {"vslam_laptop_running": True}  # type: ignore[method-assign]
        with pytest.raises(MutualExclusionError):
            robot.slam.start_mapping()


def test_vsix_package_integrity_if_built() -> None:
    project_root = Path(__file__).resolve().parents[2]
    version = (project_root / "VERSION").read_text(encoding="utf-8").strip()
    candidates = [
        project_root / f"release/roboskills-studio-{version}.vsix",
        project_root / "vscode-extension" / f"roboskills-studio-{version}.vsix",
    ]
    vsix = next((p for p in candidates if p.is_file()), None)
    if vsix is None:
        pytest.skip("VSIX not built in this test directory")
    with zipfile.ZipFile(vsix, "r") as zf:
        names = set(zf.namelist())
        assert "extension/package.json" in names
        assert "extension/out/extension.js" in names
        assert "extension/out/studioPanel.js" in names
        assert "extension/out/buildGuidePanel.js" in names
        assert "extension/out/treeProviders.js" in names
        assert "extension/out/backendClient.js" in names
        assert "extension/snippets/roboskills_python.json" in names


def test_lidar_obstacle_avoidance_decision_logic_and_rviz_preset() -> None:
    import importlib.util
    import yaml

    project_root = Path(__file__).resolve().parents[2]
    mod_path = project_root / "rdms_api/examples/06_lidar_obstacle_avoidance.py"
    spec = importlib.util.spec_from_file_location("example_avoid", mod_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    # Clear path ahead -> cruise forward
    vx, wz, state = mod.compute_avoidance_command(1.20, 0.80, 0.90)
    assert vx > 0 and wz == 0.0 and state == "CRUISE_FORWARD"

    # Obstacle ahead, more room on left -> turn left (+wz)
    vx, wz, state = mod.compute_avoidance_command(0.40, 1.50, 0.45)
    assert vx == 0.0 and wz > 0 and "LEFT" in state

    # Obstacle ahead, more room on right -> turn right (-wz)
    vx, wz, state = mod.compute_avoidance_command(0.40, 0.35, 1.80)
    assert vx == 0.0 and wz < 0 and "RIGHT" in state

    # Boxed in on all sides -> full stop
    vx, wz, state = mod.compute_avoidance_command(0.20, 0.20, 0.20)
    assert vx == 0.0 and wz == 0.0 and state == "BOXED_IN_STOP"

    # Verify RViz2 all-sensors preset is valid YAML and includes every confirmed sensor display
    rviz_path = project_root / "robot/configuration/rdms_all_sensors.rviz"
    rviz_cfg = yaml.safe_load(rviz_path.read_text(encoding="utf-8"))
    displays = rviz_cfg["Visualization Manager"]["Displays"]
    topics = {
        (d.get("Topic") or {}).get("Value")
        for d in displays
        if isinstance(d.get("Topic"), dict)
    }
    assert "/scan" in topics
    assert "/odom" in topics
    assert "/map" in topics
    assert "/plan" in topics
    assert "/camera/color/image_raw" in topics
    assert "/camera/depth/image_raw" in topics
    assert "/camera/depth/points" in topics
