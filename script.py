import telnetlib
import time
import re
import ipaddress
import PySimpleGUI as sg
import threading
import logging

# Create threading events for pausing and stopping
pause_event = threading.Event()
stop_event = threading.Event()

logging.basicConfig(filename='vlan_info.log', level=logging.DEBUG, format='%(asctime)s - %(levelname)s - %(message)s')

def is_extreme_device(tn):
    tn.write(b"show version\n")
    time.sleep(0.5)  # Reduced waiting time
    output = tn.read_very_eager().decode('ascii')
    return "Extreme" in output

def get_vlan_info(ip, vlan_id, username, password, output_elem, result_dict):
    if not ip or not vlan_id.isdigit():
        result_dict[ip] = "Invalid IP address or VLAN ID provided."
        return

    try:
        tn = telnetlib.Telnet(ip, timeout=5)  # Reduced timeout
        tn.read_until(b"Username: ", timeout=2)  # Reduced waiting time
        tn.write(username.encode('ascii') + b"\n")
        tn.read_until(b"Password: ", timeout=2)  # Reduced waiting time
        tn.write(password.encode('ascii') + b"\n")

        if not is_extreme_device(tn):
            result_dict[ip] = "This is not an Extreme Networks device. Moving to the next IP."
            return

        tn.read_until(b"Switch#", timeout=5)  # Reduced waiting time

        command = f'show vlan-{vlan_id} | begin Untag:|Tag:'
        tn.write(command.encode('ascii') + b"\n")

        time.sleep(0.5)  # Reduced waiting time
        output = tn.read_until(b"Switch#", timeout=5).decode('ascii')

        output = re.sub(r'^show vlan-\d+ \| begin Untag:\|Tag:\s*$', '', output, flags=re.MULTILINE)
        output = re.sub(r'^\s*(Flags:|\(b\) Port blocked on the vlan|\(m\) Mac-Based port|\(a\) Egress traffic allowed for NetLogin|\(u\) Egress traffic unallowed for NetLogin|\(t\) Translate VLAN tag for Private-VLAN|\(s\) Private-VLAN System Port|\(L\) Loopback port|\(x\) VMAN Tag Translated port|\(G\) Multi-switch LAG Group port|\(H\) Dynamically added by MVRP|\(D\) TRILL Designated, \(A\) TRILL Appointed Forwarder|\(I\) Dynamically added by IDM|\(U\) Dynamically added uplink port|\(V\) Dynamically added by VM Tracking).*$', '', output, flags=re.MULTILINE)
        
        # Remove consecutive empty lines
        output = re.sub(r'\n\s*\n+', '\n', output)

        result_dict[ip] = output

    except EOFError:
        result_dict[ip] = "Telnet connection closed unexpectedly."
    except TimeoutError:
        result_dict[ip] = "Timeout: Timed out waiting for response from the switch."
    except Exception as e:
        result_dict[ip] = f"An error occurred: {e}"
        logging.error(f"An error occurred while processing {ip}: {e}")
    finally:
        try:
            tn.close()
        except:
            pass

def get_vlan_info_gui(window):
    vlan_id = window["vlan_id"].get()
    username = window["username"].get()
    password = window["password"].get()
    output_elem = window["output"]
    output_elem.print(f"Starting VLAN info retrieval for VLAN ID: {vlan_id}")
    output_elem.print(f"Give it a sec :)")
    network = ipaddress.ip_network(window["network_scope"].get())
    threads = []
    result_dict = {}

    for ip in network.hosts():
        # Check for stop signal
        if stop_event.is_set():
            output_elem.print("Search stopped.")
            return

        # Wait if pause signal is set
        pause_event.wait()

        # output_elem.print(f"Checking {ip}...")
        if vlan_id.isdigit():
            thread = threading.Thread(target=get_vlan_info, args=(str(ip), vlan_id, username, password, output_elem, result_dict))
            threads.append(thread)
            thread.start()
        else:
            output_elem.print("Invalid VLAN ID. Skipping IP check.")
        # output_elem.print("\n")
    
    # Wait for all threads to finish
    for thread in threads:
        thread.join()

    # Print results in a structured manner
    for ip, result in result_dict.items():
        output_elem.print(f"IP: {ip}\nResult:\n{result}\n")

def save_to_file(output_text):
    filename = sg.popup_get_file('Save to file', save_as=True)
    if filename:
        with open(filename, 'w') as file:
            file.write(output_text)
        sg.popup(f'File saved as: {filename}')

def clear_output(output_elem):
    output_elem.update("")

# GUI layout
layout = [
    [sg.Text("Network Scope (e.g., 192.168.1.0/24):"), sg.InputText(key="network_scope", size=(30, 1), background_color="black", text_color="white")],
    [sg.Text("Username:"), sg.InputText(key="username", size=(30, 1), background_color="black", text_color="white")],
    [sg.Text("Password:"), sg.InputText(key="password", size=(30, 1), password_char="*", background_color="black", text_color="white")],
    [sg.Text("Enter VLAN ID:"), sg.InputText(key="vlan_id", size=(30, 1), background_color="black", text_color="white"), sg.Button("Get VLAN Info", key="get_info")],
    [sg.Button("Save to File", key="save_to_file"), sg.Button("Clear Output", key="clear_output")],
    [sg.Multiline(size=(100, 20), key="output", background_color="black", text_color="white", expand_x=True, expand_y=True, disabled=True)]
]


# Create the window
window = sg.Window("VLAN Info Retrieval", layout, return_keyboard_events=True, resizable=True)

# Event loop
while True:
    event, values = window.read()
    if event == sg.WINDOW_CLOSED:
        sg.popup("Largo was here :)", title="Leaving?", background_color="black")
        break
    if event == "get_info" or event == "\r":  # '\r' is the Enter key
        # Reset stop event before starting a new search
        stop_event.clear()
        pause_event.set()  # Make sure the search is not paused
        threading.Thread(target=get_vlan_info_gui, args=(window,), daemon=True).start()
    if event == "stop":
        stop_event.set()  # Stop the search
        print("Stopping the search")
    if event == "resume":
        pause_event.clear()  # Resume the search
        print("Resuming the search")
    if event == "save_to_file":
        output_text = window["output"].get()
        save_to_file(output_text)
    if event == "clear_output":
        clear_output(window["output"])

# Close the window
window.close()
