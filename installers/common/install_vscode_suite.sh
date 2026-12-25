#!/usr/bin/env bash
# ==============================================================================
# RDMS v1.6 — VS Code, Core Extensions & RDMS Dashboard Extension Installer
#
# Installs:
#   1. Visual Studio Code (via official Microsoft .deb if not already installed)
#   2. Core Extensions:
#        - GitHub.copilot
#        - GitHub.copilot-chat
#        - ms-iot.vscode-ros
#        - ms-vscode.cpptools
#        - ms-python.python
#   3. Bundled RDMS Dashboard Extension (rdms-amr-platform-<version>.vsix, 100% offline)
#   4. Pre-configured ~/RDMS_Workspace/.vscode/settings.json,
#      ~/RDMS_Workspace/RDMS_Studica.code-workspace, and Desktop shortcut.
#
# Usage:
#   bash install_vscode_suite.sh [--mode online|offline] [--workspace-dir ~/RDMS_Workspace]
#                                [--vsix /path/to/rdms-amr-platform-1.6.0.vsix]
#                                [--offline-cache /path/to/vscode_offline]
#                                [--skip-code-install]
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUNDLE_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

MODE="online"
WS_DIR="${HOME}/RDMS_Workspace"
VSIX_PATH=""
OFFLINE_CACHE=""
SKIP_CODE_INSTALL="false"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --mode) MODE="$2"; shift 2 ;;
        --workspace-dir) WS_DIR="$2"; shift 2 ;;
        --vsix) VSIX_PATH="$2"; shift 2 ;;
        --offline-cache) OFFLINE_CACHE="$2"; shift 2 ;;
        --skip-code-install) SKIP_CODE_INSTALL="true"; shift ;;
        -h|--help)
            echo "Usage: $0 [--mode online|offline] [--workspace-dir DIR] [--vsix FILE] [--offline-cache DIR] [--skip-code-install]"
            exit 0
            ;;
        *) echo "Unknown option: $1"; exit 1 ;;
    esac
done

log() {
    printf '[%s] [LAPTOP] [VSCODE] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"
}

# Locate bundled RDMS .vsix automatically if not explicitly passed
if [ -z "$VSIX_PATH" ]; then
    for candidate in \
        "$BUNDLE_ROOT/packages/vscode/"rdms-amr-platform-*.vsix \
        "$BUNDLE_ROOT/release/"rdms-amr-platform-*.vsix \
        "$WS_DIR/packages/vscode/"rdms-amr-platform-*.vsix \
        "/opt/rdms-studica/packages/vscode/"rdms-amr-platform-*.vsix; do
        if [ -f "$candidate" ]; then
            VSIX_PATH="$candidate"
            break
        fi
    done
fi

# Locate optional offline Microsoft VS Code cache if present
if [ -z "$OFFLINE_CACHE" ]; then
    for cand_dir in "$BUNDLE_ROOT/vscode_offline" "$WS_DIR/packages/vscode_offline" "/opt/rdms-studica/vscode_offline"; do
        if [ -d "$cand_dir" ]; then
            OFFLINE_CACHE="$cand_dir"
            break
        fi
    done
fi

# 1. Install Visual Studio Code if missing
if command -v code >/dev/null 2>&1; then
    log "VS Code already installed: $(code --version | head -n 1)"
elif [ "$SKIP_CODE_INSTALL" = "true" ]; then
    log "WARNING: VS Code is not installed and --skip-code-install was passed."
else
    if [ -n "$OFFLINE_CACHE" ] && ls "$OFFLINE_CACHE"/code_*.deb >/dev/null 2>&1; then
        DEB_FILE="$(ls -1 "$OFFLINE_CACHE"/code_*.deb | head -n 1)"
        log "Installing VS Code from offline cache: $DEB_FILE"
        sudo apt-get install -y "$DEB_FILE"
    elif [ "$MODE" = "online" ]; then
        TMP_DEB="/tmp/code_latest_amd64.deb"
        log "Downloading official VS Code .deb package from code.visualstudio.com..."
        curl -fL "https://code.visualstudio.com/sha/download?build=stable&os=linux-deb-x64" -o "$TMP_DEB"
        log "Installing VS Code via sudo apt install ./code_latest_amd64.deb..."
        sudo apt-get update -qq || true
        sudo apt-get install -y "$TMP_DEB"
        rm -f "$TMP_DEB"
    else
        log "WARNING: Offline mode without cached code_*.deb. Install VS Code manually with 'sudo apt install ./code_*.deb' or run cache_vscode_offline.sh."
    fi
fi

# 2. Install Core Extensions + RDMS Studica AMR Extension
CORE_EXTENSIONS=(
    "GitHub.copilot"
    "GitHub.copilot-chat"
    "ms-iot.vscode-ros"
    "ms-vscode.cpptools"
    "ms-python.python"
)

if command -v code >/dev/null 2>&1; then
    INSTALLED_LIST="$(code --list-extensions 2>/dev/null | tr '[:upper:]' '[:lower:]' || true)"

    if [ -n "$OFFLINE_CACHE" ] && ls "$OFFLINE_CACHE"/*.vsix >/dev/null 2>&1; then
        log "Installing cached offline extensions from $OFFLINE_CACHE..."
        for ext_vsix in "$OFFLINE_CACHE"/*.vsix; do
            log "  Installing $(basename "$ext_vsix")..."
            code --install-extension "$ext_vsix" --force >/dev/null 2>&1 || log "  WARNING: failed to install $(basename "$ext_vsix")"
        done
    fi

    if [ "$MODE" = "online" ]; then
        for ext_id in "${CORE_EXTENSIONS[@]}"; do
            ext_lower="$(printf '%s' "$ext_id" | tr '[:upper:]' '[:lower:]')"
            if printf '%s\n' "$INSTALLED_LIST" | grep -qx "$ext_lower"; then
                log "Extension already installed: $ext_id"
            else
                log "Installing VS Code extension: $ext_id..."
                ext_out="$(code --install-extension "$ext_id" 2>&1)" && ext_rc=0 || ext_rc=$?
                if [ "$ext_rc" -eq 0 ]; then
                    log "Installed: $ext_id"
                elif printf '%s' "$ext_out" | grep -qiE "built-in extension|already installed"; then
                    log "Built-in / newer version already included in VS Code: $ext_id"
                else
                    log "WARNING: Could not install $ext_id (check internet/marketplace connectivity)."
                fi
            fi
        done
    else
        log "Offline mode: skipping online Marketplace downloads for core extensions."
    fi

    if [ -n "$VSIX_PATH" ] && [ -f "$VSIX_PATH" ]; then
        log "Installing bundled RDMS Dashboard VS Code extension: $(basename "$VSIX_PATH")"
        code --install-extension "$VSIX_PATH" --force
        log "SUCCESS: RDMS Studica AMR VS Code extension installed!"
    else
        log "WARNING: Bundled rdms-amr-platform-*.vsix not found."
    fi
else
    log "WARNING: 'code' CLI not on PATH; skipping extension installation."
fi

# 3. Configure ~/RDMS_Workspace for Pylance, GitHub Copilot, ROS, and rdms_api IntelliSense
mkdir -p "$WS_DIR/.vscode" "$WS_DIR/missions"

PY_INTERP="$WS_DIR/.venv/bin/python3"
[ -x "$PY_INTERP" ] || PY_INTERP="/usr/bin/python3"

cat > "$WS_DIR/.vscode/settings.json" << EOF
{
  "python.defaultInterpreterPath": "${PY_INTERP}",
  "python.analysis.extraPaths": [
    "${WS_DIR}/app"
  ],
  "python.terminal.activateEnvironment": true,
  "terminal.integrated.env.linux": {
    "PYTHONPATH": "${WS_DIR}/app:\${env:PYTHONPATH}",
    "RDMS_WORKSPACE_DIR": "${WS_DIR}"
  },
  "rdms.backendUrl": "http://127.0.0.1:8765",
  "rdms.workspacePath": "${WS_DIR}",
  "rdms.autoStartBackend": true,
  "files.exclude": {
    "**/__pycache__": true,
    "**/.pytest_cache": true
  }
}
EOF

cat > "$WS_DIR/RDMS_Studica.code-workspace" << EOF
{
  "folders": [
    {
      "name": "RDMS Missions (Your Code)",
      "path": "missions"
    },
    {
      "name": "Robot Configs (YAML)",
      "path": "config/user"
    },
    {
      "name": "RDMS Python API & Examples",
      "path": "app/rdms_api"
    },
    {
      "name": "Saved SLAM Maps",
      "path": "maps"
    }
  ],
  "settings": {
    "python.defaultInterpreterPath": "${PY_INTERP}",
    "python.analysis.extraPaths": [
      "${WS_DIR}/app"
    ],
    "rdms.backendUrl": "http://127.0.0.1:8765",
    "rdms.workspacePath": "${WS_DIR}"
  }
}
EOF

# Copy example mission scripts into ~/RDMS_Workspace/missions/examples/ (without overwriting student code)
if [ -d "$WS_DIR/app/rdms_api/examples" ]; then
    mkdir -p "$WS_DIR/missions/examples"
    cp -n "$WS_DIR/app/rdms_api/examples/"*.py "$WS_DIR/missions/examples/" 2>/dev/null || true
fi

# Create Desktop shortcut to open the RDMS VS Code Workspace directly
if [ -d "${HOME}/Desktop" ] && command -v code >/dev/null 2>&1; then
    ICON_PATH="$WS_DIR/app/dashboard/frontend/assets/rdms_icon.svg"
    cat > "${HOME}/Desktop/RDMS_VSCode_Studio.desktop" << EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=RDMS VS Code Robotics Studio
Comment=Open RDMS Studica AMR Workspace, Embedded 9-Tab Dashboard & Python API in VS Code
Exec=code ${WS_DIR}/RDMS_Studica.code-workspace
Icon=${ICON_PATH}
Terminal=false
Categories=Development;Robotics;IDE;
StartupNotify=true
EOF
    chmod +x "${HOME}/Desktop/RDMS_VSCode_Studio.desktop"
    if command -v gio >/dev/null 2>&1; then
        gio set "${HOME}/Desktop/RDMS_VSCode_Studio.desktop" metadata::trusted true >/dev/null 2>&1 || true
    fi
    log "Desktop shortcut created: ${HOME}/Desktop/RDMS_VSCode_Studio.desktop"
fi

echo ""
echo "=================================================================="
echo "  VS Code Robotics Studio Setup Complete!"
echo "  Next Step (Interactive — Requires Student GitHub Account):"
echo "    1. Double-click 'RDMS VS Code Robotics Studio' on Desktop"
echo "       (or run: code ${WS_DIR}/RDMS_Studica.code-workspace)"
echo "    2. Click the Accounts icon (bottom-left) -> Sign in with GitHub"
echo "       to activate GitHub Copilot & GitHub Copilot Chat."
echo "    3. Click the 'RDMS Studica AMR' icon in the left Activity Bar"
echo "       to open the embedded 9-Tab Robotics Dashboard."
echo "  Note: During competition on robot Wi-Fi hotspot (no internet),"
echo "        the RDMS Dashboard extension and rdms_api work 100% offline."
echo "=================================================================="
