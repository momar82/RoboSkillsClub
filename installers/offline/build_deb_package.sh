#!/usr/bin/env bash
# ==============================================================================
# Build Ubuntu 22.04 amd64 .deb package: rdms-amr-dashboard_<VERSION>_amd64.deb
# Runs on an Ubuntu host (requires dpkg-deb) using the already-built RDMS_Offline.zip
# bundle so the .deb is 100% offline-capable for both Laptop (x86_64) & Robot (aarch64).
# ==============================================================================
set -euo pipefail

OFFLINE_ZIP="${1:?Usage: $0 <path-to-RDMS_Offline.zip> <output-dir>}"
OUT_DIR="${2:?Usage: $0 <path-to-RDMS_Offline.zip> <output-dir>}"

mkdir -p "$OUT_DIR"
WORK="$(mktemp -d /tmp/rdms_deb_build.XXXXXX)"
trap 'rm -rf "$WORK"' EXIT

unzip -q "$OFFLINE_ZIP" -d "$WORK/bundle"
VERSION="$(cat "$WORK/bundle/src/VERSION" | tr -d '[:space:]')"
PKG_NAME="rdms-amr-dashboard"
PKG_ROOT="$WORK/${PKG_NAME}_${VERSION}_amd64"

mkdir -p \
    "$PKG_ROOT/DEBIAN" \
    "$PKG_ROOT/opt/rdms-studica" \
    "$PKG_ROOT/usr/bin" \
    "$PKG_ROOT/usr/share/applications" \
    "$PKG_ROOT/usr/share/icons/hicolor/scalable/apps"

# Copy complete offline bundle into /opt/rdms-studica
cp -a "$WORK/bundle/." "$PKG_ROOT/opt/rdms-studica/"
chmod +x "$PKG_ROOT/opt/rdms-studica/installers/common/"*.sh
chmod +x "$PKG_ROOT/opt/rdms-studica/src/robot/scripts/rdms_robot_ctl.sh"
chmod +x "$PKG_ROOT/opt/rdms-studica/src/robot/ros2/"*.py
chmod +x "$PKG_ROOT/opt/rdms-studica/src/application/main.py"

# Install icon
cp "$WORK/bundle/src/dashboard/frontend/assets/rdms_icon.svg" \
   "$PKG_ROOT/usr/share/icons/hicolor/scalable/apps/rdms-studica.svg"

# /usr/bin/rdms-setup — User-space workspace initializer & shortcut creator
cat > "$PKG_ROOT/usr/bin/rdms-setup" << 'EOF'
#!/usr/bin/env bash
set -euo pipefail
exec bash /opt/rdms-studica/installers/common/deploy_student_laptop.sh --mode offline --skip-apt "$@"
EOF
chmod +x "$PKG_ROOT/usr/bin/rdms-setup"

# /usr/bin/rdms-vscode-setup — Only included in v1.6+ VS Code Robotics Studio editions
if [ -f "$PKG_ROOT/opt/rdms-studica/installers/common/install_vscode_suite.sh" ]; then
    cat > "$PKG_ROOT/usr/bin/rdms-vscode-setup" << 'EOF'
#!/usr/bin/env bash
set -euo pipefail
exec bash /opt/rdms-studica/installers/common/install_vscode_suite.sh --mode online "$@"
EOF
    chmod +x "$PKG_ROOT/usr/bin/rdms-vscode-setup"
fi

# /usr/bin/rdms-dashboard — Initializes ~/RDMS_Workspace on first run, then launches dashboard
cat > "$PKG_ROOT/usr/bin/rdms-dashboard" << 'EOF'
#!/usr/bin/env bash
set -euo pipefail
WS="${HOME}/RDMS_Workspace"
if [ ! -x "$WS/bin/launch_rdms_dashboard.sh" ]; then
    bash /opt/rdms-studica/installers/common/deploy_student_laptop.sh --mode offline --workspace-action preserve --skip-apt
fi
exec "$WS/bin/launch_rdms_dashboard.sh" "$@"
EOF
chmod +x "$PKG_ROOT/usr/bin/rdms-dashboard"

# System-wide Application Menu entry
cat > "$PKG_ROOT/usr/share/applications/rdms-amr-dashboard.desktop" << 'EOF'
[Desktop Entry]
Version=1.0
Type=Application
Name=RDMS Studica AMR Dashboard
Comment=Studica WorldSkills Autonomous Mobile Robot Management & Control Platform
Exec=/usr/bin/rdms-dashboard
Icon=rdms-studica
Terminal=false
Categories=Development;Robotics;Science;Education;
StartupNotify=true
EOF

# DEBIAN/control
INSTALLED_KB="$(du -sk "$PKG_ROOT/opt" | awk '{print $1}')"
cat > "$PKG_ROOT/DEBIAN/control" << EOF
Package: ${PKG_NAME}
Version: ${VERSION}
Section: science
Priority: optional
Architecture: amd64
Installed-Size: ${INSTALLED_KB}
Maintainer: QSTSS Robotics Team <rdms@studica-worldskills.local>
Depends: python3 (>= 3.10), python3-venv, python3-pip, rsync, openssh-client, avahi-utils, iproute2, iputils-ping, curl, jq, unzip
Recommends: joystick, evtest, gnome-keyring
Description: AMR Platform (Kit 70211 Compatible) Deployment, Configuration & Control Platform
 Offline-first local robotics management dashboard and zero-internet ARM64
 robot deployment platform for the Studica WorldSkills Autonomous Mobile Robot
 (VMX-pi + Titan + ROS 2 Humble). Includes bundled x86_64 laptop wheels and
 aarch64 robot wheels, Workspace Guard, and desktop shortcuts.
EOF

# DEBIAN/postinst — Create Desktop shortcuts (App + Workspace Folder) for installing user
cat > "$PKG_ROOT/DEBIAN/postinst" << 'EOF'
#!/usr/bin/env bash
set -e
if [ -n "${SUDO_USER:-}" ] && [ "${SUDO_USER}" != "root" ]; then
    USER_HOME="$(getent passwd "$SUDO_USER" | cut -d: -f6)"
    if [ -d "$USER_HOME" ]; then
        su - "$SUDO_USER" -c "bash /opt/rdms-studica/installers/common/deploy_student_laptop.sh --mode offline --workspace-action preserve --skip-apt" || true
    fi
fi
exit 0
EOF
chmod 0755 "$PKG_ROOT/DEBIAN/postinst"

DEB_PATH="${OUT_DIR}/${PKG_NAME}_${VERSION}_amd64.deb"
dpkg-deb --build --root-owner-group "$PKG_ROOT" "$DEB_PATH"
(cd "$OUT_DIR" && sha256sum "$(basename "$DEB_PATH")" > "$(basename "$DEB_PATH").sha256")
echo "DEB_BUILT_OK: $DEB_PATH"
ls -lh "$DEB_PATH"
dpkg-deb --info "$DEB_PATH"
