#!/bin/bash
# Build script for Linux
# Creates a Release build with optimizations

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD_DIR="$SCRIPT_DIR/build_linux"

echo "Building KUKA RSI Controller for Linux..."
echo "Build directory: $BUILD_DIR"

# Clean and create build directory
rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR"
cd "$BUILD_DIR"

# Configure with Release build type
cmake -DCMAKE_BUILD_TYPE=Release ..

# Build
make -j$(nproc)

echo ""
echo "Build complete!"
echo "Executable: $BUILD_DIR/kuka_rsi_controller"
echo ""
echo "To run with real-time priority, use: ./run.sh"
