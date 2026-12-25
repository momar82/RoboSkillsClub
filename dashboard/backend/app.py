"""RoboSkills Studio V0.2 FastAPI Backend — Unified Robotics Studio, 3D Build Guide, WebSocket Telemetry & Control API."""
from __future__ import annotations

import asyncio
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from fastapi import Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from application.core.config_generator import generate_all_ros_configs
from application.core.kit_70211_catalog import (
    KIT_70211_CATALOG,
    ROBOT_PROFILES,
    ROBOT_PROFILES_BY_ID,
    build_configs_from_profile,
)
from application.core.config_loader import (
    PROJECT_ROOT,
    get_project_version,
    load_yaml,
    save_yaml,
    validate_mechanical_config,
    validate_sensor_config,
)
from application.core.gamepad_manager import GamepadManager
from application.core.installer_runner import InstallerRunner
from application.core.ros2_bridge import ROS2Bridge
from application.logging.logger import TargetLogger
from application.networking.network_manager import (
    apply_network_profile,
    get_laptop_system_info,
    ping_host,
    preview_network_profile,
    sync_robot_clock,
)
from application.security.admin_guard import (
    ADMIN_PASSWORD_HEADER,
    require_admin_password,
    verify_admin_password,
)
from application.security.credentials import CredentialManager
from deployment.discovery.robot_discovery import discover_robots
from deployment.rollback.workspace_guard import inspect_workspace, read_install_manifest
from deployment.ssh.ssh_client import RobotSSHClient
from deployment.transfer.git_sync import get_sync_status, safe_sync_pull

def _default_workspace_dir() -> Path:
    env_dir = os.environ.get("ROBOSKILLS_WORKSPACE_DIR") or os.environ.get("RDMS_WORKSPACE_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    sf_ws = Path("~/RoboSkills_Workspace").expanduser()
    rdms_ws = Path("~/RDMS_Workspace").expanduser()
    if sf_ws.exists() or not rdms_ws.exists():
        return sf_ws.resolve()
    return rdms_ws.resolve()


WORKSPACE_DIR = _default_workspace_dir()
APP_ROOT = Path(os.environ.get("ROBOSKILLS_APP_ROOT") or os.environ.get("RDMS_APP_ROOT") or str(PROJECT_ROOT)).resolve()
FRONTEND_DIR = APP_ROOT / "dashboard/frontend"
BUILD_GUIDES_DIR = APP_ROOT / "building_instructions"


def _resolve_user_config(filename: str, fallback_rel: str) -> Path:
    user_path = WORKSPACE_DIR / "config/user" / filename
    if user_path.is_file():
        return user_path
    return APP_ROOT / fallback_rel


# --- Pydantic Request Schemas ---
class RobotConnectionReq(BaseModel):
    host: str = "172.22.11.2"
    username: str = "vmx"
    port: int = 22
    password: Optional[str] = None
    save_in_keyring: bool = False


class DiscoverReq(BaseModel):
    scan_subnet: bool = False
    verify_identity: bool = True
    custom_subnet: Optional[str] = None


class NetworkProfileReq(BaseModel):
    profile_name: str
    confirm: bool = False


class InstallReq(BaseModel):
    mode: str = Field(..., pattern="^(online|offline)$")
    target: str = Field(..., pattern="^(laptop|robot|both)$")
    workspace_action: str = Field(..., pattern="^(preserve|clean|cancel)$")
    confirm_clean: bool = False
    skip_apt: bool = True


class MotorTestReq(BaseModel):
    channel: int = Field(..., ge=0, le=3)
    speed: float = Field(..., ge=-0.6, le=0.6)
    duration_sec: float = Field(default=0.8, ge=0.1, le=3.0)
    confirm_wheels_elevated: bool = False


class DriveCmdVelReq(BaseModel):
    vx: float = Field(default=0.0, ge=-1.0, le=1.0)
    vy: float = Field(default=0.0, ge=-1.0, le=1.0)
    wz: float = Field(default=0.0, ge=-3.0, le=3.0)


class DIOCmdReq(BaseModel):
    name: str
    value: bool = False
    action: str = Field(default="set", pattern="^(set|toggle|pulse)$")


class NavGoalReq(BaseModel):
    x: float
    y: float
    yaw_deg: float = 0.0
    confirmed: bool = False


class MapSaveReq(BaseModel):
    name: str


class TeleopEnableReq(BaseModel):
    enabled: bool


class RobotControlActionReq(BaseModel):
    action: str = Field(..., pattern="^(start-core|stop-core|start-lidar|stop-lidar|start-camera|stop-camera|start-slam|stop-slam|start-nav2|stop-nav2|estop|stop-all|status)$")


class RobotPowerReq(BaseModel):
    action: str = Field(..., pattern="^(reboot|shutdown)$")
    confirm: bool = False


class ClockSyncReq(BaseModel):
    confirm: bool = False


class ThemeReq(BaseModel):
    theme: str = Field(..., pattern="^(dark|light|system)$")


class UIModeReq(BaseModel):
    ui_mode: str = Field(..., pattern="^(simple|advanced)$")


class MissionOpenReq(BaseModel):
    mission_id: str = Field(..., pattern="^[a-z0-9_-]{2,40}$")


class BuildProgressReq(BaseModel):
    robot_id: str = Field(default="ws_base_robot_mecanum", pattern="^[a-z0-9_-]{2,64}$")
    completed_steps: list[int] = Field(default_factory=list)


class RobotProfileSelectReq(BaseModel):
    robot_id: str = Field(..., pattern="^[a-z0-9_-]{2,64}$")
    custom_name: Optional[str] = None
    drive_type: Optional[str] = None
    chassis_mm: Optional[dict[str, float]] = None
    track_width_mm: Optional[float] = None
    wheelbase_mm: Optional[float] = None
    omni_radius_mm: Optional[float] = None
    kit_selection: Optional[dict[str, Any]] = None
    custom_params: Optional[dict[str, Any]] = None
    save_configs: bool = True


# --- Application State ---
class RDMSRuntime:
    def __init__(self) -> None:
        WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
        (WORKSPACE_DIR / "logs").mkdir(parents=True, exist_ok=True)
        (WORKSPACE_DIR / "config/user").mkdir(parents=True, exist_ok=True)
        (WORKSPACE_DIR / "config/generated").mkdir(parents=True, exist_ok=True)

        self.logger = TargetLogger("rdms.backend", log_file=WORKSPACE_DIR / "logs/rdms_backend.jsonl")
        self.creds = CredentialManager()
        self.ros2 = ROS2Bridge(WORKSPACE_DIR)
        self.ws_clients: set[WebSocket] = set()
        self._loop: Optional[asyncio.AbstractEventLoop] = None

        self.robot_host = "172.22.11.2"
        self.robot_user = "vmx"
        self.robot_port = 22
        self.robot_connected = False
        self.last_robot_inspection: Optional[dict[str, Any]] = None
        self.last_discovery: list[dict[str, Any]] = []
        self.ui_theme = "dark"
        self.ui_mode = "simple"

        self.installer = InstallerRunner(APP_ROOT, WORKSPACE_DIR, on_log=self._broadcast_threadsafe)
        self.gamepad = GamepadManager(
            _resolve_user_config("controller_profiles.yaml", "application/configuration/controller_profiles.yaml"),
            on_cmd_vel=lambda vx, vy, wz: self.ros2.publish_cmd_vel(vx, vy, wz),
            on_software_estop=lambda reason: self.ros2.trigger_estop(reason, self.get_ssh_client() if self.robot_connected else None),
        )

    def _broadcast_threadsafe(self, payload: dict[str, Any]) -> None:
        if self._loop and self.ws_clients:
            asyncio.run_coroutine_threadsafe(self.broadcast(payload), self._loop)

    async def broadcast(self, payload: dict[str, Any]) -> None:
        dead: list[WebSocket] = []
        data = json.dumps(payload)
        for ws in list(self.ws_clients):
            try:
                await ws.send_text(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.ws_clients.discard(ws)

    def get_ssh_client(self, password: Optional[str] = None) -> RobotSSHClient:
        pw = password or self.creds.get_password(self.robot_host, self.robot_user)
        return RobotSSHClient(
            host=self.robot_host,
            username=self.robot_user,
            port=self.robot_port,
            password=pw,
            logger=self.logger,
        )

    def start_background(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        self.ros2.start()
        self.gamepad.start()

    def stop_background(self) -> None:
        self.gamepad.stop()
        self.ros2.stop()


runtime = RDMSRuntime()
app = FastAPI(title="RDMS — AMR Platform (Kit 70211 Compatible) Dashboard", version=get_project_version())


@app.on_event("startup")
async def _on_startup() -> None:
    runtime.start_background(asyncio.get_running_loop())
    try:
        hwio = load_yaml(_resolve_user_config("hardware_io.yaml", "robot/configuration/hardware_io.yaml"))
        runtime.ros2.sync_dio_config(hwio)
    except Exception:
        pass


@app.on_event("shutdown")
async def _on_shutdown() -> None:
    runtime.stop_background()


# --- Health & Persistent Safety Bar ---
@app.get("/api/v1/health")
def api_health() -> dict[str, Any]:
    net_cfg = load_yaml(_resolve_user_config("network_profiles.yaml", "application/configuration/network_profiles.yaml"))
    active_robot = _load_active_robot()
    ros_snap = runtime.ros2.get_snapshot()
    odom = ros_snap.get("odom", {})
    moving = abs(float(odom.get("vx") or 0.0)) > 0.01 or abs(float(odom.get("wz") or 0.0)) > 0.02
    return {
        "ok": True,
        "platform": "RoboSkills Studio",
        "version": get_project_version(),
        "build_guides_available": (BUILD_GUIDES_DIR / "manifest.json").is_file(),
        "active_robot_id": active_robot.get("robot_id", "ws_base_robot_mecanum"),
        "active_robot_name": active_robot.get("name", "WS Base Robot Mecanum"),
        "active_drive_type": active_robot.get("drive_type", "4wd_mecanum"),
        "robot_connected": runtime.robot_connected,
        "robot_host": runtime.robot_host,
        "robot_user": runtime.robot_user,
        "active_network_profile": net_cfg.get("active_profile", "development"),
        "motion_state": "MOVING" if moving else ("LOCKED_ESTOP" if ros_snap["dio"]["estop_latched"] else "STOPPED"),
        "estop_latched": bool(ros_snap["dio"]["estop_latched"] or ros_snap["software_estop_engaged"]),
        "estop_ch8_normal": ros_snap["dio"]["estop_signal_normal"],
        "ros2_running": ros_snap["ros2_running"],
        "titan_connected": bool(ros_snap.get("titan_connected", False)),
        "drive_bridge_connected": bool(ros_snap.get("drive_bridge_connected", False)),
        "active_errors_count": len(ros_snap["active_errors"]),
        "active_errors": ros_snap["active_errors"],
        "theme": runtime.ui_theme,
        "ui_mode": runtime.ui_mode,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.post("/api/v1/security/verify-admin")
def api_verify_admin_password(request: Request) -> dict[str, Any]:
    candidate = request.headers.get(ADMIN_PASSWORD_HEADER)
    valid = verify_admin_password(candidate, workspace_dir=WORKSPACE_DIR)
    if not valid:
        runtime.logger.warning("LAPTOP", "Supervisor password verification failed.", component="security")
    return {"ok": True, "valid": valid}


@app.post("/api/v1/preferences/theme")
def api_set_theme(req: ThemeReq) -> dict[str, Any]:
    runtime.ui_theme = req.theme
    return {"ok": True, "theme": runtime.ui_theme}


@app.post("/api/v1/preferences/ui-mode")
def api_set_ui_mode(req: UIModeReq) -> dict[str, Any]:
    runtime.ui_mode = req.ui_mode
    return {"ok": True, "ui_mode": runtime.ui_mode}


# --- Emergency Stop (Persistent Safety Bar) ---
@app.post("/api/v1/estop/engage")
def api_estop_engage() -> dict[str, Any]:
    runtime.gamepad.set_teleop_enabled(False)
    ssh = runtime.get_ssh_client() if runtime.robot_connected else None
    res = runtime.ros2.trigger_estop("Dashboard persistent E-Stop button", ssh_client=ssh)
    runtime.logger.error("ROBOT", "Software-Interlocked E-Stop engaged from Dashboard", component="safety")
    return res


@app.post("/api/v1/estop/reset")
def api_estop_reset() -> dict[str, Any]:
    res = runtime.ros2.reset_estop()
    if res.get("ok"):
        runtime.logger.info("ROBOT", "E-Stop latch reset by operator", component="safety")
    return res


# --- TAB 1: SETUP ---
@app.get("/api/v1/setup/laptop")
def api_setup_laptop() -> dict[str, Any]:
    info = get_laptop_system_info(WORKSPACE_DIR)
    info["install_manifest"] = read_install_manifest(WORKSPACE_DIR)
    info["workspace_plan"] = inspect_workspace(WORKSPACE_DIR).__dict__
    info["os_keyring_available"] = runtime.creds.os_keyring_available
    info["ssh_keys_found"] = runtime.creds.discover_ssh_keys()
    return info


@app.post("/api/v1/setup/connect")
@app.post("/api/v1/setup/robot/connect")
def api_setup_connect(req: RobotConnectionReq) -> dict[str, Any]:
    runtime.robot_host = req.host.strip()
    runtime.robot_user = req.username.strip() or "vmx"
    runtime.robot_port = req.port
    cred_status = None
    if req.password:
        cred_status = runtime.creds.save_password(
            runtime.robot_host, runtime.robot_user, req.password, persist=req.save_in_keyring
        )
    client = runtime.get_ssh_client(password=req.password)
    res = client.test_connection()
    runtime.robot_connected = bool(res.get("connected"))
    if runtime.robot_connected:
        runtime.ros2.clear_component_errors("ssh")
        runtime.logger.success("ROBOT", f"SSH connected to {runtime.robot_user}@{runtime.robot_host}", component="setup")
    else:
        runtime.ros2.record_error("ssh", f"SSH failed for {runtime.robot_host}: {res.get('error', 'unreachable')}")
    return {**res, "credential_storage": cred_status}


@app.post("/api/v1/setup/forget-credentials")
def api_forget_credentials() -> dict[str, Any]:
    res = runtime.creds.forget_credentials(runtime.robot_host, runtime.robot_user)
    runtime.logger.info("LAPTOP", f"Forgot stored credentials for {runtime.robot_user}@{runtime.robot_host}", component="security")
    return res


@app.post("/api/v1/setup/discover")
def api_setup_discover(req: DiscoverReq) -> dict[str, Any]:
    net_cfg = load_yaml(_resolve_user_config("network_profiles.yaml", "application/configuration/network_profiles.yaml"))
    subnets = [p["laptop"]["robot_subnet_cidr"] for p in net_cfg.get("profiles", {}).values()]
    default_ips = [p["robot"]["default_ip"] for p in net_cfg.get("profiles", {}).values()]
    if req.custom_subnet:
        subnets.append(req.custom_subnet.strip())
    pw = runtime.creds.get_password(runtime.robot_host, runtime.robot_user)
    cands = discover_robots(
        allowed_subnets=subnets,
        default_ips=default_ips,
        mdns_hostname=net_cfg.get("discovery", {}).get("mdns_hostname", "vmx.local"),
        ssh_username=runtime.robot_user,
        ssh_password=pw,
        verify_identity=req.verify_identity,
        scan_subnet=req.scan_subnet,
    )
    runtime.last_discovery = cands
    return {"ok": True, "candidates": cands}


@app.get("/api/v1/setup/inspect-robot")
def api_setup_inspect_robot() -> dict[str, Any]:
    client = runtime.get_ssh_client()
    insp = client.inspect_robot()
    if insp.get("ok"):
        runtime.robot_connected = True
        runtime.last_robot_inspection = insp
    return insp


@app.post("/api/v1/setup/sync-clock", dependencies=[Depends(require_admin_password)])
def api_setup_sync_clock(req: ClockSyncReq) -> dict[str, Any]:
    return sync_robot_clock(runtime.get_ssh_client(), confirm=req.confirm)


@app.get("/api/v1/setup/network-profiles")
def api_get_network_profiles() -> dict[str, Any]:
    return load_yaml(_resolve_user_config("network_profiles.yaml", "application/configuration/network_profiles.yaml"))


@app.post("/api/v1/setup/network-profiles/preview")
def api_preview_network_profile(req: NetworkProfileReq) -> dict[str, Any]:
    return preview_network_profile(
        _resolve_user_config("network_profiles.yaml", "application/configuration/network_profiles.yaml"),
        req.profile_name,
    )


@app.post("/api/v1/setup/network-profiles/apply", dependencies=[Depends(require_admin_password)])
def api_apply_network_profile(req: NetworkProfileReq) -> dict[str, Any]:
    cfg_path = WORKSPACE_DIR / "config/user/network_profiles.yaml"
    if not cfg_path.is_file():
        save_yaml(cfg_path, load_yaml(APP_ROOT / "application/configuration/network_profiles.yaml"))
    ssh = runtime.get_ssh_client() if runtime.robot_connected else None
    return apply_network_profile(cfg_path, WORKSPACE_DIR, req.profile_name, confirm=req.confirm, ssh_client=ssh)


@app.get("/api/v1/setup/ping/{ip}")
def api_ping(ip: str) -> dict[str, Any]:
    return ping_host(ip)


@app.post("/api/v1/setup/install", dependencies=[Depends(require_admin_password)])
def api_setup_install(req: InstallReq) -> dict[str, Any]:
    return runtime.installer.start_install(
        mode=req.mode,
        target=req.target,
        workspace_action=req.workspace_action,
        confirm_clean=req.confirm_clean,
        robot_ip=runtime.robot_host,
        robot_user=runtime.robot_user,
        skip_apt=req.skip_apt,
    )


@app.get("/api/v1/setup/install-status")
def api_setup_install_status() -> dict[str, Any]:
    return runtime.installer.get_status()


@app.get("/api/v1/setup/git-sync")
def api_git_sync_status() -> dict[str, Any]:
    repo_dir = WORKSPACE_DIR / "repo" if (WORKSPACE_DIR / "repo/.git").exists() else APP_ROOT
    return get_sync_status(repo_dir)


@app.post("/api/v1/setup/git-sync/pull", dependencies=[Depends(require_admin_password)])
def api_git_sync_pull() -> dict[str, Any]:
    repo_dir = WORKSPACE_DIR / "repo" if (WORKSPACE_DIR / "repo/.git").exists() else APP_ROOT
    return safe_sync_pull(repo_dir, backup_root=WORKSPACE_DIR / "backups")


# --- TAB 2: ROBOT STATUS ---
@app.get("/api/v1/status/live")
def api_robot_status_live() -> dict[str, Any]:
    robot_metrics: dict[str, Any] = {"ssh_reachable": False}
    if runtime.robot_connected:
        res = runtime.get_ssh_client().run(
            r"""python3 - << 'PY'
import json, os, shutil, time
load1 = os.getloadavg()[0]
mem = {}
for ln in open("/proc/meminfo"):
    k, v = ln.split(":", 1)
    mem[k.strip()] = int(v.strip().split()[0])
ram_total = mem.get("MemTotal", 1)
ram_avail = mem.get("MemAvailable", 0)
ram_pct = round((1.0 - ram_avail / ram_total) * 100.0, 1)
temp_c = None
if os.path.isfile("/sys/class/thermal/thermal_zone0/temp"):
    temp_c = round(int(open("/sys/class/thermal/thermal_zone0/temp").read().strip()) / 1000.0, 1)
du = shutil.disk_usage("/")
print(json.dumps({
    "ssh_reachable": True,
    "cpu_load_1m": round(load1, 2),
    "cpu_percent_est": min(100.0, round(load1 / (os.cpu_count() or 4) * 100.0, 1)),
    "ram_total_gb": round(ram_total / (1024*1024), 2),
    "ram_used_percent": ram_pct,
    "disk_free_gb": round(du.free / (1024**3), 2),
    "disk_total_gb": round(du.total / (1024**3), 2),
    "temp_c": temp_c,
    "robot_utc_epoch": int(time.time()),
}))
PY""",
            timeout=6.0,
        )
        if res.exit_code == 0 and res.stdout.strip():
            try:
                robot_metrics = json.loads(res.stdout.splitlines()[-1])
            except Exception:
                pass
    return {
        "robot_host": runtime.robot_host,
        "robot_connected": runtime.robot_connected,
        "metrics": robot_metrics,
        "ros2_telemetry": runtime.ros2.get_snapshot(),
        "inspection": runtime.last_robot_inspection,
    }


def _ensure_robot_ssh_connected() -> tuple[bool, str]:
    if runtime.robot_connected:
        return True, ""
    client = runtime.get_ssh_client()
    test = client.test_connection()
    if test.get("ok"):
        runtime.robot_connected = True
        return True, ""
    return False, str(test.get("error") or "Robot is not connected via SSH. Connect in Tab 1 Setup first.")


@app.post("/api/v1/robot/control")
def api_robot_control(req: RobotControlActionReq) -> dict[str, Any]:
    ok_ssh, err = _ensure_robot_ssh_connected()
    if not ok_ssh:
        return {"ok": False, "error": err}
    res = runtime.get_ssh_client().run(
        f"bash ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh {req.action}",
        timeout=25.0,
    )
    return {"ok": res.exit_code == 0, "action": req.action, "stdout": res.stdout, "stderr": res.stderr}


@app.post("/api/v1/robot/wake-all")
def api_robot_wake_all() -> dict[str, Any]:
    """Safely wake up Robot Core, YDLidar X2, and Orbbec 3D Camera in one click (zero motor motion)."""
    ok_ssh, err = _ensure_robot_ssh_connected()
    if not ok_ssh:
        return {"ok": False, "error": err, "steps": {}}
    client = runtime.get_ssh_client()
    steps: dict[str, Any] = {}
    all_ok = True
    for act in ("start-core", "start-lidar", "start-camera"):
        r = client.run(f"bash ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh {act}", timeout=25.0)
        ok = r.exit_code == 0
        steps[act] = {"ok": ok, "output": (r.stdout or r.stderr or "").strip()[:300]}
        if not ok:
            all_ok = False
    runtime.logger.info("ROBOT", f"Wake-All executed (all_ok={all_ok})", component="simple_cockpit")
    return {"ok": all_ok, "steps": steps, "message": "Robot Core, LiDAR, and 3D Camera started." if all_ok else "Some subsystems reported warnings."}


_MISSIONS_CATALOG = [
    {
        "id": "square_drive",
        "title": "Mission 1: Drive in a 1m × 1m Square",
        "difficulty": "Beginner",
        "icon": "🟩",
        "summary": "Make your Studica AMR drive forward 1 meter and turn 90° four times using wheel encoders & IMU.",
        "file": "rdms_api/examples/05_move_in_square.py",
        "run_cmd": "~/RDMS_Workspace/.venv/bin/python ~/RDMS_Workspace/app/rdms_api/examples/05_move_in_square.py",
    },
    {
        "id": "lidar_dodge",
        "title": "Mission 2: LiDAR Obstacle Dodger",
        "difficulty": "Beginner",
        "icon": "🛡️",
        "summary": "Read live 360° YDLidar distances and steer smoothly around classroom obstacles automatically.",
        "file": "rdms_api/examples/06_lidar_obstacle_avoidance.py",
        "run_cmd": "~/RDMS_Workspace/.venv/bin/python ~/RDMS_Workspace/app/rdms_api/examples/06_lidar_obstacle_avoidance.py",
    },
    {
        "id": "gpio_lab",
        "title": "Mission 3: Lights & Buttons Lab (GPIO)",
        "difficulty": "Beginner",
        "icon": "💡",
        "summary": "Verify Red/Green LEDs, Push Button, and E-Stop with the 1-click Full VMX GPIO Hardware Test Suite.",
        "file": "rdms_api/examples/02_safe_drive_and_sensors.py",
        "builtin_action": "open_gpio_tester",
        "run_cmd": "~/RDMS_Workspace/.venv/bin/python ~/RDMS_Workspace/app/rdms_api/examples/02_safe_drive_and_sensors.py",
    },
    {
        "id": "slam_nav",
        "title": "Mission 4: Autonomous Room Explorer (SLAM)",
        "difficulty": "Intermediate",
        "icon": "🧭",
        "summary": "Build a 2D map of your room with SLAM Toolbox, save it, and send autonomous navigation goals.",
        "file": "rdms_api/examples/07_slam_mapping_and_navigation.py",
        "builtin_action": "open_map_go",
        "run_cmd": "~/RDMS_Workspace/.venv/bin/python ~/RDMS_Workspace/app/rdms_api/examples/07_slam_mapping_and_navigation.py",
    },
    {
        "id": "rviz_all",
        "title": "Mission 5: View All Sensors in 3D (RViz2)",
        "difficulty": "Intermediate",
        "icon": "👁️",
        "summary": "Launch RViz2 showing the Studica robot model, live LiDAR laser dots, RGB + Depth camera, and TF tree.",
        "file": "rdms_api/examples/08_launch_rviz_all_sensors.sh",
        "run_cmd": "bash ~/RDMS_Workspace/app/rdms_api/examples/08_launch_rviz_all_sensors.sh",
    },
]


@app.get("/api/v1/missions")
def api_list_missions() -> dict[str, Any]:
    import shutil as _shutil

    vscode_installed = bool(_shutil.which("code"))
    items = []
    for m in _MISSIONS_CATALOG:
        fpath = APP_ROOT / m["file"]
        items.append({**m, "exists": fpath.is_file(), "abs_path": str(fpath)})
    return {"ok": True, "vscode_installed": vscode_installed, "missions": items}


@app.post("/api/v1/missions/open")
def api_open_mission(req: MissionOpenReq) -> dict[str, Any]:
    import shutil as _shutil
    import subprocess as _sub

    match = next((m for m in _MISSIONS_CATALOG if m["id"] == req.mission_id), None)
    if not match:
        raise HTTPException(status_code=404, detail="Unknown mission_id")
    fpath = APP_ROOT / match["file"]
    if not fpath.is_file():
        return {"ok": False, "error": f"Mission script not found: {fpath}"}
    preview = fpath.read_text(encoding="utf-8", errors="ignore")[:3500]
    opened_vscode = False
    if _shutil.which("code"):
        try:
            _sub.Popen(["code", str(fpath)], stdout=_sub.DEVNULL, stderr=_sub.DEVNULL)
            opened_vscode = True
        except Exception:
            opened_vscode = False
    return {
        "ok": True,
        "mission": match,
        "abs_path": str(fpath),
        "opened_in_vscode": opened_vscode,
        "code_preview": preview,
    }


@app.post("/api/v1/robot/power")
def api_robot_power(req: RobotPowerReq) -> dict[str, Any]:
    if not req.confirm:
        return {
            "ok": False,
            "error": f"Explicit operator confirmation required before Raspberry Pi {req.action}.",
        }
    ok_ssh, err = _ensure_robot_ssh_connected()
    if not ok_ssh:
        return {"ok": False, "error": err}

    # Safety first: halt motors and stop all ROS 2 nodes before power transition
    runtime.gamepad.set_teleop_enabled(False)
    client = runtime.get_ssh_client()
    runtime.ros2.trigger_estop(f"Pre-{req.action} safe halt", ssh_client=client)
    client.run("bash ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh stop-all", timeout=15.0)

    sys_cmd = "reboot" if req.action == "reboot" else "poweroff"
    res = client.run(
        f"sudo -n nohup sh -c 'sleep 1 && {sys_cmd}' >/dev/null 2>&1 </dev/null &",
        timeout=8.0,
    )
    if res.exit_code != 0:
        return {"ok": False, "action": req.action, "error": res.stderr or f"Failed to execute {sys_cmd}."}

    runtime.robot_connected = False
    runtime.logger.warning(
        "ROBOT",
        f"Operator initiated safe Raspberry Pi {req.action} (all motors halted first).",
        component="power",
    )
    return {
        "ok": True,
        "action": req.action,
        "message": (
            "Raspberry Pi is rebooting safely (wait ~45s then reconnect SSH)."
            if req.action == "reboot"
            else "Raspberry Pi is shutting down safely. Wait 15s for green ACT LED to stop blinking before turning off battery power."
        ),
    }


# --- TAB 3: MOTOR & MECHANICAL CONFIGURATION ---
@app.get("/api/v1/mechanical")
def api_get_mechanical() -> dict[str, Any]:
    return load_yaml(_resolve_user_config("mechanical.yaml", "robot/configuration/mechanical.yaml"))


@app.put("/api/v1/mechanical", dependencies=[Depends(require_admin_password)])
def api_put_mechanical(cfg: dict[str, Any]) -> dict[str, Any]:
    errors = validate_mechanical_config(cfg)
    if errors:
        raise HTTPException(status_code=422, detail={"errors": errors})
    dst = WORKSPACE_DIR / "config/user/mechanical.yaml"
    save_yaml(dst, cfg)
    return {"ok": True, "saved_to": str(dst)}


@app.post("/api/v1/config/generate-ros", dependencies=[Depends(require_admin_password)])
def api_generate_ros_configs(push_to_robot: bool = False) -> dict[str, Any]:
    mech = load_yaml(_resolve_user_config("mechanical.yaml", "robot/configuration/mechanical.yaml"))
    sens = load_yaml(_resolve_user_config("sensors.yaml", "robot/configuration/sensors.yaml"))
    hwio = load_yaml(_resolve_user_config("hardware_io.yaml", "robot/configuration/hardware_io.yaml"))
    res = generate_all_ros_configs(mech, sens, hwio, WORKSPACE_DIR / "config/generated")
    if not res.get("ok"):
        raise HTTPException(status_code=422, detail=res)
    pushed = False
    if push_to_robot and runtime.robot_connected:
        client = runtime.get_ssh_client()
        client.run("mkdir -p ~/RDMS_Workspace/config/user ~/RDMS_Workspace/config/generated", timeout=8.0)
        for name, src in [
            ("mechanical.yaml", _resolve_user_config("mechanical.yaml", "robot/configuration/mechanical.yaml")),
            ("sensors.yaml", _resolve_user_config("sensors.yaml", "robot/configuration/sensors.yaml")),
            ("hardware_io.yaml", _resolve_user_config("hardware_io.yaml", "robot/configuration/hardware_io.yaml")),
        ]:
            client.upload_file(src, f"/home/{runtime.robot_user}/RDMS_Workspace/config/user/{name}")
        for _k, fpath in res["generated_files"].items():
            p = Path(fpath)
            client.upload_file(p, f"/home/{runtime.robot_user}/RDMS_Workspace/config/generated/{p.name}")
        pushed = True
    return {**res, "pushed_to_robot": pushed}


@app.post("/api/v1/motors/test")
def api_motor_test(req: MotorTestReq) -> dict[str, Any]:
    return runtime.ros2.test_motor_channel(
        req.channel, req.speed, req.duration_sec, req.confirm_wheels_elevated
    )


@app.post("/api/v1/motors/stop")
def api_motor_stop() -> dict[str, Any]:
    return runtime.ros2.stop_all_motors()


@app.post("/api/v1/motors/reset-encoders")
def api_motor_reset_encoders() -> dict[str, Any]:
    return runtime.ros2.reset_encoders()


@app.post("/api/v1/mechanical/apply", dependencies=[Depends(require_admin_password)])
def api_mechanical_apply(cfg: dict[str, Any]) -> dict[str, Any]:
    errors = validate_mechanical_config(cfg)
    if errors:
        raise HTTPException(status_code=422, detail={"errors": errors})
    dst = WORKSPACE_DIR / "config/user/mechanical.yaml"
    save_yaml(dst, cfg)

    ok_ssh, err = _ensure_robot_ssh_connected()
    gen_res = api_generate_ros_configs(push_to_robot=ok_ssh)
    restarted = False
    restart_out = ""
    if ok_ssh:
        r = runtime.get_ssh_client().run(
            "bash ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh start-core",
            timeout=25.0,
        )
        restarted = r.exit_code == 0
        restart_out = r.stdout or r.stderr
    return {
        "ok": True,
        "saved_to": str(dst),
        "pushed_to_robot": bool(gen_res.get("pushed_to_robot")),
        "core_restarted": restarted,
        "detail": restart_out if restarted else (err or "Saved locally."),
    }


@app.post("/api/v1/drive/cmd_vel")
def api_drive_cmd_vel(req: DriveCmdVelReq) -> dict[str, Any]:
    if runtime.ros2.software_estop_engaged or runtime.ros2.telemetry["dio"].get("estop_latched"):
        return {"ok": False, "error": "Motion blocked: Software-Interlocked E-Stop is engaged."}
    return runtime.ros2.publish_cmd_vel(req.vx, req.vy, req.wz)


# --- TAB 4: RC CONTROLLER ---
@app.get("/api/v1/controller/state")
def api_controller_state() -> dict[str, Any]:
    return runtime.gamepad.get_state()


@app.post("/api/v1/controller/scan")
def api_controller_scan() -> dict[str, Any]:
    return {"ok": True, "devices": runtime.gamepad.scan_devices(), "state": runtime.gamepad.get_state()}


@app.post("/api/v1/controller/teleop")
def api_controller_teleop(req: TeleopEnableReq) -> dict[str, Any]:
    if req.enabled and runtime.ros2.software_estop_engaged:
        return {"ok": False, "error": "Cannot enable teleoperation while E-Stop is active."}
    return runtime.gamepad.set_teleop_enabled(req.enabled)


@app.put("/api/v1/controller/profile", dependencies=[Depends(require_admin_password)])
def api_controller_save_profile(cfg: dict[str, Any]) -> dict[str, Any]:
    runtime.gamepad.profile_path = WORKSPACE_DIR / "config/user/controller_profiles.yaml"
    return runtime.gamepad.save_config(cfg)


# --- TAB 5: GPIO & ACTUATORS ---
def _validate_hardware_io_pins(cfg: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    used: dict[int, str] = {}
    for section in ("digital_outputs", "digital_inputs"):
        for name, item in (cfg.get(section) or {}).items():
            if not isinstance(item, dict):
                continue
            if item.get("installed") and item.get("enabled") and item.get("vmx_channel") is not None:
                ch = int(item["vmx_channel"])
                if not (0 <= ch <= 21):
                    errors.append(f"Pin '{name}' has invalid VMX DIO channel {ch} (must be 0..21).")
                elif ch in used:
                    errors.append(f"Duplicate active VMX DIO channel {ch} used by both '{used[ch]}' and '{name}'.")
                else:
                    used[ch] = name
    return errors


@app.get("/api/v1/gpio/config")
def api_gpio_config() -> dict[str, Any]:
    hwio = load_yaml(_resolve_user_config("hardware_io.yaml", "robot/configuration/hardware_io.yaml"))
    runtime.ros2.sync_dio_config(hwio)
    snap = runtime.ros2.get_snapshot()
    return {
        "config": hwio,
        "live_dio": snap["dio"],
        "dio_channels": snap.get("dio_channels", {}),
        "titan_connected": bool(snap.get("titan_connected", False)),
        "ros2_running": bool(snap.get("ros2_running", False)),
    }


@app.put("/api/v1/gpio/config", dependencies=[Depends(require_admin_password)])
def api_put_gpio_config(cfg: dict[str, Any]) -> dict[str, Any]:
    errors = _validate_hardware_io_pins(cfg)
    if errors:
        raise HTTPException(status_code=422, detail={"errors": errors})
    dst = WORKSPACE_DIR / "config/user/hardware_io.yaml"
    save_yaml(dst, cfg)
    runtime.ros2.sync_dio_config(cfg)
    return {"ok": True, "saved_to": str(dst)}


@app.post("/api/v1/gpio/apply", dependencies=[Depends(require_admin_password)])
def api_apply_gpio_config(cfg: dict[str, Any]) -> dict[str, Any]:
    errors = _validate_hardware_io_pins(cfg)
    if errors:
        raise HTTPException(status_code=422, detail={"errors": errors})
    dst = WORKSPACE_DIR / "config/user/hardware_io.yaml"
    save_yaml(dst, cfg)
    runtime.ros2.sync_dio_config(cfg)

    ok_ssh, err = _ensure_robot_ssh_connected()
    gen_res = api_generate_ros_configs(push_to_robot=ok_ssh)
    restarted = False
    restart_out = ""
    if ok_ssh:
        r = runtime.get_ssh_client().run(
            "bash ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh start-core",
            timeout=25.0,
        )
        restarted = r.exit_code == 0
        restart_out = r.stdout or r.stderr
    return {
        "ok": True,
        "saved_to": str(dst),
        "pushed_to_robot": bool(gen_res.get("pushed_to_robot")),
        "core_restarted": restarted,
        "detail": restart_out if restarted else (err or "Saved locally."),
    }


@app.post("/api/v1/gpio/output")
def api_gpio_output(req: DIOCmdReq) -> dict[str, Any]:
    return runtime.ros2.set_dio_output(req.name, req.value, action=req.action)


@app.post("/api/v1/gpio/test-all")
def api_gpio_test_all() -> dict[str, Any]:
    """Run safe automated HIGH -> LOW readback verification on all enabled VMX digital outputs.

    Restores each output's original state at the end. Also returns live snapshot of all inputs.
    """
    import time

    hwio = load_yaml(_resolve_user_config("hardware_io.yaml", "robot/configuration/hardware_io.yaml"))
    runtime.ros2.sync_dio_config(hwio)
    snap0 = runtime.ros2.get_snapshot()

    outputs_results: list[dict[str, Any]] = []
    for name, cfg in (hwio.get("digital_outputs") or {}).items():
        active = bool(cfg.get("installed") and cfg.get("enabled") and cfg.get("vmx_channel") is not None)
        ch = cfg.get("vmx_channel")
        if not active:
            outputs_results.append(
                {"name": name, "vmx_channel": ch, "status": "SKIPPED", "detail": "Pending HW / Disabled"}
            )
            continue

        orig = (snap0.get("dio_channels", {}).get(name) or {}).get("state")
        r_hi = runtime.ros2.set_dio_output(name, True, action="set")
        if not r_hi.get("ok"):
            outputs_results.append(
                {
                    "name": name,
                    "vmx_channel": ch,
                    "status": "FAIL",
                    "detail": r_hi.get("error") or "Failed to command HIGH",
                }
            )
            continue
        time.sleep(0.35)
        rb_hi = (runtime.ros2.get_snapshot().get("dio_channels", {}).get(name) or {}).get("state")

        r_lo = runtime.ros2.set_dio_output(name, False, action="set")
        time.sleep(0.35)
        rb_lo = (runtime.ros2.get_snapshot().get("dio_channels", {}).get(name) or {}).get("state")

        # Restore original state cleanly
        if orig is not None:
            runtime.ros2.set_dio_output(name, bool(orig), action="set")

        passed = (rb_hi is True) and (rb_lo is False)
        outputs_results.append(
            {
                "name": name,
                "vmx_channel": ch,
                "status": "PASS" if passed else "FAIL",
                "readback_high": rb_hi,
                "readback_low": rb_lo,
                "restored_to": orig,
                "detail": "Verified HIGH (1) & LOW (0) via VMX /state readback" if passed else f"Readback mismatch (HIGH={rb_hi}, LOW={rb_lo})",
            }
        )

    snap_end = runtime.ros2.get_snapshot()
    inputs_results: list[dict[str, Any]] = []
    for name, cfg in (hwio.get("digital_inputs") or {}).items():
        active = bool(cfg.get("installed") and cfg.get("enabled") and cfg.get("vmx_channel") is not None)
        ch = cfg.get("vmx_channel")
        if not active:
            inputs_results.append({"name": name, "vmx_channel": ch, "status": "SKIPPED", "state": None})
            continue
        ch_info = snap_end.get("dio_channels", {}).get(name) or {}
        st = ch_info.get("state")
        inputs_results.append(
            {
                "name": name,
                "vmx_channel": ch,
                "status": "LIVE" if st is not None else "NO_SIGNAL",
                "state": st,
                "updated_at": ch_info.get("updated_at"),
            }
        )

    passed_cnt = sum(1 for r in outputs_results if r["status"] == "PASS")
    tested_cnt = sum(1 for r in outputs_results if r["status"] in {"PASS", "FAIL"})
    return {
        "ok": tested_cnt > 0 and passed_cnt == tested_cnt,
        "summary": f"Outputs: {passed_cnt}/{tested_cnt} PASSED",
        "outputs": outputs_results,
        "inputs": inputs_results,
    }


# --- TAB 6: SENSORS & SENSOR POSITIONING ---
def _make_placeholder_jpeg(title: str, subtitle: str) -> bytes:
    try:
        import cv2
        import numpy as np

        img = np.full((270, 480, 3), (36, 26, 18), dtype=np.uint8)
        cv2.rectangle(img, (8, 8), (471, 261), (82, 65, 48), 2)
        cv2.putText(img, title, (28, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.72, (235, 210, 170), 2, cv2.LINE_AA)
        cv2.putText(img, subtitle, (28, 158), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (170, 155, 135), 1, cv2.LINE_AA)
        ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
        if ok:
            return buf.tobytes()
    except Exception:
        pass
    return b""


@app.get("/api/v1/sensors")
def api_get_sensors() -> dict[str, Any]:
    cfg = load_yaml(_resolve_user_config("sensors.yaml", "robot/configuration/sensors.yaml"))
    usb_list = runtime.last_robot_inspection.get("usb_devices", []) if runtime.last_robot_inspection else []
    snap = runtime.ros2.get_snapshot()
    return {
        "config": cfg,
        "detected_usb_devices": usb_list,
        "live_telemetry": {
            "lidar": snap["lidar"],
            "imu": snap["imu"],
            "camera_rgb": snap.get("camera_rgb", {}),
            "camera_depth": snap.get("camera_depth", {}),
            "camera_pointcloud": snap.get("camera_pointcloud", {}),
        },
    }


@app.get("/api/v1/sensors/live")
def api_sensors_live() -> dict[str, Any]:
    snap = runtime.ros2.get_snapshot()
    return {
        "ok": True,
        "ros2_running": snap.get("ros2_running", False),
        "lidar": snap["lidar"],
        "imu": snap["imu"],
        "camera_rgb": snap.get("camera_rgb", {}),
        "camera_depth": snap.get("camera_depth", {}),
        "camera_pointcloud": snap.get("camera_pointcloud", {}),
    }


@app.get("/api/v1/sensors/frame/{stream}.jpg")
def api_sensor_frame_jpg(stream: str) -> Response:
    if stream not in {"rgb", "depth"}:
        raise HTTPException(status_code=404, detail="Unknown stream (expected 'rgb' or 'depth').")
    frame = runtime.ros2.get_camera_jpeg(stream)
    if not frame:
        label = "RGB Camera Standby (/camera/color/image_raw)" if stream == "rgb" else "3D Depth Standby (/camera/depth/image_raw)"
        frame = _make_placeholder_jpeg(label, "Click 'Start 3D Camera (Orbbec)' above to stream live.")
    return Response(content=frame, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.get("/api/v1/sensors/stream/{stream}.mjpeg")
async def api_sensor_mjpeg(stream: str) -> StreamingResponse:
    if stream not in {"rgb", "depth"}:
        raise HTTPException(status_code=404, detail="Unknown stream (expected 'rgb' or 'depth').")
    placeholder = _make_placeholder_jpeg(
        "Orbbec RGB Camera Standby" if stream == "rgb" else "Orbbec 3D Depth Camera Standby",
        "Click 'Start 3D Camera (Orbbec)' to begin live stream.",
    )

    async def _gen():
        while True:
            jpg = runtime.ros2.get_camera_jpeg(stream) or placeholder
            if jpg:
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n"
                    + f"Content-Length: {len(jpg)}\r\n\r\n".encode("ascii")
                    + jpg
                    + b"\r\n"
                )
            await asyncio.sleep(0.14)

    return StreamingResponse(
        _gen(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-store"},
    )


@app.put("/api/v1/sensors", dependencies=[Depends(require_admin_password)])
def api_put_sensors(cfg: dict[str, Any]) -> dict[str, Any]:
    errors = validate_sensor_config(cfg)
    if errors:
        raise HTTPException(status_code=422, detail={"errors": errors})
    dst = WORKSPACE_DIR / "config/user/sensors.yaml"
    save_yaml(dst, cfg)
    return {"ok": True, "saved_to": str(dst)}


# --- TAB 7: SLAM, MAPPING & NAVIGATION ---
@app.get("/api/v1/slam/overview")
def api_slam_overview() -> dict[str, Any]:
    pkgs = runtime.ros2.list_slam_vslam_packages()
    snap = runtime.ros2.get_snapshot()
    return {
        "packages": pkgs,
        "lidar_available": snap["lidar"]["available"],
        "odom_available": snap["odom"]["updated_at"] is not None,
        "odom": snap["odom"],
        "lidar": snap["lidar"],
        "map": snap["map"],
        "saved_maps": runtime.ros2.list_saved_maps(),
        "vslam_active_conflict": snap["vslam_laptop_running"],
    }


@app.post("/api/v1/slam/maps/save")
def api_slam_save_map(req: MapSaveReq, request: Request) -> dict[str, Any]:
    safe_name = "".join(c for c in req.name if c.isalnum() or c in ("-", "_")) or "map"
    existing_names = {str(m.get("name", "")) for m in runtime.ros2.list_saved_maps()}
    if safe_name in existing_names:
        require_admin_password(request)
    return runtime.ros2.save_map(req.name)


@app.post("/api/v1/slam/nav/goal")
def api_slam_nav_goal(req: NavGoalReq) -> dict[str, Any]:
    return runtime.ros2.send_nav_goal(req.x, req.y, req.yaw_deg, req.confirmed)


# --- TAB 8: VSLAM ---
@app.get("/api/v1/vslam/overview")
def api_vslam_overview() -> dict[str, Any]:
    pkgs = runtime.ros2.list_slam_vslam_packages()
    usb_list = runtime.last_robot_inspection.get("usb_devices", []) if runtime.last_robot_inspection else []
    orbbec_detected = any("2bc5:" in u.lower() or "orbbec" in u.lower() for u in usb_list)
    snap = runtime.ros2.get_snapshot()
    return {
        "camera_model": "Orbbec Gemini E (USB 2bc5:055c RGB + 2bc5:065c Depth)",
        "camera_detected": orbbec_detected,
        "compute_architecture": "Distributed Offload: Orbbec driver on VMX Pi 4 (3.7 GiB RAM) -> RTAB-Map VSLAM on Student Laptop (i7-1265U, 15 GiB RAM)",
        "vslam_packages": pkgs["vslam_packages"],
        "vslam_running": snap["vslam_laptop_running"],
        "sensor_config": load_yaml(_resolve_user_config("sensors.yaml", "robot/configuration/sensors.yaml"))["sensors"].get("depth_camera_front"),
    }


@app.post("/api/v1/vslam/start")
def api_vslam_start() -> dict[str, Any]:
    return runtime.ros2.start_vslam_laptop()


@app.post("/api/v1/vslam/stop")
def api_vslam_stop() -> dict[str, Any]:
    return runtime.ros2.stop_vslam_laptop()


# --- TAB 9: DIAGNOSTICS & ROS 2 MONITOR ---
@app.get("/api/v1/diagnostics/ros2")
def api_diagnostics_ros2() -> dict[str, Any]:
    return {
        "graph": runtime.ros2.get_ros2_graph(),
        "packages": runtime.ros2.list_slam_vslam_packages(),
        "telemetry": runtime.ros2.get_snapshot(),
    }


@app.get("/api/v1/diagnostics/logs")
def api_diagnostics_logs(limit: int = 120) -> dict[str, Any]:
    log_path = WORKSPACE_DIR / "logs/rdms_backend.jsonl"
    entries: list[dict[str, Any]] = []
    if log_path.is_file():
        lines = log_path.read_text(encoding="utf-8").splitlines()[-limit:]
        for ln in lines:
            try:
                entries.append(json.loads(ln))
            except Exception:
                continue
    return {"logs": entries}


@app.get("/api/v1/diagnostics/export")
def api_diagnostics_export() -> JSONResponse:
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "rdms_version": get_project_version(),
        "laptop": get_laptop_system_info(WORKSPACE_DIR),
        "robot_connected": runtime.robot_connected,
        "robot_inspection": runtime.last_robot_inspection,
        "ros2_graph": runtime.ros2.get_ros2_graph(),
        "ros2_packages": runtime.ros2.list_slam_vslam_packages(),
        "telemetry": runtime.ros2.get_snapshot(),
        "gamepad": runtime.gamepad.get_state(),
        "network_profiles": load_yaml(_resolve_user_config("network_profiles.yaml", "application/configuration/network_profiles.yaml")),
        "install_manifest": read_install_manifest(WORKSPACE_DIR),
    }
    return JSONResponse(
        content=report,
        headers={"Content-Disposition": 'attachment; filename="rdms_diagnostics_report.json"'},
    )


# --- WebSocket Stream (Live Logs + Telemetry) ---
@app.websocket("/ws/stream")
async def ws_stream(websocket: WebSocket) -> None:
    await websocket.accept()
    runtime.ws_clients.add(websocket)
    try:
        while True:
            await websocket.send_json(
                {
                    "type": "heartbeat",
                    "health": api_health(),
                    "telemetry": runtime.ros2.get_snapshot(),
                    "gamepad": {
                        "connected": runtime.gamepad.connected,
                        "device_name": runtime.gamepad.device_name,
                        "teleop_enabled": runtime.gamepad.teleop_enabled,
                        "axes": runtime.gamepad.axes,
                        "buttons": runtime.gamepad.buttons,
                        "last_cmd_vel": runtime.gamepad.last_cmd_vel,
                    },
                    "install": runtime.installer.get_status(),
                }
            )
            await asyncio.sleep(1.0)
    except WebSocketDisconnect:
        runtime.ws_clients.discard(websocket)
    except Exception:
        runtime.ws_clients.discard(websocket)


# --- ROBOT SELECTOR & KIT 70211 CUSTOM CONFIGURATION ---
def _active_robot_file() -> Path:
    return WORKSPACE_DIR / "config/user/active_robot.json"


def _load_active_robot() -> dict[str, Any]:
    p = _active_robot_file()
    if p.is_file():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("robot_id"):
                return data
        except Exception:
            pass
    default_bundle = build_configs_from_profile("ws_base_robot_mecanum")
    return default_bundle["active_robot"]


@app.get("/api/v1/robots/profiles")
def api_robot_profiles() -> dict[str, Any]:
    return {
        "ok": True,
        "active_robot": _load_active_robot(),
        "profiles": ROBOT_PROFILES,
        "kit_70211_catalog": KIT_70211_CATALOG,
    }


@app.post("/api/v1/robots/select")
def api_robot_select(req: RobotProfileSelectReq) -> dict[str, Any]:
    if req.robot_id not in ROBOT_PROFILES_BY_ID:
        raise HTTPException(status_code=404, detail=f"Unknown robot profile '{req.robot_id}'")
    base_sensors = load_yaml(_resolve_user_config("sensors.yaml", "robot/configuration/sensors.yaml"))
    base_hwio = load_yaml(_resolve_user_config("hardware_io.yaml", "robot/configuration/hardware_io.yaml"))
    overrides = req.model_dump(exclude={"robot_id", "save_configs"}, exclude_none=True)
    bundle = build_configs_from_profile(req.robot_id, overrides=overrides, base_sensors=base_sensors, base_hwio=base_hwio)
    if req.save_configs:
        p_act = _active_robot_file()
        p_act.parent.mkdir(parents=True, exist_ok=True)
        p_act.write_text(json.dumps(bundle["active_robot"], indent=2), encoding="utf-8")
        save_yaml(WORKSPACE_DIR / "config/user/mechanical.yaml", bundle["mechanical"])
        save_yaml(WORKSPACE_DIR / "config/user/sensors.yaml", bundle["sensors"])
        save_yaml(WORKSPACE_DIR / "config/user/hardware_io.yaml", bundle["hardware_io"])
        runtime.ros2.sync_dio_config(bundle["hardware_io"])
        runtime.logger.info(
            "LAPTOP",
            f"Selected robot profile '{bundle['active_robot']['name']}' ({bundle['active_robot']['drive_type']})",
            component="robot_selector",
        )
    return {"ok": True, **bundle}


# --- BUILDING INSTRUCTIONS & KIT 70211 CATALOG ---
def _load_build_manifest() -> dict[str, Any]:
    manifest_path = BUILD_GUIDES_DIR / "manifest.json"
    if not manifest_path.is_file():
        return {"robots": [], "kit_catalog": None}
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def _build_progress_file() -> Path:
    return WORKSPACE_DIR / "config/user/build_progress.json"


def _load_build_progress() -> dict[str, list[int]]:
    p = _build_progress_file()
    if p.is_file():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {str(k): [int(x) for x in v] for k, v in data.items() if isinstance(v, list)}
        except Exception:
            pass
    return {}


@app.get("/api/v1/build/catalog")
def api_build_catalog() -> dict[str, Any]:
    manifest = _load_build_manifest()
    progress = _load_build_progress()
    robots = []
    for r in manifest.get("robots", []):
        rid = r.get("id", "")
        done = sorted(set(progress.get(rid, [])))
        robots.append(
            {
                **r,
                "manual_url": f"/build-guide/{r.get('html_entry', '')}",
                "hero_url": f"/build-guide/{r.get('hero_image', '')}",
                "exploded_url": f"/build-guide/{r.get('exploded_image', '')}",
                "completed_steps": done,
                "completed_count": len(done),
            }
        )
    return {
        "ok": True,
        "default_robot_id": manifest.get("default_robot_id"),
        "kit_catalog": manifest.get("kit_catalog"),
        "robots": robots,
    }


@app.get("/api/v1/build/parts/{robot_id}")
def api_build_parts(robot_id: str) -> dict[str, Any]:
    manifest = _load_build_manifest()
    robot = next((r for r in manifest.get("robots", []) if r.get("id") == robot_id), None)
    if not robot:
        raise HTTPException(status_code=404, detail=f"Unknown robot build guide: {robot_id}")
    parts_path = BUILD_GUIDES_DIR / robot["parts_json"]
    if not parts_path.is_file():
        raise HTTPException(status_code=404, detail="Parts list JSON not found")
    data = json.loads(parts_path.read_text(encoding="utf-8"))
    return {"ok": True, "robot_id": robot_id, **data}


@app.get("/api/v1/build/kit")
def api_build_kit() -> dict[str, Any]:
    manifest = _load_build_manifest()
    kit_meta = manifest.get("kit_catalog") or {}
    json_rel = kit_meta.get("json_file")
    if not json_rel:
        raise HTTPException(status_code=404, detail="Kit catalog not configured")
    kit_path = BUILD_GUIDES_DIR / json_rel
    if not kit_path.is_file():
        raise HTTPException(status_code=404, detail="Kit 70211 parts JSON not found")
    data = json.loads(kit_path.read_text(encoding="utf-8"))
    return {"ok": True, **data}


@app.get("/api/v1/build/progress")
def api_get_build_progress() -> dict[str, Any]:
    return {"ok": True, "progress": _load_build_progress()}


@app.post("/api/v1/build/progress")
def api_save_build_progress(req: BuildProgressReq) -> dict[str, Any]:
    progress = _load_build_progress()
    cleaned = sorted({int(s) for s in req.completed_steps if 1 <= int(s) <= 99})
    progress[req.robot_id] = cleaned
    p = _build_progress_file()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(progress, indent=2), encoding="utf-8")
    return {"ok": True, "robot_id": req.robot_id, "completed_steps": cleaned}


# --- Static Offline-First Frontend & 3D Building Instructions ---
if BUILD_GUIDES_DIR.is_dir():
    app.mount("/build-guide", StaticFiles(directory=str(BUILD_GUIDES_DIR)), name="build-guide")

if FRONTEND_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    index_file = FRONTEND_DIR / "index.html"
    if not index_file.is_file():
        raise HTTPException(status_code=404, detail="Dashboard frontend index.html not found")
    return FileResponse(str(index_file))
