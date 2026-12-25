# 📘 How to Install RoboSkills Studio V0.2 in VS Code (Step-by-Step Visual Guide)

> **Format:** Strictly **2 steps per screen**, with numbered callout badges, click-target highlights, and exact commands to type.  
> **Primary OS:** Ubuntu 22.04 LTS (WorldSkills Student Laptop) — with **macOS** & **Windows** callouts included on every step.

---

## 📋 Prerequisites

| Requirement | Ubuntu 22.04 LTS (Recommended) | macOS / Windows |
| :--- | :--- | :--- |
| **Visual Studio Code** | `1.85+` (`code --version`) | `1.85+` |
| **Python** | `3.10+` (`python3 --version`) | `3.10+` |
| **Git** | `git --version` | `git --version` |
| **ROS 2 (for live robot)** | ROS 2 Humble + `rmw_cyclonedds_cpp` | Optional (3D Build Guides & Config work standalone) |

---

## Screen 1 of 6 — Open Terminal & Clone the Repository (Steps 1–2)

![Install Screen 1: Open Terminal and Clone Repo](images/install_screen_01.png)

1. **[CLICK / SHORTCUT] Open Terminal:** Click the **Terminal** icon in the Ubuntu Dock (or press `Ctrl + Alt + T`).  
   - *macOS:* Press `Cmd + Space`, type `Terminal`, press `Enter`.  
   - *Windows:* Press `Win`, type `PowerShell`, press `Enter`.
2. **[WRITE] Clone the Repository:** Type the exact command below and press `Enter`:
   ```bash
   git clone https://github.com/momar82/RoboSkillsClub.git ~/RoboSkills
   ```

---

## Screen 2 of 6 — Run the Student Laptop Setup Script (Steps 3–4)

![Install Screen 2: Run Setup Script](images/install_screen_02.png)

3. **[WRITE] Run the Setup Script:** Enter the cloned folder and run the unified installer:
   ```bash
   cd ~/RoboSkills && bash installers/setup_student_laptop.sh --mode online --workspace-action preserve
   ```
   - *Zero-Internet Competition Laptop?* Replace `--mode online` with `--mode offline`.
   - *macOS / Windows Quick Python Venv:*
     ```bash
     python3 -m venv .venv && source .venv/bin/activate && pip install fastapi uvicorn pyyaml pydantic
     ```
4. **[VERIFY] Confirm Success:** Wait until the terminal prints:
   ```text
   [SUCCESS] RoboSkills Studio V0.2 Ready! Launch VS Code next.
   ```

---

## Screen 3 of 6 — Launch VS Code & Open Extensions (Steps 5–6)

![Install Screen 3: Open VS Code and Extensions](images/install_screen_03.png)

5. **[WRITE] Open the Workspace in VS Code:** Type:
   ```bash
   code ~/RoboSkills/RoboSkills.code-workspace
   ```
   *(Or open VS Code → `File` → `Open Workspace from File...` → select `RoboSkills.code-workspace`.)*
6. **[CLICK] Open the Extensions View:** Click the **Extensions** icon (four squares) on the left Activity Bar (or press `Ctrl + Shift + X` on Ubuntu/Windows, `Cmd + Shift + X` on macOS).

---

## Screen 4 of 6 — Open More Actions (`...`) → Install from VSIX (Steps 7–8)

![Install Screen 4: Extensions Menu Install from VSIX](images/install_screen_04.png)

7. **[CLICK] Open the Extensions Menu:** Click the **`...` (Views and More Actions)** button at the top-right corner of the Extensions sidebar.
8. **[CLICK] Select VSIX Installer:** Click **"Install from VSIX..."** in the dropdown menu.

---

## Screen 5 of 6 — Select `roboskills-studio-0.2.0.vsix` & Click Install (Steps 9–10)

![Install Screen 5: Select VSIX and Install](images/install_screen_05.png)

9. **[CLICK] Choose the `.vsix` Package:** Browse to `~/RoboSkills/release/` and click **`roboskills-studio-0.2.0.vsix`**.
10. **[CLICK] Install the Extension:** Click the blue **"Install"** button.
    - *One-line Terminal Alternative (works on Ubuntu, macOS & Windows):*
      ```bash
      code --install-extension ~/RoboSkills/release/roboskills-studio-0.2.0.vsix
      ```

---

## Screen 6 of 6 — Verify Installation & Open RoboSkills Studio (Steps 11–12)

![Install Screen 6: Launch RoboSkills Studio](images/install_screen_06.png)

11. **[CLICK] Open the RoboSkills Sidebar:** Click the new **RoboSkills** icon in the VS Code Activity Bar (left sidebar). You will also see three new Status Bar buttons along the bottom (`RoboSkills`, `3D Build Guide`, and red `E-STOP`).
12. **[CLICK] Launch the Studio:** Click **"1. Select Robot & Kit 70211"** in the Quick Command Center (or press `Ctrl + Shift + P` → type `RoboSkills: Open Robotics Studio Cockpit`).

---

✅ **Installation Complete!** Continue to the **[Complete User Guide & All-Functions Reference](USER_GUIDE_TUTORIAL.md)** to build your robot in 3D, connect your laptop to the VMX2 robot, and run autonomous missions.
