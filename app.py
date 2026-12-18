from flask import Flask, render_template, request, redirect, make_response
import os
import json
from datetime import datetime
import subprocess
import platform
import re
import shlex
import time
import socket
import threading

app = Flask(__name__)
DATA_FILE = "attendance.json"
# Serializes load-check-save so simultaneous registrations cannot
# overwrite each other (Flask serves requests in threads).
DATA_LOCK = threading.Lock()

def load_data():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r") as f:
                content = f.read().strip()
                if not content:
                    return {}
                return json.loads(content)
        except Exception as e:
            print("Error loading JSON:", e)
            return {}
    return {}

def save_data(data):
    try:
        temp_file = DATA_FILE + ".tmp"
        with open(temp_file, "w") as f:
            json.dump(data, f, indent=4)
        os.replace(temp_file, DATA_FILE)
    except Exception as e:
        print("Error saving data:", e)

def ping_ip(ip):
    try:
        system = platform.system().lower()
        if system == "windows":
            cmd = f"ping -n 1 -w 1000 {ip}"
        else:
            cmd = f"ping -c 1 -W 1 {ip}"
        subprocess.run(shlex.split(cmd), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass

def get_mac_from_ip(ip):
    try:
        ping_ip(ip)
        time.sleep(0.1)
        system = platform.system().lower()
        arp_cmd = "arp -a" if system == "windows" else "arp -n"
        proc = subprocess.run(shlex.split(arp_cmd), capture_output=True, text=True)
        return parse_mac_from_arp(proc.stdout, ip)
    except Exception as e:
        print("get_mac_from_ip error:", e)
    return "unknown"

def parse_mac_from_arp(arp_output, ip):
    """Return the MAC for exactly this IP from ARP output, or "unknown".

    The IP must match a whole token, so 10.0.0.1 never matches the line
    for 10.0.0.15 (substring matching bound the wrong device).
    """
    mac_regex = re.compile(r"([0-9A-Fa-f]{2}[:-]){5}([0-9A-Fa-f]{2})")
    for line in arp_output.splitlines():
        tokens = [t.strip("(),;") for t in line.split()]
        if ip in tokens:
            m = mac_regex.search(line)
            if m:
                return m.group(0).lower()
    return "unknown"


def determine_device_key(ip, cookies):
    """One identity rule for every route: MAC, then device cookie, then IP."""
    mac = get_mac_from_ip(ip)
    if mac and mac != "unknown":
        return mac, mac
    device_id = cookies.get('device_id')
    if device_id:
        return device_id, None
    return ip, None

def create_hotspot():
    try:
        result = subprocess.run("netsh wlan show interfaces", capture_output=True, text=True)
        if "State" in result.stdout and "connected" in result.stdout.lower():
            print("📶 Wi-Fi network already active.")
            return
        print("⚙️ No active Wi-Fi detected. Creating local hotspot...")
        ssid = os.environ.get("HOTSPOT_SSID", "SmartAttendance")
        key = os.environ.get("HOTSPOT_PASSWORD", "change-me-please")
        subprocess.run(f'netsh wlan set hostednetwork mode=allow ssid={ssid} key={key}', shell=True)
        subprocess.run('netsh wlan start hostednetwork', shell=True)
        print(f"✅ Hotspot created successfully!")
        print(f"📡 SSID: {ssid}")
        print("Connect other devices to this network to access the system.")
    except Exception as e:
        print(f"❌ Error creating hotspot: {e}")

@app.route('/')
def index():
    ip = request.remote_addr
    data = load_data()
    today = datetime.now().strftime("%Y-%m-%d")
    device_key, mac = determine_device_key(ip, request.cookies)
    if today in data and device_key in data[today]:
        resp = make_response(redirect('/attendance'))
        if not request.cookies.get('device_id'):
            resp.set_cookie('device_id', device_key, max_age=60*60*24*365)
        return resp
    resp = make_response(render_template('index.html'))
    if not request.cookies.get('device_id'):
        resp.set_cookie('device_id', device_key, max_age=60*60*24*365)
    return resp

@app.route('/register', methods=['POST'])
def register():
    ip = request.remote_addr
    today = datetime.now().strftime("%Y-%m-%d")
    name = request.form.get('name', '').strip()
    student_id = request.form.get('student_id', '').strip()
    if not name or not student_id:
        return redirect('/')
    device_key, mac = determine_device_key(ip, request.cookies)
    # Hold the lock across load-check-save: two students registering in
    # the same second must not read the same old file and erase each other.
    with DATA_LOCK:
        data = load_data()
        day = data.setdefault(today, {})
        for record in day.values():
            if record.get("student_id") == student_id:
                return render_template("index.html", error="Student Already Registered Today ❌.")
        if device_key in day:
            # Never overwrite: a second student on the same device is
            # rejected instead of silently erasing the first record.
            return render_template(
                "index.html",
                error="This device is already registered today ❌.")
        day[device_key] = {
            "name": name,
            "student_id": student_id,
            "ip": ip,
            "time": datetime.now().strftime("%H:%M:%S"),
            "mac": mac if mac else ip
        }
        save_data(data)
    resp = make_response(redirect('/attendance'))
    resp.set_cookie('device_id', device_key, max_age=60*60*24*365)
    return resp

@app.route('/attendance')
def attendance():
    ip = request.remote_addr
    data = load_data()
    today = datetime.now().strftime("%Y-%m-%d")
    device_key, mac = determine_device_key(ip, request.cookies)
    if today not in data or device_key not in data[today]:
        return redirect('/')
    records = []
    for dev_id, info in data[today].items():
        records.append({
            "device_id": dev_id,
            "name": info.get("name", ""),
            "student_id": info.get("student_id", ""),
            "ip": info.get("ip", ""),
            "time": info.get("time", ""),
            "mac": info.get("mac", "")
        })
    records.sort(key=lambda x: x["time"])
    return render_template('attendance.html', records=records, today=today)

if __name__ == '__main__':
    create_hotspot()
    try:
        hostname = socket.gethostname()
        local_ip = socket.gethostbyname(hostname)
    except:
        local_ip = "127.0.0.1"
    print("======================================")
    print("✅ Smart Attendance System is running...")
    print(f"📡 Local Access (this device): http://127.0.0.1:5000")
    print(f"🌐 Network Access (same Wi-Fi): http://{local_ip}:5000")
    print("======================================")
    app.run(host='0.0.0.0', port=5000)
