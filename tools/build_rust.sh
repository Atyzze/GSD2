#!/bin/sh
# Build GSD's Rust engine into the lab's own environment. It needs cargo (rustup.rs, or "sudo pacman -S rust" on Arch and CachyOS).
set -e
cd "$(dirname "$0")/.."
command -v cargo >/dev/null || { echo "cargo is not installed"; exit 1; }
if command -v uv >/dev/null; then
    uv sync --inexact
    uv pip install --reinstall ./gsd/engines/engine_rs
else
    python3 -m pip install --force-reinstall ./gsd/engines/engine_rs
fi
echo "Built. Start the lab again to use it."
