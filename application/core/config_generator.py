"""Generates derived ROS 2 runtime configs from separated mechanical, sensor, and hardware YAML."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from application.core.config_loader import (
    save_yaml,
    validate_mechanical_config,
    validate_sensor_config,
)


def generate_cyclonedds_xml(interface_name: str, allow_multicast: bool = True) -> str:
    mc = "true" if allow_multicast else "false"
    return (
        '<?xml version="1.0" encoding="UTF-8" ?>\n'
        '<CycloneDDS xmlns="https://cdds.io/config">\n'
        '    <Domain id="any">\n'
        "        <General>\n"
        "            <Interfaces>\n"
        f'                <NetworkInterface name="{interface_name}" />\n'
        "            </Interfaces>\n"
        f"            <AllowMulticast>{mc}</AllowMulticast>\n"
        "        </General>\n"
        "    </Domain>\n"
        "</CycloneDDS>\n"
    )


def build_studica_params(
    mechanical: dict[str, Any],
    sensors: dict[str, Any],
    hardware_io: dict[str, Any],
) -> dict[str, Any]:
    """Generate studica_params.yaml for official studica_control (passed via params_file:=)."""
    drive_type = mechanical["drive_type"]
    drive_geom = mechanical["drive_geometry"][drive_type]
    wheels = drive_geom.get("wheels", {})
    enc = mechanical["drivetrain"]["encoder"]

    titan_cfg = hardware_io.get("titan_controllers", {}).get("titan0", {})
    titan0_params: dict[str, Any] = {
        "can_id": int(titan_cfg.get("can_id", 42)),
        "motor_freq": int(titan_cfg.get("motor_freq", 15600)),
        "encoder_rate_hz": int(titan_cfg.get("encoder_rate_hz", 20)),
        "motor_update_rate_hz": int(titan_cfg.get("motor_update_rate_hz", 50)),
        "limit_switches": bool(titan_cfg.get("limit_switches", False)),
        "enable_freshness": bool(titan_cfg.get("enable_freshness", False)),
    }

    # Default all 4 channels safely, then override with active mechanical wheel definitions
    for ch in range(4):
        titan0_params[f"m_{ch}"] = {
            "encoder_mode": enc.get("mode", "quadrature"),
            "dist_per_tick": float(enc.get("dist_per_tick_m", 0.0006830601)),
            "invert_motor": False,
            "invert_encoder": False,
            "invert_rpm": False,
        }
    for _wname, wcfg in wheels.items():
        ch = int(wcfg["motor_channel"])
        titan0_params[f"m_{ch}"] = {
            "encoder_mode": enc.get("mode", "quadrature"),
            "dist_per_tick": float(enc.get("dist_per_tick_m", 0.0006830601)),
            "invert_motor": bool(wcfg.get("invert_motor", False)),
            "invert_encoder": bool(wcfg.get("invert_encoder", False)),
            "invert_rpm": bool(wcfg.get("invert_rpm", False)),
        }

    # DIO entries (only installed & enabled)
    dio_names: list[str] = []
    dio_block: dict[str, Any] = {}
    for name, cfg in hardware_io.get("digital_outputs", {}).items():
        if cfg.get("installed") and cfg.get("enabled") and cfg.get("vmx_channel") is not None:
            dio_names.append(name)
            dio_block[name] = {"pin": int(cfg["vmx_channel"]), "type": "output"}
    for name, cfg in hardware_io.get("digital_inputs", {}).items():
        if cfg.get("installed") and cfg.get("enabled") and cfg.get("vmx_channel") is not None:
            dio_names.append(name)
            edge = str(cfg.get("interrupt_edge", "falling")).lower()
            if edge not in {"none", "rising", "falling"}:
                edge = "falling"
            dio_block[name] = {
                "pin": int(cfg["vmx_channel"]),
                "type": "input",
                "interrupt_edge": edge,
                "debounce_ms": int(cfg.get("debounce_ms", 50)),
            }

    imu_cfg = sensors.get("sensors", {}).get("imu_onboard", {})
    imu_enabled = bool(imu_cfg.get("installed", True) and imu_cfg.get("enabled", True))
    power_cfg = hardware_io.get("power", {})

    ros_params: dict[str, Any] = {
        "use_sim_time": False,
        "power": {"battery_count": int(power_cfg.get("battery_count", 1))},
        "titan": {
            "enabled": bool(titan_cfg.get("installed", True) and titan_cfg.get("enabled", True)),
            "sensors": ["titan0"],
            "titan0": titan0_params,
        },
        "imu": {
            "enabled": imu_enabled,
            "name": "imu",
            "topic": "imu",
            "frame_id": imu_cfg.get("frame_id", "imu_link"),
        },
        "dio": {
            "enabled": len(dio_names) > 0,
            "sensors": dio_names,
            **dio_block,
        },
    }

    # Optional servos if configured and installed
    servos = [s for s in hardware_io.get("actuators", {}).get("servos", []) if s.get("installed") and s.get("enabled")]
    if servos:
        servo_block: dict[str, Any] = {"enabled": True, "sensors": [s["name"] for s in servos]}
        for s in servos:
            servo_block[s["name"]] = {"port": int(s["vmx_channel"]), "type": s.get("type", "standard")}
        ros_params["servo"] = servo_block

    return {"control_server": {"ros__parameters": ros_params}}


def build_ydlidar_params(sensors: dict[str, Any]) -> dict[str, Any]:
    lidar = sensors.get("sensors", {}).get("lidar_main", {})
    dp = lidar.get("driver_params", {})
    return {
        "ydlidar_ros2_driver_node": {
            "ros__parameters": {
                "port": dp.get("port", "/dev/ydlidar"),
                "frame_id": lidar.get("frame_id", "laser_frame"),
                "ignore_array": "",
                "baudrate": int(dp.get("baudrate", 115200)),
                "lidar_type": int(dp.get("lidar_type", 1)),
                "device_type": int(dp.get("device_type", 0)),
                "isSingleChannel": bool(dp.get("isSingleChannel", True)),
                "intensity": bool(dp.get("intensity", False)),
                "intensity_bit": int(dp.get("intensity_bit", 0)),
                "sample_rate": int(dp.get("sample_rate", 3)),
                "abnormal_check_count": 4,
                "fixed_resolution": True,
                "reversion": bool(dp.get("reversion", False)),
                "inverted": bool(dp.get("inverted", False)),
                "auto_reconnect": True,
                "support_motor_dtr": bool(dp.get("support_motor_dtr", True)),
                "angle_max": float(dp.get("angle_max", 180.0)),
                "angle_min": float(dp.get("angle_min", -180.0)),
                "range_max": float(dp.get("range_max", 12.0)),
                "range_min": float(dp.get("range_min", 0.10)),
                "frequency": float(dp.get("frequency", 10.0)),
                "invalid_range_is_inf": False,
                "debug": False,
            }
        }
    }


def build_slam_toolbox_params(sensors: dict[str, Any]) -> dict[str, Any]:
    lidar = sensors.get("sensors", {}).get("lidar_main", {})
    scan_topic = lidar.get("topics", {}).get("scan", "/scan")
    max_range = float(lidar.get("driver_params", {}).get("range_max", 12.0))
    return {
        "slam_toolbox": {
            "ros__parameters": {
                "solver_plugin": "solver_plugins::CeresSolver",
                "ceres_linear_solver": "SPARSE_NORMAL_CHOLESKY",
                "ceres_preconditioner": "SCHUR_JACOBI",
                "ceres_trust_strategy": "LEVENBERG_MARQUARDT",
                "ceres_dogleg_type": "TRADITIONAL_DOGLEG",
                "ceres_loss_function": "None",
                "odom_frame": "odom",
                "map_frame": "map",
                "base_frame": "base_link",
                "scan_topic": scan_topic,
                "use_map_saver": True,
                "mode": "mapping",
                "debug_logging": False,
                "throttle_scans": 1,
                "transform_publish_period": 0.05,
                "map_update_interval": 2.0,
                "resolution": 0.05,
                "max_laser_range": min(max_range, 10.0),
                "minimum_time_interval": 0.3,
                "transform_timeout": 0.5,
                "tf_buffer_duration": 30.0,
                "stack_size_to_use": 40000000,
                "enable_interactive_mode": True,
                "use_scan_matching": True,
                "minimum_travel_distance": 0.15,
                "minimum_travel_heading": 0.15,
                "do_loop_closing": True,
            }
        }
    }


def build_nav2_params(mechanical: dict[str, Any], sensors: dict[str, Any]) -> dict[str, Any]:
    chassis = mechanical["chassis"]
    limits = mechanical["drivetrain"]["limits"]
    half_l = round(float(chassis["length_m"]) / 2.0, 4)
    half_w = round(float(chassis["width_m"]) / 2.0, 4)
    radius = round(math.hypot(half_l, half_w), 4)
    max_v = float(limits.get("max_linear_speed_mps", 0.55))
    max_w = float(limits.get("max_angular_speed_radps", 2.0))
    is_holonomic = mechanical["drive_type"] in {"4wd_mecanum", "4wd_xdrive", "3wd_omni"}
    scan_topic = sensors.get("sensors", {}).get("lidar_main", {}).get("topics", {}).get("scan", "/scan")

    return {
        "amcl": {
            "ros__parameters": {
                "use_sim_time": False,
                "base_frame_id": "base_link",
                "odom_frame_id": "odom",
                "global_frame_id": "map",
                "scan_topic": scan_topic,
                "robot_model_type": "nav2_amcl::OmniMotionModel" if is_holonomic else "nav2_amcl::DifferentialMotionModel",
                "max_particles": 1500,
                "min_particles": 400,
            }
        },
        "controller_server": {
            "ros__parameters": {
                "use_sim_time": False,
                "controller_frequency": 15.0,
                "controller_plugins": ["FollowPath"],
                "FollowPath": {
                    "plugin": "dwb_core::DWBLocalPlanner",
                    "max_vel_x": max_v,
                    "max_vel_y": max_v if is_holonomic else 0.0,
                    "max_vel_theta": max_w,
                    "min_speed_xy": 0.0,
                    "max_speed_xy": max_v,
                    "acc_lim_x": 1.2,
                    "acc_lim_y": 1.2 if is_holonomic else 0.0,
                    "acc_lim_theta": 2.5,
                    "decel_lim_x": -1.5,
                    "decel_lim_theta": -2.5,
                },
            }
        },
        "planner_server": {
            "ros__parameters": {
                "use_sim_time": False,
                "planner_plugins": ["GridBased"],
                "GridBased": {
                    "plugin": "nav2_navfn_planner/NavfnPlanner",
                    "tolerance": 0.25,
                    "use_astar": True,
                    "allow_unknown": True,
                },
            }
        },
        "local_costmap": {
            "local_costmap": {
                "ros__parameters": {
                    "global_frame": "odom",
                    "robot_base_frame": "base_link",
                    "rolling_window": True,
                    "width": 3,
                    "height": 3,
                    "resolution": 0.05,
                    "robot_radius": radius,
                    "footprint": f"[[{half_l},{half_w}],[{half_l},-{half_w}],[-{half_l},-{half_w}],[-{half_l},{half_w}]]",
                    "plugins": ["obstacle_layer", "inflation_layer"],
                    "obstacle_layer": {
                        "plugin": "nav2_costmap_2d::ObstacleLayer",
                        "observation_sources": "scan",
                        "scan": {"topic": scan_topic, "data_type": "LaserScan", "clearing": True, "marking": True},
                    },
                    "inflation_layer": {"plugin": "nav2_costmap_2d::InflationLayer", "inflation_radius": 0.35},
                }
            }
        },
        "global_costmap": {
            "global_costmap": {
                "ros__parameters": {
                    "global_frame": "map",
                    "robot_base_frame": "base_link",
                    "resolution": 0.05,
                    "robot_radius": radius,
                    "plugins": ["static_layer", "obstacle_layer", "inflation_layer"],
                    "static_layer": {"plugin": "nav2_costmap_2d::StaticLayer", "map_subscribe_transient_local": True},
                    "obstacle_layer": {
                        "plugin": "nav2_costmap_2d::ObstacleLayer",
                        "observation_sources": "scan",
                        "scan": {"topic": scan_topic, "data_type": "LaserScan", "clearing": True, "marking": True},
                    },
                    "inflation_layer": {"plugin": "nav2_costmap_2d::InflationLayer", "inflation_radius": 0.40},
                }
            }
        },
    }


def build_robot_urdf(mechanical: dict[str, Any], sensors: dict[str, Any]) -> str:
    """Generate clean REP-103 URDF from mechanical.yaml and sensors.yaml."""
    ch = mechanical["chassis"]
    L, W, H = float(ch["length_m"]), float(ch["width_m"]), float(ch["height_m"])
    fp_z = float(ch.get("base_footprint_z_offset_m", -float(mechanical["drivetrain"]["wheel_radius_m"])))

    lines = [
        '<?xml version="1.0"?>',
        '<robot name="studica_worldskills_amr">',
        '  <link name="base_footprint"/>',
        '  <link name="base_link">',
        "    <visual>",
        f'      <geometry><box size="{L:.4f} {W:.4f} {H:.4f}"/></geometry>',
        f'      <origin xyz="0 0 {H/2:.4f}" rpy="0 0 0"/>',
        '      <material name="studica_slate"><color rgba="0.18 0.24 0.32 1.0"/></material>',
        "    </visual>",
        "  </link>",
        '  <joint name="base_to_footprint" type="fixed">',
        '    <parent link="base_link"/><child link="base_footprint"/>',
        f'    <origin xyz="0 0 {fp_z:.4f}" rpy="0 0 0"/>',
        "  </joint>",
    ]
    for key, s in sensors.get("sensors", {}).items():
        if not s.get("installed"):
            continue
        frame = s["frame_id"]
        ext = s["extrinsics"]
        r = math.radians(float(ext.get("roll_deg", 0.0)))
        p = math.radians(float(ext.get("pitch_deg", 0.0)))
        y = math.radians(float(ext.get("yaw_deg", 0.0)))
        lines.extend(
            [
                f'  <link name="{frame}"/>',
                f'  <joint name="base_to_{key}" type="fixed">',
                f'    <parent link="base_link"/><child link="{frame}"/>',
                f'    <origin xyz="{float(ext["x_m"]):.4f} {float(ext["y_m"]):.4f} {float(ext["z_m"]):.4f}" rpy="{r:.6f} {p:.6f} {y:.6f}"/>',
                "  </joint>",
            ]
        )
    lines.append("</robot>\n")
    return "\n".join(lines)


def generate_all_ros_configs(
    mechanical: dict[str, Any],
    sensors: dict[str, Any],
    hardware_io: dict[str, Any],
    output_dir: Path,
) -> dict[str, Any]:
    """Validate schemas and write all derived ROS 2 configuration files to output_dir."""
    mech_errs = validate_mechanical_config(mechanical)
    sens_errs = validate_sensor_config(sensors)
    if mech_errs or sens_errs:
        return {"ok": False, "mechanical_errors": mech_errs, "sensor_errors": sens_errs}

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    generated: dict[str, str] = {}

    p_studica = out / "studica_params.yaml"
    save_yaml(p_studica, build_studica_params(mechanical, sensors, hardware_io))
    generated["studica_params"] = str(p_studica)

    p_lidar = out / "ydlidar_params.yaml"
    save_yaml(p_lidar, build_ydlidar_params(sensors))
    generated["ydlidar_params"] = str(p_lidar)

    p_slam = out / "slam_toolbox.yaml"
    save_yaml(p_slam, build_slam_toolbox_params(sensors))
    generated["slam_toolbox"] = str(p_slam)

    p_nav2 = out / "nav2_params.yaml"
    save_yaml(p_nav2, build_nav2_params(mechanical, sensors))
    generated["nav2_params"] = str(p_nav2)

    p_urdf = out / "robot.urdf"
    p_urdf.write_text(build_robot_urdf(mechanical, sensors), encoding="utf-8")
    generated["robot_urdf"] = str(p_urdf)

    return {"ok": True, "generated_files": generated}
