import 'package:flutter/material.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:wakelock_plus/wakelock_plus.dart';

import 'screens/qr_scanner_screen.dart';
import 'services/storage_service.dart';
import 'services/transfer_server.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const DroidBridgeMobileApp());
}

class DroidBridgeMobileApp extends StatelessWidget {
  const DroidBridgeMobileApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'DroidBridge Companion',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        colorSchemeSeed: const Color(0xFF0F766E),
        scaffoldBackgroundColor: const Color(0xFFF8FAFC),
      ),
      home: const CompanionDashboard(),
    );
  }
}

class CompanionDashboard extends StatefulWidget {
  const CompanionDashboard({super.key});

  @override
  State<CompanionDashboard> createState() => _CompanionDashboardState();
}

class _CompanionDashboardState extends State<CompanionDashboard> {
  final StorageService _storage = StorageService();
  final TransferServer _server = TransferServer();

  bool _hasStorageAccess = false;
  bool _serverRunning = false;
  String _pairedHost = 'Not paired with PC';
  Map<String, int> _folderCounts = {};

  @override
  void initState() {
    super.initState();
    _checkPermissions();
  }

  Future<void> _checkPermissions() async {
    final manage = await Permission.manageExternalStorage.status;
    final photos = await Permission.photos.status;
    final granted = manage.isGranted || photos.isGranted;
    setState(() => _hasStorageAccess = granted);
    if (granted) {
      await _scanWhatsAppCounts();
    }
  }

  Future<void> _requestAllFilesAccess() async {
    final res = await Permission.manageExternalStorage.request();
    if (!res.isGranted) {
      await [Permission.photos, Permission.videos, Permission.storage].request();
    }
    await _checkPermissions();
  }

  Future<void> _scanWhatsAppCounts() async {
    final counts = await _storage.countWhatsAppMedia();
    if (mounted) {
      setState(() => _folderCounts = counts);
    }
  }

  Future<void> _toggleLocalServer() async {
    if (_serverRunning) {
      await _server.stop();
      await WakelockPlus.disable();
      setState(() => _serverRunning = false);
    } else {
      await _server.start(port: 8766);
      await WakelockPlus.enable();
      setState(() => _serverRunning = true);
    }
  }

  Future<void> _openQrScanner() async {
    final result = await Navigator.of(context).push<String>(
      MaterialPageRoute(builder: (_) => const QrScannerScreen()),
    );
    if (result != null && result.startsWith('droidbridge://pair')) {
      final uri = Uri.parse(result);
      final ip = uri.queryParameters['ip'] ?? 'unknown';
      final port = uri.queryParameters['port'] ?? '8765';
      final token = uri.queryParameters['token'] ?? '';
      _server.setSessionToken(token);
      if (!_serverRunning) {
        await _toggleLocalServer();
      }
      setState(() => _pairedHost = '$ip:$port');
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('DroidBridge Companion')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Card(
            child: ListTile(
              title: Text(_hasStorageAccess ? 'WhatsApp Storage Ready' : 'Storage Permission Required'),
              subtitle: Text(_hasStorageAccess
                  ? 'Android 11-15 Scoped Media & Legacy paths indexed'
                  : 'Grant All Files Access to browse WhatsApp Images & Documents'),
              trailing: FilledButton(
                onPressed: _hasStorageAccess ? _scanWhatsAppCounts : _requestAllFilesAccess,
                child: Text(_hasStorageAccess ? 'Rescan' : 'Grant'),
              ),
            ),
          ),
          const SizedBox(height: 12),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Wi-Fi LAN File Server', style: Theme.of(context).textTheme.titleMedium),
                  const SizedBox(height: 6),
                  Text('Paired PC: $_pairedHost'),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      FilledButton.icon(
                        onPressed: _openQrScanner,
                        icon: const Icon(Icons.qr_code_scanner),
                        label: const Text('Scan PC QR'),
                      ),
                      const SizedBox(width: 12),
                      OutlinedButton(
                        onPressed: _toggleLocalServer,
                        child: Text(_serverRunning ? 'Stop Server' : 'Start Server'),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          ..._folderCounts.entries.map((entry) => Card(
                child: ListTile(
                  title: Text(entry.key),
                  trailing: Text('${entry.value} files',
                      style: const TextStyle(fontWeight: FontWeight.w600)),
                ),
              )),
        ],
      ),
    );
  }
}
