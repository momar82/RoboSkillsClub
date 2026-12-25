#!/usr/bin/env bash
# ==============================================================================
# RDMS-AMR-Platform — Unified Online & Offline Installer
# Supports:
#   --mode online | offline
#   --target laptop | robot | both
#   --workspace-dir <path>         (default: $HOME/RDMS_Workspace)
#   --workspace-action prompt | preserve | clean | cancel
#   --confirm-clean                (required when --workspace-action clean)
#   --robot-ip <ip>                (default: 172.22.11.2)
#   --robot-user <user>            (default: vmx)
#   --robot-local-install          (internal: run directly on robot from staged files)
#   --skip-apt                     (skip apt-get/dpkg steps; useful for isolated tests)
#
# Strict Safety Rules:
#   - Never hardcodes passwords or writes secrets to logs.
#   - Never overwrites ~/RDMS_Workspace without backup and explicit choice.
#   - Never modifies VMX HAL (/usr/local/lib/vmxpi/) or ~/studica_ws.
#   - Never requires internet access on the robot (transfers all files from laptop).
#   - Never commands robot motors during installation.
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUNDLE_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
SRC_DIR="$BUNDLE_ROOT"
if [ -d "$BUNDLE_ROOT/src/application" ]; then
    SRC_DIR="$BUNDLE_ROOT/src"
fi

MODE="online"
TARGET="laptop"
WORKSPACE_DIR="${HOME}/RDMS_Workspace"
WORKSPACE_ACTION="prompt"
CONFIRM_CLEAN="false"
ROBOT_IP="172.22.11.2"
ROBOT_USER="vmx"
ROBOT_PORT="22"
ROBOT_LOCAL_INSTALL="false"
SKIP_APT="false"

log_msg() {
    local comp="$1"; shift
    local lvl="$1"; shift
    printf '[%s] [%s] [%s] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$comp" "$lvl" "$*"
}

usage() {
    cat <<EOF
Usage: $(basename "$0") [options]
  --mode online|offline
  --target laptop|robot|both
  --workspace-dir <path>            (default: \$HOME/RDMS_Workspace)
  --workspace-action prompt|preserve|clean|cancel
  --confirm-clean                   (required for non-interactive clean install)
  --robot-ip <ip>                   (default: 172.22.11.2)
  --robot-user <user>               (default: vmx)
  --robot-port <port>               (default: 22)
  --skip-apt                        (skip system apt/dpkg checks)
  --robot-local-install             (internal: execute offline robot install locally)
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --mode) MODE="$2"; shift 2 ;;
        --target) TARGET="$2"; shift 2 ;;
        --workspace-dir) WORKSPACE_DIR="$2"; shift 2 ;;
        --workspace-action) WORKSPACE_ACTION="$2"; shift 2 ;;
        --confirm-clean) CONFIRM_CLEAN="true"; shift ;;
        --robot-ip) ROBOT_IP="$2"; shift 2 ;;
        --robot-user) ROBOT_USER="$2"; shift 2 ;;
        --robot-port) ROBOT_PORT="$2"; shift 2 ;;
        --robot-local-install) ROBOT_LOCAL_INSTALL="true"; shift ;;
        --skip-apt) SKIP_APT="true"; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Unknown option: $1"; usage; exit 1 ;;
    esac
done

verify_bundle_checksums() {
    local tag="$1"
    if [ -f "$BUNDLE_ROOT/SHA256SUMS" ]; then
        log_msg "$tag" "INFO" "Verifying bundle SHA-256 checksums..."
        (cd "$BUNDLE_ROOT" && sha256sum -c SHA256SUMS --quiet) || {
            log_msg "$tag" "ERROR" "Checksum verification FAILED! Aborting installation."
            exit 1
        }
        log_msg "$tag" "SUCCESS" "Bundle checksums verified."
    fi
}

run_workspace_guard() {
    local tag="$1"
    local ws="$2"
    local action="$3"
    local confirm="$4"

    if [ -d "$ws" ] && [ "$action" = "prompt" ]; then
        echo ""
        echo "=================================================================="
        echo "  WARNING: Existing RDMS workspace detected at: $ws"
        echo "=================================================================="
        PYTHONPATH="$SRC_DIR" python3 - "$ws" << 'PY'
import json, sys
from pathlib import Path
from deployment.rollback.workspace_guard import inspect_workspace
plan = inspect_workspace(Path(sys.argv[1]))
print("  Existing top-level items:", ", ".join(plan.existing_items) or "(empty)")
print("  Student files preserved under Option B:", len(plan.preserved_user_files))
print("  Backup destination:", plan.recommended_backup_path)
PY
        echo ""
        echo "  OPTION A - CLEAN INSTALLATION    (creates backup, asks confirmation, installs fresh)"
        echo "  OPTION B - PRESERVE WORKSPACE    (keeps student configs/maps/code, updates core files)"
        echo "  OPTION C - CANCEL                (make no changes)"
        read -r -p "Choose [A/B/C] (default B): " choice
        case "${choice:-B}" in
            [Aa])
                action="clean"
                read -r -p "Type CLEAN to confirm deleting and replacing $ws after backup: " ack
                if [ "$ack" = "CLEAN" ]; then
                    confirm="true"
                else
                    log_msg "$tag" "WARNING" "Clean install not confirmed. Cancelling."
                    exit 0
                fi
                ;;
            [Cc])
                action="cancel"
                ;;
            *)
                action="preserve"
                ;;
        esac
    elif [ ! -d "$ws" ] && [ "$action" = "prompt" ]; then
        action="preserve"
    fi

    PYTHONPATH="$SRC_DIR" python3 - "$ws" "$action" "$confirm" "$SRC_DIR" << 'PY'
import json, sys
from pathlib import Path
from deployment.rollback.workspace_guard import execute_workspace_guard

ws = Path(sys.argv[1])
action = sys.argv[2]
confirm = sys.argv[3].lower() == "true"
src_dir = Path(sys.argv[4])

incoming = {
    "mechanical.yaml": src_dir / "robot/configuration/mechanical.yaml",
    "sensors.yaml": src_dir / "robot/configuration/sensors.yaml",
    "hardware_io.yaml": src_dir / "robot/configuration/hardware_io.yaml",
    "network_profiles.yaml": src_dir / "application/configuration/network_profiles.yaml",
    "controller_profiles.yaml": src_dir / "application/configuration/controller_profiles.yaml",
}
res = execute_workspace_guard(ws, action=action, confirm_clean=confirm, incoming_user_configs=incoming)
print(json.dumps({
    "action": res.action,
    "status": res.status,
    "backup_path": res.backup_path,
    "preserved_count": len(res.preserved_files),
    "conflicts": res.conflicts,
    "message": res.message,
}, indent=2))
if res.status == "cancelled":
    sys.exit(10)
if res.status != "completed":
    sys.exit(1)
PY
    local rc=$?
    if [ "$rc" -eq 10 ]; then
        log_msg "$tag" "INFO" "Installation cancelled. No changes were made."
        exit 0
    elif [ "$rc" -ne 0 ]; then
        log_msg "$tag" "ERROR" "Workspace guard aborted installation (code $rc)."
        exit "$rc"
    fi
}

install_python_venv() {
    local tag="$1"
    local ws="$2"
    local req_file="$3"
    local wheel_dir="$4"
    local venv_dir="$ws/.venv"
    local py_libs="$ws/py_libs"
    mkdir -p "$ws/bin"

    local use_venv="false"
    if [ -x "$venv_dir/bin/pip" ]; then
        use_venv="true"
    else
        log_msg "$tag" "INFO" "Attempting to create Python venv (--system-site-packages) at $venv_dir"
        if python3 -m venv --system-site-packages "$venv_dir" >/dev/null 2>&1 && [ -x "$venv_dir/bin/pip" ]; then
            use_venv="true"
        else
            rm -rf "$venv_dir"
            log_msg "$tag" "WARNING" "python3-venv/ensurepip unavailable; using isolated target directory $py_libs (zero apt required)"
            use_venv="false"
        fi
    fi

    if [ "$use_venv" = "true" ]; then
        if [ "$MODE" = "offline" ]; then
            if [ ! -d "$wheel_dir" ]; then
                log_msg "$tag" "ERROR" "Offline wheel directory missing: $wheel_dir"
                exit 1
            fi
            log_msg "$tag" "INFO" "Installing Python dependencies strictly OFFLINE into $venv_dir from $wheel_dir"
            "$venv_dir/bin/pip" install --no-index --find-links="$wheel_dir" --no-build-isolation -r "$req_file"
        else
            log_msg "$tag" "INFO" "Installing Python dependencies ONLINE into $venv_dir from $req_file"
            "$venv_dir/bin/pip" install --upgrade pip >/dev/null 2>&1 || true
            "$venv_dir/bin/pip" install -r "$req_file"
        fi
        cat > "$ws/bin/rdms-python" << EOF
#!/usr/bin/env bash
export PYTHONPATH="$ws/app:\${PYTHONPATH:-}"
exec "$venv_dir/bin/python3" "\$@"
EOF
        chmod +x "$ws/bin/rdms-python"
        log_msg "$tag" "SUCCESS" "Python dependencies installed in $venv_dir"
    else
        mkdir -p "$py_libs"
        if [ "$MODE" = "offline" ]; then
            if [ ! -d "$wheel_dir" ]; then
                log_msg "$tag" "ERROR" "Offline wheel directory missing: $wheel_dir"
                exit 1
            fi
            log_msg "$tag" "INFO" "Installing Python dependencies strictly OFFLINE into $py_libs from $wheel_dir"
            python3 -m pip install --no-index --find-links="$wheel_dir" --no-build-isolation --upgrade --target "$py_libs" -r "$req_file"
        else
            log_msg "$tag" "INFO" "Installing Python dependencies ONLINE into $py_libs from $req_file"
            python3 -m pip install --upgrade --target "$py_libs" -r "$req_file"
        fi
        cat > "$ws/bin/rdms-python" << EOF
#!/usr/bin/env bash
export PYTHONPATH="$py_libs:$ws/app:\${PYTHONPATH:-}"
exec python3 "\$@"
EOF
        chmod +x "$ws/bin/rdms-python"
        log_msg "$tag" "SUCCESS" "Python dependencies installed in isolated overlay $py_libs"
    fi
}

sync_runtime_source() {
    local tag="$1"
    local ws="$2"
    local dst="$ws/app"
    mkdir -p "$dst"
    log_msg "$tag" "INFO" "Deploying RDMS runtime source into $dst"
    rsync -a --delete \
        --exclude='.git' \
        --exclude='packages/' \
        --exclude='release/' \
        --exclude='logs/' \
        --exclude='backups/' \
        --exclude='__pycache__' \
        --exclude='.venv' \
        "$SRC_DIR/" "$dst/"
}

write_manifest_and_verify() {
    local tag="$1"
    local target_kind="$2"
    local ws="$3"
    local rdms_py="$ws/bin/rdms-python"
    local ver="1.6.0"
    [ -f "$SRC_DIR/VERSION" ] && ver="$(cat "$SRC_DIR/VERSION" | tr -d '[:space:]')"

    local ros_distro="none"
    [ -d "/opt/ros/humble" ] && ros_distro="humble"

    log_msg "$tag" "INFO" "Writing installation manifest to $ws/install_manifest.json"
    "$rdms_py" - "$ws" "$ver" "$MODE" "$target_kind" "$ros_distro" << 'PY'
import json, subprocess, sys
from pathlib import Path
from deployment.rollback.workspace_guard import write_install_manifest

ws, ver, mode, target, ros_distro = sys.argv[1:6]
pkg_versions = {}
try:
    out = subprocess.check_output([sys.executable, "-m", "pip", "list", "--format=json"], text=True)
    for item in json.loads(out):
        pkg_versions[item["name"]] = item["version"]
except Exception:
    pass

components = (
    ["rdms_core", "dashboard_backend", "dashboard_frontend", "deployment_tools", "config_schemas"]
    if target == "laptop"
    else ["rdms_robot_overlay", "config_schemas", "safety_verification"]
)
path = write_install_manifest(
    Path(ws),
    version=ver,
    install_mode=mode,
    target=target,
    ros_distro=ros_distro,
    components=components,
    package_versions=pkg_versions,
    status="installed",
)
print("Manifest written:", path)
PY

    log_msg "$tag" "INFO" "Running post-installation verification..."
    "$rdms_py" "$ws/app/deployment/verification/verify_install.py" \
        --target "$target_kind" --workspace "$ws"
}

install_laptop() {
    local arch
    arch="$(uname -m)"
    log_msg "LAPTOP" "INFO" "Starting RDMS Student Laptop installation (mode=$MODE, arch=$arch, ws=$WORKSPACE_DIR)"
    if [ "$arch" != "x86_64" ]; then
        log_msg "LAPTOP" "WARNING" "Expected x86_64 architecture for laptop, detected $arch"
    fi

    [ "$MODE" = "offline" ] && verify_bundle_checksums "LAPTOP"
    run_workspace_guard "LAPTOP" "$WORKSPACE_DIR" "$WORKSPACE_ACTION" "$CONFIRM_CLEAN"

    if [ "$SKIP_APT" != "true" ]; then
        if [ "$MODE" = "offline" ] && [ -d "$BUNDLE_ROOT/packages/laptop_x86_64/debs" ] && ls "$BUNDLE_ROOT/packages/laptop_x86_64/debs"/*.deb >/dev/null 2>&1; then
            log_msg "LAPTOP" "INFO" "Offline APT packages detected in packages/laptop_x86_64/debs (install via sudo dpkg -i if missing)"
        elif [ "$MODE" = "online" ]; then
            log_msg "LAPTOP" "INFO" "Checking required Ubuntu APT packages (non-destructive)..."
            local missing=()
            while IFS= read -r pkg; do
                [[ -z "$pkg" || "$pkg" == \#* ]] && continue
                dpkg -s "$pkg" >/dev/null 2>&1 || missing+=("$pkg")
            done < "$SRC_DIR/dependencies/laptop/apt_packages.txt"
            if [ "${#missing[@]}" -gt 0 ]; then
                log_msg "LAPTOP" "INFO" "Missing APT packages: ${missing[*]} (installing via sudo apt-get)"
                sudo apt-get update -qq && sudo apt-get install -y "${missing[@]}"
            else
                log_msg "LAPTOP" "SUCCESS" "All required laptop APT packages are already installed."
            fi
        fi
    fi

    sync_runtime_source "LAPTOP" "$WORKSPACE_DIR"
    install_python_venv \
        "LAPTOP" \
        "$WORKSPACE_DIR" \
        "$SRC_DIR/dependencies/laptop/requirements.txt" \
        "$BUNDLE_ROOT/packages/laptop_x86_64/wheels"

    write_manifest_and_verify "LAPTOP" "laptop" "$WORKSPACE_DIR"
    log_msg "LAPTOP" "SUCCESS" "RDMS Student Laptop installation completed."
}

install_robot_local() {
    local arch
    arch="$(uname -m)"
    log_msg "ROBOT" "INFO" "Starting RDMS Robot overlay installation (mode=offline-local, arch=$arch, ws=$WORKSPACE_DIR)"
    if [ "$arch" != "aarch64" ]; then
        log_msg "ROBOT" "WARNING" "Expected aarch64 architecture on VMX Pi 4, detected $arch"
    fi
    if [ ! -f "/usr/local/lib/vmxpi/libvmxpi_hal_cpp.so" ]; then
        log_msg "ROBOT" "WARNING" "VMX HAL not detected at /usr/local/lib/vmxpi/libvmxpi_hal_cpp.so"
    else
        log_msg "ROBOT" "INFO" "Preserving official VMX HAL and ~/studica_ws untouched."
    fi

    MODE="offline"
    verify_bundle_checksums "ROBOT"
    run_workspace_guard "ROBOT" "$WORKSPACE_DIR" "$WORKSPACE_ACTION" "$CONFIRM_CLEAN"
    sync_runtime_source "ROBOT" "$WORKSPACE_DIR"
    install_python_venv \
        "ROBOT" \
        "$WORKSPACE_DIR" \
        "$SRC_DIR/dependencies/robot/requirements.txt" \
        "$BUNDLE_ROOT/packages/robot_aarch64/wheels"

    write_manifest_and_verify "ROBOT" "robot" "$WORKSPACE_DIR"
    log_msg "ROBOT" "SUCCESS" "RDMS Robot overlay installation completed (zero internet used)."
}

deploy_robot_from_laptop() {
    log_msg "LAPTOP" "INFO" "Preparing zero-internet robot deployment package for ${ROBOT_USER}@${ROBOT_IP}:${ROBOT_PORT}"
    local stage_dir
    stage_dir="$(mktemp -d /tmp/rdms_robot_stage.XXXXXX)"
    trap 'rm -rf "$stage_dir"' RETURN

    mkdir -p "$stage_dir/src" "$stage_dir/packages/robot_aarch64/wheels" "$stage_dir/installers/common"
    rsync -a --exclude='.git' --exclude='packages/' --exclude='release/' --exclude='logs/' --exclude='backups/' --exclude='.venv' --exclude='__pycache__' \
        "$SRC_DIR/" "$stage_dir/src/"
    cp "$SRC_DIR/installers/common/install_rdms.sh" "$stage_dir/installers/common/"

    if [ "$MODE" = "offline" ]; then
        local robot_wheel_src=""
        for candidate in \
            "$BUNDLE_ROOT/packages/robot_aarch64/wheels" \
            "$WORKSPACE_DIR/packages/robot_aarch64/wheels" \
            "/opt/rdms-studica/packages/robot_aarch64/wheels"; do
            if [ -d "$candidate" ] && ls "$candidate"/*.whl >/dev/null 2>&1; then
                robot_wheel_src="$candidate"
                break
            fi
        done
        if [ -z "$robot_wheel_src" ]; then
            log_msg "LAPTOP" "ERROR" "Offline robot ARM64 wheels missing (checked bundle, workspace, and /opt/rdms-studica)"
            exit 1
        fi
        cp -a "$robot_wheel_src/." "$stage_dir/packages/robot_aarch64/wheels/"
    else
        log_msg "LAPTOP" "INFO" "Downloading ARM64 (aarch64 / cp310) Python wheels on laptop for offline robot transfer..."
        python3 -m pip download \
            --dest "$stage_dir/packages/robot_aarch64/wheels" \
            --platform manylinux2014_aarch64 \
            --platform manylinux_2_17_aarch64 \
            --python-version 310 \
            --implementation cp \
            --abi cp310 \
            --only-binary=:all: \
            -r "$SRC_DIR/dependencies/robot/requirements.txt"
    fi

    log_msg "LAPTOP" "INFO" "Transferring staged ARM64 package to robot (${ROBOT_USER}@${ROBOT_IP}:/tmp/rdms_robot_install)..."
    ssh -n -o BatchMode=yes -o ConnectTimeout=8 -p "$ROBOT_PORT" "${ROBOT_USER}@${ROBOT_IP}" "rm -rf /tmp/rdms_robot_install && mkdir -p /tmp/rdms_robot_install"
    rsync -az -e "ssh -o BatchMode=yes -p $ROBOT_PORT" "$stage_dir/" "${ROBOT_USER}@${ROBOT_IP}:/tmp/rdms_robot_install/"

    local remote_ws="$WORKSPACE_DIR"
    if [[ "$remote_ws" == "${HOME}/"* || "$remote_ws" == "${HOME}" ]]; then
        remote_ws="/home/${ROBOT_USER}${remote_ws#${HOME}}"
    fi
    local remote_flags="--robot-local-install --mode offline --workspace-dir $remote_ws --workspace-action $WORKSPACE_ACTION"
    [ "$CONFIRM_CLEAN" = "true" ] && remote_flags="$remote_flags --confirm-clean"
    [ "$SKIP_APT" = "true" ] && remote_flags="$remote_flags --skip-apt"

    log_msg "ROBOT" "INFO" "Executing offline robot overlay installation over SSH..."
    ssh -n -o BatchMode=yes -p "$ROBOT_PORT" "${ROBOT_USER}@${ROBOT_IP}" \
        "bash /tmp/rdms_robot_install/installers/common/install_rdms.sh $remote_flags"
    ssh -n -o BatchMode=yes -p "$ROBOT_PORT" "${ROBOT_USER}@${ROBOT_IP}" "rm -rf /tmp/rdms_robot_install"
    log_msg "LAPTOP" "SUCCESS" "Robot deployment and verification finished cleanly."
}

if [ "$ROBOT_LOCAL_INSTALL" = "true" ]; then
    install_robot_local
    exit 0
fi

case "$TARGET" in
    laptop)
        install_laptop
        ;;
    robot)
        deploy_robot_from_laptop
        ;;
    both)
        install_laptop
        deploy_robot_from_laptop
        ;;
    *)
        log_msg "SYSTEM" "ERROR" "Invalid target '$TARGET'. Expected laptop, robot, or both."
        exit 1
        ;;
esac
