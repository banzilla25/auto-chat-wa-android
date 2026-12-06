import io
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app import db
from app.main import app, worker
from app.template_engine import normalize_phone, render_template
from app.worker import CampaignWorker


class FakeSender:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str, str]] = []

    def list_devices(self) -> list[dict[str, str]]:
        return [{"serial": "emulator-5554", "model": "Pixel_Test"}]

    def preflight_check(self, device_serial: str, wa_package: str) -> dict[str, Any]:
        return {
            "ok": bool(device_serial),
            "checks": [{"name": "Koneksi ADB", "ok": bool(device_serial), "detail": "device"}],
            "error": "",
        }

    def set_stay_awake(self, device_serial: str, enabled: bool) -> dict[str, Any]:
        return {"ok": True, "stay_awake": enabled}

    def send_message(self, device_serial: str, wa_package: str, phone: str, text: str) -> None:
        self.sent.append((device_serial, wa_package, phone, text))


def test_normalize_phone() -> None:
    assert normalize_phone("0812-3456-7890") == "6281234567890"
    assert normalize_phone("+62 812 3456 7890") == "6281234567890"
    assert normalize_phone("   ") == ""


def test_render_template_with_spintax() -> None:
    tpl = "{Halo|Hai} {username}, tagihan Anda sebesar {Tagihan}."
    out = render_template(tpl, {"username": "Budi", "tagihan": "Rp150.000"})
    assert out in (
        "Halo Budi, tagihan Anda sebesar Rp150.000.",
        "Hai Budi, tagihan Anda sebesar Rp150.000.",
    )


def test_api_campaigns_preflight_test_send_and_import(tmp_path: Path) -> None:
    test_db = tmp_path / "test.db"
    db.init_db(test_db)
    worker.db_path = test_db
    fake_sender = FakeSender()
    worker.sender = fake_sender

    client = TestClient(app)

    # Preflight & stay-awake
    pf = client.post("/api/devices/preflight", json={"device_serial": "emulator-5554"})
    assert pf.status_code == 200
    assert pf.json()["ok"] is True

    sa = client.post("/api/devices/stay-awake", json={"device_serial": "emulator-5554", "enabled": True})
    assert sa.status_code == 200
    assert sa.json()["stay_awake"] is True

    # Create and switch campaign
    c_res = client.post("/api/campaigns", json={"name": "Promo Desember"})
    assert c_res.status_code == 200
    new_cid = c_res.json()["id"]
    assert new_cid > 1

    csv_content = (
        "kontak_wa,username,kota\n"
        "08123456789,Ani,Jakarta\n"
        "08123456789,Ani Duplikat,Jakarta\n"
        "08198765432,Budi,Bandung\n"
    )
    import_res = client.post(
        "/api/contacts/import",
        data={"phone_column": "kontak_wa", "name_column": "username"},
        files={"file": ("kontak.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")},
    )
    assert import_res.status_code == 200
    assert import_res.json()["added"] == 2
    assert import_res.json()["skipped_duplicates"] == 1

    # Switch back to campaign 1 -> should have 0 contacts
    sel_res = client.post("/api/campaigns/1/select")
    assert sel_res.status_code == 200
    assert client.get("/api/contacts").json()["summary"]["total"] == 0

    # Test send 1 message
    ts_res = client.post(
        "/api/campaign/test-send",
        json={
            "device_serial": "emulator-5554",
            "phone": "08111222333",
            "template": "Uji coba ke {nomor}",
        },
    )
    assert ts_res.status_code == 200
    assert fake_sender.sent[-1][2] == "628111222333"
    assert fake_sender.sent[-1][3] == "Uji coba ke 628111222333"


def test_api_semicolon_csv_import(tmp_path: Path) -> None:
    test_db = tmp_path / "semi.db"
    db.init_db(test_db)
    worker.db_path = test_db
    worker.sender = FakeSender()
    client = TestClient(app)

    semi_csv = "username;nomor\nameliadade24;62 81383981092\nriskanf71;62 85771247556\n"
    inspect_res = client.post(
        "/api/contacts/inspect",
        files={"file": ("reachout.csv", io.BytesIO(semi_csv.encode("utf-8")), "text/csv")},
    )
    assert inspect_res.status_code == 200
    assert inspect_res.json()["headers"] == ["username", "nomor"]
    assert inspect_res.json()["suggested_phone_column"] == "nomor"
    assert inspect_res.json()["suggested_name_column"] == "username"

    import_res = client.post(
        "/api/contacts/import",
        data={"phone_column": "nomor", "name_column": "username"},
        files={"file": ("reachout.csv", io.BytesIO(semi_csv.encode("utf-8")), "text/csv")},
    )
    assert import_res.status_code == 200
    assert import_res.json()["added"] == 2

    contacts = client.get("/api/contacts").json()["contacts"]
    assert contacts[0]["name"] == "ameliadade24"
    assert contacts[0]["phone"] == "6281383981092"
    assert contacts[1]["name"] == "riskanf71"
    assert contacts[1]["phone"] == "6285771247556"


def test_worker_dry_run_and_randomized_templates(tmp_path: Path) -> None:
    test_db = tmp_path / "worker.db"
    db.init_db(test_db)
    db.add_contacts(
        [{"phone": "62811111111", "name": "Siti", "variables": {"kota": "Surabaya"}}],
        test_db,
    )
    fake_sender = FakeSender()
    w = CampaignWorker(sender=fake_sender, db_path=test_db)
    w.start(
        device_serial="emulator-5554",
        wa_package="com.whatsapp.w4b",
        templates=["Halo {username} di {kota}!"],
        dry_run=True,
        delay_min_sec=1,
        delay_max_sec=1,
        batch_size=10,
        batch_pause_min=0,
    )
    assert w._thread is not None
    w._thread.join(timeout=5)

    # Dry-run must NOT call sender.send_message
    assert len(fake_sender.sent) == 0
    contacts = db.list_contacts(test_db)
    assert contacts[0]["status"] == "sent"
    assert contacts[0]["error_message"] == "[DRY-RUN]"
