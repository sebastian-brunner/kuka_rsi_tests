import socket
import re
import csv
import signal
import sys

UDP_IP = "0.0.0.0"
UDP_PORT = 59152
BUFFER_SIZE = 4096
CSV_FILE = "joint_data.csv"

# Motion parameters
CYCLE_TIME = 0.004              # 4ms cycle time
MAX_JOINT_ANGLE = 10.0          # Move between +10 and -10 degrees
MAX_SPEED = 4.0                 # deg/s
MAX_ACCELERATION = 1.0         # deg/s^2

# Derived limits per cycle
MAX_SPEED_PER_CYCLE = MAX_SPEED * CYCLE_TIME
MAX_ACCEL_PER_CYCLE = MAX_ACCELERATION * CYCLE_TIME * CYCLE_TIME

# Motion state
motion_direction = 1
current_speed = 0.0
cumulative_correction = 0.0
recorded_data = []
initial_joints = None
running = True


def signal_handler(sig, frame):
    """Handle Ctrl+C on Windows and Linux."""
    global running
    print("\nStopping KUKA RSI Controller...")
    running = False


def parse_rsi_data(data: bytes) -> dict:
    """Extract joint positions and IPOC from RSI data."""
    data_str = data.decode('utf-8', errors='ignore')
    result = {'joints': [0.0] * 6, 'ipoc': 0}
    
    aipos_match = re.search(
        r'<AIPos\s+A1="([^"]+)"\s+A2="([^"]+)"\s+A3="([^"]+)"\s+A4="([^"]+)"\s+A5="([^"]+)"\s+A6="([^"]+)"',
        data_str
    )
    if aipos_match:
        result['joints'] = [float(aipos_match.group(i)) for i in range(1, 7)]
    
    ipoc_match = re.search(r'<IPOC>(\d+)</IPOC>', data_str)
    if ipoc_match:
        result['ipoc'] = int(ipoc_match.group(1))
    
    return result


def calculate_stopping_distance(speed_per_cycle: float) -> float:
    """Calculate distance needed to stop at current speed."""
    speed_per_sec = abs(speed_per_cycle) / CYCLE_TIME
    return (speed_per_sec * speed_per_sec) / (2.0 * MAX_ACCELERATION)


def create_rsi_response(ipoc: int) -> bytes:
    """Create RSI response with trapezoidal velocity profile."""
    global motion_direction, current_speed, cumulative_correction
    
    target_speed = motion_direction * MAX_SPEED_PER_CYCLE
    
    # Distance to limit in current direction
    if motion_direction > 0:
        distance_to_limit = MAX_JOINT_ANGLE - cumulative_correction
    else:
        distance_to_limit = cumulative_correction + MAX_JOINT_ANGLE
    
    stopping_distance = calculate_stopping_distance(current_speed)
    
    # Decelerate or accelerate
    if stopping_distance >= distance_to_limit - 0.001:
        # Decelerate
        if current_speed > 0:
            current_speed = max(0, current_speed - MAX_ACCEL_PER_CYCLE)
        elif current_speed < 0:
            current_speed = min(0, current_speed + MAX_ACCEL_PER_CYCLE)
        
        # Reverse at limit
        if abs(current_speed) < 0.0001 and distance_to_limit < 0.01:
            motion_direction = -motion_direction
            print(f"  >>> Reached {-motion_direction * MAX_JOINT_ANGLE:+.0f} degrees, reversing <<<")
    else:
        # Accelerate toward target
        if current_speed < target_speed:
            current_speed = min(target_speed, current_speed + MAX_ACCEL_PER_CYCLE)
        elif current_speed > target_speed:
            current_speed = max(target_speed, current_speed - MAX_ACCEL_PER_CYCLE)
    
    cumulative_correction += current_speed
    cumulative_correction = max(-MAX_JOINT_ANGLE, min(MAX_JOINT_ANGLE, cumulative_correction))
    
    response = (
        f'<Sen Type="KukaRsiDriver">'
        f'<AK A1="0.0000" A2="0.0000" A3="0.0000" '
        f'A4="{cumulative_correction:.4f}" A5="{cumulative_correction:.4f}" A6="{cumulative_correction:.4f}"/>'
        f'<IPOC>{ipoc}</IPOC>'
        f'</Sen>'
    )
    return response.encode('utf-8'), cumulative_correction


def save_and_plot():
    """Save recorded data to CSV and generate plot."""
    if not recorded_data:
        print("No data to save.")
        return
    
    with open(CSV_FILE, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['cycle', 'current_A1', 'current_A2', 'current_A3', 'current_A4', 'current_A5', 'current_A6',
                        'cmd_A1', 'cmd_A2', 'cmd_A3', 'cmd_A4', 'cmd_A5', 'cmd_A6', 'speed_deg_per_s'])
        writer.writerows(recorded_data)
    print(f"\nData saved to {CSV_FILE}")
    
    # Plot the data
    try:
        import matplotlib.pyplot as plt
        import pandas as pd
        
        df = pd.read_csv(CSV_FILE)
        fig, axes = plt.subplots(2, 3, figsize=(14, 8))
        fig.suptitle('KUKA RSI Joint Positions', fontsize=14, fontweight='bold')
        
        for i, (ax, joint) in enumerate(zip(axes.flat, ['A1', 'A2', 'A3', 'A4', 'A5', 'A6'])):
            ax.plot(df['cycle'], df[f'current_{joint}'], 'b-', label='Current', linewidth=1.5)
            ax.plot(df['cycle'], df[f'cmd_{joint}'], 'r--', label='Commanded', linewidth=1.5)
            ax.set_xlabel('Cycle')
            ax.set_ylabel('Angle (degrees)')
            ax.set_title(f'Joint {joint}')
            ax.legend(loc='best')
            ax.grid(True, alpha=0.3)
        
        plt.tight_layout()
        plt.savefig('joint_plot.png', dpi=150)
        print("Plot saved to joint_plot.png")
        plt.show()
    except ImportError:
        print("Install matplotlib and pandas to generate plots: pip install matplotlib pandas")


def main():
    global initial_joints, running
    
    # Set up signal handler for Ctrl+C (works on Windows and Linux)
    signal.signal(signal.SIGINT, signal_handler)
    
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((UDP_IP, UDP_PORT))
    sock.settimeout(1.0)  # Timeout allows checking 'running' flag
    
    cycle_count = 0
    
    print(f"KUKA RSI Controller on port {UDP_PORT} (Press Ctrl+C to stop)")
    print(f"  Max speed: {MAX_SPEED} deg/s, Max accel: {MAX_ACCELERATION} deg/s^2")
    print(f"  Range: +/-{MAX_JOINT_ANGLE} degrees on A4, A5, A6")
    print(f"  Logging to: {CSV_FILE}")
    
    try:
        while running:
            try:
                data, addr = sock.recvfrom(BUFFER_SIZE)
                rsi_data = parse_rsi_data(data)
                joints = rsi_data['joints']
                ipoc = rsi_data['ipoc']
                
                if initial_joints is None:
                    initial_joints = joints.copy()
                
                cycle_count += 1
                response, correction = create_rsi_response(ipoc)
                
                # Calculate commanded positions
                cmd_joints = initial_joints.copy()
                cmd_joints[3] += correction
                cmd_joints[4] += correction
                cmd_joints[5] += correction
                
                # Record data
                speed_deg_per_s = current_speed / CYCLE_TIME
                recorded_data.append([cycle_count] + joints + cmd_joints + [speed_deg_per_s])
                
                print(f"IPOC: {ipoc} | Correction: {correction:+.4f} | Speed: {speed_deg_per_s:.2f} deg/s")
                sock.sendto(response, addr)
            except socket.timeout:
                continue  # Check running flag on timeout
    finally:
        sock.close()
        save_and_plot()


if __name__ == "__main__":
    main()
