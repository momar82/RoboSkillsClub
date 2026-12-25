#!/usr/bin/env bash
# ==============================================================================
# RDMS-AMR-Platform — Student Ubuntu Laptop All-in-One Deploy Script
#
# Installs RDMS cleanly into ~/RDMS_Workspace/, creates the offline-first
# Dashboard launcher script, installs the Ubuntu Desktop Shortcut + App Menu
# entry with custom icon, generates validated ROS 2 configs, and optionally
# deploys the zero-internet ARM64 overlay to the Studica VMX robot over SSH.
#
# Usage:
#   bash deploy_student_laptop.sh [--mode offline|online] [--workspace-action preserve|clean|prompt]
#                                 [--confirm-clean] [--deploy-robot] [--robot-ip 172.22.11.2] [--skip-apt]
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUNDLE_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
MODE="offline"
WS_DIR="${HOME}/RDMS_Workspace"
WS_ACTION="preserve"
CONFIRM_CLEAN=""
DEPLOY_ROBOT="false"
ROBOT_IP="172.22.11.2"
ROBOT_USER="vmx"
SKIP_APT=""
SETUP_VSCODE="auto"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --mode) MODE="$2"; shift 2 ;;
        --workspace-dir) WS_DIR="$2"; shift 2 ;;
        --workspace-action) WS_ACTION="$2"; shift 2 ;;
        --confirm-clean) CONFIRM_CLEAN="--confirm-clean"; shift ;;
        --deploy-robot) DEPLOY_ROBOT="true"; shift ;;
        --robot-ip) ROBOT_IP="$2"; shift 2 ;;
        --robot-user) ROBOT_USER="$2"; shift 2 ;;
        --skip-apt) SKIP_APT="--skip-apt"; shift ;;
        --with-vscode) SETUP_VSCODE="online"; shift ;;
        --skip-vscode) SETUP_VSCODE="skip"; shift ;;
        -h|--help)
            echo "Usage: $0 [--mode offline|online] [--workspace-action preserve|clean|prompt] [--confirm-clean] [--deploy-robot] [--robot-ip IP] [--robot-user USER] [--skip-apt] [--with-vscode|--skip-vscode]"
            exit 0
            ;;
        *) echo "Unknown argument: $1"; exit 1 ;;
    esac
done

echo "=================================================================="
echo "  RDMS Studica WorldSkills — Student Laptop Deployment"
echo "  Mode: $MODE | Workspace: $WS_DIR | Policy: $WS_ACTION"
echo "=================================================================="

# Auto-fallback to online if offline wheels aren't bundled in this directory
if [ "$MODE" = "offline" ] && [ ! -d "$BUNDLE_ROOT/packages/laptop_x86_64/wheels" ]; then
    echo "[LAPTOP] [WARNING] Offline wheel folder not found in bundle; switching to --mode online."
    MODE="online"
fi

# 1. Run core unified installer for laptop
bash "$SCRIPT_DIR/install_rdms.sh" \
    --mode "$MODE" \
    --target laptop \
    --workspace-dir "$WS_DIR" \
    --workspace-action "$WS_ACTION" \
    $CONFIRM_CLEAN \
    $SKIP_APT

# 1b. Cache bundled offline robot & laptop wheels inside ~/RDMS_Workspace/packages/
#     so the Tab 1 "Robot Clean & Fresh Setup Wizard" works 100% offline anytime.
if [ -d "$BUNDLE_ROOT/packages/robot_aarch64/wheels" ]; then
    mkdir -p "$WS_DIR/packages/robot_aarch64/wheels"
    cp -a "$BUNDLE_ROOT/packages/robot_aarch64/wheels/." "$WS_DIR/packages/robot_aarch64/wheels/"
fi
if [ -d "$BUNDLE_ROOT/packages/laptop_x86_64/wheels" ]; then
    mkdir -p "$WS_DIR/packages/laptop_x86_64/wheels"
    cp -a "$BUNDLE_ROOT/packages/laptop_x86_64/wheels/." "$WS_DIR/packages/laptop_x86_64/wheels/"
fi
if [ -d "$BUNDLE_ROOT/packages/vscode" ]; then
    mkdir -p "$WS_DIR/packages/vscode"
    cp -a "$BUNDLE_ROOT/packages/vscode/." "$WS_DIR/packages/vscode/"
fi

# 2. Generate derived ROS 2 configuration files from versioned user YAMLs
echo "[LAPTOP] [INFO] Generating validated ROS 2 configs under $WS_DIR/config/generated..."
"$WS_DIR/bin/rdms-python" - "$WS_DIR" << 'PY'
import sys
from pathlib import Path
from application.core.config_loader import load_yaml
from application.core.config_generator import generate_all_ros_configs, generate_cyclonedds_xml

ws = Path(sys.argv[1])
mech = load_yaml(ws / "config/user/mechanical.yaml")
sens = load_yaml(ws / "config/user/sensors.yaml")
hwio = load_yaml(ws / "config/user/hardware_io.yaml")
net  = load_yaml(ws / "config/user/network_profiles.yaml")
res = generate_all_ros_configs(mech, sens, hwio, ws / "config/generated")
if not res.get("ok"):
    raise SystemExit(f"Config generation failed: {res}")

active = net.get("active_profile", "development")
lap_iface = net["profiles"][active]["cyclonedds"]["laptop_interface"]
(ws / "config/generated/cyclonedds.xml").write_text(generate_cyclonedds_xml(lap_iface, True), encoding="utf-8")
print("Generated configs:", list(res["generated_files"].keys()))
PY

# 3. Create Dashboard Launcher Script (starts FastAPI + opens standalone app window / browser)
LAUNCHER="$WS_DIR/bin/launch_rdms_dashboard.sh"
cat > "$LAUNCHER" << EOF
#!/usr/bin/env bash
set -euo pipefail
WS="$WS_DIR"
HOST="\${RDMS_HOST:-127.0.0.1}"
PORT="\${RDMS_PORT:-8765}"
URL="http://\${HOST}:\${PORT}"

# Source ROS 2 Humble & Studica messages if installed
set +u
[ -f /opt/ros/humble/setup.bash ] && source /opt/ros/humble/setup.bash
[ -f "\${HOME}/Documents/ROS2_setup/ros2_ws/install/setup.bash" ] && source "\${HOME}/Documents/ROS2_setup/ros2_ws/install/setup.bash"
set -u

export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export ROS_DOMAIN_ID="\${ROS_DOMAIN_ID:-0}"
if [ -f "\$WS/config/generated/cyclonedds.xml" ]; then
    export CYCLONEDDS_URI="file://\$WS/config/generated/cyclonedds.xml"
elif [ -f "\${HOME}/cyclonedds.xml" ]; then
    export CYCLONEDDS_URI="file://\${HOME}/cyclonedds.xml"
fi

mkdir -p "\$WS/logs"

# Start backend server if not already listening
if ! curl -sf "\${URL}/api/v1/health" >/dev/null 2>&1; then
    (cd "\$WS/app" && nohup "\$WS/bin/rdms-python" -m application.main --host "\$HOST" --port "\$PORT" --workspace "\$WS" \
        </dev/null >> "\$WS/logs/dashboard_server.log" 2>&1 &) >/dev/null 2>&1
    for _ in \$(seq 1 25); do
        if curl -sf "\${URL}/api/v1/health" >/dev/null 2>&1; then
            break
        fi
        sleep 0.4
    done
fi

# Open in Standalone App Window if Chromium/Chrome exists, else Firefox/xdg-open
if [ "\${RDMS_NO_BROWSER:-0}" != "1" ]; then
    if command -v google-chrome >/dev/null 2>&1; then
        google-chrome --app="\$URL" >/dev/null 2>&1 &
    elif command -v chromium-browser >/dev/null 2>&1; then
        chromium-browser --app="\$URL" >/dev/null 2>&1 &
    elif command -v chromium >/dev/null 2>&1; then
        chromium --app="\$URL" >/dev/null 2>&1 &
    elif command -v firefox >/dev/null 2>&1; then
        firefox --new-window "\$URL" >/dev/null 2>&1 &
    elif command -v xdg-open >/dev/null 2>&1; then
        xdg-open "\$URL" >/dev/null 2>&1 &
    fi
fi
EOF
chmod +x "$LAUNCHER"

# 4. Create Desktop Shortcuts (App Launcher + Workspace Folder) & App Menu Entry
ICON_PATH="$WS_DIR/app/dashboard/frontend/assets/rdms_icon.svg"
mkdir -p "${HOME}/Desktop" "${HOME}/.local/share/applications"

DESKTOP_APP_CONTENT="[Desktop Entry]
Version=1.0
Type=Application
Name=RDMS Studica AMR Dashboard
Comment=Studica WorldSkills Autonomous Mobile Robot Management & Control Platform
Exec=$LAUNCHER
Icon=$ICON_PATH
Terminal=false
Categories=Development;Robotics;Science;Education;
StartupNotify=true
"

DESKTOP_WS_CONTENT="[Desktop Entry]
Version=1.0
Type=Application
Name=RDMS Workspace Folder
Comment=Open ~/RDMS_Workspace (Robot Configs, Saved Maps, Generated ROS 2 Files, Logs)
Exec=xdg-open $WS_DIR
Icon=folder
Terminal=false
Categories=Utility;Development;
"

printf '%s' "$DESKTOP_APP_CONTENT" > "${HOME}/Desktop/RDMS_Studica_Dashboard.desktop"
chmod +x "${HOME}/Desktop/RDMS_Studica_Dashboard.desktop"

printf '%s' "$DESKTOP_WS_CONTENT" > "${HOME}/Desktop/RDMS_Workspace.desktop"
chmod +x "${HOME}/Desktop/RDMS_Workspace.desktop"

printf '%s' "$DESKTOP_APP_CONTENT" > "${HOME}/.local/share/applications/rdms-amr-dashboard.desktop"
chmod +x "${HOME}/.local/share/applications/rdms-amr-dashboard.desktop"

# Mark GNOME desktop icons trusted if gio is available and DBus session exists
if command -v gio >/dev/null 2>&1; then
    gio set "${HOME}/Desktop/RDMS_Studica_Dashboard.desktop" metadata::trusted true >/dev/null 2>&1 || true
    gio set "${HOME}/Desktop/RDMS_Workspace.desktop" metadata::trusted true >/dev/null 2>&1 || true
fi

echo "[LAPTOP] [SUCCESS] App desktop shortcut installed:       ${HOME}/Desktop/RDMS_Studica_Dashboard.desktop"
echo "[LAPTOP] [SUCCESS] Workspace folder shortcut installed:  ${HOME}/Desktop/RDMS_Workspace.desktop"
echo "[LAPTOP] [SUCCESS] App menu entry installed:             ${HOME}/.local/share/applications/rdms-amr-dashboard.desktop"

# 4b. VS Code Robotics Studio, Core Extensions & Bundled RDMS .vsix Extension
if [ "$SETUP_VSCODE" != "skip" ] && [ -f "$SCRIPT_DIR/install_vscode_suite.sh" ]; then
    VSCODE_MODE="$MODE"
    [ "$SETUP_VSCODE" = "online" ] && VSCODE_MODE="online"
    echo "[LAPTOP] [INFO] Configuring VS Code Robotics Studio & RDMS Dashboard extension (mode=$VSCODE_MODE)..."
    bash "$SCRIPT_DIR/install_vscode_suite.sh" --mode "$VSCODE_MODE" --workspace-dir "$WS_DIR" || \
        echo "[LAPTOP] [WARNING] VS Code setup encountered a non-fatal warning; run 'rdms-vscode-setup' anytime."
fi

# 5. Optional Robot Deployment (Zero robot internet required)
if [ "$DEPLOY_ROBOT" = "true" ]; then
    echo "[LAPTOP] [INFO] Deploying RDMS ARM64 overlay to robot ${ROBOT_USER}@${ROBOT_IP}..."
    bash "$SCRIPT_DIR/install_rdms.sh" \
        --mode "$MODE" \
        --target robot \
        --workspace-dir "$WS_DIR" \
        --workspace-action "$WS_ACTION" \
        $CONFIRM_CLEAN \
        --robot-ip "$ROBOT_IP" \
        --robot-user "$ROBOT_USER" \
        --skip-apt
    # Ensure robot scripts are executable
    ssh -n -o BatchMode=yes "${ROBOT_USER}@${ROBOT_IP}" \
        "chmod +x ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh ~/RDMS_Workspace/app/robot/ros2/*.py"
fi

echo ""
echo "=================================================================="
echo "  RDMS Deployment Complete!"
echo "  Double-click 'RDMS Studica AMR Dashboard' on Desktop or run:"
echo "    $LAUNCHER"
echo "=================================================================="
