#!/usr/bin/env python3
"""RDMS Multi-Drive Kinematics, Odometry & Software-Interlocked E-Stop Bridge (ROS 2 Humble).

Supports all 4 drive configurations defined in mechanical.yaml:
  - 2wd_diff
  - 4wd_diff
  - 4wd_mecanum
  - 3wd_omni

Safety Interlock (VMX DIO Ch 8 Signal-Only E-Stop):
  - Subscribes to /estop/state (std_msgs/Bool, active-low: False = triggered).
  - Subscribes to /rdms/software_estop (std_msgs/Bool, True = engaged).
  - On E-Stop trigger or cmd_vel watchdog timeout:
      * Immediately outputs zero duty to all 4 Titan channels (/titan0/m_{0..3}/cmd).
      * Calls /titan0/titan_cmd with params="disable" when E-Stop is active.
      * Sets Red LED ON (/red_led/cmd=True) and Green LED OFF (/green_led/cmd=False).
  - Motors remain latched OFF until E-Stop clears AND explicit reset is received.
"""
from __future__ import annotations

import math
import os
import time
from pathlib import Path

import rclpy
import tf2_ros
import yaml
from geometry_msgs.msg import TransformStamped, Twist
from nav_msgs.msg import Odometry
from rclpy.node import Node
from sensor_msgs.msg import Imu
from std_msgs.msg import Bool, Float64

try:
    from studica_control.srv import SetData

    SETDATA_AVAILABLE = True
except ImportError:
    SETDATA_AVAILABLE = False


class RDMSDriveBridge(Node):
    def __init__(self, mechanical_path: Path) -> None:
        super().__init__("rdms_drive_bridge")
        with mechanical_path.open("r", encoding="utf-8") as fh:
            self.mech = yaml.safe_load(fh)

        self.drive_type: str = self.mech["drive_type"]
        self.geom = self.mech["drive_geometry"][self.drive_type]
        self.limits = self.mech["drivetrain"]["limits"]
        self.wheel_radius = float(self.mech["drivetrain"]["wheel_radius_m"])
        self.max_speed = float(self.limits.get("max_linear_speed_mps", 0.55))
        self.min_start_duty = float(self.limits.get("min_start_duty", 0.16))
        self.accel_limit = float(self.limits.get("accel_duty_per_sec", 2.50))
        self.decel_limit = float(self.limits.get("decel_duty_per_sec", 3.50))
        self.cmd_timeout = float(self.limits.get("cmd_vel_timeout_sec", 0.50))

        # Safety interlock state (latched until explicit reset)
        self.hw_estop_active = False
        self.sw_estop_active = False
        self.estop_latched = False
        self.titan_enabled = False

        # Titan service client
        self.cli_titan = self.create_client(SetData, "/titan0/titan_cmd") if SETDATA_AVAILABLE else None

        # Publishers
        self.pub_motors = [self.create_publisher(Float64, f"/titan0/m_{i}/cmd", 10) for i in range(4)]
        self.pub_odom = self.create_publisher(Odometry, "/odom", 10)
        self.pub_estop_status = self.create_publisher(Bool, "/rdms/estop_latched", 10)
        self.pub_red_led = self.create_publisher(Bool, "/red_led/cmd", 10)
        self.pub_green_led = self.create_publisher(Bool, "/green_led/cmd", 10)
        self.tf_broadcaster = tf2_ros.TransformBroadcaster(self)

        # Subscribers
        self.create_subscription(Twist, "/cmd_vel", self._on_cmd_vel, 10)
        self.create_subscription(Bool, "/estop/state", self._on_hw_estop, 10)
        self.create_subscription(Bool, "/rdms/software_estop", self._on_sw_estop, 10)
        self.create_subscription(Bool, "/rdms/estop_reset", self._on_estop_reset, 10)
        self.create_subscription(Imu, "/imu", self._on_imu, 10)

        self.enc_dist = [0.0, 0.0, 0.0, 0.0]
        self.prev_enc_dist = [None, None, None, None]
        for i in range(4):
            self.create_subscription(Float64, f"/titan0/m_{i}/encoder", lambda msg, idx=i: self._on_enc(idx, msg), 10)

        self.target_vx = 0.0
        self.target_vy = 0.0
        self.target_wz = 0.0
        self.last_cmd_ts = 0.0
        self.drive_active = False
        self.cur_duties = [0.0, 0.0, 0.0, 0.0]

        self.x = 0.0
        self.y = 0.0
        self.theta = 0.0
        self.imu_yaw = None
        self.last_loop_ts = time.monotonic()

        self.create_timer(1.0 / 30.0, self._control_loop)
        self.get_logger().info(f"RDMSDriveBridge ready (drive_type={self.drive_type}, safety interlock active)")

    def _call_titan(self, command: str) -> None:
        if not self.cli_titan or not self.cli_titan.service_is_ready():
            return
        req = SetData.Request()
        req.params = command
        self.cli_titan.call_async(req)

    def _trigger_estop(self, reason: str) -> None:
        if not self.estop_latched:
            self.get_logger().error(f"SAFETY INTERLOCK TRIGGERED ({reason}): disabling Titan & zeroing motors")
        self.estop_latched = True
        self.target_vx = self.target_vy = self.target_wz = 0.0
        self.cur_duties = [0.0, 0.0, 0.0, 0.0]
        for pub in self.pub_motors:
            pub.publish(Float64(data=0.0))
        self._call_titan("disable")
        self.titan_enabled = False
        self.pub_red_led.publish(Bool(data=True))
        self.pub_green_led.publish(Bool(data=False))

    def _on_hw_estop(self, msg: Bool) -> None:
        # Ch 8 active-low: False = E-Stop pressed
        self.hw_estop_active = not bool(msg.data)
        if self.hw_estop_active:
            self._trigger_estop("VMX DIO Ch 8 signal active")

    def _on_sw_estop(self, msg: Bool) -> None:
        self.sw_estop_active = bool(msg.data)
        if self.sw_estop_active:
            self._trigger_estop("Dashboard software E-Stop")

    def _on_estop_reset(self, msg: Bool) -> None:
        if bool(msg.data) and not self.hw_estop_active:
            self.sw_estop_active = False
            self.estop_latched = False
            self._call_titan("enable")
            self.titan_enabled = True
            self.pub_red_led.publish(Bool(data=False))
            self.pub_green_led.publish(Bool(data=True))
            self.get_logger().info("E-Stop latch cleared & Titan re-enabled by operator reset.")

    def _on_cmd_vel(self, msg: Twist) -> None:
        if self.estop_latched or self.hw_estop_active or self.sw_estop_active:
            return
        self.target_vx = float(msg.linear.x)
        self.target_vy = float(msg.linear.y)
        self.target_wz = float(msg.angular.z)
        self.last_cmd_ts = time.monotonic()
        self.drive_active = True

    def _on_enc(self, idx: int, msg: Float64) -> None:
        self.enc_dist[idx] = float(msg.data)

    def _on_imu(self, msg: Imu) -> None:
        q = msg.orientation
        siny = 2.0 * (q.w * q.z + q.x * q.y)
        cosy = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
        self.imu_yaw = math.atan2(siny, cosy)

    def _vel_to_wheel_duties(self, vx: float, vy: float, wz: float) -> list[float]:
        duties = [0.0, 0.0, 0.0, 0.0]
        wheels = self.geom.get("wheels", {})
        if self.drive_type == "2wd_diff":
            tw = float(self.geom["track_width_m"])
            vl = vx - wz * tw / 2.0
            vr = vx + wz * tw / 2.0
            duties[int(wheels["left"]["motor_channel"])] = vl / self.max_speed
            duties[int(wheels["right"]["motor_channel"])] = vr / self.max_speed
        elif self.drive_type == "4wd_diff":
            tw = float(self.geom["track_width_m"])
            vl = (vx - wz * tw / 2.0) / self.max_speed
            vr = (vx + wz * tw / 2.0) / self.max_speed
            for key in ("front_left", "rear_left"):
                duties[int(wheels[key]["motor_channel"])] = vl
            for key in ("front_right", "rear_right"):
                duties[int(wheels[key]["motor_channel"])] = vr
        elif self.drive_type == "4wd_mecanum":
            k = (float(self.geom["track_width_m"]) + float(self.geom["wheelbase_m"])) / 2.0
            duties[int(wheels["front_left"]["motor_channel"])] = (vx - vy - wz * k) / self.max_speed
            duties[int(wheels["front_right"]["motor_channel"])] = (vx + vy + wz * k) / self.max_speed
            duties[int(wheels["rear_left"]["motor_channel"])] = (vx + vy - wz * k) / self.max_speed
            duties[int(wheels["rear_right"]["motor_channel"])] = (vx - vy + wz * k) / self.max_speed
        elif self.drive_type == "3wd_omni":
            r = float(self.geom["wheel_radius_from_center_m"])
            for wcfg in wheels.values():
                ang = math.radians(float(wcfg["angle_deg"]))
                vw = -math.sin(ang) * vx + math.cos(ang) * vy + r * wz
                duties[int(wcfg["motor_channel"])] = vw / self.max_speed
        return [max(-1.0, min(1.0, d)) for d in duties]

    def _control_loop(self) -> None:
        now = time.monotonic()
        dt = max(1e-3, min(0.2, now - self.last_loop_ts))
        self.last_loop_ts = now

        self.pub_estop_status.publish(Bool(data=self.estop_latched))

        if self.estop_latched or self.hw_estop_active or self.sw_estop_active:
            self.drive_active = False
            for pub in self.pub_motors:
                pub.publish(Float64(data=0.0))
        elif self.drive_active:
            timed_out = (now - self.last_cmd_ts) > self.cmd_timeout
            if timed_out:
                self.target_vx = self.target_vy = self.target_wz = 0.0

            target_duties = self._vel_to_wheel_duties(self.target_vx, self.target_vy, self.target_wz)
            any_nonzero = False
            for i in range(4):
                td = target_duties[i]
                if abs(td) > 0.01 and abs(td) < self.min_start_duty:
                    td = math.copysign(self.min_start_duty, td)
                diff = td - self.cur_duties[i]
                max_step = (self.accel_limit if abs(td) > abs(self.cur_duties[i]) else self.decel_limit) * dt
                if abs(diff) > max_step:
                    self.cur_duties[i] += math.copysign(max_step, diff)
                else:
                    self.cur_duties[i] = td
                if abs(self.cur_duties[i]) > 1e-4:
                    any_nonzero = True
                self.pub_motors[i].publish(Float64(data=self.cur_duties[i]))

            # Once /cmd_vel times out and all wheels have ramped smoothly to 0.0,
            # release /titan0/m_*/cmd so single-motor bench tests are never overwritten!
            if timed_out and not any_nonzero:
                self.drive_active = False

        # Odometry integration (2WD/4WD diff primary; extendable for holonomic)
        self._update_odometry(dt)

    def _update_odometry(self, dt: float) -> None:
        wheels = self.geom.get("wheels", {})
        if self.drive_type in {"2wd_diff", "4wd_diff"}:
            l_key = "left" if "left" in wheels else "front_left"
            r_key = "right" if "right" in wheels else "front_right"
            lc, rc = int(wheels[l_key]["motor_channel"]), int(wheels[r_key]["motor_channel"])
            dl = 0.0 if self.prev_enc_dist[lc] is None else (self.enc_dist[lc] - self.prev_enc_dist[lc])
            dr = 0.0 if self.prev_enc_dist[rc] is None else (self.enc_dist[rc] - self.prev_enc_dist[rc])
            self.prev_enc_dist[lc] = self.enc_dist[lc]
            self.prev_enc_dist[rc] = self.enc_dist[rc]
            tw = float(self.geom["track_width_m"])
            ds = (dl + dr) / 2.0
            dth = (dr - dl) / max(1e-4, tw)
            self.theta += dth
            self.x += ds * math.cos(self.theta)
            self.y += ds * math.sin(self.theta)
            vx, vy, wz = ds / dt, 0.0, dth / dt
        else:
            vx, vy, wz = self.target_vx, self.target_vy, self.target_wz
            self.theta += wz * dt
            self.x += (vx * math.cos(self.theta) - vy * math.sin(self.theta)) * dt
            self.y += (vx * math.sin(self.theta) + vy * math.cos(self.theta)) * dt

        stamp = self.get_clock().now().to_msg()
        qz = math.sin(self.theta / 2.0)
        qw = math.cos(self.theta / 2.0)

        odom = Odometry()
        odom.header.stamp = stamp
        odom.header.frame_id = "odom"
        odom.child_frame_id = "base_link"
        odom.pose.pose.position.x = self.x
        odom.pose.pose.position.y = self.y
        odom.pose.pose.orientation.z = qz
        odom.pose.pose.orientation.w = qw
        odom.twist.twist.linear.x = vx
        odom.twist.twist.linear.y = vy
        odom.twist.twist.angular.z = wz
        self.pub_odom.publish(odom)

        tf_msg = TransformStamped()
        tf_msg.header.stamp = stamp
        tf_msg.header.frame_id = "odom"
        tf_msg.child_frame_id = "base_link"
        tf_msg.transform.translation.x = self.x
        tf_msg.transform.translation.y = self.y
        tf_msg.transform.rotation.z = qz
        tf_msg.transform.rotation.w = qw
        self.tf_broadcaster.sendTransform(tf_msg)


def main() -> None:
    mech_file = Path(
        os.environ.get(
            "RDMS_MECHANICAL_YAML",
            os.path.expanduser("~/RDMS_Workspace/config/user/mechanical.yaml"),
        )
    )
    rclpy.init()
    node = RDMSDriveBridge(mech_file)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
