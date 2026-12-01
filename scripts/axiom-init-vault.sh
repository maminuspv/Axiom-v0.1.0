#!/usr/bin/env bash
set -euo pipefail

# ==============================================================================
# Axiom Meridian — Sovereign Vault Initializer (LUKS2 + ext4 + Sandbox Tree)
# Supports both physical block devices (--device /dev/sdX1) and loopback files
# (--image ./axiom-beta.img --size 4G) so new users can spin up a vault fast.
# ==============================================================================

MODE=""
TARGET=""
SIZE="4G"
MAPPER_NAME="axiom-vault"
MOUNT_POINT="/mnt/axiom"
OWNER_USER="${SUDO_USER:-$USER}"
OWNER_GROUP="$(id -gn "$OWNER_USER" 2>/dev/null || echo users)"

usage() {
    cat << 'EOF'
Usage:
  sudo ./axiom-init-vault.sh --image <path.img> [--size 4G] [--name axiom-beta] [--mount /mnt/axiom-beta]
  sudo ./axiom-init-vault.sh --device </dev/sdX1> [--name axiom-vault] [--mount /mnt/axiom]

Options:
  --image <file>    Create and format a sparse encrypted loopback container file
  --size <size>     Size for --image container (default: 4G)
  --device <dev>    Format an existing physical partition (DESTRUCTIVE to partition)
  --name <mapper>   LUKS device-mapper name (default: axiom-vault)
  --mount <dir>     Host mount point (default: /mnt/axiom)
  -h, --help        Show this help message
EOF
    exit 1
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --image)
            MODE="image"
            TARGET="$2"
            shift 2
            ;;
        --size)
            SIZE="$2"
            shift 2
            ;;
        --device)
            MODE="device"
            TARGET="$2"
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

if [[ -z "$MODE" || -z "$TARGET" ]]; then
    usage
fi

if [[ $EUID -ne 0 ]]; then
    echo "[!] Please run as root (via sudo) to configure LUKS2 and mount filesystems." >&2
    exit 1
fi

for cmd in cryptsetup mkfs.ext4 losetup truncate; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        echo "[!] Missing required system tool: $cmd" >&2
        exit 1
    fi
done

if [[ -e "/dev/mapper/$MAPPER_NAME" ]]; then
    echo "[!] Mapper /dev/mapper/$MAPPER_NAME already exists. Choose a unique --name." >&2
    exit 1
fi

BLOCK_DEV=""
LOOP_DEV=""

cleanup_on_error() {
    if [[ -n "$LOOP_DEV" ]] && losetup "$LOOP_DEV" >/dev/null 2>&1; then
        losetup -d "$LOOP_DEV" 2>/dev/null || true
    fi
}
trap cleanup_on_error ERR

if [[ "$MODE" == "image" ]]; then
    if [[ -e "$TARGET" ]]; then
        echo "[!] Image file already exists: $TARGET (refusing to overwrite)" >&2
        exit 1
    fi
    echo "[*] Allocating sparse container image ($SIZE) at $TARGET..."
    mkdir -p "$(dirname "$(realpath -m "$TARGET")")"
    truncate -s "$SIZE" "$TARGET"
    chown "$OWNER_USER:$OWNER_GROUP" "$TARGET"
    LOOP_DEV=$(losetup --find --show "$TARGET")
    BLOCK_DEV="$LOOP_DEV"
    echo "[*] Attached loopback device: $BLOCK_DEV"
elif [[ "$MODE" == "device" ]]; then
    if [[ ! -b "$TARGET" ]]; then
        echo "[!] Block device not found: $TARGET" >&2
        exit 1
    fi
    if mount | grep -q "^$TARGET "; then
        echo "[!] Device $TARGET is currently mounted. Unmount it first." >&2
        exit 1
    fi
    echo "[!] WARNING: All data on $TARGET will be irreversibly erased."
    read -r -p "Type YES in uppercase to format $TARGET as LUKS2: " CONFIRM
    if [[ "$CONFIRM" != "YES" ]]; then
        echo "[*] Aborted."
        exit 1
    fi
    BLOCK_DEV="$TARGET"
fi

echo "[*] Formatting LUKS2 container (Argon2id) on $BLOCK_DEV..."
cryptsetup luksFormat \
    --type luks2 \
    --pbkdf argon2id \
    --label "$MAPPER_NAME" \
    "$BLOCK_DEV"

echo "[*] Unlocking LUKS2 container as /dev/mapper/$MAPPER_NAME..."
cryptsetup luksOpen "$BLOCK_DEV" "$MAPPER_NAME"

echo "[*] Creating ext4 filesystem..."
mkfs.ext4 -F -L "$MAPPER_NAME" "/dev/mapper/$MAPPER_NAME" >/dev/null

echo "[*] Mounting vault at $MOUNT_POINT..."
mkdir -p "$MOUNT_POINT"
mount "/dev/mapper/$MAPPER_NAME" "$MOUNT_POINT"

echo "[*] Scaffolding sovereign vault directory tree..."
mkdir -p \
    "$MOUNT_POINT/bin" \
    "$MOUNT_POINT/config/kernels/tradition" \
    "$MOUNT_POINT/config/kernels/allostatic" \
    "$MOUNT_POINT/config/systemd" \
    "$MOUNT_POINT/ledger" \
    "$MOUNT_POINT/workspace/bridge/inbox" \
    "$MOUNT_POINT/workspace/bridge/outbox" \
    "$MOUNT_POINT/sandboxing" \
    "$MOUNT_POINT/logs" \
    "$MOUNT_POINT/backups/snapshots"

# Initialize baseline conductance state if not already present
cat << 'EOF' > "$MOUNT_POINT/config/conductance_state.json"
{
  "conductance": 0.145,
  "total_cycles": 0,
  "successful_cycles": 0,
  "anomaly_count": 0,
  "entropy_dissipated": 0.0,
  "last_updated": 0.0
}
EOF

# Initialize working context scratchpad
cat << 'EOF' > "$MOUNT_POINT/workspace/working_context.json"
{
  "session_id": null,
  "active_goal": "Initialize Sovereign Vault",
  "current_task": "Verify Genesis Substrate",
  "scratchpad": {
    "system_mode": "autonomous_isolated"
  },
  "recent_actions": [],
  "max_recent_actions": 20
}
EOF

chown -R "$OWNER_USER:$OWNER_GROUP" "$MOUNT_POINT"
chmod 700 "$MOUNT_POINT/ledger" "$MOUNT_POINT/config"

UUID=$(blkid -s UUID -o value "$BLOCK_DEV" 2>/dev/null || echo "N/A")

echo ""
echo "=========================================================="
echo "[+] Sovereign Vault Initialized Successfully"
echo "    Mode:        $MODE"
echo "    Target:      $TARGET"
echo "    LUKS UUID:   $UUID"
echo "    Mapper:      /dev/mapper/$MAPPER_NAME"
echo "    Mount Point: $MOUNT_POINT"
echo "=========================================================="
echo "Next steps:"
echo "  1. Copy core runtime files into $MOUNT_POINT/bin/ and $MOUNT_POINT/sandboxing/"
echo "  2. Run: AXIOM_VAULT_ROOT=$MOUNT_POINT python3 $MOUNT_POINT/bin/vault_preflight.py"
echo "  3. Teardown: sudo umount $MOUNT_POINT && sudo cryptsetup luksClose $MAPPER_NAME"