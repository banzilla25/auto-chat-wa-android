import time
import urllib.parse
from typing import Any, Protocol

import adbutils
import uiautomator2 as u2


class WhatsAppSender(Protocol):
    def list_devices(self) -> list[dict[str, str]]: ...

    def preflight_check(self, device_serial: str, wa_package: str) -> dict[str, Any]: ...

    def set_stay_awake(self, device_serial: str, enabled: bool) -> dict[str, Any]: ...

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

    def _get_screen_status(self, dev: adbutils.AdbDevice) -> tuple[bool, bool]:
        """Return (is_awake, is_locked)."""
        power_out = dev.shell("dumpsys power | grep -E 'mWakefulness|Display Power'").strip()
        is_awake = ("Awake" in power_out or "ON" in power_out) if power_out else True

        win_out = dev.shell(
            "dumpsys window | grep -E 'mDreamingLockscreen|isStatusBarKeyguard|mShowingLockscreen'"
        ).strip()
        is_locked = (
            "mDreamingLockscreen=true" in win_out
            or "isStatusBarKeyguard=true" in win_out
            or "mShowingLockscreen=true" in win_out
        )
        return is_awake, is_locked

    def set_stay_awake(self, device_serial: str, enabled: bool) -> dict[str, Any]:
        if not device_serial:
            raise ValueError("Device ADB belum dipilih.")
        dev = adbutils.adb.device(serial=device_serial)
        mode = "true" if enabled else "false"
        dev.shell(f"svc power stayon {mode}")
        if enabled:
            dev.shell("input keyevent KEYCODE_WAKEUP")
        return {"ok": True, "stay_awake": enabled}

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

            is_awake, is_locked = self._get_screen_status(dev)
            checks.append(
                {
                    "name": "Layar HP",
                    "ok": is_awake,
                    "detail": "Menyala" if is_awake else "Mati (layar dalam kondisi sleep)",
                }
            )
            checks.append(
                {
                    "name": "Kunci Layar (Unlock)",
                    "ok": not is_locked,
                    "detail": "Terbuka" if not is_locked else "Terkunci (silakan buka kunci HP dulu)",
                }
            )

            all_ok = all(c["ok"] for c in checks)
            err = ""
            if not is_awake:
                err = "Layar HP mati. Nyalakan layar atau aktifkan 'Layar Tetap Menyala'."
            elif is_locked:
                err = "HP masih terkunci (lockscreen). Silakan unlock HP terlebih dahulu."
            elif not all_ok:
                err = "Beberapa pengecekan pre-flight gagal."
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

        dev = adbutils.adb.device(serial=device_serial)
        is_awake, is_locked = self._get_screen_status(dev)
        if not is_awake:
            dev.shell("input keyevent KEYCODE_WAKEUP")
            time.sleep(0.5)
            is_awake, is_locked = self._get_screen_status(dev)
        if not is_awake:
            raise RuntimeError("Layar HP mati (sleep). Nyalakan layar atau aktifkan Stay Awake.")
        if is_locked:
            raise RuntimeError("HP belum di-unlock (masih di lockscreen). Buka kunci layar HP dulu.")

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
