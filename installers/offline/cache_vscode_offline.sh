#!/usr/bin/env bash
# ==============================================================================
# Instructor Helper: Cache Microsoft VS Code (.deb) for Air-Gapped USB Installs
#
# Downloads the official Linux x64 VS Code .deb into a local folder you can place
# alongside RDMS_Offline.zip on a USB drive (kept OUT of Git for license hygiene).
#
# Usage:
#   bash cache_vscode_offline.sh <output-dir>
# ==============================================================================
set -euo pipefail

OUT_DIR="${1:-./vscode_offline}"
mkdir -p "$OUT_DIR"

echo "[CACHE] Downloading official VS Code Linux x64 .deb into $OUT_DIR ..."
curl -fL "https://code.visualstudio.com/sha/download?build=stable&os=linux-deb-x64" -o "$OUT_DIR/code_latest_amd64.deb"

echo "[CACHE] Generating SHA256SUMS ..."
(cd "$OUT_DIR" && sha256sum *.deb > SHA256SUMS)
ls -lh "$OUT_DIR"

echo ""
echo "Place '$OUT_DIR' next to RDMS_Offline.zip (or pass --offline-cache '$OUT_DIR'"
echo "to install_vscode_suite.sh) when provisioning offline Ubuntu 22.04 laptops."
echo "Note: GitHub Copilot itself requires internet access to sign in and query GitHub."
