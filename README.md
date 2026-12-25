# 🚀 RoboSkills Studio V0.2 — Unified Open-Source VS Code Robotics Studio

**Build • Select • Configure • Setup • Control — Independent Open-Source Autonomous Mobile Robotics (AMR) Platform — Compatible with Studica® Kit 70211**


> **⚖️ Independent Open-Source Educational Project (Trademark & IP Notice):**  
> **RoboSkills Studio** is an independent, unofficial open-source educational robotics platform. It is **not** affiliated with, endorsed by, or sponsored by **Studica Limited** or **WorldSkills International**. All product names, SKUs (e.g., Kit `70211`), and trademarks (`Studica®`, `WorldSkills®`) belong to their respective owners and are referenced solely for factual hardware compatibility.  
> **100% Original Assets & Bring-Your-Own-CAD (BYO-CAD):** All bundled 3D WebGL robot models and schematic images are 100% original procedural graphics—zero proprietary CAD meshes or copyrighted vendor photos are redistributed. Users who legally download official STEP files locally can import them privately via `tools/import_local_step.py`.

[![Version](https://img.shields.io/badge/RoboSkills_Studio-V0.2.0-0284c7?style=for-the-badge)](VERSION)
[![Robots](https://img.shields.io/badge/3D_Robot_Guides-9_AMR_Presets-f97316?style=for-the-badge)](#9-imported-studica-robots--interactive-3d-building-instructions)
[![Kit](https://img.shields.io/badge/Studica_Kit-70211_Full_Collection-10b981?style=for-the-badge)](#kit-70211-standard--custom-hardware-configurator)
[![ROS2](https://img.shields.io/badge/ROS_2-Humble_%2B_CycloneDDS-7c3aed?style=for-the-badge)](docs/tutorials/USER_GUIDE_TUTORIAL.md)

> **🌐 Interactive Web Home Page:** Open [`index.html`](index.html) (or live Firebase/GitHub Pages site) to browse all **9 interactive 3D robot building manuals**, inspect every **2-step illustrated tutorial screen**, and download the VS Code `.vsix` extension directly.

---

## 📚 Illustrated Step-by-Step Tutorials (Strictly 2 Steps Per Screen)

| Guide | What You Will Learn | Link |
| :--- | :--- | :--- |
| **📘 Tutorial 1: Install in VS Code** | 6 visual screens (12 labeled & highlighted steps — **max 2 steps per screen**) showing exact clicks & commands on Ubuntu 22.04 (plus macOS/Windows callouts) | **[Open VS Code Install Tutorial →](docs/tutorials/INSTALL_VSCODE_TUTORIAL.md)** |
| **🤖 Tutorial 2: Complete User Guide & All Functions** | 1st: 3D Building Instructions (9 robots) → 2nd: Robot Selector & Kit 70211 / Custom Config → 3rd: Laptop & VMX2 Robot Setup → 4th: Complete explanation of **every single function** in the software | **[Open Complete User Guide →](docs/tutorials/USER_GUIDE_TUTORIAL.md)** |
| **📦 Pre-Built VS Code Extension** | Ready-to-install `.vsix` package (`roboskills-studio-0.2.0.vsix`) | **[Download VSIX Package →](release/roboskills-studio-0.2.0.vsix)** |

---

## 🤖 9 Modular AMR Robot Presets & Interactive 3D Building Instructions

All 9 modular AMR robot configurations are provided as **100% original offline interactive WebGL 3D procedural schematic manuals** (zero third-party CAD meshes redistributed; private local STEP import supported via `tools/import_local_step.py`) (orbit 360°, SolidWorks CAD feature edges, animated sub-step installation, exploded view, and Kit 70211 BOM).

### WorldSkills 2026 Base Robots (Kit 70211)

| WS Base Robot Mecanum | WS Base Diff Drive (All-Terrain) | WS Base Diff Drive (Regular Wheel) | WS Base Robot X-Drive |
| :---: | :---: | :---: | :---: |
| ![Mecanum](building_instructions/WS_Base_Robot_Mecanum/images/hero_overview.png) | ![All-Terrain](building_instructions/WS_Base_Robot_Diff_Drive_All_Terrain/images/hero_overview.png) | ![Reg Wheel](building_instructions/WS_Base_Robot_Diff_Drive_Reg_Wheel/images/hero_overview.png) | ![X-Drive](building_instructions/WS_Base_Robot_X_Drive/images/hero_overview.png) |
| `4wd_mecanum` • 12 Steps / 37 Sub-Steps • 100mm Mecanum (`#76246`) | `4wd_diff` • 12 Steps • 125mm All-Terrain (`#76249`) | `4wd_diff` • 12 Steps • 100mm Drive 50A (`#76262`) | `4wd_xdrive` • 12 Steps • 4× 45° Omni (`#76272`) |
| [3D Manual](building_instructions/WS_Base_Robot_Mecanum/BUILDING_INSTRUCTIONS.html) • [BOM](building_instructions/WS_Base_Robot_Mecanum/parts_list.md) | [3D Manual](building_instructions/WS_Base_Robot_Diff_Drive_All_Terrain/BUILDING_INSTRUCTIONS.html) • [BOM](building_instructions/WS_Base_Robot_Diff_Drive_All_Terrain/parts_list.md) | [3D Manual](building_instructions/WS_Base_Robot_Diff_Drive_Reg_Wheel/BUILDING_INSTRUCTIONS.html) • [BOM](building_instructions/WS_Base_Robot_Diff_Drive_Reg_Wheel/parts_list.md) | [3D Manual](building_instructions/WS_Base_Robot_X_Drive/BUILDING_INSTRUCTIONS.html) • [BOM](building_instructions/WS_Base_Robot_X_Drive/parts_list.md) |

### Competition, Training & Modular Drivetrain Frames

| Bordeaux Training Robot | Modular Basic AMR (Elevator + OMS) | Drive Train Frame 1 (4WD) | Drive Train Frame 2 (3WD Kiwi) | Drive Train Frame 3 (Bevel) |
| :---: | :---: | :---: | :---: | :---: |
| ![Bordeaux](building_instructions/Bordeaux_Training_Robot/images/hero_overview.png) | ![Basic AMR](building_instructions/Building_A_Basic_AMR/images/hero_overview.png) | ![Frame 1](building_instructions/Drive_Train_Frame_1/images/hero_overview.png) | ![Frame 2](building_instructions/Drive_Train_Frame_2/images/hero_overview.png) | ![Frame 3](building_instructions/Drive_Train_Frame_3/images/hero_overview.png) |
| 7 Steps • 73 Part Types | 5 Steps • 49 Part Types | 3 Steps • 4WD Rect | 3 Steps • 3WD 60° Kiwi | 4 Steps • 13T/26T Bevel |
| [3D Manual](building_instructions/Bordeaux_Training_Robot/BUILDING_INSTRUCTIONS.html) | [3D Manual](building_instructions/Building_A_Basic_AMR/BUILDING_INSTRUCTIONS.html) | [3D Manual](building_instructions/Drive_Train_Frame_1/BUILDING_INSTRUCTIONS.html) | [3D Manual](building_instructions/Drive_Train_Frame_2/BUILDING_INSTRUCTIONS.html) | [3D Manual](building_instructions/Drive_Train_Frame_3/BUILDING_INSTRUCTIONS.html) |

---

## ⚙️ Kit 70211 Standard & Custom Hardware Configurator

When you open RoboSkills Studio, **Step 1** lets you pick any of the **9 imported robots** (or **Custom Robot**). Selecting a robot **automatically pre-sets all mechanical, kinematic, sensor, and GPIO parameters**, and you can customize **every single hardware category** compatible with **Kit 70211** list OR enter **Custom Parameters**:

- **DC Motors (5 Kit 70211 Models + Custom):** Maverick Planetary `19.2:1` (`#75001-192`), `26.9:1` (`#75001-269`), `50.9:1` (`#75001-509`), `71.2:1` (`#75001-712`), `99.5:1` (`#75001-995`), or **Custom DC Motor** (ratio, ticks/rev, RPM, stall torque).
- **Wheels (5 Kit 70211 Models + Custom):** 100mm Slim Mecanum (`#76246`), 125mm All-Terrain (`#76249`), 100mm Drive 50A (`#76262`), 100mm Omni (`#76272`), 38mm Omni (`#76259`), or **Custom Wheel** (diameter mm, width mm).
- **External Gears / Belts / Chains (+ Custom):** 36T Helical Bevel 1:1 (`#77224H`), 13T/26T Bevel 2:1 (`#77223H`), Direct 1:1, 32T/64T Spur (`#76220`/`#76221`), #25 Chain 24T/32T (`#76226`/`#76227`), GT2 Pulleys 20T/40T (`#76450H`/`#76452H`), Round Belt (`#76234H`/`#76236H`), or **Custom Teeth**.
- **Controllers, Power & Sensors (+ Custom):** Titan Quad (`#70152` Dual/Single), VMX2 (`#70174`), Dual 12V NiMH (`#70018`) + HCPDB (`#70028`) + Control Panel V2 (`#70171`) + LED Light Tower (`#70113`), Dual/Single T-Mini LiDAR (`#70499`), 3D Depth Camera (`#71044`), Parsec (`#70149`), Ultrasonic (`#70753`), IR Range (`#40117`), Cobra Line Follower V3 (`#70150`), Limit Switches (`#72060`), Smart Servos (`#75002`/`#75007`), and Cypher MAX Encoders (`#75051`).

---

## ⚡ Quick Start (3 Commands on Ubuntu 22.04)

```bash
git clone https://github.com/momar82/RoboSkillsClub.git ~/RoboSkills
cd ~/RoboSkills && bash installers/setup_student_laptop.sh --mode online --workspace-action preserve
code --install-extension release/roboskills-studio-0.2.0.vsix && code RoboSkills.code-workspace
```

*(For step-by-step screenshots with click highlights and exact commands, see **[Install Tutorial](docs/tutorials/INSTALL_VSCODE_TUTORIAL.md)**.)*

---

## 🗂️ Repository Structure

```text
.
├── index.html                        # Interactive Web Home Page (9 Robots, Tutorials & Downloads)
├── VERSION                           # 0.2.0
├── RoboSkills.code-workspace       # Pre-configured VS Code workspace
├── release/
│   └── roboskills-studio-0.2.0.vsix # Ready-to-install VS Code Extension package
├── docs/tutorials/
│   ├── INSTALL_VSCODE_TUTORIAL.md    # 6-screen (2 steps/screen) VS Code install guide
│   ├── USER_GUIDE_TUTORIAL.md        # 6-screen user guide + full software function reference
│   └── images/                       # 12 high-resolution labeled & highlighted tutorial screens
├── vscode-extension/                 # RoboSkills Studio V0.2 TypeScript VS Code Extension
├── building_instructions/            # All 9 imported interactive 3D WebGL manuals + Kit 70211
├── dashboard/                        # FastAPI Backend + Beginner Cockpit + 11-Tab Pro Console
├── application/                      # Kit 70211 catalog, robot presets, ROS 2 bridge, security
├── deployment/                       # Robot discovery (mDNS/ARP), SSH, Workspace Guard
├── robot/                            # ARM64 robot configs, ROS 2 bridges & ctl scripts
├── roboskills_api/ & rdms_api/     # Unified Python Mission SDK & examples
├── installers/                       # Online/Offline laptop setup & VSIX release builder
└── tests/                            # Automated unit & integration test suite
```
