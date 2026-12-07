import 'dart:convert';
import 'dart:io';

import 'package:flutter_image_compress/flutter_image_compress.dart';
import 'package:nsd/nsd.dart' as nsd;
import 'package:shelf/shelf.dart';
import 'package:shelf/shelf_io.dart' as shelf_io;
import 'package:shelf_router/shelf_router.dart';

import 'storage_service.dart';

class TransferServer {
  final StorageService _storage = StorageService();
  HttpServer? _httpServer;
  nsd.Registration? _mdnsReg;
  String _sessionToken = '';

  void setSessionToken(String token) {
    _sessionToken = token;
  }

  Future<void> start({int port = 8766}) async {
    final router = Router()
      ..get('/api/list', _handleList)
      ..get('/api/thumb', _handleThumb)
      ..get('/api/pull', _handlePullRange)
      ..delete('/api/file', _handleDelete);

    final handler = const Pipeline()
        .addMiddleware(_authMiddleware)
        .addHandler(router.call);

    _httpServer = await shelf_io.serve(handler, InternetAddress.anyIPv4, port);
    _mdnsReg = await nsd.register(
      nsd.Service(name: 'DroidBridge-Android', type: '_droidbridge._tcp', port: port),
    );
  }

  Future<void> stop() async {
    if (_mdnsReg != null) {
      await nsd.unregister(_mdnsReg!);
      _mdnsReg = null;
    }
    await _httpServer?.close(force: true);
    _httpServer = null;
  }

  Middleware get _authMiddleware => (Handler innerHandler) {
        return (Request request) {
          if (_sessionToken.isNotEmpty) {
            final auth = request.headers['authorization'] ?? '';
            if (auth != 'Bearer $_sessionToken') {
              return Response.forbidden('Invalid pairing token');
            }
          }
          return innerHandler(request);
        };
      };

  Future<Response> _handleList(Request request) async {
    final folder = request.url.queryParameters['folder'] ?? 'images';
    final files = await _storage.listFiles(folder);
    return Response.ok(
      jsonEncode({'folder': folder, 'items': files}),
      headers: {'Content-Type': 'application/json'},
    );
  }

  Future<Response> _handleThumb(Request request) async {
    final path = request.url.queryParameters['path'];
    if (path == null || !File(path).existsSync()) {
      return Response.notFound('File missing');
    }
    final compressed = await FlutterImageCompress.compressWithFile(
      path,
      minWidth: 150,
      minHeight: 150,
      quality: 70,
      format: CompressFormat.webp,
    );
    if (compressed == null) {
      return Response.internalServerError(body: 'Thumbnail compression failed');
    }
    return Response.ok(compressed, headers: {'Content-Type': 'image/webp'});
  }

  Future<Response> _handlePullRange(Request request) async {
    final path = request.url.queryParameters['path'];
    if (path == null) return Response.badRequest(body: 'Missing path');
    final file = File(path);
    if (!file.existsSync()) return Response.notFound('File missing');

    final totalLength = await file.length();
    final rangeHeader = request.headers['range'];
    int startOffset = 0;

    if (rangeHeader != null && rangeHeader.startsWith('bytes=')) {
      final rawStart = rangeHeader.replaceFirst('bytes=', '').split('-').first;
      startOffset = int.tryParse(rawStart) ?? 0;
    }

    final stream = file.openRead(startOffset, totalLength);
    final statusCode = startOffset > 0 ? 206 : 200;
    return Response(
      statusCode,
      body: stream,
      headers: {
        'Content-Type': 'application/octet-stream',
        'Content-Length': '${totalLength - startOffset}',
        'Accept-Ranges': 'bytes',
      },
    );
  }

  Future<Response> _handleDelete(Request request) async {
    final path = request.url.queryParameters['path'];
    if (path == null) return Response.badRequest(body: 'Missing path');
    final file = File(path);
    if (file.existsSync()) {
      await file.delete();
    }
    return Response.ok(jsonEncode({'deleted': path}));
  }
}
