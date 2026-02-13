#!/bin/bash
# Build and run KUKA RSI Controller with real-time optimizations
#
# Usage: sudo ./build_and_run.sh [options]
# Options:
#   --cpu <N>      Pin to CPU core N (default: last core)
#   --priority <N> Set RT priority 1-99 (default: 80)
#   --no-rt        Run without real-time scheduling (no sudo required)

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=============================================="
echo "Building KUKA RSI Controller..."
echo "=============================================="

"$SCRIPT_DIR/build.sh"

echo ""
echo "=============================================="
echo "Starting KUKA RSI Controller..."
echo "=============================================="

exec "$SCRIPT_DIR/run.sh" "$@"
