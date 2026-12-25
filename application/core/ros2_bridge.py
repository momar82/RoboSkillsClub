"""Native ROS 2 Humble bridge + CLI introspection with graceful Offline Mode degradation."""
from __future__ import annotations

import base64
import math
import os
import struct
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from deployment.ssh.ssh_client import RobotSSHClient

try:
    import cv2
    import numpy as np

    CV2_AVAILABLE = True
except Exception:
    CV2_AVAILABLE = False

try:
    import rclpy
    from geometry_msgs.msg import PoseStamped, Twist
    from nav_msgs.msg import OccupancyGrid, Odometry
    from rclpy.node import Node
    from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
    from sensor_msgs.msg import BatteryState, Image, Imu, LaserScan, PointCloud2
    from std_msgs.msg import Bool, Float64

    ROS2_NATIVE_AVAILABLE = True
except Exception:
    ROS2_NATIVE_AVAILABLE = False

try:
    from studica_control.srv import SetData

    SETDATA_AVAILABLE = True
except Exception:
    SETDATA_AVAILABLE = False


class ROS2Bridge:
    """Bridges live ROS 2 Humble topics/services to the FastAPI dashboard backend.

    Degrades gracefully when ROS 2 is unavailable or the robot is disconnected.
    """

    def __init__(self, workspace_dir: Path) -> None:
        self.workspace_dir = Path(workspace_dir)
        self.maps_dir = self.workspace_dir / "maps"
        self.maps_dir.mkdir(parents=True, exist_ok=True)

        self._lock = threading.Lock()
        self._running = False
        self._node = None
        self._thread: Optional[threading.Thread] = None
        self._vslam_proc: Optional[subprocess.Popen[str]] = None
        self._motor_abort_event = threading.Event()
        self._dio_pubs: dict[str, Any] = {}
        self._dio_subs: dict[str, Any] = {}
        self._pending_dio_config: Optional[dict[str, Any]] = None
        self._rgb_jpeg: Optional[bytes] = None
        self._depth_jpeg: Optional[bytes] = None
        self._last_rgb_mono: float = 0.0
        self._last_depth_mono: float = 0.0
        self._last_pc_mono: float = 0.0
        self._last_scan_mono: float = 0.0

        self.software_estop_engaged = False
        self.errors: list[dict[str, Any]] = []
        self.telemetry: dict[str, Any] = {
            "ros2_native_available": ROS2_NATIVE_AVAILABLE,
            "ros2_running": False,
            "titan_connected": False,
            "drive_bridge_connected": False,
            "battery": {"voltage": None, "percentage": None, "present": False, "updated_at": None},
            "imu": {"roll_deg": None, "pitch_deg": None, "yaw_deg": None, "updated_at": None},
            "odom": {"x": 0.0, "y": 0.0, "yaw_deg": 0.0, "vx": 0.0, "wz": 0.0, "updated_at": None},
            "dio": {
                "estop_signal_normal": None,  # True=normal, False=Ch 8 triggered
                "estop_latched": False,
                "push_button_pressed": None,
                "red_led": None,
                "green_led": None,
            },
            "dio_channels": {},
            "motors": {
                f"m_{i}": {"encoder": None, "rpm": None, "last_cmd": 0.0} for i in range(4)
            },
            "lidar": {
                "available": False,
                "points_count": 0,
                "min_range": None,
                "hz": 0.0,
                "sectors": {"front": None, "left": None, "right": None, "rear": None},
                "scan_points": [],
                "updated_at": None,
            },
            "camera_rgb": {
                "available": False,
                "width": 0,
                "height": 0,
                "encoding": "",
                "fps": 0.0,
                "updated_at": None,
            },
            "camera_depth": {
                "available": False,
                "width": 0,
                "height": 0,
                "encoding": "",
                "center_m": None,
                "min_m": None,
                "max_m": None,
                "fps": 0.0,
                "updated_at": None,
            },
            "camera_pointcloud": {
                "available": False,
                "points_count": 0,
                "frame_id": "",
                "fps": 0.0,
                "preview_xyz": [],
                "updated_at": None,
            },
            "map": {"available": False, "width": 0, "height": 0, "resolution": 0.05, "origin": [0.0, 0.0], "cells_b64": None, "updated_at": None},
            "vslam_laptop_running": False,
        }

    def record_error(self, component: str, message: str) -> None:
        with self._lock:
            self.errors.append(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "component": component,
                    "message": message,
                    "active": True,
                }
            )
            self.errors = self.errors[-50:]

    def clear_component_errors(self, component: str) -> None:
        with self._lock:
            for e in self.errors:
                if e["component"] == component:
                    e["active"] = False

    def start(self) -> None:
        if self._running or not ROS2_NATIVE_AVAILABLE:
            return
        self._running = True
        self._thread = threading.Thread(target=self._spin_ros, daemon=True, name="rdms-ros2-bridge")
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        self.stop_vslam_laptop()
        if self._thread is not None and self._thread.is_alive() and self._thread is not threading.current_thread():
            self._thread.join(timeout=1.5)
        self._thread = None

    def _spin_ros(self) -> None:
        try:
            if not rclpy.ok():
                rclpy.init(args=None)
            node = rclpy.create_node("rdms_dashboard_bridge")
            self._node = node

            sensor_qos = QoSProfile(depth=5, reliability=ReliabilityPolicy.BEST_EFFORT)
            map_qos = QoSProfile(
                depth=1,
                reliability=ReliabilityPolicy.RELIABLE,
                durability=DurabilityPolicy.TRANSIENT_LOCAL,
            )

            # Publishers
            self._pub_cmd_vel = node.create_publisher(Twist, "/cmd_vel", 10)
            self._pub_sw_estop = node.create_publisher(Bool, "/rdms/software_estop", 10)
            self._pub_estop_reset = node.create_publisher(Bool, "/rdms/estop_reset", 10)
            self._pub_red_led = node.create_publisher(Bool, "/red_led/cmd", 10)
            self._pub_green_led = node.create_publisher(Bool, "/green_led/cmd", 10)
            self._dio_pubs["red_led"] = self._pub_red_led
            self._dio_pubs["green_led"] = self._pub_green_led
            self._pub_goal = node.create_publisher(PoseStamped, "/goal_pose", 10)
            self._pub_motors = [node.create_publisher(Float64, f"/titan0/m_{i}/cmd", 10) for i in range(4)]
            self._cli_titan = node.create_client(SetData, "/titan0/titan_cmd") if SETDATA_AVAILABLE else None

            # Subscribers
            cam_qos = QoSProfile(depth=2, reliability=ReliabilityPolicy.BEST_EFFORT)
            node.create_subscription(BatteryState, "/battery_state", self._on_battery, 10)
            node.create_subscription(Imu, "/imu", self._on_imu, sensor_qos)
            node.create_subscription(Odometry, "/odom", self._on_odom, 10)
            node.create_subscription(LaserScan, "/scan", self._on_scan, sensor_qos)
            node.create_subscription(Image, "/camera/color/image_raw", self._on_rgb_image, cam_qos)
            node.create_subscription(Image, "/camera/depth/image_raw", self._on_depth_image, cam_qos)
            node.create_subscription(PointCloud2, "/camera/depth/points", self._on_pointcloud, cam_qos)
            node.create_subscription(OccupancyGrid, "/map", self._on_map, map_qos)
            node.create_subscription(Bool, "/estop/state", self._on_estop_state, 10)
            node.create_subscription(Bool, "/rdms/estop_latched", self._on_estop_latched, 10)
            node.create_subscription(Bool, "/push_button/state", self._on_push_btn, 10)
            node.create_subscription(Bool, "/red_led/state", self._on_red_led, 10)
            node.create_subscription(Bool, "/green_led/state", self._on_green_led, 10)
            self._dio_subs.update({"estop": True, "push_button": True, "red_led": True, "green_led": True})
            for i in range(4):
                node.create_subscription(Float64, f"/titan0/m_{i}/encoder", lambda m, idx=i: self._on_enc(idx, m), 10)
                node.create_subscription(Float64, f"/titan0/m_{i}/rpm", lambda m, idx=i: self._on_rpm(idx, m), 10)

            with self._lock:
                self.telemetry["ros2_running"] = True

            while self._running and rclpy.ok():
                if self._pending_dio_config is not None:
                    cfg_to_sync = self._pending_dio_config
                    self._pending_dio_config = None
                    self._apply_dio_config_in_ros_thread(node, cfg_to_sync)
                titan_ok = any(p.get_subscription_count() > 0 for p in self._pub_motors)
                bridge_ok = self._pub_cmd_vel.get_subscription_count() > 0
                with self._lock:
                    self.telemetry["titan_connected"] = titan_ok
                    self.telemetry["drive_bridge_connected"] = bridge_ok
                rclpy.spin_once(node, timeout_sec=0.1)
        except Exception as exc:
            self.record_error("ros2_bridge", f"ROS 2 native bridge error: {exc}")
            with self._lock:
                self.telemetry["ros2_running"] = False
        finally:
            node = self._node
            self._node = None
            with self._lock:
                self.telemetry["ros2_running"] = False
            if node is not None:
                try:
                    node.destroy_node()
                except Exception:
                    pass

    def _on_battery(self, msg: Any) -> None:
        with self._lock:
            self.telemetry["battery"] = {
                "voltage": round(float(msg.voltage), 2) if not math.isnan(msg.voltage) else None,
                "percentage": round(float(msg.percentage) * 100.0, 1) if not math.isnan(msg.percentage) else None,
                "present": bool(msg.present),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }

    def _on_imu(self, msg: Any) -> None:
        q = msg.orientation
        sinr = 2.0 * (q.w * q.x + q.y * q.z)
        cosr = 1.0 - 2.0 * (q.x * q.x + q.y * q.y)
        roll = math.degrees(math.atan2(sinr, cosr))
        sinp = max(-1.0, min(1.0, 2.0 * (q.w * q.y - q.z * q.x)))
        pitch = math.degrees(math.asin(sinp))
        siny = 2.0 * (q.w * q.z + q.x * q.y)
        cosy = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
        yaw = math.degrees(math.atan2(siny, cosy))
        with self._lock:
            self.telemetry["imu"] = {
                "roll_deg": round(roll, 2),
                "pitch_deg": round(pitch, 2),
                "yaw_deg": round(yaw, 2),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }

    def _on_odom(self, msg: Any) -> None:
        q = msg.pose.pose.orientation
        yaw = math.degrees(math.atan2(2.0 * (q.w * q.z + q.x * q.y), 1.0 - 2.0 * (q.y * q.y + q.z * q.z)))
        with self._lock:
            self.telemetry["odom"] = {
                "x": round(float(msg.pose.pose.position.x), 3),
                "y": round(float(msg.pose.pose.position.y), 3),
                "yaw_deg": round(yaw, 1),
                "vx": round(float(msg.twist.twist.linear.x), 3),
                "wz": round(float(msg.twist.twist.angular.z), 3),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }

    def _on_scan(self, msg: Any) -> None:
        now_m = time.monotonic()
        dt = now_m - self._last_scan_mono if self._last_scan_mono > 0 else 0.0
        self._last_scan_mono = now_m
        hz = round(1.0 / dt, 1) if dt > 0.01 else 0.0

        pts: list[list[float]] = []
        min_r = 999.0
        sec_f = sec_l = sec_r = sec_b = 999.0
        total = len(msg.ranges)
        step = max(1, total // 240)
        for idx in range(0, total):
            r = msg.ranges[idx]
            if msg.range_min < r < msg.range_max and math.isfinite(r):
                ang = msg.angle_min + idx * msg.angle_increment
                deg = math.degrees(ang)
                if deg > 180.0:
                    deg -= 360.0
                elif deg < -180.0:
                    deg += 360.0
                if r < min_r:
                    min_r = r
                if -30.0 <= deg <= 30.0:
                    sec_f = min(sec_f, r)
                elif 30.0 < deg <= 120.0:
                    sec_l = min(sec_l, r)
                elif -120.0 <= deg < -30.0:
                    sec_r = min(sec_r, r)
                else:
                    sec_b = min(sec_b, r)
                if idx % step == 0:
                    pts.append([round(r * math.cos(ang), 3), round(r * math.sin(ang), 3)])
        with self._lock:
            self.telemetry["lidar"] = {
                "available": True,
                "points_count": total,
                "min_range": round(min_r, 3) if min_r < 999.0 else None,
                "hz": hz,
                "sectors": {
                    "front": round(sec_f, 2) if sec_f < 999.0 else None,
                    "left": round(sec_l, 2) if sec_l < 999.0 else None,
                    "right": round(sec_r, 2) if sec_r < 999.0 else None,
                    "rear": round(sec_b, 2) if sec_b < 999.0 else None,
                },
                "scan_points": pts,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }

    def _on_rgb_image(self, msg: Any) -> None:
        if not CV2_AVAILABLE:
            return
        now_m = time.monotonic()
        dt = now_m - self._last_rgb_mono if self._last_rgb_mono > 0 else 0.0
        if dt > 0 and dt < 0.11:  # Throttle encoding to ~9 FPS to stay lightweight
            return
        self._last_rgb_mono = now_m
        fps = round(1.0 / dt, 1) if dt > 0.01 else 0.0
        try:
            h, w = int(msg.height), int(msg.width)
            enc = str(msg.encoding).lower()
            raw = np.frombuffer(msg.data, dtype=np.uint8)
            if enc == "rgb8":
                img = cv2.cvtColor(raw.reshape((h, w, 3)), cv2.COLOR_RGB2BGR)
            elif enc == "bgr8":
                img = raw.reshape((h, w, 3))
            elif enc == "rgba8":
                img = cv2.cvtColor(raw.reshape((h, w, 4)), cv2.COLOR_RGBA2BGR)
            elif enc == "bgra8":
                img = cv2.cvtColor(raw.reshape((h, w, 4)), cv2.COLOR_BGRA2BGR)
            elif enc == "mono8":
                img = cv2.cvtColor(raw.reshape((h, w)), cv2.COLOR_GRAY2BGR)
            elif enc in {"yuyv", "yuv422_yuy2"}:
                img = cv2.cvtColor(raw.reshape((h, w, 2)), cv2.COLOR_YUV2BGR_YUY2)
            else:
                return
            if w > 480:
                nh = int(h * 480 / w)
                img = cv2.resize(img, (480, nh), interpolation=cv2.INTER_AREA)
            ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 76])
            if ok:
                with self._lock:
                    self._rgb_jpeg = buf.tobytes()
                    self.telemetry["camera_rgb"] = {
                        "available": True,
                        "width": w,
                        "height": h,
                        "encoding": enc,
                        "fps": fps,
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                    }
        except Exception:
            pass

    def _on_depth_image(self, msg: Any) -> None:
        if not CV2_AVAILABLE:
            return
        now_m = time.monotonic()
        dt = now_m - self._last_depth_mono if self._last_depth_mono > 0 else 0.0
        if dt > 0 and dt < 0.11:
            return
        self._last_depth_mono = now_m
        fps = round(1.0 / dt, 1) if dt > 0.01 else 0.0
        try:
            h, w = int(msg.height), int(msg.width)
            enc = str(msg.encoding).lower()
            if enc in {"16uc1", "mono16"}:
                depth_mm = np.frombuffer(msg.data, dtype=np.uint16).reshape((h, w))
                depth_m = depth_mm.astype(np.float32) * 0.001
            elif enc == "32fc1":
                depth_m = np.frombuffer(msg.data, dtype=np.float32).reshape((h, w))
            else:
                return

            valid = np.isfinite(depth_m) & (depth_m > 0.15) & (depth_m < 6.0)
            min_m = round(float(np.min(depth_m[valid])), 2) if np.any(valid) else None
            max_m = round(float(np.max(depth_m[valid])), 2) if np.any(valid) else None

            cy, cx = h // 2, w // 2
            roi = depth_m[max(0, cy - 8) : min(h, cy + 8), max(0, cx - 8) : min(w, cx + 8)]
            roi_valid = roi[np.isfinite(roi) & (roi > 0.15) & (roi < 6.0)]
            center_m = round(float(np.median(roi_valid)), 2) if roi_valid.size > 0 else None

            # False-color depth heatmap (0.2m = warm red/orange -> 4.0m = cool blue)
            clipped = np.clip(depth_m, 0.2, 4.0)
            norm = ((1.0 - (clipped - 0.2) / 3.8) * 255.0).astype(np.uint8)
            color = cv2.applyColorMap(norm, cv2.COLORMAP_TURBO)
            color[~valid] = (24, 32, 44)  # Dark slate for out-of-range/no-return pixels

            if w > 480:
                nh = int(h * 480 / w)
                color = cv2.resize(color, (480, nh), interpolation=cv2.INTER_NEAREST)
            ch_h, ch_w = color.shape[:2]
            ccx, ccy = ch_w // 2, ch_h // 2
            cv2.drawMarker(color, (ccx, ccy), (255, 255, 255), cv2.MARKER_CROSS, 18, 2)
            label = f"{center_m:.2f} m" if center_m is not None else "-- m"
            cv2.putText(color, label, (ccx + 12, ccy - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2, cv2.LINE_AA)

            ok, buf = cv2.imencode(".jpg", color, [int(cv2.IMWRITE_JPEG_QUALITY), 78])
            if ok:
                with self._lock:
                    self._depth_jpeg = buf.tobytes()
                    self.telemetry["camera_depth"] = {
                        "available": True,
                        "width": w,
                        "height": h,
                        "encoding": enc,
                        "center_m": center_m,
                        "min_m": min_m,
                        "max_m": max_m,
                        "fps": fps,
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                    }
        except Exception:
            pass

    def _on_pointcloud(self, msg: Any) -> None:
        now_m = time.monotonic()
        dt = now_m - self._last_pc_mono if self._last_pc_mono > 0 else 0.0
        if dt > 0 and dt < 0.25:  # 4 Hz 3D preview is plenty for browser canvas
            return
        self._last_pc_mono = now_m
        fps = round(1.0 / dt, 1) if dt > 0.01 else 0.0
        try:
            total = int(msg.width) * int(msg.height)
            pstep = int(msg.point_step)
            offsets = {f.name: int(f.offset) for f in msg.fields}
            preview: list[list[float]] = []
            if total > 0 and pstep >= 12 and {"x", "y", "z"}.issubset(offsets):
                ox, oy, oz = offsets["x"], offsets["y"], offsets["z"]
                stride = max(1, total // 550)
                data = msg.data
                for idx in range(0, total, stride):
                    base = idx * pstep
                    if base + max(ox, oy, oz) + 4 > len(data):
                        break
                    x = struct.unpack_from("<f", data, base + ox)[0]
                    y = struct.unpack_from("<f", data, base + oy)[0]
                    z = struct.unpack_from("<f", data, base + oz)[0]
                    if math.isfinite(x) and math.isfinite(y) and math.isfinite(z) and 0.15 < z < 5.0:
                        preview.append([round(x, 3), round(y, 3), round(z, 3)])
            with self._lock:
                self.telemetry["camera_pointcloud"] = {
                    "available": total > 0,
                    "points_count": total,
                    "frame_id": str(msg.header.frame_id),
                    "fps": fps,
                    "preview_xyz": preview,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
        except Exception:
            pass

    def get_camera_jpeg(self, stream: str) -> Optional[bytes]:
        with self._lock:
            if stream == "rgb":
                return self._rgb_jpeg
            if stream == "depth":
                return self._depth_jpeg
            return None

    def _on_map(self, msg: Any) -> None:
        w, h = int(msg.info.width), int(msg.info.height)
        raw = bytes((c if 0 <= c <= 100 else 255) for c in msg.data[: w * h])
        with self._lock:
            self.telemetry["map"] = {
                "available": w > 0 and h > 0,
                "width": w,
                "height": h,
                "resolution": round(float(msg.info.resolution), 4),
                "origin": [round(float(msg.info.origin.position.x), 3), round(float(msg.info.origin.position.y), 3)],
                "cells_b64": base64.b64encode(raw).decode("ascii"),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }

    def sync_dio_config(self, hardware_io: dict[str, Any]) -> None:
        """Schedule dynamic ROS 2 pub/sub creation for all enabled VMX DIO pins in hardware_io.yaml."""
        self._pending_dio_config = hardware_io

    def _apply_dio_config_in_ros_thread(self, node: Any, hardware_io: dict[str, Any]) -> None:
        for name, cfg in (hardware_io.get("digital_outputs") or {}).items():
            if not (cfg.get("installed") and cfg.get("enabled") and cfg.get("vmx_channel") is not None):
                continue
            if name not in self._dio_pubs:
                self._dio_pubs[name] = node.create_publisher(Bool, f"/{name}/cmd", 10)
            if name not in self._dio_subs:
                self._dio_subs[name] = node.create_subscription(
                    Bool, f"/{name}/state", lambda m, pin_name=name: self._on_generic_dio(pin_name, m), 10
                )
        for name, cfg in (hardware_io.get("digital_inputs") or {}).items():
            if not (cfg.get("installed") and cfg.get("enabled") and cfg.get("vmx_channel") is not None):
                continue
            if name not in self._dio_subs:
                self._dio_subs[name] = node.create_subscription(
                    Bool, f"/{name}/state", lambda m, pin_name=name: self._on_generic_dio(pin_name, m), 10
                )

    def _on_generic_dio(self, name: str, msg: Any) -> None:
        val = bool(msg.data)
        with self._lock:
            self.telemetry["dio_channels"][name] = {
                "state": val,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
            self.telemetry["dio"][name] = val

    def _on_estop_state(self, msg: Any) -> None:
        val = bool(msg.data)
        with self._lock:
            self.telemetry["dio"]["estop_signal_normal"] = val
            self.telemetry["dio_channels"]["estop"] = {
                "state": val,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
            if not val:
                self.telemetry["dio"]["estop_latched"] = True

    def _on_estop_latched(self, msg: Any) -> None:
        with self._lock:
            self.telemetry["dio"]["estop_latched"] = bool(msg.data)

    def _on_push_btn(self, msg: Any) -> None:
        val = bool(msg.data)
        with self._lock:
            self.telemetry["dio"]["push_button_pressed"] = not val
            self.telemetry["dio_channels"]["push_button"] = {
                "state": val,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }

    def _on_red_led(self, msg: Any) -> None:
        val = bool(msg.data)
        with self._lock:
            self.telemetry["dio"]["red_led"] = val
            self.telemetry["dio_channels"]["red_led"] = {
                "state": val,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }

    def _on_green_led(self, msg: Any) -> None:
        val = bool(msg.data)
        with self._lock:
            self.telemetry["dio"]["green_led"] = val
            self.telemetry["dio_channels"]["green_led"] = {
                "state": val,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }

    def _on_enc(self, idx: int, msg: Any) -> None:
        with self._lock:
            self.telemetry["motors"][f"m_{idx}"]["encoder"] = round(float(msg.data), 4)

    def _on_rpm(self, idx: int, msg: Any) -> None:
        with self._lock:
            self.telemetry["motors"][f"m_{idx}"]["rpm"] = round(float(msg.data), 2)

    def publish_cmd_vel(self, vx: float, vy: float, wz: float) -> dict[str, Any]:
        if self.software_estop_engaged or self.telemetry["dio"].get("estop_latched"):
            vx = vy = wz = 0.0
        if self._node is None:
            return {"ok": False, "error": "ROS 2 bridge not active (offline mode)."}
        msg = Twist()
        msg.linear.x = float(vx)
        msg.linear.y = float(vy)
        msg.angular.z = float(wz)
        self._pub_cmd_vel.publish(msg)
        return {"ok": True, "vx": vx, "vy": vy, "wz": wz}

    def trigger_estop(self, reason: str = "Operator button", ssh_client: Optional[RobotSSHClient] = None) -> dict[str, Any]:
        """Engage software-interlocked E-Stop (stops cmd_vel, zeroes Titan, calls Titan disable)."""
        self.software_estop_engaged = True
        with self._lock:
            self.telemetry["dio"]["estop_latched"] = True
        ros_sent = False
        if self._node is not None:
            try:
                self._pub_sw_estop.publish(Bool(data=True))
                self._pub_cmd_vel.publish(Twist())
                for pub in self._pub_motors:
                    pub.publish(Float64(data=0.0))
                if self._cli_titan and self._cli_titan.service_is_ready():
                    req = SetData.Request()
                    req.params = "disable"
                    self._cli_titan.call_async(req)
                ros_sent = True
            except Exception as exc:
                self.record_error("estop", str(exc))

        ssh_sent = False
        if ssh_client is not None:
            res = ssh_client.run("bash ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh estop", timeout=8.0)
            ssh_sent = res.exit_code == 0

        self.record_error("estop", f"Software-Interlocked E-Stop engaged ({reason})")
        return {
            "ok": True,
            "estop_engaged": True,
            "reason": reason,
            "ros_command_sent": ros_sent,
            "ssh_fallback_sent": ssh_sent,
            "safety_notice": "Software-interlocked stop (Ch 8 is signal-only; not a certified hardware power cutoff).",
        }

    def reset_estop(self) -> dict[str, Any]:
        if self.telemetry["dio"].get("estop_signal_normal") is False:
            return {"ok": False, "error": "Cannot reset: VMX DIO Ch 8 physical E-Stop button is still pressed."}
        self.software_estop_engaged = False
        with self._lock:
            self.telemetry["dio"]["estop_latched"] = False
        if self._node is not None:
            self._pub_sw_estop.publish(Bool(data=False))
            self._pub_estop_reset.publish(Bool(data=True))
            if self._cli_titan and self._cli_titan.service_is_ready():
                req = SetData.Request()
                req.params = "enable"
                self._cli_titan.call_async(req)
        self.clear_component_errors("estop")
        return {"ok": True, "estop_engaged": False}

    def reset_encoders(self) -> dict[str, Any]:
        if self._node is None or not self._cli_titan:
            return {"ok": False, "error": "ROS 2 / studica_control SetData service unavailable."}
        if not self._cli_titan.service_is_ready():
            return {"ok": False, "error": "Titan service (/titan0/titan_cmd) not ready — click Start Robot Core first."}
        for ch in range(4):
            req = SetData.Request()
            req.params = "reset_encoder"
            req.initparams.n_encoder = ch
            self._cli_titan.call_async(req)
        return {"ok": True, "message": "Reset all 4 Titan encoder counters to 0.0."}

    def test_motor_channel(
        self,
        channel: int,
        speed: float,
        duration_sec: float,
        confirm_wheels_elevated: bool,
    ) -> dict[str, Any]:
        if not confirm_wheels_elevated:
            return {"ok": False, "error": "Safety check failed: operator must confirm robot wheels are elevated."}
        if self.software_estop_engaged or self.telemetry["dio"].get("estop_latched"):
            return {"ok": False, "error": "Blocked by active E-Stop interlock."}
        if channel not in {0, 1, 2, 3}:
            return {"ok": False, "error": "Invalid Titan channel (must be 0..3)."}
        if self._node is None:
            return {"ok": False, "error": "ROS 2 bridge not running; connect robot and start studica_control first."}

        pub = self._pub_motors[channel]
        if pub.get_subscription_count() == 0:
            return {
                "ok": False,
                "error": (
                    f"Robot Titan driver (/titan0/m_{channel}/cmd) has 0 active subscribers! "
                    "Click 'Start Robot Core' first and verify CycloneDDS connection."
                ),
            }

        clamped_speed = max(-0.6, min(0.6, float(speed)))
        clamped_dur = max(0.1, min(3.0, float(duration_sec)))
        self._motor_abort_event.clear()

        def _pulse() -> None:
            end_t = time.monotonic() + clamped_dur
            while time.monotonic() < end_t:
                if self._motor_abort_event.is_set() or self.software_estop_engaged or self.telemetry["dio"].get("estop_latched"):
                    break
                pub.publish(Float64(data=clamped_speed))
                with self._lock:
                    self.telemetry["motors"][f"m_{channel}"]["last_cmd"] = clamped_speed
                time.sleep(0.05)  # 20 Hz sustained pulse
            for _ in range(3):
                pub.publish(Float64(data=0.0))
                time.sleep(0.02)
            with self._lock:
                self.telemetry["motors"][f"m_{channel}"]["last_cmd"] = 0.0

        threading.Thread(target=_pulse, daemon=True, name=f"rdms-motor-test-m{channel}").start()
        return {"ok": True, "channel": channel, "speed": clamped_speed, "duration_sec": clamped_dur}

    def stop_all_motors(self) -> dict[str, Any]:
        self._motor_abort_event.set()
        if self._node is None:
            return {"ok": False, "error": "ROS 2 bridge offline."}
        self._pub_cmd_vel.publish(Twist())
        for i, pub in enumerate(self._pub_motors):
            pub.publish(Float64(data=0.0))
            with self._lock:
                self.telemetry["motors"][f"m_{i}"]["last_cmd"] = 0.0
        return {"ok": True, "message": "Zero command published to all Titan channels."}

    def set_dio_output(self, name: str, value: bool, action: str = "set") -> dict[str, Any]:
        if self._node is None:
            return {"ok": False, "error": "ROS 2 bridge offline; cannot command VMX DIO."}

        pub = self._dio_pubs.get(name)
        if pub is None:
            # Lazily create publisher for custom user-configured DIO outputs
            pub = self._node.create_publisher(Bool, f"/{name}/cmd", 10)
            self._dio_pubs[name] = pub
            time.sleep(0.25)  # Brief CycloneDDS discovery window for new topic

        if pub.get_subscription_count() == 0:
            return {
                "ok": False,
                "error": (
                    f"VMX DIO output '/{name}/cmd' has 0 active subscribers on the robot! "
                    "Click 'Save & Apply GPIO to Robot' or 'Start Robot Core' first."
                ),
            }

        if action == "toggle":
            cur = self.telemetry["dio_channels"].get(name, {}).get("state")
            if cur is None:
                cur = self.telemetry["dio"].get(name, False)
            target_val = not bool(cur)
            pub.publish(Bool(data=target_val))
            return {"ok": True, "name": name, "value": target_val, "action": "toggle"}

        if action == "pulse":
            def _dio_pulse() -> None:
                pub.publish(Bool(data=True))
                time.sleep(1.0)
                pub.publish(Bool(data=False))

            threading.Thread(target=_dio_pulse, daemon=True, name=f"rdms-dio-pulse-{name}").start()
            return {"ok": True, "name": name, "value": True, "action": "pulse", "duration_sec": 1.0}

        pub.publish(Bool(data=bool(value)))
        return {"ok": True, "name": name, "value": bool(value), "action": "set"}

    def send_nav_goal(self, x: float, y: float, yaw_deg: float, confirmed: bool) -> dict[str, Any]:
        if not confirmed:
            return {"ok": False, "error": "Explicit operator confirmation required before autonomous motion."}
        if self.software_estop_engaged or self.telemetry["dio"].get("estop_latched"):
            return {"ok": False, "error": "Cannot send navigation goal while E-Stop is engaged."}
        if self._node is None:
            return {"ok": False, "error": "ROS 2 bridge offline."}
        yaw = math.radians(float(yaw_deg))
        msg = PoseStamped()
        msg.header.frame_id = "map"
        msg.header.stamp = self._node.get_clock().now().to_msg()
        msg.pose.position.x = float(x)
        msg.pose.position.y = float(y)
        msg.pose.orientation.z = math.sin(yaw / 2.0)
        msg.pose.orientation.w = math.cos(yaw / 2.0)
        self._pub_goal.publish(msg)
        return {"ok": True, "goal": {"x": x, "y": y, "yaw_deg": yaw_deg}}

    def _ros2_cli(self, subcmd: str, timeout: float = 5.0) -> tuple[bool, str]:
        if not Path("/opt/ros/humble/setup.bash").is_file():
            return False, "ROS 2 Humble not installed on this host."
        cyclone = os.environ.get("CYCLONEDDS_URI", "")
        if not cyclone:
            gen = self.workspace_dir / "config/generated/cyclonedds.xml"
            if gen.is_file():
                cyclone = f"file://{gen}"
            elif Path(os.path.expanduser("~/cyclonedds.xml")).is_file():
                cyclone = f"file://{os.path.expanduser('~/cyclonedds.xml')}"
        full = (
            "source /opt/ros/humble/setup.bash && "
            "export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp && "
            f"export ROS_DOMAIN_ID={os.environ.get('ROS_DOMAIN_ID', '0')} && "
            + (f"export CYCLONEDDS_URI='{cyclone}' && " if cyclone else "")
            + f"timeout {int(timeout)} ros2 {subcmd}"
        )
        try:
            r = subprocess.run(["bash", "-c", full], capture_output=True, text=True, timeout=timeout + 2)
            return r.returncode == 0, (r.stdout.strip() or r.stderr.strip())
        except Exception as exc:
            return False, str(exc)

    def get_ros2_graph(self) -> dict[str, Any]:
        ok_n, nodes = self._ros2_cli("node list")
        ok_t, topics = self._ros2_cli("topic list -t")
        ok_s, services = self._ros2_cli("service list")
        ok_a, actions = self._ros2_cli("action list")
        return {
            "ros2_available": Path("/opt/ros/humble/setup.bash").is_file(),
            "nodes": [ln for ln in nodes.splitlines() if ln.strip()] if ok_n else [],
            "topics": [ln for ln in topics.splitlines() if ln.strip()] if ok_t else [],
            "services": [ln for ln in services.splitlines() if ln.strip()] if ok_s else [],
            "actions": [ln for ln in actions.splitlines() if ln.strip()] if ok_a else [],
        }

    def list_slam_vslam_packages(self) -> dict[str, list[str]]:
        ok, out = self._ros2_cli("pkg list")
        pkgs = set(out.splitlines()) if ok else set()
        return {
            "slam_packages": sorted(p for p in ["slam_toolbox", "cartographer_ros", "nav2_amcl", "nav2_bringup"] if p in pkgs),
            "vslam_packages": sorted(p for p in ["rtabmap_slam", "rtabmap_odom", "rtabmap_viz", "rtabmap_ros"] if p in pkgs),
            "driver_packages": sorted(p for p in ["studica_control", "ydlidar_ros2_driver", "orbbec_camera", "usb_cam", "cv_bridge"] if p in pkgs),
        }

    def list_saved_maps(self) -> list[dict[str, Any]]:
        maps: list[dict[str, Any]] = []
        for yml in sorted(self.maps_dir.glob("*.yaml")):
            stat = yml.stat()
            pgm = yml.with_suffix(".pgm")
            maps.append(
                {
                    "name": yml.stem,
                    "yaml_path": str(yml),
                    "pgm_exists": pgm.is_file(),
                    "size_kb": round((stat.st_size + (pgm.stat().st_size if pgm.is_file() else 0)) / 1024.0, 1),
                    "modified_utc": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
                }
            )
        return maps

    def save_map(self, map_name: str) -> dict[str, Any]:
        safe_name = "".join(c for c in map_name if c.isalnum() or c in "-_")
        if not safe_name:
            return {"ok": False, "error": "Map name must contain alphanumeric characters."}
        out_prefix = self.maps_dir / safe_name
        ok, out = self._ros2_cli(f"run nav2_map_server map_saver_cli -f '{out_prefix}'", timeout=12.0)
        return {"ok": ok, "map_name": safe_name, "path": str(out_prefix), "output": out}

    def start_vslam_laptop(self) -> dict[str, Any]:
        if self._vslam_proc and self._vslam_proc.poll() is None:
            return {"ok": True, "message": "Offloaded RTAB-Map VSLAM is already running on laptop."}
        if not Path("/opt/ros/humble/setup.bash").is_file():
            return {"ok": False, "error": "ROS 2 Humble not installed on laptop."}
        cmd = (
            "source /opt/ros/humble/setup.bash && "
            "export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp && "
            f"ros2 launch rtabmap_launch rtabmap.launch.py rgb_topic:=/camera/color/image_raw "
            f"depth_topic:=/camera/depth/image_raw camera_info_topic:=/camera/color/camera_info "
            f"frame_id:=base_link approx_sync:=true database_path:='{self.maps_dir}/rtabmap_vslam.db' rtabmap_viz:=false"
        )
        log_file = (self.workspace_dir / "logs/vslam_laptop.log").open("w", encoding="utf-8")
        self._vslam_proc = subprocess.Popen(["bash", "-c", cmd], stdout=log_file, stderr=subprocess.STDOUT, text=True)
        with self._lock:
            self.telemetry["vslam_laptop_running"] = True
        return {"ok": True, "pid": self._vslam_proc.pid, "message": "Started offloaded RTAB-Map VSLAM on student laptop."}

    def stop_vslam_laptop(self) -> dict[str, Any]:
        if self._vslam_proc and self._vslam_proc.poll() is None:
            self._vslam_proc.terminate()
            try:
                self._vslam_proc.wait(timeout=4)
            except Exception:
                self._vslam_proc.kill()
        self._vslam_proc = None
        with self._lock:
            self.telemetry["vslam_laptop_running"] = False
        return {"ok": True, "message": "Stopped offloaded RTAB-Map VSLAM."}

    def get_snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                **self.telemetry,
                "software_estop_engaged": self.software_estop_engaged,
                "active_errors": [e for e in self.errors if e["active"]],
                "recent_errors": self.errors[-15:],
            }
