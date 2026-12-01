$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$StageDir = "D:\staging\axiom-v0.1.0"
New-Item -ItemType Directory -Force -Path "$StageDir\sandbox" | Out-Null

$BwrapScript = @'
#!/usr/bin/env bash
set -euo pipefail

# Portable Bubblewrap launcher for Axiom (Meridian & Horizon)
# Defaults to isolated local directories; override via environment variables.
AXIOM_ROOT="${AXIOM_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
AXIOM_STATE_DIR="${AXIOM_STATE_DIR:-${XDG_RUNTIME_DIR:-/tmp}/axiom-state}"
AXIOM_SECCOMP_BPF="${AXIOM_SECCOMP_BPF:-${AXIOM_ROOT}/policy.bpf}"
PYTHON_BIN="${PYTHON_BIN:-$(command -v python3)}"

mkdir -p "$AXIOM_STATE_DIR"

if [[ ! -r "$AXIOM_SECCOMP_BPF" ]]; then
  echo "ERROR: Seccomp BPF profile not found at $AXIOM_SECCOMP_BPF" >&2
  echo "Compile sandbox/generate_seccomp.c first or set AXIOM_SECCOMP_BPF." >&2
  exit 1
fi

# Open BPF profile on file descriptor 3 for Bubblewrap --seccomp 3
exec 3< "$AXIOM_SECCOMP_BPF"

exec bwrap \
  --unshare-user \
  --unshare-pid \
  --unshare-ipc \
  --unshare-uts \
  --unshare-net \
  --die-with-parent \
  --new-session \
  --ro-bind /nix/store /nix/store \
  --ro-bind-try /usr /usr \
  --ro-bind-try /lib /lib \
  --ro-bind-try /lib64 /lib64 \
  --ro-bind "$AXIOM_ROOT/axiom" /opt/axiom/axiom \
  --bind "$AXIOM_STATE_DIR" /var/lib/axiom \
  --proc /proc \
  --dev /dev \
  --tmpfs /tmp \
  --chdir /opt/axiom \
  --setenv PYTHONPATH /opt/axiom \
  --setenv AXIOM_STATE_DIR /var/lib/axiom \
  --setenv PYTHONDONTWRITEBYTECODE 1 \
  --seccomp 3 \
  "$PYTHON_BIN" -m axiom.bridge_broker "$@"
'@

[System.IO.File]::WriteAllText("$StageDir\sandbox\axiom-bwrap.sh", ($BwrapScript -replace "`r`n", "`n"), $Utf8NoBom)
Write-Host "[OK] Created $StageDir\sandbox\axiom-bwrap.sh (Unix LF)" -ForegroundColor Green