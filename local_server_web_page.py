import socket
import threading
import streamlit as st
from datetime import datetime
import time

if "connected_clients" not in st.session_state:
    st.session_state.connected_clients = []
if "clients" not in st.session_state:
    st.session_state.clients = {}
if "client_threads" not in st.session_state:
    st.session_state.client_threads = {}
if "closed_flag" not in st.session_state:
    st.session_state.closed_flag = threading.Event()
if "received_messages" not in st.session_state:
    st.session_state.received_messages = []
if "message_update_trigger" not in st.session_state:
    st.session_state.message_update_trigger = 0


connected_clients = st.session_state.connected_clients
clients = st.session_state.clients
client_threads = st.session_state.client_threads
closed_flag = st.session_state.closed_flag
received_messages = st.session_state.received_messages


st.sidebar.header("Server Configuration")
# Leave host empty to bind to all addresses (IPv4 and/or IPv6)
SERVER_HOST = st.sidebar.text_input("Server Host", value="")
SERVER_PORT = st.sidebar.number_input("Server Port", value=4059, min_value=1, max_value=65535) 

def run_server():
    # Resolve address and choose correct socket family (IPv4/IPv6)
    # Choose bind host: if left blank, prefer IPv6 any ('::') then fallback to IPv4 any ('0.0.0.0')
    host_to_try = SERVER_HOST if SERVER_HOST else '::'
    try:
        addrinfos = socket.getaddrinfo(host_to_try, SERVER_PORT, socket.AF_UNSPEC, socket.SOCK_STREAM)
        family, socktype, proto, canonname, sockaddr = addrinfos[0]
    except Exception:
        try:
            addrinfos = socket.getaddrinfo('0.0.0.0', SERVER_PORT, socket.AF_UNSPEC, socket.SOCK_STREAM)
            family, socktype, proto, canonname, sockaddr = addrinfos[0]
        except Exception as e:
            received_messages.append(f"Address resolution error: {e}")
            try:
                st.error(f"Address resolution error: {e}")
            except Exception:
                pass
            return

    server_socket = socket.socket(family, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    # Allow dual-stack if using IPv6
    if family == socket.AF_INET6:
        try:
            server_socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        except Exception:
            pass

    server_socket.settimeout(1)
    try:
        server_socket.bind(sockaddr)
        # record bound address for UI and logging
        received_messages.append(f"Server bound to {sockaddr}")
        try:
            st.session_state['bound_address'] = sockaddr
        except Exception:
            pass
    except Exception as e:
        received_messages.append(f"Bind error: {e}")
        try:
            st.error(f"Bind error: {e}")
        except Exception:
            pass
        server_socket.close()
        return

    server_socket.listen(5)
    try:
        while not closed_flag.is_set():
            try:
                client_socket, client_address = server_socket.accept()
                receive_thread = threading.Thread(target=receive_data, args=(client_socket,), daemon=True)
                receive_thread.start()
                client_threads[client_address] = receive_thread
                clients[client_address] = client_socket
                connected_clients.append(client_address)
                # update client list in sidebar
                if not connected_clients:
                    client_list = "No clients connected"
                else:
                    client_list = "\n".join(str(client) for client in connected_clients)
                st.sidebar.write("### Connected Clients")
                st.sidebar.write(client_list)
            except socket.timeout:
                continue
            except Exception as e:
                received_messages.append(f"Server error: {e}")
    finally:
        server_socket.close()

def receive_data(client_socket):
    client_address = client_socket.getpeername()
    client_socket.settimeout(1) 
    while not closed_flag.is_set():
        try:           
            data = client_socket.recv(4096)
            if not data:
                received_messages.append(f"Client {client_address} disconnected")
                break
            decoded_data = data.decode(errors="ignore")
            received_messages.append(f"[RX {datetime.now().strftime('%I:%M:%S %p')}] {decoded_data}")
        except socket.timeout:
            continue
        except Exception as e:
            received_messages.append(f"Error: {e}")
            remove_client(client_address)
            break

def remove_client(client_address):
    if client_address in clients:
        try:
            clients[client_address].close()
        except:
            pass
    clients.pop(client_address, None)
    if client_address in connected_clients:
        connected_clients.remove(client_address)

def send_command(command_to_send):
    with threading.Lock(): 
        for client_address, client_socket in list(clients.items()):
            try:
                bytes_command = bytes.fromhex(command_to_send.replace(' ', '')) if ' ' in command_to_send else (command_to_send + '\r\n').encode()
                client_socket.sendall(bytes_command)
                received_messages.append(f"[TX {datetime.now().strftime('%I:%M:%S %p')}] {command_to_send}")
            except Exception as e:
                received_messages.append(f"Error sending to {client_address}: {e}")

def main():
    if st.button("Start Server"):
        if "server_started" not in st.session_state:
            threading.Thread(target=run_server, daemon=True).start()
            st.session_state["server_started"] = True
            st.write(f"Server starting on **{SERVER_HOST or 'all interfaces'}** : **{SERVER_PORT}**")
            st.success("Server started!")

    # Show the actual bound address if available
    if "bound_address" in st.session_state:
        bound = st.session_state['bound_address']
        st.info(f"Bound address: {bound}")
    
    st.sidebar.write("### Connected Clients")
    st.sidebar.write(st.session_state.connected_clients or "No clients connected")
    
    command = st.text_input("Enter command to send:")
    if st.button("Send") and command:
        send_command(command)
    
    st.write("### Commands")
    col1, col2, col3, col4, col5, col6, col7 = st.columns(7)
    with col1:
        if st.button("INFO"):
            send_command("AT+DEBUGINFO")
    with col2:
        if st.button("TR"):
            send_command("AT+TR")
    with col3:
        if st.button("TT"):
            send_command("AT+TT")

    if any("OK" in msg and "AT+TT" in msg for msg in st.session_state.received_messages):
        with st.columns(3)[0]:
            if st.button("SIGNAL QUALITY"):
                send_command("AT+CSQ")
        with st.columns(3)[1]:
            if st.button("SIM STATUS"):
                send_command("AT+CPIN?")

    with col4:
        if st.button("MASTER SIM"):
            send_command("AT+SIMSWITCHM")
    with col5:
        if st.button("SLAVE SIM"):
            send_command("AT+SIMSWITCHS")
    with col6:
        if st.button("MODEM RESET"):
            send_command("AT+TESTMODEM")
    with col7:
        if st.button("GW RESET"):
            send_command("AT+TEST*!@!#BB")                                
    
    st.text_area("Received Data", "\n".join(st.session_state.received_messages), height=200)
    
    if st.button("Stop Server"):
        closed_flag.set()
        st.stop()

    if not st.session_state.connected_clients:
        st.write("Refreshing in 2 seconds...")
        time.sleep(2)
        st.rerun()


main()
