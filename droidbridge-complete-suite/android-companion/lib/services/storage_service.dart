import 'dart:io';
import 'dart:isolate';
import 'package:crclib/catalog.dart';

class StorageService {
  static const List<String> _whatsappRoots = [
    '/storage/emulated/0/Android/media/com.whatsapp/WhatsApp/Media',
    '/storage/emulated/0/WhatsApp/Media',
  ];

  Directory? resolveMediaRoot() {
    for (final path in _whatsappRoots) {
      final dir = Directory(path);
      if (dir.existsSync()) return dir;
    }
    return null;
  }

  Directory? resolveFolder(String folderId) {
    final root = resolveMediaRoot();
    if (root == null) return null;
    switch (folderId) {
      case 'images':
        return Directory('${root.path}/WhatsApp Images');
      case 'documents':
        return Directory('${root.path}/WhatsApp Documents');
      case 'videos':
        return Directory('${root.path}/WhatsApp Video');
      case 'sent':
        return Directory('${root.path}/WhatsApp Images/Sent');
      default:
        return Directory('${root.path}/WhatsApp Images');
    }
  }

  Future<Map<String, int>> countWhatsAppMedia() async {
    return Isolate.run(() {
      final folders = ['images', 'documents', 'videos', 'sent'];
      final counts = <String, int>{};
      for (final f in folders) {
        final dir = resolveFolder(f);
        if (dir != null && dir.existsSync()) {
          counts[f] = dir.listSync(followLinks: false).whereType<File>().length;
        } else {
          counts[f] = 0;
        }
      }
      return counts;
    });
  }

  Future<List<Map<String, dynamic>>> listFiles(String folderId) async {
    return Isolate.run(() {
      final dir = resolveFolder(folderId);
      if (dir == null || !dir.existsSync()) return [];
      final files = dir.listSync(followLinks: false).whereType<File>();
      final items = <Map<String, dynamic>>[];
      for (final file in files) {
        final stat = file.statSync();
        items.add({
          'name': file.uri.pathSegments.last,
          'android_path': file.path,
          'size_bytes': stat.size,
          'modified_epoch': stat.modified.millisecondsSinceEpoch ~/ 1000,
        });
      }
      items.sort((a, b) => (b['modified_epoch'] as int).compareTo(a['modified_epoch'] as int));
      return items;
    });
  }

  Future<String> computeFileCrc32(String path) async {
    return Isolate.run(() {
      final bytes = File(path).readAsBytesSync();
      final crc = Crc32().convert(bytes);
      return crc.toRadixString(16).toUpperCase().padStart(8, '0');
    });
  }
}
