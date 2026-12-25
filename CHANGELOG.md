# Changelog — RoboSkills Studio

All updates to the AMR Platform (Kit 70211 Compatible) platform ship from this unified VS Code Robotics Studio.

## [0.2.0] — Multi-Robot 3D Studio, Kit 70211 Customizer & Visual Tutorials
### Added
- **All 9 Imported Studica STEP Assemblies as Interactive 3D Building Manuals**:
  - `WS Base Robot Mecanum` (12 Steps / 37 Sub-Steps)
  - `WS Base Robot Diff Drive (All-Terrain)` (12 Steps, 125mm All-Terrain `#76249`)
  - `WS Base Robot Diff Drive (Regular Wheel)` (12 Steps, 100mm Drive 50A `#76262`)
  - `WS Base Robot X-Drive` (12 Steps, 4× 45° Holonomic 100mm Omni `#76272`)
  - `Bordeaux WorldSkills Training Robot` (7 Steps, 73 part types)
  - `Modular Basic AMR` (5 Steps: Drive Base, A-Frame, 250mm Linear Slide Elevator, OMS)
  - `Drive Train Frame 1` (4WD Rect), `Drive Train Frame 2` (3WD 60° Kiwi), `Drive Train Frame 3` (13T/26T Bevel)
- **Robot-First Selection & Kit 70211 / Custom Hardware Configurator**:
  - New `application/core/kit_70211_catalog.py` & `/api/v1/robots/profiles` + `/api/v1/robots/select` APIs.
  - Step 1 in Beginner Cockpit (`1. Choose Robot`), Pro Console (`Tab 0: Select Robot & Kit 70211`), and VS Code Command (`RoboSkills: Select Robot Preset or Custom Robot...`).
  - Pre-sets all mechanical, kinematics (`2wd_diff`, `4wd_diff`, `4wd_mecanum`, `4wd_xdrive`, `3wd_omni`), dual T-Mini LiDAR, 3D camera, Titan CAN, and GPIO settings automatically on robot selection, with full **Kit 70211 + Custom Parameter** customization for every part category (all 5 Maverick DC Motors, 5 Wheels, Gears/Belts/Chains, Controllers, Power, LiDAR, Camera, Auxiliary Sensors, Servos/Encoders, and Chassis).
- **VS Code Extension v0.2.0 (`roboskills-studio-0.2.0.vsix`)**:
  - Multi-robot 3D Build Guide Webview selector (switch between all 9 robots & dynamic steps).
  - Expandable Activity Bar tree listing all 9 robots + Active Robot status indicator.
- **2-Step Illustrated Tutorials & Interactive Web Home Page**:
  - 12 high-resolution annotated screenshots (**strictly max 2 steps per screen** with click highlights and exact commands).
  - Full VS Code installation tutorial (`docs/tutorials/INSTALL_VSCODE_TUTORIAL.md`), complete User Guide & All-Functions Reference (`docs/tutorials/USER_GUIDE_TUTORIAL.md`), and interactive web Home Page (`index.html`).

## [0.1.0] — Initial Unified Platform Release
- Merged Standalone Dashboard, VS Code Extension, Interactive 3D Building Instructions (`WS Base Robot Mecanum` V1.15), and Kit 70211 Catalog into RoboSkills Studio.
