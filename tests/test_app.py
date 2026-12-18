import json
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app as attendance_app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(attendance_app, "DATA_FILE", str(tmp_path / "attendance.json"))
    # Deterministic device identity: MAC derived from the client IP.
    monkeypatch.setattr(
        attendance_app, "get_mac_from_ip",
        lambda ip: f"aa:bb:cc:dd:ee:{int(ip.split('.')[-1]):02x}")
    attendance_app.app.config.update(TESTING=True)
    return attendance_app.app.test_client()


def register(client, name="Osama", student_id="1001", ip="10.0.0.5"):
    return client.post(
        "/register", data={"name": name, "student_id": student_id},
        environ_base={"REMOTE_ADDR": ip})


def saved(tmp_path):
    return json.loads((tmp_path / "attendance.json").read_text())


def test_index_renders_registration_form(client):
    resp = client.get("/", environ_base={"REMOTE_ADDR": "10.0.0.5"})
    assert resp.status_code == 200
    assert b"student_id" in resp.data


def test_register_success_and_attendance_list(client, tmp_path):
    resp = register(client)
    assert resp.status_code == 302
    day = next(iter(saved(tmp_path).values()))
    assert list(day.values())[0]["student_id"] == "1001"
    resp = client.get("/attendance", environ_base={"REMOTE_ADDR": "10.0.0.5"})
    assert resp.status_code == 200
    assert b"Osama" in resp.data


def test_duplicate_student_id_rejected(client, tmp_path):
    register(client)
    resp = register(client, name="Other", student_id="1001", ip="10.0.0.6")
    assert b"Already Registered" in resp.data
    day = next(iter(saved(tmp_path).values()))
    assert len(day) == 1


def test_second_student_same_device_does_not_erase_first(client, tmp_path):
    register(client, name="First", student_id="1001")
    resp = register(client, name="Second", student_id="1002")  # same IP/device
    assert b"already registered" in resp.data
    day = next(iter(saved(tmp_path).values()))
    assert len(day) == 1
    assert list(day.values())[0]["name"] == "First"


def test_arp_parsing_matches_exact_ip_token():
    arp = ("10.0.0.15 aa:bb:cc:dd:ee:0f C eth0\n"
           "10.0.0.1 aa:bb:cc:dd:ee:01 C eth0\n")
    assert attendance_app.parse_mac_from_arp(arp, "10.0.0.1") == "aa:bb:cc:dd:ee:01"
    assert attendance_app.parse_mac_from_arp(arp, "10.0.0.9") == "unknown"


def test_identity_prefers_mac_over_cookie(monkeypatch):
    monkeypatch.setattr(attendance_app, "get_mac_from_ip",
                        lambda ip: "aa:bb:cc:dd:ee:05")
    key, mac = attendance_app.determine_device_key(
        "10.0.0.5", {"device_id": "some-cookie"})
    assert key == mac == "aa:bb:cc:dd:ee:05"


def test_identity_falls_back_to_cookie_then_ip(monkeypatch):
    monkeypatch.setattr(attendance_app, "get_mac_from_ip", lambda ip: "unknown")
    assert attendance_app.determine_device_key(
        "10.0.0.5", {"device_id": "cookie-1"}) == ("cookie-1", None)
    assert attendance_app.determine_device_key("10.0.0.5", {}) == ("10.0.0.5", None)


def test_concurrent_registrations_all_saved(client, tmp_path):
    def worker(n):
        with attendance_app.app.test_client() as c:
            register(c, name=f"S{n}", student_id=str(2000 + n),
                     ip=f"10.0.0.{10 + n}")
    threads = [threading.Thread(target=worker, args=(n,)) for n in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    day = next(iter(saved(tmp_path).values()))
    assert len(day) == 10
