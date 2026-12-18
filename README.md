# Smart Attendance System Using MAC Address

Graduation project — Faculty of Computer Science and Information Systems, October 6 University (2025/2026). Team project of 8 students.

**My role: Backend & Network Logic** — MAC-to-student device binding, verification flow, and attendance recording.

Graduation project with 7 teammates — Faculty of Computer Science and Information Systems, October 6 University (2025/2026). This repository contains the Flask application (backend, MAC-address device binding, and attendance recording flow), maintained by Osama Shaheen.

## The problem

Taking attendance manually in lectures is slow, and a student can register attendance for an absent friend (proxy attendance). This system ties attendance to the student's physical device on the lecture's local network.

## How it works

1. The instructor's laptop creates a local Wi-Fi hotspot (`SmartAttendance`) — or uses an existing local network — and runs the Flask server.
2. Students connect to that network and open the attendance page from their phones.
3. The server reads the student's device **MAC address** from the ARP table (after pinging the device IP) and binds it to the submitted name and student ID.
4. A student ID can register only once per day, and a recognized device is redirected straight to the attendance list — making it hard to register for someone who is not physically present.
5. Attendance is stored per day in `attendance.json` with name, student ID, IP, MAC/device key, and timestamp, written atomically (temp file + replace).

Fallbacks: if the MAC cannot be resolved, the system falls back to a persistent device cookie, then to the IP address.

## Tech stack

Python · Flask · ARP / ping network utilities · JSON file storage · HTML/CSS templates

## Run it

```bash
pip install -r requirements.txt
python app.py
```

Then open `http://127.0.0.1:5000` on the instructor's laptop. Students on the same Wi-Fi open `http://<laptop-local-ip>:5000` (printed at startup).

On Windows, if no Wi-Fi network is active, the app tries to create a hosted-network hotspot automatically. Set your own hotspot credentials before running:

```bash
set HOTSPOT_SSID=SmartAttendance
set HOTSPOT_PASSWORD=your-own-password
python app.py
```

> Change the default hotspot password — do not use the placeholder in a real lecture.

## Tests

```bash
pip install -r requirements.txt pytest
python -m pytest -q
```

CI (GitHub Actions) runs the test suite on every push.

## Honest limitations

- MAC randomization on modern phones can weaken device binding; the cookie fallback helps but is not bulletproof.
- Storage is a single JSON file, suitable for one lecture at a time, not a multi-class production system.
- Hotspot creation uses Windows `netsh` hosted network, which newer Windows versions may restrict; using an existing local network/hotspot works too.

---

Built by the graduation team, October 6 University. This repository is maintained by **Osama Shaheen** — [github.com/osama-shaheen7](https://github.com/osama-shaheen7)
