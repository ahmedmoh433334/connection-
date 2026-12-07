import hashlib
import io
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional

from PIL import Image, ImageOps


class ThumbnailWorker:
    def __init__(self, adb_engine, max_workers: int = 4, thumb_size: int = 150):
        self.adb_engine = adb_engine
        self.executor = ThreadPoolExecutor(max_workers=max_workers)
        self.thumb_size = thumb_size
        self.cache_dir = Path.home() / ".droidbridge" / "thumbs"
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _cache_key(self, android_path: str) -> Path:
        digest = hashlib.sha1(android_path.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.webp"

    def get_or_create_thumbnail(self, android_path: str, serial: Optional[str] = None) -> Optional[bytes]:
        cache_file = self._cache_key(android_path)
        if cache_file.exists():
            return cache_file.read_bytes()

        future = self.executor.submit(self._build_thumbnail, android_path, cache_file, serial)
        return future.result(timeout=12)

    def _build_thumbnail(self, android_path: str, cache_file: Path, serial: Optional[str]) -> Optional[bytes]:
        raw = self.adb_engine.stream_raw_file(android_path, serial=serial)
        if not raw:
            return None

        with Image.open(io.BytesIO(raw)) as img:
            img = ImageOps.exif_transpose(img)
            img.thumbnail((self.thumb_size, self.thumb_size), Image.Resampling.BILINEAR)
            out = io.BytesIO()
            img.save(out, format="WEBP", quality=72, method=3)
            webp_bytes = out.getvalue()
            cache_file.write_bytes(webp_bytes)
            return webp_bytes
