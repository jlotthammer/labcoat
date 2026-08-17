#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

for tool in uv cargo rustc; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "error: $tool is required for desktop development" >&2
    exit 2
  fi
done

if ! cargo tauri --version >/dev/null 2>&1; then
  echo "error: Tauri CLI is missing. Install it with:" >&2
  echo "  cargo install tauri-cli --version 2.11.4 --locked" >&2
  exit 2
fi

cd "$ROOT"
uv sync --extra dev

export LABCOAT_DESKTOP_DEV_BACKEND=1
export LABCOAT_DESKTOP_PROJECT_ROOT="$ROOT"
export LABCOAT_DESKTOP_UV="$(command -v uv)"

cd desktop/src-tauri
cargo tauri icon ../app-icon.svg --output icons
cargo tauri dev --config tauri.dev.conf.json
