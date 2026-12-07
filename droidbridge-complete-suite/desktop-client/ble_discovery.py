import asyncio
import zlib
from pathlib import Path
from typing import List, Tuple

try:
    from bleak import BleakClient, BleakScanner
except ImportError:
    BleakClient = None
    BleakScanner = None

DROIDBRIDGE_BLE_SERVICE_UUID = "7e57d004-2b97-4c11-9b14-9a0b44e01100"
DROIDBRIDGE_FILE_CHAR_UUID = "7e57d004-2b97-4c11-9b14-9a0b44e01101"


class BleFallbackManager:
    def is_available(self) -> bool:
        return BleakScanner is not None

    async def scan_peers(self, timeout_sec: float = 4.0) -> List[dict]:
        if not BleakScanner:
            return []
        devices = await BleakScanner.discover(timeout=timeout_sec)
        peers = []
        for dev in devices:
            uuids = dev.metadata.get("uuids", []) if hasattr(dev, "metadata") else []
            if DROIDBRIDGE_BLE_SERVICE_UUID in uuids or (dev.name and "DroidBridge" in dev.name):
                peers.append({"address": dev.address, "name": dev.name or "Android Peer"})
        return peers

    async def pull_rfcomm_file(self, android_path: str, dest_path: Path) -> Tuple[bool, str]:
        peers = await self.scan_peers()
        if not peers or not BleakClient:
            raise ConnectionError("No DroidBridge BLE peer found nearby")

        async with BleakClient(peers[0]["address"]) as client:
            await client.write_gatt_char(DROIDBRIDGE_FILE_CHAR_UUID, android_path.encode("utf-8"))
            payload = await client.read_gatt_char(DROIDBRIDGE_FILE_CHAR_UUID)
            dest_path.write_bytes(payload)
            crc = zlib.crc32(payload) & 0xFFFFFFFF
            return True, f"{crc:08X}"
