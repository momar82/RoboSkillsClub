#!/usr/bin/env python3
"""Publishes calibrated static TF2 transforms strictly from sensors.yaml and mechanical.yaml."""
from __future__ import annotations

import math
import os
from pathlib import Path

import rclpy
import tf2_ros
import yaml
from geometry_msgs.msg import TransformStamped
from rclpy.node import Node


def euler_to_quaternion(roll: float, pitch: float, yaw: float) -> tuple[float, float, float, float]:
    cr, sr = math.cos(roll / 2.0), math.sin(roll / 2.0)
    cp, sp = math.cos(pitch / 2.0), math.sin(pitch / 2.0)
    cy, sy = math.cos(yaw / 2.0), math.sin(yaw / 2.0)
    return (
        sr * cp * cy - cr * sp * sy,
        cr * sp * cy + sr * cp * sy,
        cr * cp * sy - sr * sp * cy,
        cr * cp * cy + sr * sp * sy,
    )


class RDMSTFPublisher(Node):
    def __init__(self, sensors_path: Path, mechanical_path: Path) -> None:
        super().__init__("rdms_tf_publisher")
        self.broadcaster = tf2_ros.StaticTransformBroadcaster(self)

        with sensors_path.open("r", encoding="utf-8") as fh:
            sensors_cfg = yaml.safe_load(fh)
        with mechanical_path.open("r", encoding="utf-8") as fh:
            mech_cfg = yaml.safe_load(fh)

        parent = sensors_cfg.get("parent_frame", "base_link")
        transforms: list[TransformStamped] = []
        now = self.get_clock().now().to_msg()

        # base_link -> base_footprint
        fp_z = float(mech_cfg.get("chassis", {}).get("base_footprint_z_offset_m", -0.05))
        t_fp = TransformStamped()
        t_fp.header.stamp = now
        t_fp.header.frame_id = parent
        t_fp.child_frame_id = "base_footprint"
        t_fp.transform.translation.z = fp_z
        t_fp.transform.rotation.w = 1.0
        transforms.append(t_fp)

        # base_link -> each installed sensor frame
        for key, s in sensors_cfg.get("sensors", {}).items():
            if not s.get("installed"):
                continue
            ext = s["extrinsics"]
            qx, qy, qz, qw = euler_to_quaternion(
                math.radians(float(ext.get("roll_deg", 0.0))),
                math.radians(float(ext.get("pitch_deg", 0.0))),
                math.radians(float(ext.get("yaw_deg", 0.0))),
            )
            tf = TransformStamped()
            tf.header.stamp = now
            tf.header.frame_id = parent
            tf.child_frame_id = s["frame_id"]
            tf.transform.translation.x = float(ext["x_m"])
            tf.transform.translation.y = float(ext["y_m"])
            tf.transform.translation.z = float(ext["z_m"])
            tf.transform.rotation.x = qx
            tf.transform.rotation.y = qy
            tf.transform.rotation.z = qz
            tf.transform.rotation.w = qw
            transforms.append(tf)
            self.get_logger().info(f"Static TF: {parent} -> {s['frame_id']} ({ext['x_m']}, {ext['y_m']}, {ext['z_m']})")

        self.broadcaster.sendTransform(transforms)


def main() -> None:
    sensors_path = Path(
        os.environ.get("RDMS_SENSORS_YAML", os.path.expanduser("~/RDMS_Workspace/config/user/sensors.yaml"))
    )
    mech_path = Path(
        os.environ.get("RDMS_MECHANICAL_YAML", os.path.expanduser("~/RDMS_Workspace/config/user/mechanical.yaml"))
    )
    rclpy.init()
    node = RDMSTFPublisher(sensors_path, mech_path)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
