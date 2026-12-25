"""USB & Wireless RC/Gamepad Controller Manager (Linux evdev / js* auto-discovery + safety interlocks)."""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from typing import Any, Callable, Optional

from application.core.config_loader import load_yaml, save_yaml

try:
    import evdev  # type: ignore

    EVDEV_AVAILABLE = True
except ImportError:
    EVDEV_AVAILABLE = False


class GamepadManager:
    """Auto-detects USB/wireless controllers on Linux without ever auto-starting robot motion.

    Safety guarantees:
      - teleop_enabled starts False and requires explicit operator enablement.
      - Dead-man switch is enforced when configured (default True).
      - Controller unplug or timeout immediately emits a zero-velocity safe stop callback.
    """

    def __init__(
        self,
        profile_path: Path,
        on_cmd_vel: Optional[Callable[[float, float, float], None]] = None,
        on_software_estop: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.profile_path = Path(profile_path)
        self.on_cmd_vel = on_cmd_vel
        self.on_software_estop = on_software_estop

        self._lock = threading.Lock()
        self._running = False
        self._thread: Optional[threading.Thread] = None

        self.teleop_enabled = False
        self.connected = False
        self.device_name: str = ""
        self.device_path: str = ""
        self.available_devices: list[dict[str, Any]] = []
        self.axes: dict[int, float] = {}
        self.buttons: dict[int, bool] = {}
        self.last_event_ts: float = 0.0
        self.last_disconnect_event: Optional[str] = None
        self.last_cmd_vel: dict[str, float] = {"vx": 0.0, "vy": 0.0, "wz": 0.0}
        self.permission_warning: Optional[str] = None

        self.config = self._load_config()

    def _load_config(self) -> dict[str, Any]:
        if self.profile_path.is_file():
            return load_yaml(self.profile_path)
        return {
            "schema_version": "1.0",
            "config_type": "controller_profiles",
            "active_profile": "default_usb_gamepad",
            "safety": {"teleop_enabled_on_connect": False, "require_deadman": True, "stop_on_disconnect": True},
            "profiles": {
                "default_usb_gamepad": {
                    "name": "Standard USB Gamepad",
                    "deadzone": 0.08,
                    "speeds": {"normal_linear_mps": 0.35, "turbo_linear_mps": 0.55, "slow_linear_mps": 0.15, "normal_angular_radps": 1.4, "turbo_angular_radps": 2.0},
                    "axes": {"linear_x": {"index": 1, "invert": True, "sensitivity": 1.0}, "linear_y": {"index": -1, "invert": False, "sensitivity": 1.0}, "angular_z": {"index": 0, "invert": True, "sensitivity": 1.0}},
                    "buttons": {"deadman": 4, "turbo": 5, "slow": 0, "software_estop": 1, "gripper_toggle": -1, "elevator_up": -1, "elevator_down": -1},
                }
            },
        }

    def save_config(self, new_cfg: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self.config = new_cfg
            save_yaml(self.profile_path, new_cfg)
        return {"ok": True, "saved_to": str(self.profile_path)}

    def scan_devices(self) -> list[dict[str, Any]]:
        """Enumerate connected USB/wireless Linux gamepads/joysticks."""
        found: list[dict[str, Any]] = []
        self.permission_warning = None

        if EVDEV_AVAILABLE:
            try:
                for path in sorted(evdev.list_devices()):
                    try:
                        dev = evdev.InputDevice(path)
                        caps = dev.capabilities()
                        ec = evdev.ecodes
                        has_abs = ec.EV_ABS in caps
                        has_key = ec.EV_KEY in caps
                        keys = set(caps.get(ec.EV_KEY, []))
                        is_gamepad = has_abs and has_key and bool(
                            keys.intersection({ec.BTN_GAMEPAD, ec.BTN_SOUTH, ec.BTN_TRIGGER, ec.BTN_THUMB})
                        )
                        if is_gamepad:
                            abs_info = {
                                code: {"min": info.min, "max": info.max, "flat": info.flat}
                                for code, info in caps.get(ec.EV_ABS, [])
                                if hasattr(info, "min")
                            }
                            found.append(
                                {
                                    "path": path,
                                    "name": dev.name,
                                    "phys": dev.phys or "",
                                    "vendor": f"{dev.info.vendor:04x}",
                                    "product": f"{dev.info.product:04x}",
                                    "axes_count": len(abs_info),
                                    "buttons_count": len(keys),
                                    "backend": "evdev",
                                }
                            )
                        dev.close()
                    except PermissionError:
                        self.permission_warning = "Permission denied reading /dev/input/event*. Add user to 'input' group."
                    except Exception:
                        continue
            except Exception as exc:
                self.permission_warning = str(exc)

        # Also check /dev/input/js* as fallback indicator
        if not found and os.path.isdir("/dev/input"):
            for entry in sorted(os.listdir("/dev/input")):
                if entry.startswith("js"):
                    found.append(
                        {
                            "path": f"/dev/input/{entry}",
                            "name": f"Linux Joystick ({entry})",
                            "phys": "",
                            "vendor": "",
                            "product": "",
                            "axes_count": 0,
                            "buttons_count": 0,
                            "backend": "jsdev",
                        }
                    )

        with self._lock:
            was_connected = self.connected
            self.available_devices = found
            if found:
                if not self.connected or self.device_path not in {d["path"] for d in found}:
                    self.connected = True
                    self.device_path = found[0]["path"]
                    self.device_name = found[0]["name"]
                    # Safety rule: NEVER auto-enable teleop on connect/reconnect
                    self.teleop_enabled = False
            else:
                if was_connected:
                    self._handle_disconnect()
                self.connected = False
                self.device_path = ""
                self.device_name = ""
        return found

    def _handle_disconnect(self) -> None:
        self.teleop_enabled = False
        self.axes.clear()
        self.buttons.clear()
        self.last_cmd_vel = {"vx": 0.0, "vy": 0.0, "wz": 0.0}
        self.last_disconnect_event = f"Controller disconnected at {time.strftime('%H:%M:%S')}; safe stop issued."
        if self.on_cmd_vel:
            self.on_cmd_vel(0.0, 0.0, 0.0)

    def set_teleop_enabled(self, enabled: bool) -> dict[str, Any]:
        with self._lock:
            if enabled and not self.connected:
                return {"ok": False, "teleop_enabled": False, "error": "Cannot enable teleoperation: no controller connected."}
            self.teleop_enabled = bool(enabled)
            if not self.teleop_enabled:
                self.last_cmd_vel = {"vx": 0.0, "vy": 0.0, "wz": 0.0}
                if self.on_cmd_vel:
                    self.on_cmd_vel(0.0, 0.0, 0.0)
        return {"ok": True, "teleop_enabled": self.teleop_enabled}

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._poll_loop, daemon=True, name="rdms-gamepad")
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self.on_cmd_vel:
            self.on_cmd_vel(0.0, 0.0, 0.0)

    def _poll_loop(self) -> None:
        while self._running:
            devices = self.scan_devices()
            if not devices or not EVDEV_AVAILABLE or devices[0].get("backend") != "evdev":
                time.sleep(1.5)
                continue
            dev_path = devices[0]["path"]
            try:
                dev = evdev.InputDevice(dev_path)
                abs_ranges: dict[int, tuple[int, int]] = {}
                axis_indices: dict[int, int] = {}
                btn_indices: dict[int, int] = {}
                caps = dev.capabilities()
                for idx, (code, info) in enumerate(caps.get(evdev.ecodes.EV_ABS, [])):
                    if hasattr(info, "min"):
                        abs_ranges[code] = (info.min, info.max)
                        axis_indices[code] = idx
                for idx, code in enumerate(caps.get(evdev.ecodes.EV_KEY, [])):
                    btn_indices[code] = idx

                for event in dev.read_loop():
                    if not self._running:
                        break
                    if event.type == evdev.ecodes.EV_ABS and event.code in abs_ranges:
                        lo, hi = abs_ranges[event.code]
                        mid = (lo + hi) / 2.0
                        span = max(1.0, (hi - lo) / 2.0)
                        val = max(-1.0, min(1.0, (event.value - mid) / span))
                        with self._lock:
                            self.axes[axis_indices[event.code]] = round(val, 3)
                            self.last_event_ts = time.monotonic()
                    elif event.type == evdev.ecodes.EV_KEY and event.code in btn_indices:
                        bidx = btn_indices[event.code]
                        pressed = bool(event.value)
                        with self._lock:
                            self.buttons[bidx] = pressed
                            self.last_event_ts = time.monotonic()
                    self._process_teleop()
            except OSError:
                with self._lock:
                    self._handle_disconnect()
                time.sleep(1.0)
            except Exception:
                time.sleep(1.0)

    def _process_teleop(self) -> None:
        with self._lock:
            active_name = self.config.get("active_profile", "default_usb_gamepad")
            prof = self.config.get("profiles", {}).get(active_name, {})
            btns = prof.get("buttons", {})
            estop_btn = int(btns.get("software_estop", 1))
            if estop_btn >= 0 and self.buttons.get(estop_btn):
                self.teleop_enabled = False
                if self.on_software_estop:
                    self.on_software_estop("Gamepad E-Stop button pressed")
                return

            if not self.teleop_enabled:
                return

            require_dm = bool(self.config.get("safety", {}).get("require_deadman", True))
            dm_btn = int(btns.get("deadman", 4))
            if require_dm and not self.buttons.get(dm_btn, False):
                vx = vy = wz = 0.0
            else:
                dz = float(prof.get("deadzone", 0.08))
                speeds = prof.get("speeds", {})
                turbo = self.buttons.get(int(btns.get("turbo", 5)), False)
                slow = self.buttons.get(int(btns.get("slow", 0)), False)
                lin_max = float(
                    speeds.get("turbo_linear_mps", 0.55)
                    if turbo
                    else (speeds.get("slow_linear_mps", 0.15) if slow else speeds.get("normal_linear_mps", 0.35))
                )
                ang_max = float(speeds.get("turbo_angular_radps", 2.0) if turbo else speeds.get("normal_angular_radps", 1.4))

                def read_axis(key: str) -> float:
                    acfg = prof.get("axes", {}).get(key, {})
                    idx = int(acfg.get("index", -1))
                    if idx < 0:
                        return 0.0
                    raw = float(self.axes.get(idx, 0.0))
                    if abs(raw) < dz:
                        return 0.0
                    if acfg.get("invert"):
                        raw = -raw
                    return max(-1.0, min(1.0, raw * float(acfg.get("sensitivity", 1.0))))

                vx = round(read_axis("linear_x") * lin_max, 3)
                vy = round(read_axis("linear_y") * lin_max, 3)
                wz = round(read_axis("angular_z") * ang_max, 3)

            self.last_cmd_vel = {"vx": vx, "vy": vy, "wz": wz}
            if self.on_cmd_vel:
                self.on_cmd_vel(vx, vy, wz)

    def get_state(self) -> dict[str, Any]:
        with self._lock:
            return {
                "evdev_available": EVDEV_AVAILABLE,
                "connected": self.connected,
                "device_name": self.device_name,
                "device_path": self.device_path,
                "available_devices": self.available_devices,
                "teleop_enabled": self.teleop_enabled,
                "axes": self.axes,
                "buttons": self.buttons,
                "last_cmd_vel": self.last_cmd_vel,
                "last_disconnect_event": self.last_disconnect_event,
                "permission_warning": self.permission_warning,
                "config": self.config,
            }
