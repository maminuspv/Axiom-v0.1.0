# Copyright 2026 Matthew B. Minus
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# Reproducible NixOS derivation for Axiom Meridian / Horizon:
#   - Compiles generate_seccomp.c against libseccomp and emits policy.bpf
#   - Validates & bundles pure-Python stdlib modules (monad_tradition, ego_gate,
#     synaptic_engine, peer_conductance_bridge, bridge_broker)
#   - Installs `axiom-runner` wrapping Bubblewrap (bwrap) + seccomp BPF FD

{ pkgs ? import <nixpkgs> { } }:

let
  pythonEnv = pkgs.python313;
  pyModules = [
    "monad_tradition.py"
    "ego_gate.py"
    "synaptic_engine.py"
    "peer_conductance_bridge.py"
    "bridge_broker.py"
  ];
in
pkgs.stdenv.mkDerivation rec {
  pname = "axiom-runtime";
  version = "0.1.0";

  src = pkgs.lib.cleanSource ./.;

  nativeBuildInputs = [
    pkgs.gcc
    pkgs.pkg-config
  ];

  buildInputs = [
    pkgs.libseccomp
    pkgs.bubblewrap
    pythonEnv
  ];

  buildPhase = ''
    runHook preBuild

    $CC -O2 -Wall -Wextra -Werror \
      generate_seccomp.c \
      $(pkg-config --cflags --libs libseccomp) \
      -o generate_seccomp

    ./generate_seccomp policy.bpf

    ${pythonEnv}/bin/python3 -B -m py_compile ${pkgs.lib.concatStringsSep " " pyModules}

    runHook postBuild
  '';

  doCheck = true;

  checkPhase = ''
    runHook preCheck

    test -s policy.bpf
    PYTHONPATH="$src" ${pythonEnv}/bin/python3 -B monad_tradition.py
    PYTHONPATH="$src" ${pythonEnv}/bin/python3 -B ego_gate.py
    PYTHONPATH="$src" ${pythonEnv}/bin/python3 -B synaptic_engine.py
    PYTHONPATH="$src" ${pythonEnv}/bin/python3 -B peer_conductance_bridge.py
    PYTHONPATH="$src" ${pythonEnv}/bin/python3 -B bridge_broker.py --self-test

    runHook postCheck
  '';

  installPhase = ''
    runHook preInstall

    mkdir -p "$out/lib/axiom" "$out/share/axiom" "$out/bin"

    cp ${pkgs.lib.concatStringsSep " " pyModules} "$out/lib/axiom/"

    cp generate_seccomp "$out/bin/axiom-gen-seccomp"
    cp policy.bpf "$out/share/axiom/policy.bpf"

    cat > "$out/bin/axiom-runner" <<EOF
    #!${pkgs.bash}/bin/bash
    set -euo pipefail

    VAULT_ROOT="\''${AXIOM_VAULT_ROOT:-\$PWD}"
    BRIDGE_SOCK="\''${AXIOM_BRIDGE_SOCKET:-/run/axiom-bridge/bridge.sock}"
    POLICY_BPF="$out/share/axiom/policy.bpf"

    mkdir -p "\$VAULT_ROOT"

    BWRAP_ARGS=(
      --ro-bind /nix/store /nix/store
      --ro-bind "$out/lib/axiom" /app
      --bind "\$VAULT_ROOT" /vault
      --proc /proc
      --dev /dev
      --tmpfs /tmp
      --unshare-all
      --die-with-parent
      --new-session
      --setenv PYTHONPATH /app
      --setenv AXIOM_VAULT_ROOT /vault
      --setenv AXIOM_BRIDGE_SOCKET /run/axiom-bridge/bridge.sock
    )

    if [ -S "\$BRIDGE_SOCK" ]; then
      BWRAP_ARGS+=(--bind "\$BRIDGE_SOCK" /run/axiom-bridge/bridge.sock)
    fi

    exec 9<"\$POLICY_BPF"
    exec ${pkgs.bubblewrap}/bin/bwrap "\''${BWRAP_ARGS[@]}" --seccomp 9 \
      ${pythonEnv}/bin/python3 -B "\''${@:-/app/synaptic_engine.py}"
    EOF

    chmod +x "$out/bin/axiom-runner"

    runHook postInstall
  '';

  meta = with pkgs.lib; {
    description = "Axiom Meridian/Horizon thermodynamic cognitive runtime with Bubblewrap and seccomp BPF isolation";
    license = licenses.asl20;
    platforms = platforms.linux;
  };
}