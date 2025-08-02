import socket
import threading
from datetime import datetime
import sys

# Change HOST to accept connections from any IP address
HOST = '0.0.0.0'  # Listen on all available interfaces
PORT = 12345

HEADER_LENGTH = 10

# Get the server's public IP address using an external service
def get_public_ip():
    try:
        import urllib.request
        with urllib.request.urlopen('https://api.ipify.org?format=text', timeout=5) as response:
            return response.read().decode('utf-8')
    except Exception:
        return None

clients = {}
clients_lock = threading.Lock()

def get_server_ip():
    """Get the server's local IP address"""
    try:
        # Create a dummy socket to get local IP
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))  # Connect to Google DNS
        local_ip = s.getsockname()[0]
        s.close()
        return local_ip
    except Exception:
        return "127.0.0.1"

def broadcast(message: str):
    """
    Broadcasts a message to all connected clients and logs it with date and IP.
    """
    encoded_message = message.encode('utf-8')
    message_header = f"{len(encoded_message):<{HEADER_LENGTH}}".encode('utf-8')
    try:
        log_date = datetime.now().strftime('%Y-%m-%d')
        log_filename = f"chat_log_{log_date}.txt"
        with open(log_filename, 'a', encoding='utf-8') as log_file:
            log_file.write(message + '\n')
    except Exception as e:
        print(f"Error writing chat log: {e}")
    sockets_to_remove = []
    with clients_lock:
        for client_socket in list(clients.keys()):
            try:
                client_socket.sendall(message_header + encoded_message)
            except (OSError, Exception) as e:
                print(f"Error sending to {clients.get(client_socket, 'unknown')}: {e}")
                sockets_to_remove.append(client_socket)
    for client_socket in sockets_to_remove:
        remove_client(client_socket)

def remove_client(client_socket: socket.socket):
    with clients_lock:
        if client_socket in clients:
            username = clients[client_socket]
            del clients[client_socket]
            try:
                client_socket.shutdown(socket.SHUT_RDWR)
                client_socket.close()
            except OSError as e:
                print(f"Error closing socket for {username}: {e}")
            try:
                peer_ip = client_socket.getpeername()[0]
            except Exception:
                peer_ip = "unknown"
            print(f"Client {username} ({peer_ip}) disconnected.")
            leave_message = f"{username} (Public IP: {peer_ip}) has left the chat."
            broadcast(leave_message)

def handle_client(client_socket: socket.socket, address: tuple):
    username = "Anonymous"
    try:
        print(f"[DEBUG] Attempting to receive username from {address}...")
        message_header_bytes = client_socket.recv(HEADER_LENGTH)
        print(f"[DEBUG] Username header bytes: {message_header_bytes}")
        if not message_header_bytes:
            print(f"[DEBUG] Client {address} disconnected before sending username.")
            return
        try:
            message_length = int(message_header_bytes.decode('utf-8').strip())
            print(f"[DEBUG] Username length: {message_length}")
        except ValueError:
            print(f"[DEBUG] Client {address} sent malformed username header.")
            return
        username_bytes = client_socket.recv(message_length)
        print(f"[DEBUG] Username bytes: {username_bytes}")
        if not username_bytes:
            print(f"[DEBUG] Client {address} disconnected after sending username header.")
            return
        username = username_bytes.decode('utf-8')
        print(f"[DEBUG] Username received: {username}")
        public_ip = None
        try:
            ip_header_bytes = client_socket.recv(HEADER_LENGTH)
            print(f"[DEBUG] IP header bytes: {ip_header_bytes}")
            if ip_header_bytes:
                ip_length = int(ip_header_bytes.decode('utf-8').strip())
                print(f"[DEBUG] IP length: {ip_length}")
                ip_bytes = client_socket.recv(ip_length) if ip_length > 0 else b''
                print(f"[DEBUG] IP bytes: {ip_bytes}")
                if ip_length > 0 and ip_bytes:
                    public_ip = ip_bytes.decode('utf-8')
                else:
                    public_ip = "unknown"
        except Exception as e:
            print(f"[DEBUG] Error receiving public IP from {username}: {e}")
        if not public_ip:
            public_ip = address[0]
        print(f"[DEBUG] Public IP used: {public_ip}")
        with clients_lock:
            if username in clients.values():
                original_username = username
                counter = 1
                while username in clients.values():
                    username = f"{original_username}{counter}"
                    counter += 1
                client_socket.sendall(f"{len(username.encode('utf-8')):<{HEADER_LENGTH}}".encode('utf-8') + username.encode('utf-8'))
                print(f"[DEBUG] Username '{original_username}' already exists. Assigned '{username}' to {address}.")
            clients[client_socket] = username
            print(f"[DEBUG] Client {username} ({public_ip}) connected.")
        join_message = f"{username} (Public IP: {public_ip}) has joined the chat."
        broadcast(join_message)
        while True:
            message_header_bytes = client_socket.recv(HEADER_LENGTH)
            print(f"[DEBUG] Message header bytes: {message_header_bytes}")
            if not message_header_bytes:
                print(f"[DEBUG] Client {username} ({public_ip}) disconnected.")
                break
            try:
                message_length = int(message_header_bytes.decode('utf-8').strip())
                print(f"[DEBUG] Message length: {message_length}")
            except ValueError:
                print(f"[DEBUG] Client {username} ({public_ip}) sent malformed message header.")
                break
            message_bytes = client_socket.recv(message_length)
            print(f"[DEBUG] Message bytes: {message_bytes}")
            if not message_bytes:
                print(f"[DEBUG] Client {username} ({public_ip}) disconnected during message reception.")
                break
            message = message_bytes.decode('utf-8')
            print(f"[DEBUG] Message received: {message}")
            if message.lower() == 'quit':
                print(f"[DEBUG] Client {username} ({public_ip}) sent 'quit' command.")
                break
            broadcast(message)
    except ConnectionResetError:
        print(f"Client {username} ({address}) forcibly disconnected.")
    except OSError as e:
        print(f"Socket error with client {username} ({address}): {e}")
    except Exception as e:
        print(f"An unexpected error occurred with client {username} ({address}): {e}")
    finally:
        remove_client(client_socket)

def main():
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        server_socket.bind((HOST, PORT))
        server_socket.listen()

        # Get and display server IP information
        server_ip = get_server_ip()
        public_ip = get_public_ip()
        print(f"Server started successfully!")
        print(f"Server listening on all interfaces (0.0.0.0):{PORT}")
        print(f"Local network IP: {server_ip}:{PORT}")
        if public_ip:
            print(f"Public IP: {public_ip}:{PORT}")
            print(f"If connecting from outside your network, use: {public_ip}:{PORT} (ensure port {PORT} is open/forwarded)")
        else:
            print(f"Could not determine public IP. Use your router's public IP and ensure port {PORT} is open/forwarded.")
        print(f"If connecting from another machine on the same network, use: {server_ip}:{PORT}")
        print("-" * 50)

    except OSError as e:
        print(f"Could not bind server to {HOST}:{PORT}. Error: {e}\nMake sure no other process is using this port and try again.")
        sys.exit(1)
    except Exception as e:
        print(f"Unexpected error during server startup: {e}")
        sys.exit(1)
    try:
        while True:
            try:
                client_socket, address = server_socket.accept()
                print(f"New connection from {address}")
                client_thread = threading.Thread(target=handle_client, args=(client_socket, address))
                client_thread.daemon = True
                client_thread.start()
            except Exception as e:
                print(f"Error accepting new connection: {e}")
    except KeyboardInterrupt:
        print("\nShutting down server...")
    except Exception as e:
        print(f"An unexpected error occurred in the main server loop: {e}")
    finally:
        print("Closing all client connections...")
        with clients_lock:
            for client_sock in list(clients.keys()):
                remove_client(client_sock)
        print("Closing server socket.")
        try:
            server_socket.close()
        except Exception as e:
            print(f"Error closing server socket: {e}")
        print("Server shut down.")

if __name__ == "__main__":
    main()