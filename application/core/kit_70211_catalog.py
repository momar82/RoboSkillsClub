"""Studica Kit 70211 (WorldSkills AMR FULL Collection) Hardware Catalog & 9-Robot Preset Engine.

Provides:
  1. Complete standard Kit 70211 component catalog across ALL categories:
     - DC Motors (all 5 Maverick planetary ratios + Custom)
     - Wheels (all 5 Kit 70211 wheel models + Custom)
     - External Transmission / Gears / Pulleys / Sprockets / Chains / Racks (+ Custom)
     - Motor Controllers (Titan Quad #70152 + Custom)
     - Main Robotics Controllers (VMX2 #70174 + Custom)
     - Power, Battery & Safety (#70018, #70028, #70171, #70113 + Custom)
     - LiDAR Sensors (T-Mini #70499 Dual/Single, YDLidar X2 + Custom)
     - Depth Cameras (3D Depth Camera #71044 + Custom)
     - Distance, Line & Limit Sensors (#70149, #70753, #40117, #70150, #72060 + Custom)
     - Servos & External Encoders (#75002, #75007, #75051, #75006 + Custom)
     - Chassis Frames, Base Plates & Linear Slides (#73998, #73999, U-Channels, #72064 + Custom)
  2. All 9 imported Studica robots + Custom Robot profile, each pre-setting complete
     mechanical.yaml, sensors.yaml, hardware_io.yaml, and kit_selection parameters.
"""
from __future__ import annotations

import copy
import math
from typing import Any

# =============================================================================
# 1. COMPATIBLE KIT 70211 HARDWARE PARAMETER CATALOG (ALL PART CATEGORIES + CUSTOM)
# =============================================================================

KIT_70211_CATALOG: dict[str, list[dict[str, Any]]] = {
    "dc_motors": [
        {
            "id": "75001-192",
            "sku": "75001-192",
            "name": "Maverick Hex Planetary Motor 19.2:1 w/ Encoder",
            "qty_in_kit": 4,
            "gear_ratio": 19.2,
            "ticks_per_motor_rev": 537.6,
            "no_load_rpm": 312,
            "stall_torque_nm": 1.8,
            "shaft_mm": 6.0,
            "voltage_v": 12.0,
            "notes": "High-speed drivetrain option (6mm Hex shaft, built-in Hall quadrature encoder).",
        },
        {
            "id": "75001-269",
            "sku": "75001-269",
            "name": "Maverick Hex Planetary Motor 26.9:1 w/ Encoder",
            "qty_in_kit": 2,
            "gear_ratio": 26.9,
            "ticks_per_motor_rev": 753.2,
            "no_load_rpm": 223,
            "stall_torque_nm": 2.5,
            "shaft_mm": 6.0,
            "voltage_v": 12.0,
            "notes": "Balanced speed & torque (6mm Hex shaft, quadrature encoder).",
        },
        {
            "id": "75001-509",
            "sku": "75001-509",
            "name": "Maverick Hex Planetary Motor 50.9:1 w/ Encoder (WS Standard)",
            "qty_in_kit": 4,
            "gear_ratio": 50.9,
            "ticks_per_motor_rev": 1425.1,
            "no_load_rpm": 118,
            "stall_torque_nm": 4.7,
            "shaft_mm": 6.0,
            "voltage_v": 12.0,
            "notes": "Standard AMR Base Robot drivetrain motor (4× in Kit 70211).",
        },
        {
            "id": "75001-712",
            "sku": "75001-712",
            "name": "Maverick Hex Planetary Motor 71.2:1 w/ Encoder",
            "qty_in_kit": 1,
            "gear_ratio": 71.2,
            "ticks_per_motor_rev": 1993.6,
            "no_load_rpm": 84,
            "stall_torque_nm": 6.5,
            "shaft_mm": 6.0,
            "voltage_v": 12.0,
            "notes": "High-torque auxiliary actuator / lift motor.",
        },
        {
            "id": "75001-995",
            "sku": "75001-995",
            "name": "Maverick Hex Planetary Motor 99.5:1 w/ Encoder",
            "qty_in_kit": 1,
            "gear_ratio": 99.5,
            "ticks_per_motor_rev": 2786.0,
            "no_load_rpm": 60,
            "stall_torque_nm": 9.1,
            "shaft_mm": 6.0,
            "voltage_v": 12.0,
            "notes": "Maximum-torque elevator / heavy manipulator motor.",
        },
        {
            "id": "custom",
            "sku": "CUSTOM",
            "name": "Custom DC Motor (Manual Parameters)",
            "qty_in_kit": 0,
            "gear_ratio": 50.9,
            "ticks_per_motor_rev": 1425.1,
            "no_load_rpm": 120,
            "stall_torque_nm": 4.0,
            "shaft_mm": 6.0,
            "voltage_v": 12.0,
            "notes": "Enter any custom motor ratio, encoder ticks/rev, RPM, and torque.",
        },
    ],
    "wheels": [
        {
            "id": "76246",
            "sku": "76246",
            "legacy_key": "studica_100mm_mecanum",
            "name": "100mm Slim Mecanum Wheel Set (2L / 2R Bearing Rollers)",
            "qty_in_kit": 4,
            "diameter_mm": 100.0,
            "width_mm": 38.0,
            "wheel_category": "mecanum",
            "roller_angle_deg": 45.0,
            "notes": "45° omnidirectional holonomic rollers; mount in X-pattern viewed from top.",
        },
        {
            "id": "76249",
            "sku": "76249",
            "legacy_key": "studica_125mm_allterrain",
            "name": "125mm All-Terrain Wheel Set",
            "qty_in_kit": 4,
            "diameter_mm": 125.0,
            "width_mm": 48.0,
            "wheel_category": "all_terrain",
            "roller_angle_deg": 0.0,
            "notes": "High-clearance treaded rubber wheels for uneven floors & ramps.",
        },
        {
            "id": "76262",
            "sku": "76262",
            "legacy_key": "studica_100mm_traction",
            "name": "100mm Drive Wheel (50A Blue, 25mm Wide, 1/2\" Hex)",
            "qty_in_kit": 4,
            "diameter_mm": 100.0,
            "width_mm": 25.0,
            "wheel_category": "traction",
            "roller_angle_deg": 0.0,
            "notes": "High-grip 50A durometer urethane drive wheel for differential/skid robots.",
        },
        {
            "id": "76272",
            "sku": "76272",
            "legacy_key": "studica_100mm_omni",
            "name": "100mm Omni Wheel",
            "qty_in_kit": 4,
            "diameter_mm": 100.0,
            "width_mm": 33.0,
            "wheel_category": "omni",
            "roller_angle_deg": 90.0,
            "notes": "Zero-lateral-friction omni wheel for X-Drive (45°) or 3WD Kiwi drives.",
        },
        {
            "id": "76259",
            "sku": "76259",
            "legacy_key": "studica_38mm_omni",
            "name": "38mm Omni Wheel w/ 6mm Hex Insert",
            "qty_in_kit": 4,
            "diameter_mm": 38.0,
            "width_mm": 16.0,
            "wheel_category": "omni_caster",
            "roller_angle_deg": 90.0,
            "notes": "Compact omni support wheel / intake roller.",
        },
        {
            "id": "custom",
            "sku": "CUSTOM",
            "legacy_key": "custom",
            "name": "Custom Wheel (Manual Diameter / Width / Type)",
            "qty_in_kit": 0,
            "diameter_mm": 100.0,
            "width_mm": 30.0,
            "wheel_category": "custom",
            "roller_angle_deg": 0.0,
            "notes": "Specify custom wheel diameter (mm), width (mm), and kinematics type.",
        },
    ],
    "transmissions": [
        {
            "id": "77224H",
            "sku": "77224H",
            "name": "36T Hex-Shaft Helical Bevel Gear 1:1 Set (WS Base Standard)",
            "qty_in_kit": 4,
            "motor_teeth": 36,
            "wheel_teeth": 36,
            "ratio": 1.0,
            "type": "bevel_gear",
            "notes": "90° right-angle helical bevel transfer used on all 4 WS Base Robots.",
        },
        {
            "id": "77223H",
            "sku": "77223H",
            "name": "13T → 26T Hex-Shaft Helical Bevel Gear 2:1 Set",
            "qty_in_kit": 2,
            "motor_teeth": 13,
            "wheel_teeth": 26,
            "ratio": 2.0,
            "type": "bevel_gear",
            "notes": "2:1 torque reduction right-angle bevel gear set (Drive Train Frame 3).",
        },
        {
            "id": "direct_1_1",
            "sku": "DIRECT",
            "name": "Direct Hex-Shaft Drive (1:1 — No External Gears)",
            "qty_in_kit": 0,
            "motor_teeth": 1,
            "wheel_teeth": 1,
            "ratio": 1.0,
            "type": "direct",
            "notes": "Wheel hub coupled directly onto Maverick 6mm hex output shaft.",
        },
        {
            "id": "76220_76221",
            "sku": "76220-2 / 76221-2",
            "name": "32T → 64T Spur Gear Stage (2:1)",
            "qty_in_kit": 2,
            "motor_teeth": 32,
            "wheel_teeth": 64,
            "ratio": 2.0,
            "type": "spur_gear",
            "notes": "Standard Kit 70211 spur gear 2:1 reduction.",
        },
        {
            "id": "76226_76227",
            "sku": "76226-2 / 76227-2",
            "name": "#25 Chain 24T → 32T Sprocket Drive (1.33:1)",
            "qty_in_kit": 1,
            "motor_teeth": 24,
            "wheel_teeth": 32,
            "ratio": 1.3333,
            "type": "chain",
            "notes": "Uses #25 Chain (#76230) with 24T & 32T sprockets.",
        },
        {
            "id": "76450_76452",
            "sku": "76450H / 76452H",
            "name": "GT2-6mm Timing Belt 20T → 40T Pulley (2:1)",
            "qty_in_kit": 2,
            "motor_teeth": 20,
            "wheel_teeth": 40,
            "ratio": 2.0,
            "type": "belt",
            "notes": "Low-backlash GT2 2mm pitch belt drive (#76464-2).",
        },
        {
            "id": "76234_76236",
            "sku": "76234H / 76236H",
            "name": "Round Belt 10mm → 30mm Groove Pulley (3:1)",
            "qty_in_kit": 2,
            "motor_teeth": 10,
            "wheel_teeth": 30,
            "ratio": 3.0,
            "type": "belt",
            "notes": "5mm urethane round belt (#76400).",
        },
        {
            "id": "custom",
            "sku": "CUSTOM",
            "name": "Custom External Gear / Pulley / Chain Ratio",
            "qty_in_kit": 0,
            "motor_teeth": 1,
            "wheel_teeth": 1,
            "ratio": 1.0,
            "type": "custom",
            "notes": "Enter any custom motor teeth, wheel teeth, and belt/chain length.",
        },
    ],
    "motor_controllers": [
        {
            "id": "70152_dual",
            "sku": "70152",
            "name": "2× Titan Quad Motor Controller (CAN ID 42 + 43 — 8 Channels)",
            "qty_in_kit": 2,
            "count": 2,
            "can_ids": [42, 43],
            "channels_per_unit": 4,
            "motor_freq_hz": 15600,
            "max_current_a": 20.0,
            "notes": "Dual Titan setup (4 drive motors on Titan #1 + 4 auxiliary/arm motors on Titan #2).",
        },
        {
            "id": "70152_single",
            "sku": "70152",
            "name": "1× Titan Quad Motor Controller (CAN ID 42 — 4 Channels)",
            "qty_in_kit": 2,
            "count": 1,
            "can_ids": [42],
            "channels_per_unit": 4,
            "motor_freq_hz": 15600,
            "max_current_a": 20.0,
            "notes": "Single Titan Quad controller driving up to 4 DC motors w/ quadrature encoders.",
        },
        {
            "id": "custom",
            "sku": "CUSTOM",
            "name": "Custom Motor Controller (Manual CAN ID / Freq / Channels)",
            "qty_in_kit": 0,
            "count": 1,
            "can_ids": [42],
            "channels_per_unit": 4,
            "motor_freq_hz": 15600,
            "max_current_a": 20.0,
            "notes": "Configure custom CAN bus ID, PWM frequency, and channel count.",
        },
    ],
    "main_controllers": [
        {
            "id": "70174",
            "sku": "70174",
            "name": "VMX2 Robotics Controller (Pi 4 + NavX 9-Axis IMU + CAN/DIO)",
            "qty_in_kit": 1,
            "default_ip": "172.22.11.2",
            "hotspot_ip": "10.12.34.2",
            "flex_dio_count": 12,
            "hicurr_dio_count": 10,
            "has_navx_imu": True,
            "notes": "Official AMR Platform (Kit 70211 Compatible) main compute & real-time I/O controller.",
        },
        {
            "id": "custom",
            "sku": "CUSTOM",
            "name": "Custom Robotics Controller (Manual IP / GPIO Spec)",
            "qty_in_kit": 0,
            "default_ip": "172.22.11.2",
            "hotspot_ip": "10.12.34.2",
            "flex_dio_count": 12,
            "hicurr_dio_count": 10,
            "has_navx_imu": True,
            "notes": "Custom Linux/ROS 2 robot controller.",
        },
    ],
    "power_systems": [
        {
            "id": "70018_dual_hcpdb",
            "sku": "70018 + 70028 + 70171 + 70113",
            "name": "2× 12V 3000mAh NiMH + HCPDB + Control Panel V2 + LED Tower",
            "qty_in_kit": 2,
            "battery_count": 2,
            "nominal_voltage_v": 12.0,
            "capacity_mah": 6000,
            "low_warn_v": 11.4,
            "low_critical_v": 10.8,
            "has_control_panel_v2": True,
            "has_led_tower": True,
            "notes": "Full WorldSkills dual-battery power stack with fused HCPDB & E-Stop.",
        },
        {
            "id": "70018_single",
            "sku": "70018 + 70028",
            "name": "1× 12V 3000mAh NiMH Battery Pack + HCPDB",
            "qty_in_kit": 1,
            "battery_count": 1,
            "nominal_voltage_v": 12.0,
            "capacity_mah": 3000,
            "low_warn_v": 11.4,
            "low_critical_v": 10.8,
            "has_control_panel_v2": False,
            "has_led_tower": False,
            "notes": "Single battery pack for compact or bench-test builds.",
        },
        {
            "id": "custom",
            "sku": "CUSTOM",
            "name": "Custom Battery / Power System",
            "qty_in_kit": 0,
            "battery_count": 1,
            "nominal_voltage_v": 12.0,
            "capacity_mah": 3000,
            "low_warn_v": 11.4,
            "low_critical_v": 10.8,
            "has_control_panel_v2": False,
            "has_led_tower": False,
            "notes": "Enter custom voltage, battery count, and low-voltage thresholds.",
        },
    ],
    "lidars": [
        {
            "id": "70499_dual",
            "sku": "70499",
            "name": "2× Studica T-Mini Pro LiDAR (Front + Rear 360° — WS Base Standard)",
            "qty_in_kit": 2,
            "count": 2,
            "baudrate": 230400,
            "range_min_m": 0.05,
            "range_max_m": 12.0,
            "frequency_hz": 10.0,
            "port": "/dev/ydlidar",
            "rear_port": "/dev/ydlidar_rear",
            "notes": "Dual front & rear T-Mini LiDARs for full blind-spot-free 360° mapping.",
        },
        {
            "id": "70499_single",
            "sku": "70499",
            "name": "1× Studica T-Mini Pro LiDAR (Single Front/Top 360°)",
            "qty_in_kit": 2,
            "count": 1,
            "baudrate": 230400,
            "range_min_m": 0.05,
            "range_max_m": 12.0,
            "frequency_hz": 10.0,
            "port": "/dev/ydlidar",
            "notes": "Single T-Mini LiDAR scanner.",
        },
        {
            "id": "ydlidar_x2",
            "sku": "YDLIDAR-X2",
            "name": "1× YDLidar X2 360° Laser Scanner (115200 baud)",
            "qty_in_kit": 0,
            "count": 1,
            "baudrate": 115200,
            "range_min_m": 0.10,
            "range_max_m": 12.0,
            "frequency_hz": 10.0,
            "port": "/dev/ydlidar",
            "notes": "Legacy Studica YDLidar X2 scanner.",
        },
        {
            "id": "none",
            "sku": "NONE",
            "name": "No LiDAR Installed (Drivetrain / Bench Mode)",
            "qty_in_kit": 0,
            "count": 0,
            "baudrate": 115200,
            "range_min_m": 0.10,
            "range_max_m": 12.0,
            "frequency_hz": 10.0,
            "port": "/dev/ydlidar",
            "notes": "Disable LiDAR nodes for bare drivetrain testing.",
        },
        {
            "id": "custom",
            "sku": "CUSTOM",
            "name": "Custom 2D LiDAR (Manual Port / Baud / Range / Extrinsics)",
            "qty_in_kit": 0,
            "count": 1,
            "baudrate": 230400,
            "range_min_m": 0.05,
            "range_max_m": 12.0,
            "frequency_hz": 10.0,
            "port": "/dev/ydlidar",
            "notes": "Configure custom serial device, baudrate, range, and XYZ/RPY mount.",
        },
    ],
    "cameras": [
        {
            "id": "71044",
            "sku": "71044",
            "name": "Studica 3D Depth Camera (Orbbec Gemini E — RGB-D)",
            "qty_in_kit": 1,
            "installed": True,
            "resolution": "640x360",
            "fov_h_deg": 73.0,
            "depth_min_m": 0.25,
            "depth_max_m": 5.0,
            "notes": "Official Kit 70211 RGB-D camera for Visual SLAM & AprilTag/object detection.",
        },
        {
            "id": "none",
            "sku": "NONE",
            "name": "No 3D Camera Installed",
            "qty_in_kit": 0,
            "installed": False,
            "resolution": "none",
            "fov_h_deg": 0.0,
            "depth_min_m": 0.0,
            "depth_max_m": 0.0,
            "notes": "Base robot without front RGB-D depth camera.",
        },
        {
            "id": "custom",
            "sku": "CUSTOM",
            "name": "Custom RGB / Depth Camera (Manual Resolution / FOV / Extrinsics)",
            "qty_in_kit": 0,
            "installed": True,
            "resolution": "640x480",
            "fov_h_deg": 70.0,
            "depth_min_m": 0.20,
            "depth_max_m": 6.0,
            "notes": "Configure any USB/ROS 2 camera topic and 3D TF mount.",
        },
    ],
    "auxiliary_sensors": [
        {
            "id": "70149",
            "sku": "70149",
            "name": "Parsec Distance Sensor (ToF Laser)",
            "qty_in_kit": 2,
            "interface": "I2C",
            "range_cm": [2, 400],
            "notes": "Precision Time-of-Flight distance measurement.",
        },
        {
            "id": "70753",
            "sku": "70753",
            "name": "Ultrasonic Distance Sensor (w/ Bracket #40238)",
            "qty_in_kit": 2,
            "interface": "DIO_PING_ECHO",
            "range_cm": [2, 400],
            "notes": "Dual-pin FlexDIO ping/echo sonar.",
        },
        {
            "id": "40117",
            "sku": "40117",
            "name": "IR Range Sensor 10–80cm (w/ Bracket #40118)",
            "qty_in_kit": 2,
            "interface": "ANALOG",
            "range_cm": [10, 80],
            "notes": "Analog infrared proximity/distance sensor.",
        },
        {
            "id": "70150",
            "sku": "70150",
            "name": "Cobra Line Follower Sensor V3 (4-Ch Optical)",
            "qty_in_kit": 1,
            "interface": "I2C",
            "range_cm": [0.5, 4],
            "notes": "4-channel reflective line tracking module over I2C.",
        },
        {
            "id": "72060",
            "sku": "72060",
            "name": "Short Lever Limit Switch (4-pack)",
            "qty_in_kit": 4,
            "interface": "DIO_INPUT",
            "range_cm": [0, 0],
            "notes": "Mechanical end-stop homing switches for elevators & grippers.",
        },
        {
            "id": "custom",
            "sku": "CUSTOM",
            "name": "Custom Sensor (Manual Interface / Channel / Range)",
            "qty_in_kit": 0,
            "interface": "DIO_INPUT",
            "range_cm": [0, 100],
            "notes": "Add any custom DIO, Analog, I2C, SPI, or UART sensor.",
        },
    ],
    "servos_encoders": [
        {
            "id": "75002",
            "sku": "75002",
            "name": "Multi-Mode Smart Servo (Standard / Continuous)",
            "qty_in_kit": 2,
            "torque_kgcm": 20.0,
            "range_deg": 300.0,
            "interface": "VMX_PWM",
            "notes": "Programmable angular (300°) or continuous-rotation smart servo.",
        },
        {
            "id": "75007",
            "sku": "75007",
            "name": "Multi-Mode Smart Servo 200 (High-Torque)",
            "qty_in_kit": 2,
            "torque_kgcm": 35.0,
            "range_deg": 300.0,
            "interface": "VMX_PWM",
            "notes": "Heavy-duty smart servo for grippers and arms.",
        },
        {
            "id": "75051",
            "sku": "75051",
            "name": "Cypher MAX Through Bore Encoder (6mm Hex)",
            "qty_in_kit": 4,
            "cpr": 2048,
            "interface": "TITAN_OR_VMX_ENC",
            "notes": "External shaft absolute/quadrature encoder for precision odometry/joints.",
        },
        {
            "id": "custom",
            "sku": "CUSTOM",
            "name": "Custom Servo / External Actuator / Encoder",
            "qty_in_kit": 0,
            "torque_kgcm": 15.0,
            "range_deg": 180.0,
            "interface": "VMX_PWM",
            "notes": "Enter custom PWM channel, min/max angle, or encoder CPR.",
        },
    ],
    "chassis_plates": [
        {
            "id": "73998_73999",
            "sku": "73998 + 73999",
            "name": "WorldSkills 3-Deck Plates (2× Base Plate B + 1× Top Plate T, 432×336mm)",
            "qty_in_kit": 3,
            "length_mm": 432.0,
            "width_mm": 336.0,
            "thickness_mm": 3.0,
            "notes": "Official 3-deck WorldSkills AMR modular architecture.",
        },
        {
            "id": "u_channel_rect",
            "sku": "76012 + 76016-2",
            "name": "U-Channel Modular Rectangular Frame (336mm × 144mm)",
            "qty_in_kit": 4,
            "length_mm": 392.0,
            "width_mm": 392.0,
            "thickness_mm": 2.5,
            "notes": "Studica structural U-Channel chassis without upper plates.",
        },
        {
            "id": "u_channel_kiwi",
            "sku": "76012 + 76080-2",
            "name": "U-Channel 60°/120° Triangular Kiwi Frame (3× 336mm)",
            "qty_in_kit": 3,
            "length_mm": 440.0,
            "width_mm": 417.0,
            "thickness_mm": 2.5,
            "notes": "Triangular 3-wheel holonomic chassis frame.",
        },
        {
            "id": "custom",
            "sku": "CUSTOM",
            "name": "Custom Chassis Dimensions (Manual L × W × H)",
            "qty_in_kit": 0,
            "length_mm": 400.0,
            "width_mm": 340.0,
            "thickness_mm": 3.0,
            "notes": "Specify custom chassis length, width, height, ground clearance, and mass.",
        },
    ],
}


def _calc_dist_per_tick(wheel_d_m: float, ticks_per_motor_rev: float, ext_ratio: float) -> float:
    eff = max(1.0, ticks_per_motor_rev * max(0.01, ext_ratio))
    return round((math.pi * wheel_d_m) / eff, 10)


def _base_drive_geometry(track_w: float, wheelbase: float, omni_r: float = 0.165) -> dict[str, Any]:
    hx, hy = round(wheelbase / 2.0, 4), round(track_w / 2.0, 4)
    return {
        "2wd_diff": {
            "wheel_count": 2,
            "track_width_m": round(track_w, 4),
            "axle_x_offset_m": 0.0,
            "wheels": {
                "left": {"titan_sensor": "titan0", "motor_channel": 0, "x_m": 0.0, "y_m": hy, "invert_motor": False, "invert_encoder": False, "invert_rpm": False},
                "right": {"titan_sensor": "titan0", "motor_channel": 1, "x_m": 0.0, "y_m": -hy, "invert_motor": True, "invert_encoder": True, "invert_rpm": True},
            },
        },
        "4wd_diff": {
            "wheel_count": 4,
            "track_width_m": round(track_w, 4),
            "wheelbase_m": round(wheelbase, 4),
            "wheels": {
                "front_left": {"titan_sensor": "titan0", "motor_channel": 0, "x_m": hx, "y_m": hy, "invert_motor": False, "invert_encoder": False, "invert_rpm": False},
                "front_right": {"titan_sensor": "titan0", "motor_channel": 1, "x_m": hx, "y_m": -hy, "invert_motor": True, "invert_encoder": True, "invert_rpm": True},
                "rear_left": {"titan_sensor": "titan0", "motor_channel": 2, "x_m": -hx, "y_m": hy, "invert_motor": False, "invert_encoder": False, "invert_rpm": False},
                "rear_right": {"titan_sensor": "titan0", "motor_channel": 3, "x_m": -hx, "y_m": -hy, "invert_motor": True, "invert_encoder": True, "invert_rpm": True},
            },
        },
        "4wd_mecanum": {
            "wheel_count": 4,
            "track_width_m": round(track_w, 4),
            "wheelbase_m": round(wheelbase, 4),
            "roller_orientation": "X_pattern",
            "wheels": {
                "front_left": {"titan_sensor": "titan0", "motor_channel": 0, "x_m": hx, "y_m": hy, "invert_motor": False, "invert_encoder": False, "invert_rpm": False},
                "front_right": {"titan_sensor": "titan0", "motor_channel": 1, "x_m": hx, "y_m": -hy, "invert_motor": True, "invert_encoder": True, "invert_rpm": True},
                "rear_left": {"titan_sensor": "titan0", "motor_channel": 2, "x_m": -hx, "y_m": hy, "invert_motor": False, "invert_encoder": False, "invert_rpm": False},
                "rear_right": {"titan_sensor": "titan0", "motor_channel": 3, "x_m": -hx, "y_m": -hy, "invert_motor": True, "invert_encoder": True, "invert_rpm": True},
            },
        },
        "4wd_xdrive": {
            "wheel_count": 4,
            "track_width_m": round(track_w, 4),
            "wheelbase_m": round(wheelbase, 4),
            "wheel_mount_angle_deg": 45.0,
            "wheels": {
                "front_left": {"titan_sensor": "titan0", "motor_channel": 0, "x_m": hx, "y_m": hy, "angle_deg": 45.0, "invert_motor": False, "invert_encoder": False, "invert_rpm": False},
                "front_right": {"titan_sensor": "titan0", "motor_channel": 1, "x_m": hx, "y_m": -hy, "angle_deg": -45.0, "invert_motor": True, "invert_encoder": True, "invert_rpm": True},
                "rear_left": {"titan_sensor": "titan0", "motor_channel": 2, "x_m": -hx, "y_m": hy, "angle_deg": 135.0, "invert_motor": False, "invert_encoder": False, "invert_rpm": False},
                "rear_right": {"titan_sensor": "titan0", "motor_channel": 3, "x_m": -hx, "y_m": -hy, "angle_deg": -135.0, "invert_motor": True, "invert_encoder": True, "invert_rpm": True},
            },
        },
        "3wd_omni": {
            "wheel_count": 3,
            "wheel_radius_from_center_m": round(omni_r, 4),
            "wheels": {
                "wheel_0": {"titan_sensor": "titan0", "motor_channel": 0, "angle_deg": 60.0, "invert_motor": False, "invert_encoder": False, "invert_rpm": False},
                "wheel_1": {"titan_sensor": "titan0", "motor_channel": 1, "angle_deg": 180.0, "invert_motor": False, "invert_encoder": False, "invert_rpm": False},
                "wheel_2": {"titan_sensor": "titan0", "motor_channel": 2, "angle_deg": 300.0, "invert_motor": False, "invert_encoder": False, "invert_rpm": False},
            },
        },
    }


# =============================================================================
# 2. ALL 9 IMPORTED STUDICA ROBOTS + CUSTOM ROBOT PRESETS
# =============================================================================

ROBOT_PROFILES: list[dict[str, Any]] = [
    {
        "id": "ws_base_robot_mecanum",
        "name": "WS Base Robot Mecanum",
        "category": "WorldSkills Base Robots (Kit 70211)",
        "tagline": "4WD Holonomic Mecanum • 100mm Slim Mecanum (#76246) • 4× Maverick 50.9:1 • Dual T-Mini LiDAR",
        "build_guide_id": "ws_base_robot_mecanum",
        "hero_image": "/build-guide/WS_Base_Robot_Mecanum/images/hero_overview.png",
        "drive_type": "4wd_mecanum",
        "chassis_mm": {"length": 432.0, "width": 368.0, "height": 345.0, "clearance": 26.0, "mass_kg": 6.8},
        "track_width_mm": 328.0,
        "wheelbase_mm": 288.0,
        "kit_selection": {
            "dc_motor": "75001-509",
            "wheel": "76246",
            "transmission": "77224H",
            "motor_controller": "70152_dual",
            "main_controller": "70174",
            "power_system": "70018_dual_hcpdb",
            "lidar": "70499_dual",
            "camera": "71044",
            "chassis_plate": "73998_73999",
            "auxiliary_sensors": ["70149", "72060"],
            "servos_encoders": [],
        },
        "sensor_extrinsics": {
            "lidar_main": {"x_m": 0.175, "y_m": 0.0, "z_m": 0.145, "yaw_deg": 0.0},
            "lidar_rear": {"x_m": -0.175, "y_m": 0.0, "z_m": 0.145, "yaw_deg": 180.0},
            "depth_camera_front": {"x_m": 0.215, "y_m": 0.0, "z_m": 0.235, "yaw_deg": 0.0},
        },
    },
    {
        "id": "ws_base_robot_diff_all_terrain",
        "name": "WS Base Robot Diff Drive (All-Terrain)",
        "category": "WorldSkills Base Robots (Kit 70211)",
        "tagline": "4WD Skid/Diff All-Terrain • 125mm Treaded Wheels (#76249) • 4× Maverick 50.9:1 • Dual T-Mini LiDAR",
        "build_guide_id": "ws_base_robot_diff_all_terrain",
        "hero_image": "/build-guide/WS_Base_Robot_Diff_Drive_All_Terrain/images/hero_overview.png",
        "drive_type": "4wd_diff",
        "chassis_mm": {"length": 445.0, "width": 395.0, "height": 358.0, "clearance": 38.0, "mass_kg": 7.1},
        "track_width_mm": 348.0,
        "wheelbase_mm": 288.0,
        "kit_selection": {
            "dc_motor": "75001-509",
            "wheel": "76249",
            "transmission": "77224H",
            "motor_controller": "70152_dual",
            "main_controller": "70174",
            "power_system": "70018_dual_hcpdb",
            "lidar": "70499_dual",
            "camera": "71044",
            "chassis_plate": "73998_73999",
            "auxiliary_sensors": ["70753"],
            "servos_encoders": [],
        },
        "sensor_extrinsics": {
            "lidar_main": {"x_m": 0.175, "y_m": 0.0, "z_m": 0.158, "yaw_deg": 0.0},
            "lidar_rear": {"x_m": -0.175, "y_m": 0.0, "z_m": 0.158, "yaw_deg": 180.0},
            "depth_camera_front": {"x_m": 0.215, "y_m": 0.0, "z_m": 0.248, "yaw_deg": 0.0},
        },
    },
    {
        "id": "ws_base_robot_diff_reg_wheel",
        "name": "WS Base Robot Diff Drive (Regular Wheel)",
        "category": "WorldSkills Base Robots (Kit 70211)",
        "tagline": "4WD Skid/Diff High-Grip • 100mm Drive Wheels 50A (#76262) • 4× Maverick 50.9:1 • Dual T-Mini LiDAR",
        "build_guide_id": "ws_base_robot_diff_reg_wheel",
        "hero_image": "/build-guide/WS_Base_Robot_Diff_Drive_Reg_Wheel/images/hero_overview.png",
        "drive_type": "4wd_diff",
        "chassis_mm": {"length": 432.0, "width": 362.0, "height": 345.0, "clearance": 26.0, "mass_kg": 6.6},
        "track_width_mm": 324.0,
        "wheelbase_mm": 288.0,
        "kit_selection": {
            "dc_motor": "75001-509",
            "wheel": "76262",
            "transmission": "77224H",
            "motor_controller": "70152_dual",
            "main_controller": "70174",
            "power_system": "70018_dual_hcpdb",
            "lidar": "70499_dual",
            "camera": "71044",
            "chassis_plate": "73998_73999",
            "auxiliary_sensors": ["70150"],
            "servos_encoders": [],
        },
        "sensor_extrinsics": {
            "lidar_main": {"x_m": 0.175, "y_m": 0.0, "z_m": 0.145, "yaw_deg": 0.0},
            "lidar_rear": {"x_m": -0.175, "y_m": 0.0, "z_m": 0.145, "yaw_deg": 180.0},
            "depth_camera_front": {"x_m": 0.215, "y_m": 0.0, "z_m": 0.235, "yaw_deg": 0.0},
        },
    },
    {
        "id": "ws_base_robot_xdrive",
        "name": "WS Base Robot X-Drive (Holonomic Omni)",
        "category": "WorldSkills Base Robots (Kit 70211)",
        "tagline": "4WD 45° X-Drive Holonomic • 4× 100mm Omni Wheels (#76272) • 4× Maverick 50.9:1 • Dual T-Mini LiDAR",
        "build_guide_id": "ws_base_robot_xdrive",
        "hero_image": "/build-guide/WS_Base_Robot_X_Drive/images/hero_overview.png",
        "drive_type": "4wd_xdrive",
        "chassis_mm": {"length": 448.0, "width": 448.0, "height": 345.0, "clearance": 26.0, "mass_kg": 6.7},
        "track_width_mm": 350.0,
        "wheelbase_mm": 350.0,
        "kit_selection": {
            "dc_motor": "75001-509",
            "wheel": "76272",
            "transmission": "direct_1_1",
            "motor_controller": "70152_dual",
            "main_controller": "70174",
            "power_system": "70018_dual_hcpdb",
            "lidar": "70499_dual",
            "camera": "71044",
            "chassis_plate": "73998_73999",
            "auxiliary_sensors": ["70149"],
            "servos_encoders": [],
        },
        "sensor_extrinsics": {
            "lidar_main": {"x_m": 0.175, "y_m": 0.0, "z_m": 0.145, "yaw_deg": 0.0},
            "lidar_rear": {"x_m": -0.175, "y_m": 0.0, "z_m": 0.145, "yaw_deg": 180.0},
            "depth_camera_front": {"x_m": 0.215, "y_m": 0.0, "z_m": 0.235, "yaw_deg": 0.0},
        },
    },
    {
        "id": "bordeaux_training_robot",
        "name": "Bordeaux WorldSkills Training Robot",
        "category": "Competition & Training Robots",
        "tagline": "Full Competition AMR • Cobra Line Follower (#70150) • IR/Ultrasonic • Manipulation Stack",
        "build_guide_id": "bordeaux_training_robot",
        "hero_image": "/build-guide/Bordeaux_Training_Robot/images/hero_overview.png",
        "drive_type": "4wd_mecanum",
        "chassis_mm": {"length": 450.0, "width": 380.0, "height": 420.0, "clearance": 28.0, "mass_kg": 7.5},
        "track_width_mm": 310.0,
        "wheelbase_mm": 280.0,
        "kit_selection": {
            "dc_motor": "75001-509",
            "wheel": "76272",
            "transmission": "76226_76227",
            "motor_controller": "70152_dual",
            "main_controller": "70174",
            "power_system": "70018_single",
            "lidar": "70499_single",
            "camera": "71044",
            "chassis_plate": "u_channel_rect",
            "auxiliary_sensors": ["70150", "40117", "70753", "72060"],
            "servos_encoders": ["75002", "75051"],
        },
        "sensor_extrinsics": {
            "lidar_main": {"x_m": 0.140, "y_m": 0.0, "z_m": 0.180, "yaw_deg": 0.0},
            "depth_camera_front": {"x_m": 0.200, "y_m": 0.0, "z_m": 0.260, "yaw_deg": 0.0},
        },
    },
    {
        "id": "building_a_basic_amr",
        "name": "Modular Basic AMR (Drive Base + Elevator + OMS)",
        "category": "Competition & Training Robots",
        "tagline": "Modular 4-Stage AMR • Drive Base + A-Frame + 250mm Linear Slide Elevator (#72064) + Servo OMS",
        "build_guide_id": "building_a_basic_amr",
        "hero_image": "/build-guide/Building_A_Basic_AMR/images/hero_overview.png",
        "drive_type": "4wd_diff",
        "chassis_mm": {"length": 485.0, "width": 435.0, "height": 551.0, "clearance": 28.0, "mass_kg": 6.4},
        "track_width_mm": 340.0,
        "wheelbase_mm": 288.0,
        "kit_selection": {
            "dc_motor": "75001-509",
            "wheel": "76272",
            "transmission": "direct_1_1",
            "motor_controller": "70152_single",
            "main_controller": "70174",
            "power_system": "70018_single",
            "lidar": "70499_single",
            "camera": "none",
            "chassis_plate": "u_channel_rect",
            "auxiliary_sensors": ["72060"],
            "servos_encoders": ["75002", "75007"],
        },
        "sensor_extrinsics": {
            "lidar_main": {"x_m": 0.120, "y_m": 0.0, "z_m": 0.140, "yaw_deg": 0.0},
            "depth_camera_front": {"x_m": 0.200, "y_m": 0.0, "z_m": 0.200, "yaw_deg": 0.0},
        },
    },
    {
        "id": "drive_train_frame_1",
        "name": "Drive Train Frame 1 (4WD Rectangular Direct-Drive)",
        "category": "Modular Drivetrain Frames",
        "tagline": "394×424mm U-Channel Frame • 4× Maverick Direct-Drive • 100mm Omni/Drive Wheels",
        "build_guide_id": "drive_train_frame_1",
        "hero_image": "/build-guide/Drive_Train_Frame_1/images/hero_overview.png",
        "drive_type": "4wd_diff",
        "chassis_mm": {"length": 424.0, "width": 394.0, "height": 126.0, "clearance": 26.0, "mass_kg": 3.4},
        "track_width_mm": 344.0,
        "wheelbase_mm": 288.0,
        "kit_selection": {
            "dc_motor": "75001-509",
            "wheel": "76272",
            "transmission": "direct_1_1",
            "motor_controller": "70152_single",
            "main_controller": "70174",
            "power_system": "70018_single",
            "lidar": "none",
            "camera": "none",
            "chassis_plate": "u_channel_rect",
            "auxiliary_sensors": [],
            "servos_encoders": [],
        },
        "sensor_extrinsics": {
            "lidar_main": {"x_m": 0.100, "y_m": 0.0, "z_m": 0.130, "yaw_deg": 0.0},
            "depth_camera_front": {"x_m": 0.180, "y_m": 0.0, "z_m": 0.130, "yaw_deg": 0.0},
        },
    },
    {
        "id": "drive_train_frame_2",
        "name": "Drive Train Frame 2 (3WD 60° Kiwi Omni)",
        "category": "Modular Drivetrain Frames",
        "tagline": "440×417mm Triangular 120° Frame • 3× Maverick Direct-Drive • 3× 100mm Omni Wheels (#76272)",
        "build_guide_id": "drive_train_frame_2",
        "hero_image": "/build-guide/Drive_Train_Frame_2/images/hero_overview.png",
        "drive_type": "3wd_omni",
        "chassis_mm": {"length": 440.0, "width": 417.0, "height": 129.0, "clearance": 26.0, "mass_kg": 3.1},
        "track_width_mm": 320.0,
        "wheelbase_mm": 320.0,
        "omni_radius_mm": 175.0,
        "kit_selection": {
            "dc_motor": "75001-509",
            "wheel": "76272",
            "transmission": "direct_1_1",
            "motor_controller": "70152_single",
            "main_controller": "70174",
            "power_system": "70018_single",
            "lidar": "none",
            "camera": "none",
            "chassis_plate": "u_channel_kiwi",
            "auxiliary_sensors": [],
            "servos_encoders": [],
        },
        "sensor_extrinsics": {
            "lidar_main": {"x_m": 0.0, "y_m": 0.0, "z_m": 0.140, "yaw_deg": 0.0},
            "depth_camera_front": {"x_m": 0.180, "y_m": 0.0, "z_m": 0.140, "yaw_deg": 0.0},
        },
    },
    {
        "id": "drive_train_frame_3",
        "name": "Drive Train Frame 3 (Right-Angle Bevel Gear)",
        "category": "Modular Drivetrain Frames",
        "tagline": "411×338mm Compact Frame • 13T/26T Helical Bevel Gear 2:1 (#77223H) • 4× Wheels",
        "build_guide_id": "drive_train_frame_3",
        "hero_image": "/build-guide/Drive_Train_Frame_3/images/hero_overview.png",
        "drive_type": "4wd_diff",
        "chassis_mm": {"length": 411.0, "width": 338.0, "height": 123.0, "clearance": 25.0, "mass_kg": 3.5},
        "track_width_mm": 300.0,
        "wheelbase_mm": 260.0,
        "kit_selection": {
            "dc_motor": "75001-192",
            "wheel": "76272",
            "transmission": "77223H",
            "motor_controller": "70152_single",
            "main_controller": "70174",
            "power_system": "70018_single",
            "lidar": "none",
            "camera": "none",
            "chassis_plate": "u_channel_rect",
            "auxiliary_sensors": [],
            "servos_encoders": [],
        },
        "sensor_extrinsics": {
            "lidar_main": {"x_m": 0.100, "y_m": 0.0, "z_m": 0.130, "yaw_deg": 0.0},
            "depth_camera_front": {"x_m": 0.180, "y_m": 0.0, "z_m": 0.130, "yaw_deg": 0.0},
        },
    },
    {
        "id": "custom_robot",
        "name": "Custom Robot Configuration",
        "category": "Custom Build",
        "tagline": "Start from scratch or mix any Kit 70211 parts + custom motors, wheels, gears, sensors & dimensions",
        "build_guide_id": None,
        "hero_image": "/static/assets/roboskills_icon.svg",
        "drive_type": "4wd_mecanum",
        "chassis_mm": {"length": 400.0, "width": 340.0, "height": 280.0, "clearance": 30.0, "mass_kg": 5.0},
        "track_width_mm": 300.0,
        "wheelbase_mm": 260.0,
        "kit_selection": {
            "dc_motor": "custom",
            "wheel": "custom",
            "transmission": "custom",
            "motor_controller": "custom",
            "main_controller": "70174",
            "power_system": "custom",
            "lidar": "custom",
            "camera": "custom",
            "chassis_plate": "custom",
            "auxiliary_sensors": [],
            "servos_encoders": [],
        },
        "sensor_extrinsics": {
            "lidar_main": {"x_m": 0.120, "y_m": 0.0, "z_m": 0.140, "yaw_deg": 0.0},
            "depth_camera_front": {"x_m": 0.200, "y_m": 0.0, "z_m": 0.180, "yaw_deg": 0.0},
        },
    },
]

ROBOT_PROFILES_BY_ID: dict[str, dict[str, Any]] = {p["id"]: p for p in ROBOT_PROFILES}


def _find_item(category: str, item_id: str) -> dict[str, Any]:
    items = KIT_70211_CATALOG.get(category, [])
    for it in items:
        if it["id"] == item_id:
            return it
    return items[0] if items else {}


def build_configs_from_profile(
    profile_id: str,
    overrides: dict[str, Any] | None = None,
    base_sensors: dict[str, Any] | None = None,
    base_hwio: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate complete mechanical.yaml, sensors.yaml, hardware_io.yaml, and active_robot.json
    from a selected robot profile + optional custom part/parameter overrides.
    """
    prof = copy.deepcopy(ROBOT_PROFILES_BY_ID.get(profile_id) or ROBOT_PROFILES[0])
    ov = overrides or {}

    sel = copy.deepcopy(prof["kit_selection"])
    if isinstance(ov.get("kit_selection"), dict):
        sel.update(ov["kit_selection"])

    custom_params = copy.deepcopy(ov.get("custom_params") or {})

    motor = copy.deepcopy(_find_item("dc_motors", sel.get("dc_motor", "75001-509")))
    wheel = copy.deepcopy(_find_item("wheels", sel.get("wheel", "76246")))
    trans = copy.deepcopy(_find_item("transmissions", sel.get("transmission", "77224H")))
    mctrl = copy.deepcopy(_find_item("motor_controllers", sel.get("motor_controller", "70152_dual")))
    power = copy.deepcopy(_find_item("power_systems", sel.get("power_system", "70018_dual_hcpdb")))
    lidar = copy.deepcopy(_find_item("lidars", sel.get("lidar", "70499_dual")))
    cam = copy.deepcopy(_find_item("cameras", sel.get("camera", "71044")))

    # Apply custom overrides on any part category
    if isinstance(custom_params.get("dc_motor"), dict):
        motor.update({k: v for k, v in custom_params["dc_motor"].items() if v is not None and v != ""})
    if isinstance(custom_params.get("wheel"), dict):
        wheel.update({k: v for k, v in custom_params["wheel"].items() if v is not None and v != ""})
    if isinstance(custom_params.get("transmission"), dict):
        trans.update({k: v for k, v in custom_params["transmission"].items() if v is not None and v != ""})
    if isinstance(custom_params.get("motor_controller"), dict):
        mctrl.update({k: v for k, v in custom_params["motor_controller"].items() if v is not None and v != ""})
    if isinstance(custom_params.get("power_system"), dict):
        power.update({k: v for k, v in custom_params["power_system"].items() if v is not None and v != ""})
    if isinstance(custom_params.get("lidar"), dict):
        lidar.update({k: v for k, v in custom_params["lidar"].items() if v is not None and v != ""})
    if isinstance(custom_params.get("camera"), dict):
        cam.update({k: v for k, v in custom_params["camera"].items() if v is not None and v != ""})

    drive_type = ov.get("drive_type") or prof["drive_type"]
    ch_mm = copy.deepcopy(prof["chassis_mm"])
    if isinstance(ov.get("chassis_mm"), dict):
        ch_mm.update({k: float(v) for k, v in ov["chassis_mm"].items() if v is not None})

    track_m = float(ov.get("track_width_mm", prof["track_width_mm"])) / 1000.0
    wheelbase_m = float(ov.get("wheelbase_mm", prof["wheelbase_mm"])) / 1000.0
    omni_r_m = float(ov.get("omni_radius_mm", prof.get("omni_radius_mm", 170.0))) / 1000.0

    wheel_d_m = float(wheel.get("diameter_mm", 100.0)) / 1000.0
    wheel_w_m = float(wheel.get("width_mm", 30.0)) / 1000.0
    gear_ratio = float(motor.get("gear_ratio", 50.9))
    motor_ticks = float(motor.get("ticks_per_motor_rev", 1425.1))
    motor_t = max(1, int(trans.get("motor_teeth", 1)))
    wheel_t = max(1, int(trans.get("wheel_teeth", 1)))
    ext_ratio = round(wheel_t / motor_t, 4)
    eff_ticks = round(motor_ticks * ext_ratio, 2)
    dist_per_tick = _calc_dist_per_tick(wheel_d_m, motor_ticks, ext_ratio)

    mechanical = {
        "schema_version": "2.0",
        "config_type": "mechanical_geometry",
        "profile_name": prof["id"],
        "robot_display_name": ov.get("custom_name") or prof["name"],
        "display_unit": "mm",
        "drive_type": drive_type,
        "kit_70211_selection": sel,
        "custom_part_params": custom_params,
        "chassis": {
            "length_m": round(float(ch_mm["length"]) / 1000.0, 4),
            "width_m": round(float(ch_mm["width"]) / 1000.0, 4),
            "height_m": round(float(ch_mm["height"]) / 1000.0, 4),
            "ground_clearance_m": round(float(ch_mm.get("clearance", 28.0)) / 1000.0, 4),
            "base_footprint_z_offset_m": round(-wheel_d_m / 2.0, 4),
            "mass_kg": float(ch_mm.get("mass_kg", 5.5)),
        },
        "drivetrain": {
            "wheel_type": wheel.get("legacy_key", "custom"),
            "wheel_sku": wheel.get("sku", "CUSTOM"),
            "wheel_diameter_m": round(wheel_d_m, 4),
            "wheel_radius_m": round(wheel_d_m / 2.0, 4),
            "wheel_width_m": round(wheel_w_m, 4),
            "motor_sku": motor.get("sku", "CUSTOM"),
            "motor_gearbox_preset": motor.get("id", "custom"),
            "external_gear_preset": trans.get("id", "custom"),
            "motor_gear_teeth": motor_t,
            "wheel_gear_teeth": wheel_t,
            "internal_gearbox_ratio": gear_ratio,
            "external_gear_ratio": ext_ratio,
            "chain_length_m": float(custom_params.get("transmission", {}).get("chain_length_mm", 0.0)) / 1000.0,
            "belt_length_m": 0.0,
            "rack_length_m": 0.0,
            "encoder": {
                "mode": "quadrature",
                "motor_ticks_per_rev": motor_ticks,
                "ticks_per_wheel_rev": eff_ticks,
                "dist_per_tick_m": dist_per_tick,
            },
            "limits": {
                "max_linear_speed_mps": 0.55,
                "max_angular_speed_radps": 2.0,
                "min_start_duty": 0.16,
                "accel_duty_per_sec": 2.5,
                "decel_duty_per_sec": 3.5,
                "cmd_vel_timeout_sec": 0.50,
            },
        },
        "drive_geometry": _base_drive_geometry(track_m, wheelbase_m, omni_r_m),
    }

    # Build sensors.yaml preserving driver structure
    sensors = copy.deepcopy(base_sensors) if base_sensors else {
        "schema_version": "2.0",
        "config_type": "sensor_extrinsics",
        "coordinate_convention": "REP-103",
        "parent_frame": "base_link",
        "display_unit": "mm",
        "sensors": {},
    }
    s_map = sensors.setdefault("sensors", {})
    ext_prof = prof.get("sensor_extrinsics", {})

    lidar_installed = int(lidar.get("count", 1)) > 0
    l_main = s_map.setdefault("lidar_main", {
        "name": lidar.get("name", "T-Mini LiDAR"),
        "category": "lidar_2d",
        "driver_package": "ydlidar_ros2_driver",
        "ros_node": "ydlidar_ros2_driver_node",
        "topics": {"scan": "/scan"},
        "frame_id": "laser_frame",
        "driver_params": {},
        "extrinsics": {"x_m": 0.175, "y_m": 0.0, "z_m": 0.145, "roll_deg": 0.0, "pitch_deg": 0.0, "yaw_deg": 0.0},
    })
    l_main["name"] = lidar.get("name", "Studica T-Mini LiDAR")
    l_main["kit_sku"] = lidar.get("sku", "70499")
    l_main["installed"] = lidar_installed
    l_main["enabled"] = lidar_installed
    l_main.setdefault("driver_params", {}).update({
        "port": lidar.get("port", "/dev/ydlidar"),
        "baudrate": int(lidar.get("baudrate", 230400)),
        "range_min": float(lidar.get("range_min_m", 0.05)),
        "range_max": float(lidar.get("range_max_m", 12.0)),
        "frequency": float(lidar.get("frequency_hz", 10.0)),
    })
    if "lidar_main" in ext_prof:
        l_main.setdefault("extrinsics", {}).update({
            "x_m": ext_prof["lidar_main"]["x_m"],
            "y_m": ext_prof["lidar_main"]["y_m"],
            "z_m": ext_prof["lidar_main"]["z_m"],
            "roll_deg": 0.0,
            "pitch_deg": 0.0,
            "yaw_deg": ext_prof["lidar_main"].get("yaw_deg", 0.0),
        })

    # Dual LiDAR support (Front + Rear T-Mini #70499 on all 4 WS Base Robots)
    if int(lidar.get("count", 1)) >= 2:
        l_rear_ext = ext_prof.get("lidar_rear", {"x_m": -0.175, "y_m": 0.0, "z_m": 0.145, "yaw_deg": 180.0})
        s_map["lidar_rear"] = {
            "name": "Studica T-Mini Pro LiDAR (Rear 360°)",
            "kit_sku": lidar.get("sku", "70499"),
            "category": "lidar_2d",
            "installed": True,
            "enabled": True,
            "driver_package": "ydlidar_ros2_driver",
            "ros_node": "ydlidar_rear_driver_node",
            "topics": {"scan": "/scan_rear"},
            "driver_params": {
                "port": lidar.get("rear_port", "/dev/ydlidar_rear"),
                "baudrate": int(lidar.get("baudrate", 230400)),
                "range_min": float(lidar.get("range_min_m", 0.05)),
                "range_max": float(lidar.get("range_max_m", 12.0)),
                "frequency": float(lidar.get("frequency_hz", 10.0)),
            },
            "frame_id": "laser_rear_frame",
            "extrinsics": {
                "x_m": l_rear_ext["x_m"],
                "y_m": l_rear_ext["y_m"],
                "z_m": l_rear_ext["z_m"],
                "roll_deg": 0.0,
                "pitch_deg": 0.0,
                "yaw_deg": l_rear_ext.get("yaw_deg", 180.0),
            },
        }
    elif "lidar_rear" in s_map:
        s_map["lidar_rear"]["installed"] = False
        s_map["lidar_rear"]["enabled"] = False

    cam_installed = bool(cam.get("installed", True))
    c_front = s_map.setdefault("depth_camera_front", {
        "name": cam.get("name", "Studica 3D Depth Camera"),
        "category": "depth_camera",
        "driver_package": "orbbec_camera",
        "launch_file": "gemini_e.launch.py",
        "ros_node": "camera/camera",
        "topics": {"rgb": "/camera/color/image_raw", "depth": "/camera/depth/image_raw", "points": "/camera/depth/points"},
        "frame_id": "camera_link",
        "extrinsics": {"x_m": 0.215, "y_m": 0.0, "z_m": 0.235, "roll_deg": 0.0, "pitch_deg": 0.0, "yaw_deg": 0.0},
    })
    c_front["name"] = cam.get("name", "Studica 3D Depth Camera (#71044)")
    c_front["kit_sku"] = cam.get("sku", "71044")
    c_front["installed"] = cam_installed
    c_front["enabled"] = cam_installed
    if "depth_camera_front" in ext_prof:
        c_front.setdefault("extrinsics", {}).update({
            "x_m": ext_prof["depth_camera_front"]["x_m"],
            "y_m": ext_prof["depth_camera_front"]["y_m"],
            "z_m": ext_prof["depth_camera_front"]["z_m"],
            "roll_deg": 0.0,
            "pitch_deg": 0.0,
            "yaw_deg": ext_prof["depth_camera_front"].get("yaw_deg", 0.0),
        })

    # Build hardware_io.yaml
    hwio = copy.deepcopy(base_hwio) if base_hwio else {
        "schema_version": "2.0",
        "config_type": "hardware_io",
        "power": {},
        "titan_controllers": {},
        "digital_outputs": {},
        "digital_inputs": {},
        "actuators": {},
    }
    hwio.setdefault("power", {}).update({
        "installed": True,
        "always_enabled": True,
        "battery_count": int(power.get("battery_count", 2)),
        "nominal_voltage_v": float(power.get("nominal_voltage_v", 12.0)),
        "low_voltage_warn_v": float(power.get("low_warn_v", 11.4)),
        "low_voltage_critical_v": float(power.get("low_critical_v", 10.8)),
        "kit_sku": power.get("sku", "70018"),
    })
    can_ids = mctrl.get("can_ids", [42])
    if isinstance(can_ids, int):
        can_ids = [can_ids]
    t0 = hwio.setdefault("titan_controllers", {}).setdefault("titan0", {"installed": True, "enabled": True, "channels": {}})
    t0["can_id"] = int(can_ids[0]) if can_ids else 42
    t0["motor_freq"] = int(mctrl.get("motor_freq_hz", 15600))
    t0["installed"] = True
    t0["enabled"] = True

    if int(mctrl.get("count", 1)) >= 2:
        hwio["titan_controllers"]["titan1"] = {
            "installed": True,
            "enabled": True,
            "can_id": int(can_ids[1]) if len(can_ids) > 1 else 43,
            "motor_freq": int(mctrl.get("motor_freq_hz", 15600)),
            "encoder_rate_hz": 20,
            "motor_update_rate_hz": 50,
            "limit_switches": False,
            "enable_freshness": False,
            "service": "/titan1/titan_cmd",
            "channels": {f"m_{i}": {"role": "auxiliary", "installed": False, "encoder_mode": "quadrature"} for i in range(4)},
        }
    elif "titan1" in hwio["titan_controllers"]:
        hwio["titan_controllers"]["titan1"]["installed"] = False
        hwio["titan_controllers"]["titan1"]["enabled"] = False

    # Auxiliary sensors enablement from Kit 70211 selection
    aux_sel = set(sel.get("auxiliary_sensors") or [])
    din = hwio.setdefault("digital_inputs", {})
    if "ultrasonic_front" in din:
        din["ultrasonic_front"]["installed"] = "70753" in aux_sel
        din["ultrasonic_front"]["enabled"] = "70753" in aux_sel
    if "cobra_line_sensor" in din:
        din["cobra_line_sensor"]["installed"] = "70150" in aux_sel
        din["cobra_line_sensor"]["enabled"] = "70150" in aux_sel
    if "sharp_ir_sensor" in din:
        din["sharp_ir_sensor"]["installed"] = "40117" in aux_sel
        din["sharp_ir_sensor"]["enabled"] = "40117" in aux_sel
    if "limit_switch_aux" in din:
        din["limit_switch_aux"]["installed"] = "72060" in aux_sel
        din["limit_switch_aux"]["enabled"] = "72060" in aux_sel

    act = hwio.setdefault("actuators", {})
    if "light_tower" in act:
        act["light_tower"]["installed"] = bool(power.get("has_led_tower", False))
        act["light_tower"]["enabled"] = bool(power.get("has_led_tower", False))

    active_robot = {
        "robot_id": prof["id"],
        "name": ov.get("custom_name") or prof["name"],
        "category": prof["category"],
        "build_guide_id": prof.get("build_guide_id"),
        "hero_image": prof.get("hero_image"),
        "drive_type": drive_type,
        "kit_selection": sel,
        "custom_params": custom_params,
        "summary": {
            "motor": motor.get("name"),
            "wheel": wheel.get("name"),
            "transmission": trans.get("name"),
            "motor_controller": mctrl.get("name"),
            "lidar": lidar.get("name"),
            "camera": cam.get("name"),
            "power": power.get("name"),
            "dist_per_tick_m": dist_per_tick,
            "ticks_per_wheel_rev": eff_ticks,
        },
    }

    return {
        "active_robot": active_robot,
        "mechanical": mechanical,
        "sensors": sensors,
        "hardware_io": hwio,
    }
