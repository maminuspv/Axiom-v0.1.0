#!/usr/bin/env bash
set -euo pipefail

# ==============================================================================
# Axiom Meridian — Sovereign Vault Mount Helper
# Unlocks a physical LUKS2 partition (by UUID/device) or .img container file
# and mounts it cleanly to the target directory.
# ==============================================================================

SOURCE=""
MAPPER_NAME="axiom-vault"
MOUNT_POINT="/mnt/axiom"
OWNER_USER="${SUDO_USER:-$USER}"
OWNER_GROUP="$(id -gn "$OWNER_USER" 2>/dev/null || echo users)"

usage() {
    cat << 'EOF'
Usage:
  sudo ./axiom-mount.sh --uuid <LUKS-UUID> [--name axiom-vault] [--mount /mnt/axiom]
  sudo ./axiom-mount.sh --image <path.img> [--name axiom-beta] [--mount /mnt/axiom-beta]
  sudo ./axiom-mount.sh --device </dev/sdX1> [--name axiom-vault] [--mount /mnt/axiom]
EOF
    exit 1
}

MODE=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --uuid)
            MODE="uuid"
            SOURCE="$2"
            shift 2
            ;;
        --image)
            MODE="image"
            SOURCE="$2"
            shift 2
            ;;
        --device)
            MODE="device"
            SOURCE="$2"
            shift 2
            ;;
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

if [[ -z "$MODE" || -z "$SOURCE" ]]; then
    usage
fi

if [[ $EUID -ne 0 ]]; then
    echo "[!] Please run as root (via sudo)." >&2
    exit 1
fi

BLOCK_DEV=""
ATTACHED_LOOP=""

cleanup_err() {
    if [[ -n "$ATTACHED_LOOP" ]]; then
        losetup -d "$ATTACHED_LOOP" 2>/dev/null || true
    fi
}
trap cleanup_err ERR

if [[ "$MODE" == "uuid" ]]; then
    BLOCK_DEV="/dev/disk/by-uuid/$SOURCE"
    if [[ ! -e "$BLOCK_DEV" ]]; then
        echo "[!] LUKS UUID not found: $BLOCK_DEV" >&2
        exit 1
    fi
elif [[ "$MODE" == "device" ]]; then
    BLOCK_DEV="$SOURCE"
    if [[ ! -b "$BLOCK_DEV" ]]; then
        echo "[!] Block device not found: $BLOCK_DEV" >&2
        exit 1
    fi
elif [[ "$MODE" == "image" ]]; then
    if [[ ! -f "$SOURCE" ]]; then
        echo "[!] Image file not found: $SOURCE" >&2
        exit 1
    fi
    REAL_IMG="$(realpath "$SOURCE")"
    # Reuse existing loop device if already attached, otherwise attach a new one
    EXISTING_LOOP="$(losetup -j "$REAL_IMG" | cut -d: -f1 | head -n 1 || true)"
    if [[ -n "$EXISTING_LOOP" ]]; then
        BLOCK_DEV="$EXISTING_LOOP"
    else
        ATTACHED_LOOP="$(losetup --find --show "$REAL_IMG")"
        BLOCK_DEV="$ATTACHED_LOOP"
    fi
    echo "[*] Loopback device: $BLOCK_DEV -> $REAL_IMG"
fi

if [[ ! -e "/dev/mapper/$MAPPER_NAME" ]]; then
    echo "[*] Unlocking LUKS2 volume as /dev/mapper/$MAPPER_NAME..."
    cryptsetup luksOpen "$BLOCK_DEV" "$MAPPER_NAME"
else
    echo "[*] Mapper /dev/mapper/$MAPPER_NAME is already open."
fi

# Unmount desktop automounter if NixOS grabbed /run/media/... first
AUTO_MNT="$(findmnt -n -o TARGET "/dev/mapper/$MAPPER_NAME" 2>/dev/null || true)"
if [[ -n "$AUTO_MNT" && "$AUTO_MNT" != "$MOUNT_POINT" ]]; then
    echo "[*] Releasing desktop automount at $AUTO_MNT..."
    umount "$AUTO_MNT"
fi

mkdir -p "$MOUNT_POINT"
if ! mountpoint -q "$MOUNT_POINT"; then
    mount "/dev/mapper/$MAPPER_NAME" "$MOUNT_POINT"
    chown "$OWNER_USER:$OWNER_GROUP" "$MOUNT_POINT"
    echo "[+] Vault mounted at $MOUNT_POINT"
else
    echo "[*] $MOUNT_POINT is already mounted."
fi