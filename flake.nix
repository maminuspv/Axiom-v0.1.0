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

{
  description = "Axiom Meridian / Horizon — Thermodynamic Sovereign Cognitive Runtime";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  };

  outputs = { self, nixpkgs }:
    let
      supportedSystems = [
        "x86_64-linux"
        "aarch64-linux"
      ];
      forAllSystems = f:
        nixpkgs.lib.genAttrs supportedSystems (system:
          f {
            inherit system;
            pkgs = nixpkgs.legacyPackages.${system};
          });
    in
    {
      packages = forAllSystems ({ pkgs, ... }:
        let
          axiomRuntime = pkgs.callPackage ./default.nix { };
        in
        {
          default = axiomRuntime;
          axiom-runtime = axiomRuntime;
        });

      apps = forAllSystems ({ system, ... }: {
        default = {
          type = "app";
          program = "${self.packages.${system}.default}/bin/axiom-runner";
        };
      });

      checks = forAllSystems ({ system, ... }: {
        build-and-selftest = self.packages.${system}.default;
      });

      devShells = forAllSystems ({ pkgs, ... }: {
        default = pkgs.mkShell {
          packages = [
            pkgs.gcc
            pkgs.pkg-config
            pkgs.libseccomp
            pkgs.bubblewrap
            pkgs.python313
          ];
        };
      });
    };
}