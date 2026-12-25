# RoboSkills Studio — Third-Party Licenses, Trademarks & IP Notices

> **Independent Project Notice:** RoboSkills Studio (`RoboSkillsClub`) is an independent, unofficial open-source educational robotics project. It is **not** affiliated with, endorsed by, or sponsored by **Studica Limited** or **WorldSkills International**. All third-party trademarks belong to their respective owners and are cited solely for factual hardware compatibility.

## Zero Third-Party Proprietary Assets Policy
- **No third-party CAD / STEP meshes** are redistributed in this repository. All bundled 3D WebGL building scenes (`robot_scene_data.js`) and PNG schematics are 100% original procedural parametric geometry generated from factual kit dimensions. Users who have legally downloaded official vendor STEP files for local personal/classroom use may import them privately on their own machine via `tools/import_local_step.py` (Bring-Your-Own-CAD).
- **No third-party product photographs or vendor logos** are redistributed. All hardware reference visuals in `dashboard/frontend/assets/parts/` are 100% original open-source technical schematics.
- **No proprietary vendor binaries** (`/usr/local/lib/vmxpi/`, Orbbec proprietary runtime blobs, etc.) are redistributed in Git.

## Upstream Open-Source Dependencies

| Component | Upstream Repository / Source | License | Redistribution Note |
| :--- | :--- | :--- | :--- |
| **Studica ROS 2 (`studica_control`)** | https://github.com/Studica-Robotics/ROS2 | Apache-2.0 | Referenced as an external upstream ROS 2 driver installed on the robot; not vendored in Git. |
| **VMX-pi HAL** | Kauai Labs / Vendor OS Image | Vendor / MIT Headers | Preserved in-place on the robot's existing OS image; **never** redistributed in Git or release zips. |
| **YDLIDAR ROS 2 Driver** | https://github.com/YDLIDAR/ydlidar_ros2_driver | Apache-2.0 / MIT | Installed from upstream open-source repositories. |
| **OrbbecSDK_ROS2** | https://github.com/orbbec/OrbbecSDK_ROS2 | Apache-2.0 | Installed from upstream; proprietary runtime binaries are not bundled in Git. |
| **ROS 2 Humble / Navigation2 / SLAM Toolbox / RTAB-Map** | https://docs.ros.org/en/humble/ | Apache-2.0 / BSD-3-Clause / LGPL-2.1 | Installed via official Ubuntu/ROS 2 apt repositories. |
| **FastAPI / Uvicorn / Paramiko / Pydantic / PyYAML / Zeroconf** | PyPI | MIT / BSD / LGPL-2.1 | Installed via standard Python `pip` / virtual environment. |
