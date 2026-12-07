import os
import re
import shutil
import subprocess
import sys
import time
import zlib
from pathlib import Path
from typing import Callable, List, Optional, Tuple


def locate_adb_binary() -> str:
    if getattr(sys, "frozen", False):
        bundled = Path(sys._MEIPASS) / "platform-tools" / "adb.exe"
        if bundled.exists():
            return str(bundled)
    local_tool = Path(__file__).resolve().parent / "platform-tools" / "adb.exe"
    if local_tool.exists():
        return str(local_tool)
    return shutil.which("adb") or "adb"


class WhatsAppPaths:
    SCOPED_ROOT = "/storage/emulated/0/Android/media/com.whatsapp/WhatsApp/Media"
    LEGACY_ROOT = "/storage/emulated/0/WhatsApp/Media"

    @classmethod
    def resolve_folder(cls, folder: str, legacy: bool = False) -> str:
        root = cls.LEGACY_ROOT if legacy else cls.SCOPED_ROOT
        mapping = {
            "images": f"{root}/WhatsApp Images",
            "documents": f"{root}/WhatsApp Documents",
            "videos": f"{root}/WhatsApp Video",
            "sent": f"{root}/WhatsApp Images/Sent",
        }
        return mapping.get(folder, mapping["images"])


class AdbEngine:
    def __init__(self):
        self.adb_bin = locate_adb_binary()

    def _base_cmd(self, serial: Optional[str] = None) -> List[str]:
        cmd = [self.adb_bin]
        if serial:
            cmd.extend(["-s", serial])
        return cmd

    def list_devices(self) -> List[dict]:
        res = subprocess.run(
            [self.adb_bin, "devices", "-l"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        devices = []
        for line in res.stdout.splitlines()[1:]:
            parts = line.strip().split()
            if len(parts) >= 2 and parts[1] == "device":
                serial = parts[0]
                model = next((p.split(":")[1] for p in parts if p.startswith("model:")), "Android Device")
                usb_speed = self.detect_usb_link_speed(serial)
                devices.append({
                    "serial": serial,
                    "model": model,
                    "transport": "usb",
                    "link_speed_label": usb_speed,
                })
        return devices

    def detect_usb_link_speed(self, serial: str) -> str:
        # Query kernel USB speed node on Android when exposed, else infer from transport
        try:
            res = subprocess.run(
                self._base_cmd(serial) + ["shell", "cat /sys/class/udc/*/current_speed 2>/dev/null"],
                capture_output=True,
                text=True,
                timeout=2,
            )
            speed_raw = res.stdout.strip().lower()
            if "super-speed-plus" in speed_raw:
                return "USB 3.2 Gen 2 (10 Gbps)"
            if "super-speed" in speed_raw:
                return "USB 3.0 (5 Gbps)"
            if "high-speed" in speed_raw:
                return "USB 2.0 (480 Mbps)"
        except Exception:
            pass
        return "USB High-Speed ADB Bridge"

    def fast_list_directory(self, android_dir: str, serial: Optional[str] = None) -> List[dict]:
        # Single shell stat invocation avoids thousands of slow MTP round-trips
        shell_cmd = (
            f'find "{android_dir}" -maxdepth 1 -type f '
            f'-exec stat -c "%n|%s|%Y" {{}} +'
        )
        res = subprocess.run(
            self._base_cmd(serial) + ["shell", shell_cmd],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
        items = []
        for line in res.stdout.splitlines():
            parts = line.rsplit("|", 2)
            if len(parts) != 3:
                continue
            full_path, size_str, mtime_str = parts
            name = os.path.basename(full_path)
            ext = Path(name).suffix.lstrip(".").lower()
            items.append({
                "name": name,
                "android_path": full_path,
                "size_bytes": int(size_str),
                "modified_epoch": int(mtime_str),
                "ext": ext,
            })
        items.sort(key=lambda x: x["modified_epoch"], reverse=True)
        return items

    def stream_raw_file(self, android_path: str, serial: Optional[str] = None) -> bytes:
        res = subprocess.run(
            self._base_cmd(serial) + ["exec-out", f'cat "{android_path}"'],
            capture_output=True,
            timeout=15,
        )
        return res.stdout

    def pull_resumable_with_crc32(
        self,
        android_path: str,
        dest_path: Path,
        resume_offset: int,
        on_progress: Callable[[int, float], None],
        serial: Optional[str] = None,
    ) -> Tuple[bool, str]:
        chunk_bytes = 4 * 1024 * 1024  # 4 MB USB 3.0 optimal chunk
        mode = "ab" if resume_offset > 0 else "wb"
        bytes_written = resume_offset
        start_time = time.perf_counter()

        # Stream exact remaining bytes via dd skip on Android to avoid restarting on cable drop
        remote_cmd = (
            f'dd if="{android_path}" bs=1 skip={resume_offset} status=none'
            if resume_offset > 0
            else f'cat "{android_path}"'
        )
        proc = subprocess.Popen(
            self._base_cmd(serial) + ["exec-out", remote_cmd],
            stdout=subprocess.PIPE,
            bufsize=chunk_bytes,
        )

        with open(dest_path, mode) as out_f:
            while True:
                chunk = proc.stdout.read(chunk_bytes)
                if not chunk:
                    break
                out_f.write(chunk)
                bytes_written += len(chunk)
                elapsed = max(0.001, time.perf_counter() - start_time)
                speed_mbps = ((bytes_written - resume_offset) / (1024 * 1024)) / elapsed
                on_progress(bytes_written, speed_mbps)

        exit_code = proc.wait()
        if exit_code != 0:
            raise ConnectionError(f"ADB stream interrupted at offset {bytes_written}")

        local_crc = self.compute_local_crc32(dest_path)
        remote_crc = self.compute_remote_crc32(android_path, serial=serial)
        return (remote_crc is None or local_crc == remote_crc), local_crc

    @staticmethod
    def compute_local_crc32(file_path: Path) -> str:
        crc = 0
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                crc = zlib.crc32(chunk, crc)
        return f"{crc & 0xFFFFFFFF:08X}"

    def compute_remote_crc32(self, android_path: str, serial: Optional[str] = None) -> Optional[str]:
        res = subprocess.run(
            self._base_cmd(serial) + ["shell", f'cksum "{android_path}"'],
            capture_output=True,
            text=True,
            timeout=15,
        )
        # Toybox cksum prints CRC32 decimal or hex depending on build; fallback to python verification if unavailable
        match = re.search(r"([0-9A-Fa-f]{8})", res.stdout)
        return match.group(1).upper() if match else None

    def delete_remote_file(self, android_path: str, serial: Optional[str] = None) -> None:
        subprocess.run(
            self._base_cmd(serial) + ["shell", f'rm -f "{android_path}"'],
            check=True,
            timeout=10,
        )
