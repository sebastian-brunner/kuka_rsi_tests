import socket
import re
from datetime import datetime

UDP_IP = "0.0.0.0"  # Listen on all interfaces
UDP_PORT = 59152
BUFFER_SIZE = 4096

# Relative joint angle correction per cycle (degrees)
RELATIVE_JOINT_ANGLE = 0.005
MAX_JOINT_ANGLE = 10.0  # Maximum correction limit (degrees)


def parse_rsi_data(data: bytes) -> dict:
    """Parse the KUKA RSI XML data and extract joint positions and IPOC."""
    data_str = data.decode('utf-8', errors='ignore')
    
    result = {
        'joints': [0.0] * 6,
        'ipoc': 0
    }
    
    # Extract joint positions from AIPos (actual joint positions)
    aipos_match = re.search(
        r'<AIPos\s+A1="([^"]+)"\s+A2="([^"]+)"\s+A3="([^"]+)"\s+A4="([^"]+)"\s+A5="([^"]+)"\s+A6="([^"]+)"',
        data_str
    )
    if aipos_match:
        result['joints'] = [float(aipos_match.group(i)) for i in range(1, 7)]
    
    # Extract IPOC (timestamp/counter from robot)
    ipoc_match = re.search(r'<IPOC>(\d+)</IPOC>', data_str)
    if ipoc_match:
        result['ipoc'] = int(ipoc_match.group(1))
    
    return result


def create_rsi_response(cycle_count: int, ipoc: int) -> bytes:
    """Create a KUKA RSI response XML with relative joint corrections."""
    # Calculate correction: cycle_count * relative_joint_angle, clamped to max
    correction = min(cycle_count * RELATIVE_JOINT_ANGLE, MAX_JOINT_ANGLE)
    
    # Build the RSI response according to KUKA RSI format
    # The response uses AK (Axis Korrektur) tags for joint corrections (relative offsets)
    # Only apply correction to last 3 joints (A4, A5, A6)
    response = (
        f'<Sen Type="KukaRsiDriver">'
        f'<AK A1="0.0000" A2="0.0000" A3="0.0000" '
        f'A4="{correction:.4f}" A5="{correction:.4f}" A6="{correction:.4f}"/>'
        f'<IPOC>{ipoc}</IPOC>'
        f'</Sen>'
    )
    
    return response.encode('utf-8'), correction


def main():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((UDP_IP, UDP_PORT))
    sock.settimeout(1.0)  # Timeout to allow Ctrl+C to work on Windows
    
    cycle_count = 0  # Track number of cycles
    
    print(f"KUKA RSI Controller listening on port {UDP_PORT}... (Press Ctrl+C to stop)")
    print(f"Relative joint angle: {RELATIVE_JOINT_ANGLE} degrees per cycle")
    print("-" * 60)
    
    try:
        while True:
            try:
                data, addr = sock.recvfrom(BUFFER_SIZE)
                timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
                
                # Extract sender info
                sender_ip, sender_port = addr
                
                # Parse the RSI data
                rsi_data = parse_rsi_data(data)
                joints = rsi_data['joints']
                ipoc = rsi_data['ipoc']
                
                # Print received data (compact)
                print(f"[{timestamp}] Cycle {cycle_count + 1} | IPOC: {ipoc} | From: {sender_ip}:{sender_port}")
                print(f"  IN:  A1={joints[0]:.2f} A2={joints[1]:.2f} A3={joints[2]:.2f} A4={joints[3]:.2f} A5={joints[4]:.2f} A6={joints[5]:.2f}")
                
                # Increment cycle counter
                cycle_count += 1
                
                # Create and send response
                response, correction = create_rsi_response(cycle_count, ipoc)
                
                print(f"  OUT: A1=0.00 A2=0.00 A3=0.00 A4={correction:.4f} A5={correction:.4f} A6={correction:.4f}")
                
                sock.sendto(response, addr)
                
            except socket.timeout:
                continue  # Keep listening
                
    except KeyboardInterrupt:
        print("\nStopping KUKA RSI Controller...")
    finally:
        sock.close()


if __name__ == "__main__":
    main()
