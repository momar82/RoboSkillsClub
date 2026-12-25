# 🤖 RoboSkills Studio V0.2 — Complete User Guide & Full Software Reference

> **Workflow Order:**  
> **1. 3D Robot Building Instructions (All 9 Imported Robots)** → **2. Robot Selector & Kit 70211 / Custom Hardware Config** → **3. Student Laptop Setup & Robot Connection** → **4. Complete Reference of ALL Functions in the Software**

---

## Part 1: Step-by-Step 3D Robot Building Instructions (9 Studica CAD Assemblies)

RoboSkills Studio V0.2 includes **9 modular AMR robot presets (original procedural 3D schematics + local BYO-CAD STEP support)** imported as offline, interactive WebGL 3D building manuals with animated sub-steps, SolidWorks-style CAD feature edges, exploded views, and searchable Kit 70211 Bills of Materials (BOM).

### Screen 1 of 6 — Choose Which Robot to Build (Steps 1–2)

![User Guide Screen 1: Choose Which Robot to Build](images/usage_screen_01.png)

1. **[CLICK] Open 3D Building Instructions:** In the VS Code Activity Bar, click the **RoboSkills** icon → expand **3D Building Instructions & Kit** (or click **2. Build Robot** inside the Studio Cockpit).
2. **[CLICK] Pick Any of the 9 Imported Robots:** Click any robot in the sidebar tree or top dropdown:
   - **WorldSkills Base Robots (Kit 70211):**
     1. **WS Base Robot Mecanum** (12 Steps / 37 Sub-Steps — 4WD 100mm Slim Mecanum `#76246`)
     2. **WS Base Robot Diff Drive (All-Terrain)** (12 Steps — 4WD 125mm All-Terrain `#76249`)
     3. **WS Base Robot Diff Drive (Regular Wheel)** (12 Steps — 4WD 100mm Drive 50A `#76262`)
     4. **WS Base Robot X-Drive** (12 Steps — 4WD 45° Holonomic 100mm Omni `#76272`)
   - **Competition & Training Robots:**
     5. **Bordeaux WorldSkills Training Robot** (7 Steps — Full competition AMR w/ Cobra Line Follower & manipulator)
     6. **Modular Basic AMR** (5 Steps — Drive Base + A-Frame + 250mm Linear Slide Elevator + Servo OMS)
   - **Modular Drivetrain Frames:**
     7. **Drive Train Frame 1** (3 Steps — 4WD Rectangular U-Channel Direct-Drive)
     8. **Drive Train Frame 2** (3 Steps — 3WD 60°/120° Kiwi Omni Triangular Frame)
     9. **Drive Train Frame 3** (4 Steps — Compact Right-Angle 13T/26T Bevel Gear Frame)

---

### Screen 2 of 6 — Follow Animated 3D Sub-Steps, BOM & Progress Checklist (Steps 3–4)

![User Guide Screen 2: Animate 3D Steps and BOM](images/usage_screen_02.png)

3. **[CLICK] Animate & Inspect in 3D:** Click any step pill (`Step 1`–`Step 12`), then press **`▶ Play All`** to watch every part slide into position along glowing trajectory guide lines.
   - **Drag** to orbit 360° • **Scroll** to zoom • **Shift + Drag** to pan
   - Toggle **Edges** (SolidWorks CAD crease lines), **Multi / Real** (color-coded step parts vs true SolidWorks colors), or **Iso / Front / Top / Under / Rear** camera presets.
   - Click any part chip to open the **Individual 3D Part Inspector Modal**.
4. **[CLICK] Verify Parts & Track Progress:** Switch between **🧊 3D Manual**, **📦 Robot BOM**, and **🧰 Kit 70211 (141)** to search SKUs and check off completed steps (saved automatically per robot).

---

## Part 2: Select Robot Preset, Customize Kit 70211 Hardware & Connect to the Robot

### Screen 3 of 6 — Select Your Robot (or Custom Robot) & Customize Any Part (Steps 5–6)

![User Guide Screen 3: Select Robot Preset and Customize Kit 70211](images/usage_screen_03.png)

5. **[CLICK] Select Your Built Robot (1st Step Before Setup/Control):** Open **1. Choose Robot** (Beginner Cockpit) or **Tab 0: Select Robot & Kit 70211** (Advanced Pro Console), and click the card matching the robot you built — or click **Custom Robot**.
   - Selecting any robot **automatically pre-sets** chassis dimensions, drive kinematics (`2wd_diff`, `4wd_diff`, `4wd_mecanum`, `4wd_xdrive`, `3wd_omni`), track width, wheelbase, DC motor ratio, encoder `dist_per_tick_m`, external gears, Titan CAN IDs, dual/single T-Mini LiDARs, 3D Depth Camera, and VMX GPIO.
6. **[CLICK / WRITE] Customize Any Kit 70211 Part or Enter Custom Parameters:** Every single part category lets you select from the **Kit 70211** standard list OR choose **`Custom`** to type your own specifications:
   - **DC Motors:** Choose from all 5 Kit 70211 Maverick planetary ratios (`75001-192` 19.2:1, `75001-269` 26.9:1, `75001-509` 50.9:1, `75001-712` 71.2:1, `75001-995` 99.5:1) **or Custom DC Motor** (ratio, ticks/rev, RPM, stall torque).
   - **Wheels:** Choose `76246` (100mm Slim Mecanum), `76249` (125mm All-Terrain), `76262` (100mm Drive 50A), `76272` (100mm Omni), `76259` (38mm Omni) **or Custom Wheel** (diameter mm, width mm).
   - **External Transmission:** `77224H` (36T Bevel 1:1), `77223H` (13T/26T Bevel 2:1), Direct 1:1, `76220/76221` (32T→64T Spur), `76226/76227` (#25 Chain 24T→32T), `76450/76452` (GT2 20T→40T), `76234/76236` (Round Belt) **or Custom Teeth & Chain/Belt Length**.
   - **Controllers, Power, Sensors & Servos:** Titan Quad (`70152` Single/Dual/Custom), VMX2 (`70174`/Custom), Batteries & HCPDB & Control Panel V2 & LED Tower (`70018`/`70028`/`70171`/`70113`/Custom), T-Mini LiDAR (`70499` Dual/Single/YDLidar X2/Custom), 3D Depth Camera (`71044`/Custom), Parsec (`70149`), Ultrasonic (`70753`), IR Range (`40117`), Cobra Line Follower V3 (`70150`), Limit Switches (`72060`), Smart Servos (`75002`/`75007`), and Cypher MAX Encoders (`75051`).
   - Click **💾 Save & Activate Robot Config** to immediately write validated `mechanical.yaml`, `sensors.yaml`, `hardware_io.yaml`, and `active_robot.json`.

---

### Screen 4 of 6 — Setup Student Laptop & Connect to the VMX2 Robot (Steps 7–8)

![User Guide Screen 4: Connect Laptop to Robot and Deploy Configs](images/usage_screen_04.png)

7. **[WRITE & CLICK] Connect Laptop to Robot:**
   - **Development Ethernet Cable:** Plug Ethernet directly into the VMX2 robot. Enter IP **`172.22.11.2`**, username **`vmx`**, and click **Test & Connect SSH** (or click **Auto-Detect Robot** for mDNS/ARP discovery).
   - **Competition Arena Hotspot:** Connect laptop Wi-Fi to the robot's hotspot (`vmx-1234`), switch Network Profile to **Competition Mode**, and connect to **`10.12.34.2`**.
8. **[CLICK] Sync Clock & Push Validated ROS 2 Configs:**
   - Click **Sync Robot Clock (UTC)** to eliminate ROS 2 TF2 timestamp drift between laptop and Raspberry Pi 4.
   - Click **Generate & Push ROS 2 Configs** to generate and transfer `studica_params.yaml`, `ydlidar_params.yaml`, `slam_toolbox.yaml`, `nav2_params.yaml`, and `robot.urdf` to the robot over SSH.
   - For a brand-new or factory-reset robot, click **Robot Clean & Fresh Setup Wizard...** to provision the ARM64 robot stack with **zero robot internet**.

---

## Part 3: Live Control, Safety, SLAM, VSLAM & Python Mission Programming

### Screen 5 of 6 — Wake Robot, Digital Twin Inspector & Safe Driving (Steps 9–10)

![User Guide Screen 5: Wake Systems and Drive Safely](images/usage_screen_05.png)

9. **[CLICK] Wake Up & Inspect Your Robot:** Click **⚡ Wake Up All Systems** to start Studica Core, Titan CAN driver, LiDAR, and Orbbec 3D Camera (motors stay safely at `0.0`). In **3. My Robot**, tap any hotspot on the Digital Twin (LiDAR, Camera, Wheels, VMX Brain, GPIO LEDs) to inspect live sensor telemetry or run a 1-second bench test.
10. **[CLICK / WRITE] Safe Hold-to-Drive & E-STOP:** Open **Drive**, select **🐢 Turtle (0.18 m/s)**, and hold **W / A / S / D** (plus **Q / E** strafe on Mecanum/X-Drive) or a USB/Bluetooth Gamepad (`#70112`). Press **Space** or the persistent red **E-STOP** button at any time to immediately zero `/cmd_vel` and disable Titan motors.

---

### Screen 6 of 6 — 2D SLAM, Autonomous Nav2, 3D VSLAM & Python SDK (Steps 11–12)

![User Guide Screen 6: SLAM Mapping, Nav2 and Python Mission SDK](images/usage_screen_06.png)

11. **[CLICK] Map & Navigate Autonomously:** Open **Map & Go** (or Tabs 7–8):
    - Click **▶ Start Mapping (SLAM)**, drive slowly around the arena, type a map name, and click **💾 Save Map**.
    - Click **Start Auto-Drive (Nav2)**, tap any destination on the floor map to drop a Goal Pin, and click **▶ Send Robot to Pin**.
    - For 3D RGB-D mapping, click **Start 3D Vision (VSLAM)** (offloads RTAB-Map to the laptop CPU while the Pi streams Orbbec frames).
12. **[WRITE & CLICK] Write & Run Python Missions:** Click **New Python Mission Script** in the sidebar, type **`sf-mission`** + `Tab` to expand a safe `StudicaRobot` mission template, and click **▶ Run Mission** in the editor title bar.

---

## Part 4: Complete Reference of ALL Functions Available in RoboSkills Studio V0.2

### A. All 19 VS Code Command Palette Commands (`Ctrl+Shift+P` / `Cmd+Shift+P`)

| Command | Function |
| :--- | :--- |
| `RoboSkills: Select Robot Preset or Custom Robot (Kit 70211)...` | QuickPick of all 9 imported Studica robots + Custom Robot; auto-presets all YAML configs |
| `RoboSkills: Open Robotics Studio Cockpit` | Opens the embedded Unified Studio Webview (Beginner Cockpit + 11-Tab Pro Console) |
| `RoboSkills: Open 3D Robot Building Instructions` | Opens dedicated multi-robot 3D WebGL Building Manual panel (all 9 robots + step jump) |
| `RoboSkills: Jump to Assembly Step...` | Pick Robot → Pick Step (`Step 01`–`Step 12`) to jump directly into its 3D animation |
| `RoboSkills: Open Robot BOM & Kit 70211 Catalog` | Opens searchable Robot Bill of Materials & 141-item Studica Kit 70211 explorer |
| `RoboSkills: Setup Student Laptop (ROS 2 + VS Code + SDK)` | Runs online or offline laptop provisioning script in an integrated terminal |
| `RoboSkills: Robot Clean & Fresh Setup Wizard` | Opens backup-first, zero-internet ARM64 robot deployment wizard |
| `RoboSkills: Connect to Studica Robot (SSH)` | Connects to VMX2 over Ethernet (`172.22.11.2`) or Hotspot (`10.12.34.2`) |
| `RoboSkills: Auto-Discover Studica Robots (mDNS / ARP)` | Discovers Studica VMX robots on the network without moving motors |
| `RoboSkills: Configure Robot Hardware (Drive / Sensors / GPIO)...` | Quick-jumps to any of the 11 Pro configuration/control tabs |
| `RoboSkills: Validate & Generate ROS 2 Configs` | Validates schemas & generates `studica_params.yaml`, `ydlidar_params.yaml`, `slam_toolbox.yaml`, `nav2_params.yaml`, `robot.urdf` |
| `RoboSkills: Wake Up All Robot Systems (Safe Standby)` | Starts Robot Core, LiDAR, and 3D Camera safely (`0.0` motion) |
| `RoboSkills: Control Robot ROS 2 Stack...` | Start/Stop Core, LiDAR, Camera, 2D SLAM, Nav2, 3D VSLAM, or Stop All |
| `RoboSkills: EMERGENCY STOP (Software-Interlocked)` | Immediately zeroes `/cmd_vel`, disables gamepad, and calls Titan disable |
| `RoboSkills: Reset E-Stop Latch` | Clears software E-Stop latch after physical safety check |
| `RoboSkills: New Python Mission Script` | Creates a pre-configured `roboskills_api` Python mission script in `missions/` |
| `RoboSkills: Run Active Python Mission Script` | Saves & executes the open `.py` script with ROS 2 Humble sourced automatically |
| `RoboSkills: Start Local Studio Backend` | Starts the local FastAPI + WebSocket backend (`127.0.0.1:8765`) |
| `RoboSkills: Refresh Telemetry & Views` | Refreshes all 5 sidebar TreeViews and live robot telemetry |

### B. All 5 VS Code Sidebar Views & 3 Status Bar Controls
1. **Robot & Live Telemetry:** Studio version, Active Robot preset, SSH state, Network Profile, ROS 2 status, E-Stop interlock, live Battery Voltage, and NavX IMU Yaw.
2. **Quick Command Center:** One-click buttons for Robot Selection, 3D Building Instructions, Laptop Setup, Connect/Discover, Fresh Wizard, Hardware Config, Wake All, ROS 2 Stack, New Mission, and E-STOP.
3. **3D Building Instructions & Kit:** Expandable tree containing **all 9 imported robots** → Phases → individual Steps with completion checkmarks + Kit 70211 Explorer.
4. **Robot Configurations (YAML):** Direct VS Code editing for `mechanical.yaml`, `sensors.yaml`, `hardware_io.yaml`, `network_profiles.yaml`, and `controller_profiles.yaml`.
5. **Missions, Maps & Python SDK:** Browse saved occupancy maps, student mission scripts, and example templates.
- **Persistent Status Bar:** `RoboSkills` (live IP + battery), `3D Build Guide` (instant 3D manual), and red `E-STOP` button.

### C. Beginner Student Cockpit (6 Guided Views + Coach Setup)
1. **1. Choose Robot:** Visual 9-Robot + Custom Robot gallery & full 12-category Kit 70211 Customizer.
2. **2. Build Robot:** Embedded interactive 3D manual switcher (all 9 robots), progress bar, step pills, BOM & Kit 70211 search.
3. **3. My Robot:** Clickable Digital Twin SVG — tap LiDAR, 3D Camera, Wheels, VMX2 Brain, or GPIO LEDs for instant diagnostics and safe 1s bench pulses.
4. **4. Drive:** Turtle/Normal/Fast speed caps, hold-to-drive D-Pad & WASD/QE keyboard drive, Gamepad toggle, live RGB camera stream, and Left/Front/Right LiDAR clearance shield.
5. **5. Map & Go:** 3-step visual workflow (*1. Draw Map* → *2. Tap to Go* → *3. 3D Vision VSLAM*).
6. **6. Missions & Coach Setup:** Guided WorldSkills practice labs + password-protected Coach tools.

### D. Advanced 11-Tab WorldSkills Engineering Console
- **Tab 0 — Select Robot & Kit 70211:** Master robot selector & custom hardware configurator for all 12 component categories.
- **Tab 0b — 3D Build Guide (9):** Fullscreen-capable multi-robot 3D CAD viewer, BOM, Kit 70211 catalog & checklist.
- **Tab 1 — Setup:** Laptop OS/ROS/network audit, SSH connect & OS Keyring credentials, mDNS/ARP auto-discovery, VMX2 inspection, UTC clock sync, CycloneDDS network profiles, Git sync, online/offline installer, and Clean & Fresh Robot Wizard.
- **Tab 2 — Robot Status:** Live CPU, RAM, SoC temperature, 12V NiMH battery, storage, odometry `(X, Y)`, IMU Yaw, LiDAR min obstacle, ROS 2 node/topic/service/log queries, and safe Raspberry Pi Reboot/Shutdown.
- **Tab 3 — Motor & Mechanical:** Safe bounded bench motor pulses (Titan M0–M3, ≤60% duty, ≤3.0s), encoder reset, Kit 70211 wheel/motor/gear selectors + custom entry, M0–M3 port/direction/invert mapping table, and live 2D kinematic top-view canvas.
- **Tab 4 — RC Controller:** Linux `/dev/input` USB/Bluetooth gamepad scanner, live SVG joystick visualizer, deadzone & normal/turbo speed mapping, dead-man safety switch, and Hold-to-Drive Keyboard Teleop modal.
- **Tab 5 — GPIO & Actuators:** VMX FlexDIO (Ch 0–11) & HiCurrDIO (Ch 12–21) live monitor, add/assign custom pins, toggle/pulse digital outputs, and **Full Automated VMX GPIO Hardware Test Suite** with real `/state` readback verification & report export.
- **Tab 6 — Sensors & Positioning:** Live 4-pane monitor (360° LiDAR radar, Orbbec RGB MJPEG stream, 3D Depth heatmap, 3D PointCloud + NavX Roll/Pitch/Yaw) + REP-103 `(X, Y, Z, Roll, Pitch, Yaw)` extrinsics editor + interactive 3D orbit sensor viewer.
- **Tab 7 — SLAM & Navigation:** 2D `slam_toolbox` readiness & control, interactive click-to-goal 2D occupancy grid map canvas, Nav2 (`NavfnPlanner A*` + `DWBLocalPlanner`) goal execution, and map save/management.
- **Tab 8 — VSLAM:** Distributed compute Orbbec Gemini E camera control on Pi 4 + offloaded 3D `rtabmap_slam` on student laptop.
- **Tab 9 — Diagnostics & ROS 2:** Live ROS 2 Nodes, Topics & Types, Services & Actions inspector, audit logs viewer, and 1-click JSON diagnostics report export.

### E. Python Robotics SDK (`roboskills_api` / `rdms_api`) & Snippets
```python
from roboskills_api import StudicaRobot

with StudicaRobot(host="172.22.11.2") as robot:
    print(robot.health(), robot.battery.voltage, robot.imu.yaw_deg)
    if robot.lidar.is_path_clear(min_clearance_m=0.55):
        robot.drive.move_distance(0.50, speed=0.20, confirmed=True)
        robot.drive.turn_angle(90.0, angular_speed=0.45, confirmed=True)
        robot.nav.go_to_pose(x=1.2, y=0.4, yaw_deg=0.0)
```
**Built-in VS Code Python Snippets:** `sf-mission`, `sf-mecanum`, `sf-lidar`, `sf-nav-goal`, `sf-estop`.
