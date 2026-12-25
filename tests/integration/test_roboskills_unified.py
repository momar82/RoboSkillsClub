"""Integration tests for RoboSkills Studio V0.2 unified endpoints, 9 Robots, Kit 70211 & Custom Config."""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_roboskills_health_and_build_catalog(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("ROBOSKILLS_WORKSPACE_DIR", str(tmp_path))
    monkeypatch.setenv("RDMS_WORKSPACE_DIR", str(tmp_path))

    import importlib
    import dashboard.backend.app as backend_app

    importlib.reload(backend_app)
    client = TestClient(backend_app.app)

    # 1. Health reports RoboSkills Studio v0.2.0 with active robot & build guides
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    health = res.json()
    assert health["ok"] is True
    assert health["platform"] == "RoboSkills Studio"
    assert health["version"] == "0.2.0"
    assert health["build_guides_available"] is True
    assert health["active_robot_id"] == "ws_base_robot_mecanum"

    # 2. Build catalog lists ALL 9 imported Studica robots
    cat_res = client.get("/api/v1/build/catalog")
    assert cat_res.status_code == 200
    cat = cat_res.json()
    assert cat["ok"] is True
    assert cat["default_robot_id"] == "ws_base_robot_mecanum"
    assert len(cat["robots"]) == 9
    robot_ids = {r["id"] for r in cat["robots"]}
    for expected in [
        "ws_base_robot_mecanum",
        "ws_base_robot_diff_all_terrain",
        "ws_base_robot_diff_reg_wheel",
        "ws_base_robot_xdrive",
        "bordeaux_training_robot",
        "building_a_basic_amr",
        "drive_train_frame_1",
        "drive_train_frame_2",
        "drive_train_frame_3",
    ]:
        assert expected in robot_ids

    # 3. Robot BOM & Kit 70211 catalog endpoints
    parts_res = client.get("/api/v1/build/parts/ws_base_robot_mecanum")
    assert parts_res.status_code == 200
    parts = parts_res.json()
    assert parts["ok"] is True
    assert parts["unique_part_types"] == 37

    kit_res = client.get("/api/v1/build/kit")
    assert kit_res.status_code == 200
    kit = kit_res.json()
    assert kit["ok"] is True
    assert kit["kit_part_number"] == "70211"
    assert len(kit["parts"]) == 141

    # 4. Robot Selector & Kit 70211 + Custom Part Configuration
    prof_res = client.get("/api/v1/robots/profiles")
    assert prof_res.status_code == 200
    prof_data = prof_res.json()
    assert prof_data["ok"] is True
    assert len(prof_data["profiles"]) == 10  # 9 imported robots + custom_robot
    assert len(prof_data["kit_70211_catalog"]["dc_motors"]) >= 6  # 5 Kit 70211 Maverick motors + custom

    # Select WS Base Robot X-Drive with custom DC motor & custom wheel override
    sel_res = client.post(
        "/api/v1/robots/select",
        json={
            "robot_id": "ws_base_robot_xdrive",
            "kit_selection": {"dc_motor": "custom", "wheel": "76272", "lidar": "70499_dual"},
            "custom_params": {
                "dc_motor": {"name": "Custom Brushless 30:1", "gear_ratio": 30.0, "ticks_per_motor_rev": 1000.0}
            },
            "save_configs": True,
        },
    )
    assert sel_res.status_code == 200
    sel_body = sel_res.json()
    assert sel_body["ok"] is True
    assert sel_body["active_robot"]["robot_id"] == "ws_base_robot_xdrive"
    assert sel_body["mechanical"]["drive_type"] == "4wd_xdrive"
    assert sel_body["mechanical"]["drivetrain"]["internal_gearbox_ratio"] == 30.0
    assert sel_body["sensors"]["sensors"]["lidar_rear"]["installed"] is True

    # 5. Build progress persistence
    save_res = client.post(
        "/api/v1/build/progress",
        json={"robot_id": "ws_base_robot_xdrive", "completed_steps": [1, 2, 3, 2]},
    )
    assert save_res.status_code == 200
    assert save_res.json()["completed_steps"] == [1, 2, 3]

    # 6. Static 3D Building Instructions HTML is served for newly imported robots
    html_res = client.get("/build-guide/WS_Base_Robot_X_Drive/BUILDING_INSTRUCTIONS.html")
    assert html_res.status_code == 200
    assert "WS Base Robot X-Drive" in html_res.text

    # 7. Unified frontend HTML contains RoboSkills Studio V0.2 and Robot Selector
    idx_res = client.get("/")
    assert idx_res.status_code == 200
    assert "RoboSkills Studio" in idx_res.text
    assert 'data-tab="robots"' in idx_res.text
    assert 'data-tab="build"' in idx_res.text


def test_roboskills_api_namespace() -> None:
    import roboskills_api
    import rdms_api

    assert roboskills_api.__version__ == "0.2.0"
    assert roboskills_api.StudicaRobot is rdms_api.StudicaRobot
