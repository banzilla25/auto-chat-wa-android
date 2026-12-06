import time
import urllib.parse
from typing import Any, Protocol

import adbutils
import uiautomator2 as u2


class WhatsAppSender(Protocol):
    def list_devices(self) -> list[dict[str, str]]: ...

    def preflight_check(self, device_serial: str, wa_package: str) -> dict[str, Any]: ...

    def send_message(self, device_serial: str, wa_package: str, phone: str, text: str) -> None: ...


class AdbWhatsAppSender:
    """Controls a real Android device via ADB and uiautomator2."""

    def list_devices(self) -> list[dict[str, str]]:
        devices = []
        for dev in adbutils.adb.device_list():
            model = ""
            try:
                model = dev.prop.model or ""
            except Exception:
                pass
            devices.append({"serial": dev.serial, "model": model})
        return devices

    def preflight_check(self, device_serial: str, wa_package: str) -> dict[str, Any]:
        if not device_serial:
            return {"ok": False, "checks": [], "error": "Device ADB belum dipilih."}

        checks: list[dict[str, Any]] = []
        try:
            dev = adbutils.adb.device(serial=device_serial)
            state = dev.get_state()
            checks.append({"name": "Koneksi ADB", "ok": state == "device", "detail": state})
            if state != "device":
                return {"ok": False, "checks": checks, "error": f"Status ADB: {state}"}

            # Check WhatsApp package installed
            pm_out = dev.shell(f"pm path {wa_package}").strip()
            wa_installed = bool(pm_out)
            checks.append(
                {
                    "name": f"Paket {wa_package}",
                    "ok": wa_installed,
                    "detail": "Terpasang" if wa_installed else "Tidak ditemukan di HP",
                }
            )

            # Check screen awake / lockscreen via dumpsys
            power_out = dev.shell("dumpsys power | grep -E 'mWakefulness|Display Power'").strip()
            is_awake = "Awake" in power_out or "ON" in power_out or not power_out
            checks.append(
                {
                    "name": "Layar HP",
                    "ok": is_awake,
                    "detail": "Menyala" if is_awake else "Mati / Terkunci (nyalakan layar HP)",
                }
            )

            all_ok = all(c["ok"] for c in checks)
            err = "" if all_ok else "Beberapa pengecekan pre-flight gagal."
            return {"ok": all_ok, "checks": checks, "error": err}
        except Exception as exc:
            return {"ok": False, "checks": checks, "error": str(exc)}

    def send_message(
        self,
        device_serial: str,
        wa_package: str,
        phone: str,
        text: str,
        wait_timeout: float = 10.0,
    ) -> None:
        if not device_serial:
            raise ValueError("Device ADB belum dipilih.")

        d = u2.connect(device_serial)
        encoded = urllib.parse.quote(text)
        url = f"https://wa.me/{phone}?text={encoded}"

        # Launch WhatsApp chat directly using Android VIEW intent
        d.shell(
            [
                "am",
                "start",
                "-a",
                "android.intent.action.VIEW",
                "-d",
                url,
                "-p",
                wa_package,
            ]
        )

        # Wait for either the Send button or an invalid-number dialog
        deadline = time.time() + wait_timeout
        send_selectors = [
            {"resourceId": f"{wa_package}:id/send"},
            {"resourceIdMatches": ".*:id/send"},
            {"description": "Send"},
            {"description": "Kirim"},
            {"descriptionContains": "Kirim"},
            {"descriptionContains": "Send"},
        ]
        not_registered_regex = (
            r"(?i).*(isn't on whatsapp|not on whatsapp|tidak ada di whatsapp|"
            r"tidak terdaftar|belum terdaftar|tidak ditemukan|tidak valid|invalid phone).*"
        )

        while time.time() < deadline:
            # Check for "isn't on WhatsApp" / unregistered number dialog
            if d(textMatches=not_registered_regex).exists:
                for ok_sel in ({"text": "OK"}, {"text": "OKE"}, {"textMatches": "(?i)ok|oke|tutup|close"}):
                    ok_btn = d(**ok_sel)
                    if ok_btn.exists:
                        ok_btn.click()
                        break
                raise RuntimeError(f"Nomor {phone} tidak terdaftar di WhatsApp.")

            for sel in send_selectors:
                btn = d(**sel)
                if btn.exists:
                    btn.click()
                    time.sleep(0.8)
                    # Retry once if the Send button is still visible (e.g. first tap only focused window)
                    if btn.exists:
                        btn.click()
                        time.sleep(0.8)
                    return

            time.sleep(0.5)

        raise TimeoutError(f"Tombol kirim tidak muncul untuk nomor {phone} dalam {wait_timeout} detik.")
