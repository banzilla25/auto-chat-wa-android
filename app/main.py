import csv
import io
from pathlib import Path
from typing import Any

import openpyxl
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel

from app import db
from app.template_engine import normalize_phone, render_template
from app.worker import CampaignWorker

app = FastAPI(title="Auto Chat WA Android")
worker = CampaignWorker()

PHONE_HEADER_CANDIDATES = ("nomor", "no_wa", "wa", "no", "phone", "hp", "telepon", "no_hp")
NAME_HEADER_CANDIDATES = ("username", "nama", "name", "user")


@app.on_event("startup")
def on_startup() -> None:
    db.init_db(worker.db_path)


class ManualContactRequest(BaseModel):
    phone: str
    name: str = ""
    variables: dict[str, Any] = {}


class CampaignStartRequest(BaseModel):
    device_serial: str = ""
    wa_package: str = "com.whatsapp"
    template: str = ""
    templates: list[str] = []
    dry_run: bool = False
    delay_min_sec: int = 5
    delay_max_sec: int = 10
    batch_size: int = 20
    batch_pause_min: int = 3


class CampaignCreateRequest(BaseModel):
    name: str


class PreflightRequest(BaseModel):
    device_serial: str
    wa_package: str = "com.whatsapp"


class StayAwakeRequest(BaseModel):
    device_serial: str
    enabled: bool = True


class TestSendRequest(BaseModel):
    device_serial: str
    wa_package: str = "com.whatsapp"
    phone: str
    template: str
    variables: dict[str, Any] = {}


class PreviewRequest(BaseModel):
    template: str
    variables: dict[str, Any] = {}


def _parse_tabular_upload(filename: str, raw: bytes) -> tuple[list[str], list[dict[str, Any]]]:
    lower_name = filename.lower()
    headers: list[str] = []
    rows: list[dict[str, Any]] = []

    if lower_name.endswith(".csv"):
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", errors="replace")
        first_line = next((ln for ln in text.splitlines() if ln.strip()), "")
        counts = {sep: first_line.count(sep) for sep in (";", ",", "\t", "|")}
        best_sep = max(counts, key=lambda k: counts[k])
        if counts[best_sep] > 0:
            delimiter = best_sep
        else:
            delimiter = ","
            try:
                dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
                delimiter = dialect.delimiter
            except csv.Error:
                pass
        reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
        headers = [str(h).strip() for h in (reader.fieldnames or []) if h is not None and str(h).strip()]
        for row in reader:
            rows.append({str(k).strip(): v for k, v in row.items() if k is not None and str(k).strip()})
    elif lower_name.endswith(".xlsx"):
        wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        ws = wb.active
        iter_rows = ws.iter_rows(values_only=True)
        raw_headers = next(iter_rows, ())
        headers = [str(h).strip() for h in raw_headers if h is not None and str(h).strip()]
        col_headers = [str(h).strip() if h is not None else "" for h in raw_headers]
        for values in iter_rows:
            if not any(values):
                continue
            rows.append({col_headers[i]: values[i] for i in range(len(col_headers)) if col_headers[i]})
    else:
        raise HTTPException(status_code=400, detail="Format file harus .csv atau .xlsx")

    return headers, rows


def _detect_column(headers: list[str], candidates: tuple[str, ...]) -> str:
    lower_map = {h.lower(): h for h in headers}
    for cand in candidates:
        if cand in lower_map:
            return lower_map[cand]
    return ""


@app.get("/", response_class=HTMLResponse)
def dashboard() -> str:
    html_path = Path(__file__).resolve().parent / "templates" / "index.html"
    return html_path.read_text(encoding="utf-8")


@app.get("/api/devices")
def api_list_devices() -> dict[str, Any]:
    return {"devices": worker.sender.list_devices()}


@app.post("/api/devices/preflight")
def api_preflight_check(req: PreflightRequest) -> dict[str, Any]:
    return worker.sender.preflight_check(req.device_serial, req.wa_package)


@app.post("/api/devices/stay-awake")
def api_stay_awake(req: StayAwakeRequest) -> dict[str, Any]:
    try:
        return worker.sender.set_stay_awake(req.device_serial, req.enabled)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/campaigns")
def api_list_campaigns() -> dict[str, Any]:
    return {
        "campaigns": db.list_campaigns(worker.db_path),
        "active_campaign_id": db.get_active_campaign_id(worker.db_path),
    }


@app.post("/api/campaigns")
def api_create_campaign(req: CampaignCreateRequest) -> dict[str, Any]:
    cid = db.create_campaign(req.name, worker.db_path)
    return {"id": cid, "active_campaign_id": cid}


@app.post("/api/campaigns/{campaign_id}/select")
def api_select_campaign(campaign_id: int) -> dict[str, Any]:
    if worker.is_running():
        raise HTTPException(status_code=409, detail="Hentikan kampanye yang berjalan sebelum pindah kampanye.")
    if not db.select_campaign(campaign_id, worker.db_path):
        raise HTTPException(status_code=404, detail="Kampanye tidak ditemukan.")
    return {"active_campaign_id": campaign_id}


@app.get("/api/contacts")
def api_list_contacts() -> dict[str, Any]:
    contacts = db.list_contacts(worker.db_path)
    headers = db.list_headers(worker.db_path)
    summary = {
        "total": len(contacts),
        "pending": sum(1 for c in contacts if c["status"] == "pending"),
        "sent": sum(1 for c in contacts if c["status"] == "sent"),
        "failed": sum(1 for c in contacts if c["status"] == "failed"),
    }
    return {"contacts": contacts, "summary": summary, "headers": headers}


@app.post("/api/contacts")
def api_add_contact(req: ManualContactRequest) -> dict[str, Any]:
    phone = normalize_phone(req.phone)
    if not phone:
        raise HTTPException(status_code=400, detail="Nomor telepon tidak valid.")
    added, skipped = db.add_contacts(
        [{"phone": phone, "name": req.name.strip(), "variables": req.variables}],
        worker.db_path,
    )
    return {"added": added, "skipped_duplicates": skipped}


@app.post("/api/contacts/inspect")
async def api_inspect_contacts(file: UploadFile = File(...)) -> dict[str, Any]:
    raw = await file.read()
    headers, rows = _parse_tabular_upload(file.filename or "", raw)
    return {
        "headers": headers,
        "suggested_phone_column": _detect_column(headers, PHONE_HEADER_CANDIDATES) or (headers[0] if headers else ""),
        "suggested_name_column": _detect_column(headers, NAME_HEADER_CANDIDATES),
        "row_count": len(rows),
    }


@app.post("/api/contacts/import")
async def api_import_contacts(
    file: UploadFile = File(...),
    phone_column: str = Form(""),
    name_column: str = Form(""),
) -> dict[str, Any]:
    raw = await file.read()
    headers, rows = _parse_tabular_upload(file.filename or "", raw)

    resolved_phone_col = phone_column.strip() or _detect_column(headers, PHONE_HEADER_CANDIDATES)
    resolved_name_col = name_column.strip() or _detect_column(headers, NAME_HEADER_CANDIDATES)

    if not resolved_phone_col:
        raise HTTPException(status_code=400, detail="Kolom nomor WA tidak ditemukan. Pilih kolom nomor secara manual.")

    parsed: list[dict[str, Any]] = []
    for row in rows:
        raw_phone = row.get(resolved_phone_col, "")
        phone = normalize_phone(str(raw_phone))
        if not phone:
            continue
        name = str(row.get(resolved_name_col, "") or "").strip() if resolved_name_col else ""
        extra_vars = {
            str(k).strip(): "" if v is None else str(v).strip()
            for k, v in row.items()
            if k is not None and str(k).strip()
        }
        parsed.append({"phone": phone, "name": name, "variables": extra_vars})

    added, skipped = db.add_contacts(parsed, worker.db_path, deduplicate=True)
    return {
        "added": added,
        "skipped_duplicates": skipped,
        "headers": db.list_headers(worker.db_path),
    }


@app.delete("/api/contacts")
def api_clear_contacts() -> dict[str, Any]:
    db.clear_contacts(worker.db_path)
    return {"ok": True}


@app.post("/api/contacts/retry-failed")
def api_retry_failed() -> dict[str, Any]:
    count = db.reset_failed_to_pending(worker.db_path)
    return {"reset": count}


@app.get("/api/contacts/export")
def api_export_contacts() -> StreamingResponse:
    contacts = db.list_contacts(worker.db_path)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "phone", "name", "status", "error_message", "updated_at"])
    for c in contacts:
        writer.writerow([c["id"], c["phone"], c["name"], c["status"], c["error_message"], c["updated_at"]])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=laporan_autochat.csv"},
    )


@app.post("/api/template/preview")
def api_preview_template(req: PreviewRequest) -> dict[str, str]:
    return {"rendered": render_template(req.template, req.variables)}


@app.post("/api/campaign/test-send")
def api_test_send(req: TestSendRequest) -> dict[str, Any]:
    phone = normalize_phone(req.phone)
    if not phone:
        raise HTTPException(status_code=400, detail="Nomor telepon uji coba tidak valid.")
    if not req.template.strip():
        raise HTTPException(status_code=400, detail="Template pesan tidak boleh kosong.")
    rendered = render_template(req.template, {"nomor": phone, **req.variables})
    try:
        worker.sender.send_message(
            device_serial=req.device_serial,
            wa_package=req.wa_package,
            phone=phone,
            text=rendered,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {"ok": True, "phone": phone, "rendered": rendered}


@app.post("/api/campaign/start")
def api_campaign_start(req: CampaignStartRequest) -> dict[str, Any]:
    templates = [t.strip() for t in req.templates if t and t.strip()]
    if not templates and req.template.strip():
        templates = [req.template.strip()]
    if not templates:
        raise HTTPException(status_code=400, detail="Minimal satu template pesan harus diisi.")
    try:
        worker.start(
            device_serial=req.device_serial,
            wa_package=req.wa_package,
            templates=templates,
            dry_run=req.dry_run,
            delay_min_sec=req.delay_min_sec,
            delay_max_sec=req.delay_max_sec,
            batch_size=req.batch_size,
            batch_pause_min=req.batch_pause_min,
        )
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"ok": True}


@app.post("/api/campaign/pause")
def api_campaign_pause() -> dict[str, Any]:
    worker.pause()
    return {"ok": True}


@app.post("/api/campaign/resume")
def api_campaign_resume() -> dict[str, Any]:
    worker.resume()
    return {"ok": True}


@app.post("/api/campaign/stop")
def api_campaign_stop() -> dict[str, Any]:
    worker.stop()
    return {"ok": True}


@app.get("/api/campaign/status")
def api_campaign_status() -> dict[str, Any]:
    return {"state": db.get_campaign_state(worker.db_path)}
