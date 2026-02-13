#!/bin/bash
# Run script for KUKA RSI Controller with real-time optimizations
# Requires root/sudo for real-time scheduling and memory locking
#
# Real-time features enabled:
# - SCHED_FIFO real-time scheduling with high priority (priority 80)
# - CPU affinity to isolate on a single CPU core
# - Memory locking to prevent page faults
# - Disable swap for the process
#
# Usage: sudo ./run.sh [options]
# Options:
#   --cpu <N>     Pin to CPU core N (default: last core)
#   --priority <N> Set RT priority 1-99 (default: 80)
#   --no-rt       Run without real-time scheduling (no sudo required)

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD_DIR="$SCRIPT_DIR/build_linux"
EXECUTABLE="$BUILD_DIR/kuka_rsi_controller"

# Default settings
RT_PRIORITY=80
USE_RT=true
CPU_CORE=""

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --cpu)
            CPU_CORE="$2"
            shift 2
            ;;
        --priority)
            RT_PRIORITY="$2"
            shift 2
            ;;
        --no-rt)
            USE_RT=false
            shift
            ;;
        *)
            echo "Unknown option: $1"
            exit 1
            ;;
    esac
done

# Check if executable exists
if [ ! -f "$EXECUTABLE" ]; then
    echo "Executable not found: $EXECUTABLE"
    echo "Please run ./build.sh first"
    exit 1
fi

# Get number of CPUs
NUM_CPUS=$(nproc)
LAST_CPU=$((NUM_CPUS - 1))

# Use last CPU core by default (usually less system activity)
if [ -z "$CPU_CORE" ]; then
    CPU_CORE=$LAST_CPU
fi

# Validate CPU core
if [ "$CPU_CORE" -lt 0 ] || [ "$CPU_CORE" -ge "$NUM_CPUS" ]; then
    echo "Invalid CPU core: $CPU_CORE (valid range: 0-$LAST_CPU)"
    exit 1
fi

# Change to cpp directory so output files are created there
cd "$SCRIPT_DIR"

if [ "$USE_RT" = true ]; then
    # Check for root privileges
    if [ "$EUID" -ne 0 ]; then
        echo "Real-time mode requires root privileges."
        echo "Please run with: sudo $0"
        echo "Or use --no-rt for normal priority"
        exit 1
    fi
    
    echo "=============================================="
    echo "KUKA RSI Controller - Real-Time Mode"
    echo "=============================================="
    echo "CPU Core:      $CPU_CORE (of 0-$LAST_CPU)"
    echo "RT Priority:   $RT_PRIORITY (SCHED_FIFO)"
    echo "Memory Lock:   Enabled"
    echo "=============================================="
    echo ""
    
    # Increase maximum locked memory (unlimited for this process)
    ulimit -l unlimited 2>/dev/null || true
    
    # Disable kernel samepage merging for this process (reduces latency)
    if [ -f /sys/kernel/mm/ksm/run ]; then
        echo 0 > /sys/kernel/mm/ksm/run 2>/dev/null || true
    fi
    
    # Set CPU frequency governor to performance if available
    CPU_GOVERNOR="/sys/devices/system/cpu/cpu${CPU_CORE}/cpufreq/scaling_governor"
    if [ -f "$CPU_GOVERNOR" ]; then
        ORIG_GOVERNOR=$(cat "$CPU_GOVERNOR")
        echo "performance" > "$CPU_GOVERNOR" 2>/dev/null || true
        echo "CPU Governor: performance (was: $ORIG_GOVERNOR)"
    fi
    
    # Run with real-time scheduling
    # chrt: set SCHED_FIFO with specified priority
    # taskset: pin to specific CPU core
    # The -m flag for chrt also locks memory
    exec chrt --fifo "$RT_PRIORITY" taskset -c "$CPU_CORE" "$EXECUTABLE"
    
else
    echo "=============================================="
    echo "KUKA RSI Controller - Normal Mode"
    echo "=============================================="
    echo "(Use sudo ./run.sh for real-time mode)"
    echo "=============================================="
    echo ""
    
    exec "$EXECUTABLE"
fi
