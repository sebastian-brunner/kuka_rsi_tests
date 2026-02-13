import socket
from datetime import datetime

UDP_IP = "0.0.0.0"  # Listen on all interfaces
UDP_PORT = 59152
BUFFER_SIZE = 4096

def main():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((UDP_IP, UDP_PORT))
    sock.settimeout(1.0)  # Timeout to allow Ctrl+C to work on Windows
    
    print(f"Listening for UDP packets on port {UDP_PORT}... (Press Ctrl+C to stop)")
    
    try:
        while True:
            try:
                data, addr = sock.recvfrom(BUFFER_SIZE)
                timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
                print(f"[{timestamp}] Received from {addr}: {data}")
            except socket.timeout:
                continue  # Keep listening
    except KeyboardInterrupt:
        print("\nStopping listener...")
    finally:
        sock.close()

if __name__ == "__main__":
    main()
