#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

for tool in uv cargo rustc; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "error: $tool is required to build the desktop app" >&2
    exit 2
  fi
done

if ! cargo tauri --version >/dev/null 2>&1; then
  echo "error: Tauri CLI is missing. Install it with:" >&2
  echo "  cargo install tauri-cli --version 2.11.4 --locked" >&2
  exit 2
fi

HOST_TARGET="$(rustc --print host-tuple)"
TARGET="${1:-$HOST_TARGET}"

case "$TARGET" in
  aarch64-apple-darwin|x86_64-apple-darwin)
    BUNDLES="app,dmg"
    ;;
  *-unknown-linux-gnu)
    BUNDLES="appimage,deb"
    ;;
  *-pc-windows-msvc)
    BUNDLES="nsis"
    ;;
  *)
    echo "error: unsupported Tauri target: $TARGET" >&2
    exit 2
    ;;
esac

if [[ "$TARGET" != "$HOST_TARGET" ]]; then
  cat >&2 <<EOF
error: the bundled Python backend must be built natively for its target.
Host target: $HOST_TARGET
Requested:   $TARGET
Use the matching machine/CI runner.
EOF
  exit 2
fi

TAURI_CONFIG=""
EXPECT_HARDENED="no"
if [[ "$TARGET" == *-apple-darwin ]]; then
  if [[ -n "${APPLE_SIGNING_IDENTITY:-}" && "${APPLE_SIGNING_IDENTITY}" != "-" ]]; then
    echo "macOS signing mode: Developer ID (hardened runtime enabled)"
    TAURI_CONFIG="tauri.signed.conf.json"
    EXPECT_HARDENED="yes"
  else
    echo "macOS signing mode: ad-hoc (hardened runtime disabled)"
  fi
fi

cd "$ROOT"
uv sync --extra dev --group desktop-build
uv run --no-sync pytest -q
uv run --no-sync python scripts/sync-brand-assets.py
uv run --no-sync python scripts/build-sidecar.py --target "$TARGET"

cd desktop/src-tauri
cargo tauri icon ../app-icon.svg --output icons
cargo test --target "$TARGET"
cargo check --target "$TARGET"
if [[ -n "$TAURI_CONFIG" ]]; then
  cargo tauri build --target "$TARGET" --bundles "$BUNDLES" --config "$TAURI_CONFIG"
else
  cargo tauri build --target "$TARGET" --bundles "$BUNDLES"
fi

BUNDLE_ROOT="$ROOT/desktop/src-tauri/target/$TARGET/release/bundle"

if [[ "$TARGET" == *-apple-darwin ]]; then
  APP_PATH="$(find "$BUNDLE_ROOT" -name 'Labcoat.app' -type d -print -quit)"
  if [[ -z "$APP_PATH" ]]; then
    echo "error: Labcoat.app was not produced under $BUNDLE_ROOT" >&2
    exit 3
  fi
  cd "$ROOT"
  uv run --no-sync python scripts/smoke-desktop-bundle.py \
    "$APP_PATH" examples/synthetic-repo --expect-hardened "$EXPECT_HARDENED"
  codesign --verify --deep --strict "$APP_PATH"
fi

printf '\nDesktop bundles:\n'
find "$BUNDLE_ROOT" \( -name '*.app' -o -name '*.dmg' -o -name '*.AppImage' -o -name '*.deb' -o -name '*.exe' \) -print 2>/dev/null || true
