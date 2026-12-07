# DroidBridge — High-Speed PC-to-Mobile WhatsApp Media Explorer & Transfer Suite

DroidBridge eliminates slow Windows MTP browsing and Explorer freezes when handling 50,000+ WhatsApp Images, Documents, and Videos on low-end PCs.

## 1. System Architecture & Multi-Protocol Transport

```
+-----------------------------------------------------------------------+
|  PC DESKTOP CLIENT (Python FastAPI + PyWebView · <45 MB RAM)          |
|  +------------------+   +-------------------+   +------------------+  |
|  | Virtualized UI   |   | Thumb Worker Pool |   | Transfer Ledger  |  |
|  | (60 FPS DOM)     |<->| (150px WebP LRU)  |<->| (Byte Offset +   |  |
|  +------------------+   +-------------------+   |  CRC32 Verify)   |  |
|           |                      |              +------------------+  |
|           v                      v                       |            |
|  +------------------+   +-------------------+   +------------------+  |
|  | USB ADB Engine   |   | Wi-Fi LAN Puller  |   | BLE Fallback     |  |
|  | (adb exec-out /  |   | (mDNS + QR Token +|   | (GATT Handshake/ |  |
|  |  dd skip resume) |   |  HTTP Range 206)  |   |  Small Docs)     |  |
|  +--------+---------+   +---------+---------+   +--------+---------+  |
+-----------|-----------------------|----------------------|------------+
            | USB 2.0 / 3.0         | 5GHz / Wi-Fi 6       | BLE / RFCOMM
            v                       v                      v
+-----------------------------------------------------------------------+
|  ANDROID COMPANION APP (Flutter · Android 11-15 Scoped Storage)       |
|  +-----------------------------------------------------------------+  |
|  | StorageService (Isolate indexer: Android/media/com.whatsapp/...) |  |
|  +-----------------------------------------------------------------+  |
|  | Shelf HTTP Range Server (Port 8766) + NSD mDNS + QR Scanner      |  |
|  +-----------------------------------------------------------------+  |
+-----------------------------------------------------------------------+
```

## 2. Zero-Local-Setup Cloud Build (Download .exe & .apk Directly)

If you do not want to install Python, Flutter, or Android Studio on your PC:
1. Push this extracted folder to a GitHub repository.
2. Open the **Actions** tab and run **Build DroidBridge Installers** (or push to `main`).
3. Download `DroidBridge-Windows-x64.exe` and `DroidBridge-Android-APK` directly from the workflow **Artifacts** (~4 minutes).

## 3. Building Locally on Windows (`DroidBridge.exe`)

### Prerequisites
- Python 3.11+ installed on Windows
- `pip` available in PATH

### One-Click Build
```bat
cd desktop-client
build_pc_exe.bat
```
Output binary: `desktop-client/dist/DroidBridge.exe` (includes bundled `adb.exe`).

## 4. Building Locally for Android (`.apk`)

### Prerequisites
- Flutter SDK 3.22+ and Android SDK (API 34/35)

### One-Click Build
```bat
cd android-companion
build_android_apk.bat
```
Output binary: `android-companion/build/app/outputs/flutter-apk/app-arm64-v8a-release.apk`

## 5. Enabling USB Debugging for Maximum USB 3.0 Speed (No Companion Needed)
1. On Android: **Settings -> About Phone -> Tap Build Number 7 times**.
2. Open **Developer Options -> Enable USB Debugging**.
3. Connect USB-C or USB-A cable and tap **Allow USB Debugging** on the prompt.
4. Launch `DroidBridge.exe` — WhatsApp folders load immediately via direct `adb exec-out` streaming.
