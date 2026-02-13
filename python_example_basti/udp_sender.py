import socket

UDP_IP = "127.0.0.1"
UDP_PORT = 59152

def main():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    
    message = "Hello from UDP sender!"
    sock.sendto(message.encode(), (UDP_IP, UDP_PORT))
    print(f"Sent message to {UDP_IP}:{UDP_PORT}: {message}")
    
    sock.close()

if __name__ == "__main__":
    main()
