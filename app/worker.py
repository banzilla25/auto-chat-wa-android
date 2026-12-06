import random
import threading
import time
from pathlib import Path

from app import db
from app.adb_controller import AdbWhatsAppSender, WhatsAppSender
from app.template_engine import render_template


class CampaignWorker:
    def __init__(
        self,
        sender: WhatsAppSender | None = None,
        db_path: Path = db.DEFAULT_DB_PATH,
    ) -> None:
        self.sender = sender or AdbWhatsAppSender()
        self.db_path = db_path
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._pause_event.set()  # set = not paused
        self._lock = threading.Lock()

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(
        self,
        device_serial: str,
        wa_package: str,
        template: str = "",
        templates: list[str] | None = None,
        dry_run: bool = False,
        delay_min_sec: int = 5,
        delay_max_sec: int = 10,
        batch_size: int = 20,
        batch_pause_min: int = 3,
    ) -> None:
        import json

        cleaned_templates = [t.strip() for t in (templates or []) if t and t.strip()]
        if not cleaned_templates and template.strip():
            cleaned_templates = [template.strip()]
        if not cleaned_templates:
            raise ValueError("Minimal satu template pesan harus diisi.")

        with self._lock:
            if self.is_running():
                raise RuntimeError("Kampanye sudah berjalan.")

            self._stop_event.clear()
            self._pause_event.set()

            db.update_campaign_state(
                self.db_path,
                status="running",
                device_serial=device_serial,
                wa_package=wa_package,
                template=cleaned_templates[0],
                templates_json=json.dumps(cleaned_templates, ensure_ascii=False),
                dry_run=1 if dry_run else 0,
                delay_min_sec=max(1, delay_min_sec),
                delay_max_sec=max(delay_min_sec, delay_max_sec),
                batch_size=max(1, batch_size),
                batch_pause_min=max(0, batch_pause_min),
                sent_in_batch=0,
                last_message="Memulai simulasi (Dry-Run)..." if dry_run else "Memulai pengiriman...",
            )

            self._thread = threading.Thread(target=self._run_loop, daemon=True)
            self._thread.start()

    def pause(self) -> None:
        self._pause_event.clear()
        db.update_campaign_state(self.db_path, status="paused", last_message="Dijeda oleh pengguna.")

    def resume(self) -> None:
        self._pause_event.set()
        db.update_campaign_state(self.db_path, status="running", last_message="Melanjutkan pengiriman...")

    def stop(self) -> None:
        self._stop_event.set()
        self._pause_event.set()
        db.update_campaign_state(self.db_path, status="idle", last_message="Dihentikan oleh pengguna.")

    def _sleep_interruptible(self, seconds: float) -> bool:
        """Sleep up to `seconds`, returning False if stopped."""
        end = time.time() + seconds
        while time.time() < end:
            if self._stop_event.is_set():
                return False
            self._pause_event.wait(timeout=0.5)
            time.sleep(min(0.5, max(0.0, end - time.time())))
        return not self._stop_event.is_set()

    def _run_loop(self) -> None:
        import json

        try:
            while not self._stop_event.is_set():
                self._pause_event.wait(timeout=0.5)
                if not self._pause_event.is_set():
                    continue

                pending = db.get_pending_contacts(self.db_path)
                if not pending:
                    db.update_campaign_state(
                        self.db_path,
                        status="completed",
                        last_message="Semua kontak selesai diproses.",
                    )
                    break

                state = db.get_campaign_state(self.db_path)
                is_dry_run = bool(state.get("dry_run", 0))
                try:
                    templates = json.loads(state.get("templates_json") or "[]")
                except json.JSONDecodeError:
                    templates = []
                if not templates and state.get("template"):
                    templates = [state["template"]]

                chosen_template = random.choice(templates) if templates else ""
                contact = pending[0]
                variables = {
                    "nama": contact.get("name", ""),
                    "name": contact.get("name", ""),
                    "username": contact.get("name", ""),
                    "phone": contact.get("phone", ""),
                    "nomor": contact.get("phone", ""),
                    **contact.get("variables", {}),
                }
                message_text = render_template(chosen_template, variables)

                try:
                    if is_dry_run:
                        db.update_contact_status(contact["id"], "sent", "[DRY-RUN]", self.db_path)
                        sent_in_batch = state["sent_in_batch"] + 1
                        db.update_campaign_state(
                            self.db_path,
                            sent_in_batch=sent_in_batch,
                            last_message=f"[DRY-RUN] {contact['phone']}: {message_text[:60]}",
                        )
                    else:
                        self.sender.send_message(
                            device_serial=state["device_serial"],
                            wa_package=state["wa_package"],
                            phone=contact["phone"],
                            text=message_text,
                        )
                        db.update_contact_status(contact["id"], "sent", "", self.db_path)
                        sent_in_batch = state["sent_in_batch"] + 1
                        db.update_campaign_state(
                            self.db_path,
                            sent_in_batch=sent_in_batch,
                            last_message=f"Terkirim ke {contact['phone']} ({contact.get('name', '')})",
                        )
                except Exception as exc:
                    db.update_contact_status(contact["id"], "failed", str(exc), self.db_path)
                    db.update_campaign_state(
                        self.db_path,
                        last_message=f"Gagal ke {contact['phone']}: {exc}",
                    )
                    sent_in_batch = state["sent_in_batch"]

                # Check if there are still pending contacts before sleeping
                if not db.get_pending_contacts(self.db_path):
                    continue

                if sent_in_batch >= state["batch_size"] and state["batch_pause_min"] > 0:
                    db.update_campaign_state(
                        self.db_path,
                        sent_in_batch=0,
                        last_message=f"Istirahat batch {state['batch_pause_min']} menit...",
                    )
                    if not self._sleep_interruptible(state["batch_pause_min"] * 60):
                        break
                else:
                    delay = random.randint(state["delay_min_sec"], state["delay_max_sec"])
                    db.update_campaign_state(
                        self.db_path,
                        last_message=f"Menunggu jeda {delay} detik sebelum chat berikutnya...",
                    )
                    if not self._sleep_interruptible(delay):
                        break
        except Exception as exc:
            db.update_campaign_state(
                self.db_path,
                status="idle",
                last_message=f"Worker berhenti karena error: {exc}",
            )
