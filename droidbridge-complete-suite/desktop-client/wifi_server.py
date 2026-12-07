import secrets
import socket
import time
import urllib.request
import zlib
from pathlib import Path
from typing import Callable, Optional, Tuple

from zeroconf import ServiceInfo, Zeroconf


def get_local_lan_ip() -> str:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        return sock.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        sock.close()


class WifiLanManager:
    def __init__(self):
        self.token = secrets.token_urlsafe(16)
        self.phone_endpoint: Optional[str] = None
        self.zeroconf: Optional[Zeroconf] = None
        self.service_info: Optional[ServiceInfo] = None

    def start_mdns_advertisement(self, port: int = 8765) -> None:
        local_ip = get_local_lan_ip()
        self.zeroconf = Zeroconf()
        self.service_info = ServiceInfo(
            "_droidbridge._tcp.local.",
            f"DroidBridge-{socket.gethostname()}._droidbridge._tcp.local.",
            addresses=[socket.inet_aton(local_ip)],
            port=port,
            properties={"token": self.token, "v": "1"},
        )
        self.zeroconf.register_service(self.service_info)

    def get_pairing_payload(self, port: int = 8765) -> dict:
        ip = get_local_lan_ip()
        uri = f"droidbridge://pair?ip={ip}&port={port}&token={self.token}"
        return {"ip": ip, "port": port, "token": self.token, "qr_uri": uri}

    async def pull_http_range(
        self,
        android_path: str,
        dest_path: Path,
        resume_offset: int,
        on_progress: Callable[[int, float], None],
    ) -> Tuple[bool, str]:
        if not self.phone_endpoint:
            raise ConnectionError("Phone companion endpoint not paired over Wi-Fi")

        url = f"{self.phone_endpoint}/api/pull?path={android_path}"
        req = urllib.request.Request(url)
        req.add_header("Authorization", f"Bearer {self.token}")
        if resume_offset > 0:
            req.add_header("Range", f"bytes={resume_offset}-")

        chunk_size = 2 * 1024 * 1024
        bytes_written = resume_offset
        start_time = time.perf_counter()
        mode = "ab" if resume_offset > 0 else "wb"

        with urllib.request.urlopen(req, timeout=30) as resp, open(dest_path, mode) as out_f:
            while True:
                chunk = resp.read(chunk_size)
                if not chunk:
                    break
                out_f.write(chunk)
                bytes_written += len(chunk)
                elapsed = max(0.001, time.perf_counter() - start_time)
                speed_mbps = ((bytes_written - resume_offset) / (1024 * 1024)) / elapsed
                on_progress(bytes_written, speed_mbps)

        crc = 0
        with open(dest_path, "rb") as f:
            for block in iter(lambda: f.read(1024 * 1024), b""):
                crc = zlib.crc32(block, crc)
        return True, f"{crc & 0xFFFFFFFF:08X}"
