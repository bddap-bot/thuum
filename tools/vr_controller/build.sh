#!/usr/bin/env nix-shell
#!nix-shell -i bash -p gcc patchelf
# shellcheck shell=bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -m "${1:-$here/../../.scratch/thuum_controller}")
inc=$(nix-build --no-out-link '<nixpkgs>' -A openvr)/include/openvr
mkdir -p "$out/bin/linux64"
cp "$here/driver.vrdrivermanifest" "$out/"
g++ -std=c++17 -O2 -Wall -fPIC -shared -fvisibility=hidden -static-libstdc++ -static-libgcc \
  -I"$inc" "$here/driver.cpp" -o "$out/bin/linux64/driver_thuum_controller.so"
patchelf --remove-rpath "$out/bin/linux64/driver_thuum_controller.so"
echo "$out"
