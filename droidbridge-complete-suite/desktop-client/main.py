import asyncio
import json
import os
import threading
import time
from pathlib import Path
from typing import List, Optional

import uvicorn
import webview
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from adb_engine import AdbEngine, WhatsAppPaths
from ble_discovery import BleFallbackManager
from thumb_worker import ThumbnailWorker
from wifi_server import WifiLanManager

APP_DIR = Path(__file__).resolve().parent
LEDGER_PATH = Path.home() / ".droidbridge" / "transfer_ledger.json"
LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="DroidBridge Desktop Engine", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

adb_engine = AdbEngine()
thumb_worker = ThumbnailWorker(adb_engine=adb_engine)
wifi_manager = WifiLanManager()
ble_manager = BleFallbackManager()


class TransferRequest(BaseModel):
    files: List[dict]
    protocol: str = "adb_usb"  # adb_usb | wifi_lan | ble_fallback
    target_dir: str
    move_and_free_space: bool = False


class TransferStateStore:
    def __init__(self, ledger_path: Path):
        self.ledger_path = ledger_path
        self._lock = threading.Lock()
        self.jobs: dict = self._load()

    def _load(self) -> dict:
        if self.ledger_path.exists():
            try:
                return json.loads(self.ledger_path.read_text(encoding="utf-8"))
            except Exception:
                return {}
        return {}

    def save(self) -> None:
        with self._lock:
            self.ledger_path.write_text(
                json.dumps(self.jobs, indent=2), encoding="utf-8"
            )

    def upsert(self, job_id: str, payload: dict) -> None:
        with self._lock:
            self.jobs[job_id] = payload
        self.save()


ledger = TransferStateStore(LEDGER_PATH)


@app.get("/api/device/status")
def get_device_status():
    devices = adb_engine.list_devices()
    wifi_info = wifi_manager.get_pairing_payload()
    return {
        "adb_devices": devices,
        "wifi_pairing": wifi_info,
        "ble_ready": ble_manager.is_available(),
    }


@app.get("/api/whatsapp/list")
def list_whatsapp_media(
    folder: str = Query("images", pattern="^(images|documents|videos|sent)$"),
    scope: str = Query("scoped", pattern="^(scoped|legacy)$"),
    serial: Optional[str] = None,
):
    target_dir = WhatsAppPaths.resolve_folder(folder, legacy=(scope == "legacy"))
    entries = adb_engine.fast_list_directory(target_dir, serial=serial)
    return {"folder": folder, "android_path": target_dir, "count": len(entries), "items": entries}


@app.get("/api/thumbnail")
def get_thumbnail(path: str, serial: Optional[str] = None):
    thumb_bytes = thumb_worker.get_or_create_thumbnail(path, serial=serial)
    if not thumb_bytes:
        raise HTTPException(status_code=404, detail="Thumbnail unavailable")
    return Response(content=thumb_bytes, media_type="image/webp")


@app.post("/api/transfers/start")
async def start_transfer(req: TransferRequest):
    target_root = Path(req.target_dir).expanduser().resolve()
    target_root.mkdir(parents=True, exist_ok=True)
    created_jobs = []

    for item in req.files:
        job_id = f"tx_{int(time.time() * 1000)}_{item['name']}"
        dest_file = target_root / item["name"]
        existing_offset = dest_file.stat().st_size if dest_file.exists() else 0
        job = {
            "id": job_id,
            "name": item["name"],
            "android_path": item["android_path"],
            "dest_path": str(dest_file),
            "total_bytes": int(item["size_bytes"]),
            "transferred_bytes": existing_offset,
            "protocol": req.protocol,
            "move_and_free_space": req.move_and_free_space,
            "status": "queued",
            "crc32_verified": False,
        }
        ledger.upsert(job_id, job)
        created_jobs.append(job)
        asyncio.create_task(_execute_resumable_job(job_id))

    return {"started": len(created_jobs), "jobs": created_jobs}


async def _execute_resumable_job(job_id: str) -> None:
    job = ledger.jobs[job_id]
    job["status"] = "transferring"
    ledger.save()

    def on_progress(bytes_written: int, speed_mbps: float):
        job["transferred_bytes"] = bytes_written
        job["speed_mbps"] = round(speed_mbps, 2)
        ledger.save()

    try:
        if job["protocol"] == "adb_usb":
            verified, crc_hex = await asyncio.to_thread(
                adb_engine.pull_resumable_with_crc32,
                job["android_path"],
                Path(job["dest_path"]),
                job["transferred_bytes"],
                on_progress,
            )
        elif job["protocol"] == "wifi_lan":
            verified, crc_hex = await wifi_manager.pull_http_range(
                job["android_path"],
                Path(job["dest_path"]),
                job["transferred_bytes"],
                on_progress,
            )
        else:
            verified, crc_hex = await ble_manager.pull_rfcomm_file(
                job["android_path"], Path(job["dest_path"])
            )

        job["crc32_verified"] = verified
        job["crc32_hex"] = crc_hex
        job["status"] = "verified" if verified else "checksum_mismatch"
        if verified and job["move_and_free_space"]:
            await asyncio.to_thread(adb_engine.delete_remote_file, job["android_path"])
        ledger.save()
    except Exception as exc:
        job["status"] = "paused_disconnect"
        job["error"] = str(exc)
        ledger.save()


@app.get("/api/transfers")
def get_transfers():
    return {"jobs": list(ledger.jobs.values())}


@app.post("/api/transfers/{job_id}/resume")
async def resume_transfer(job_id: str):
    if job_id not in ledger.jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    asyncio.create_task(_execute_resumable_job(job_id))
    return {"resumed": job_id}


ui_dir = APP_DIR / "ui"
if ui_dir.exists():
    app.mount("/", StaticFiles(directory=str(ui_dir), html=True), name="ui")


def run_api_server(port: int = 8765) -> None:
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    wifi_manager.start_mdns_advertisement(port=8765)
    server_thread = threading.Thread(target=run_api_server, args=(8765,), daemon=True)
    server_thread.start()

    window = webview.create_window(
        "DroidBridge — WhatsApp Media Explorer",
        "http://127.0.0.1:8765",
        width=1280,
        height=820,
        min_size=(960, 640),
    )
    webview.start()
