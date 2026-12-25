#!/usr/bin/env bash
# ==============================================================================
# RoboSkills Studio V0.2 — Unified All-in-One Student Laptop & Robot Installer
#
# Single unified installer that sets up:
#   1. ~/RoboSkills_Workspace/ (Python venv, ROS 2 Humble configs, CycloneDDS,
#      RoboSkills FastAPI backend + 3D Building Instructions + Kit 70211)
#   2. Visual Studio Code + Core Robotics Extensions (ROS, Python, C/C++, Copilot)
#      + RoboSkills Studio V0.2 Extension (.vsix)
#   3. Desktop Launcher & Application Menu entry that opens RoboSkills in VS Code
#   4. Optional zero-internet ARM64 deployment to the connected Studica VMX robot
#
# Usage:
#   bash installers/setup_student_laptop.sh [--mode online|offline]
#        [--workspace-dir ~/RoboSkills_Workspace]
#        [--workspace-action preserve|clean] [--confirm-clean]
#        [--deploy-robot] [--robot-ip 172.22.11.2] [--robot-user vmx]
#        [--skip-apt] [--skip-vscode]
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

MODE="online"
WS_DIR="${HOME}/RoboSkills_Workspace"
WS_ACTION="preserve"
CONFIRM_CLEAN=""
DEPLOY_ROBOT="false"
ROBOT_IP="172.22.11.2"
ROBOT_USER="vmx"
SKIP_APT=""
SKIP_VSCODE="false"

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
        --skip-vscode) SKIP_VSCODE="true"; shift ;;
        -h|--help)
            sed -n '2,22p' "$0"
            exit 0
            ;;
        *) echo "Unknown argument: $1"; exit 1 ;;
    esac
done

echo "========================================================================"
echo "  RoboSkills Studio V0.2 — Unified Student Laptop & Robot Setup"
echo "  Mode: $MODE | Workspace: $WS_DIR | Action: $WS_ACTION"
echo "========================================================================"

# 1. Run core workspace + Python + ROS 2 config installation
bash "$SCRIPT_DIR/common/deploy_student_laptop.sh" \
    --mode "$MODE" \
    --workspace-dir "$WS_DIR" \
    --workspace-action "$WS_ACTION" \
    $CONFIRM_CLEAN \
    $SKIP_APT \
    --skip-vscode

# 2. Copy 3D Building Instructions & Kit 70211 catalog + roboskills_api into workspace app
mkdir -p "$WS_DIR/app/building_instructions" "$WS_DIR/app/roboskills_api" "$WS_DIR/bin"
cp -a "$PROJECT_ROOT/building_instructions/." "$WS_DIR/app/building_instructions/"
cp -a "$PROJECT_ROOT/roboskills_api/." "$WS_DIR/app/roboskills_api/"
cp -f "$PROJECT_ROOT/VERSION" "$WS_DIR/app/VERSION"

# Create roboskills-python and launch_roboskills.sh wrappers
ln -sf "$WS_DIR/bin/rdms-python" "$WS_DIR/bin/roboskills-python"

cat > "$WS_DIR/bin/launch_roboskills.sh" << EOF
#!/usr/bin/env bash
set -euo pipefail
export ROBOSKILLS_WORKSPACE_DIR="$WS_DIR"
export RDMS_WORKSPACE_DIR="$WS_DIR"
export ROBOSKILLS_APP_ROOT="$WS_DIR/app"
export RDMS_APP_ROOT="$WS_DIR/app"
exec bash "$WS_DIR/bin/launch_rdms_dashboard.sh" "\$@"
EOF
chmod +x "$WS_DIR/bin/launch_roboskills.sh"

# 3. Install VS Code + Core Extensions + RoboSkills Studio V0.2 .vsix
if [ "$SKIP_VSCODE" != "true" ]; then
    VSIX_FILE="$(ls -1 "$PROJECT_ROOT"/release/roboskills-studio-*.vsix "$PROJECT_ROOT"/vscode-extension/roboskills-studio-*.vsix 2>/dev/null | head -n 1 || true)"
    VSIX_ARGS=()
    if [ -n "$VSIX_FILE" ] && [ -f "$VSIX_FILE" ]; then
        VSIX_ARGS=(--vsix "$VSIX_FILE")
    fi
    bash "$SCRIPT_DIR/common/install_vscode_suite.sh" \
        --mode "$MODE" \
        --workspace-dir "$WS_DIR" \
        "${VSIX_ARGS[@]}"
fi

# 4. Write pre-configured RoboSkills.code-workspace for students
cat > "$WS_DIR/RoboSkills.code-workspace" << EOF
{
  "folders": [
    { "name": "RoboSkills Workspace", "path": "." },
    { "name": "Missions", "path": "missions" }
  ],
  "settings": {
    "roboskills.backendUrl": "http://127.0.0.1:8765",
    "roboskills.workspacePath": "$WS_DIR",
    "roboskills.appPath": "$WS_DIR/app",
    "roboskills.autoStartBackend": true,
    "python.defaultInterpreterPath": "$WS_DIR/venv/bin/python"
  }
}
EOF

# 5. Optional zero-internet deployment to connected Studica VMX robot
if [ "$DEPLOY_ROBOT" = "true" ]; then
    echo "[RoboSkills] Deploying zero-internet ARM64 stack to ${ROBOT_USER}@${ROBOT_IP}..."
    bash "$SCRIPT_DIR/common/install_rdms.sh" \
        --mode offline \
        --target robot \
        --workspace-dir "$WS_DIR" \
        --robot-ip "$ROBOT_IP" \
        --robot-user "$ROBOT_USER"
fi

echo "========================================================================"
echo "  RoboSkills Studio V0.2 Setup Complete!"
echo "  Open VS Code with: code \"$WS_DIR/RoboSkills.code-workspace\""
echo "========================================================================"
