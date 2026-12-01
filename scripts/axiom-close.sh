#!/usr/bin/env bash
set -euo pipefail

# ==============================================================================
# Axiom Meridian — Sovereign Vault Safe Teardown Helper
# Flushes writes, unmounts the vault, locks the LUKS2 mapper, and detaches any
# backing loopback device if the vault was backed by an .img file.
# ==============================================================================

MAPPER_NAME="axiom-vault"
MOUNT_POINT="/mnt/axiom"

usage() {
    cat << 'EOF'
Usage:
  sudo ./axiom-close.sh [--name axiom-vault] [--mount /mnt/axiom]
EOF
    exit 1
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --name)
            MAPPER_NAME="$2"
            shift 2
            ;;
        --mount)
            MOUNT_POINT="$2"
            shift 2
            ;;
        -h|--help)
            usage
            ;;
        *)
            echo "[!] Unknown option: $1" >&2
            usage
            ;;
    esac
done

if [[ $EUID -ne 0 ]]; then
    echo "[!] Please run as root (via sudo)." >&2
    exit 1
fi

# 1. Inspect underlying backing device before closing mapper
BACKING_DEV=""
if [[ -e "/dev/mapper/$MAPPER_NAME" ]]; then
    BACKING_DEV="$(cryptsetup status "$MAPPER_NAME" 2>/dev/null | awk '/device:/ {print $2}' || true)"
fi

# 2. Flush pending writes and unmount primary mountpoint (or any automount)
sync
if mountpoint -q "$MOUNT_POINT"; then
    echo "[*] Unmounting $MOUNT_POINT..."
    umount "$MOUNT_POINT"
fi

EXTRA_MNT="$(findmnt -n -o TARGET "/dev/mapper/$MAPPER_NAME" 2>/dev/null || true)"
if [[ -n "$EXTRA_MNT" ]]; then
    echo "[*] Unmounting secondary mount at $EXTRA_MNT..."
    umount "$EXTRA_MNT"
fi

# 3. Close LUKS2 container
if [[ -e "/dev/mapper/$MAPPER_NAME" ]]; then
    echo "[*] Locking LUKS2 mapper /dev/mapper/$MAPPER_NAME..."
    cryptsetup luksClose "$MAPPER_NAME"
else
    echo "[*] Mapper /dev/mapper/$MAPPER_NAME already closed."
fi

# 4. Detach loopback device if the backing device was /dev/loop*
if [[ "$BACKING_DEV" == /dev/loop* ]] && losetup "$BACKING_DEV" >/dev/null 2>&1; then
    echo "[*] Detaching loopback device $BACKING_DEV..."
    losetup -d "$BACKING_DEV"
fi

echo "[+] Vault '$MAPPER_NAME' cleanly unmounted and locked."