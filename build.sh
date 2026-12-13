#!/usr/bin/env bash
set -euo pipefail
cargo test --locked --manifest-path plugin/Cargo.toml
cargo build --locked --release --target wasm32-wasip1 --manifest-path plugin/Cargo.toml
cp plugin/target/wasm32-wasip1/release/offload-frc.wasm plugin.wasm
offload extension test .
offload extension pack .
