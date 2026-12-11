import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:path_provider/path_provider.dart';

import 'api_service.dart';

/// Keeps received conversation photos on the device, outside MongoDB.
///
/// MongoDB stores only the media URL and metadata. The original file lives in
/// the backend media directory so other members can download it; each device
/// then keeps its own persistent copy in the app documents directory.
class MediaCacheService {
  MediaCacheService._();

  static final Map<String, Future<File>> _downloads = {};
  static final ApiService _api = ApiService();

  static Future<File> localCopyFor(String url) async {
    final existing = _downloads[url];
    if (existing != null) return existing;

    final pending = _download(url);
    _downloads[url] = pending;
    try {
      return await pending;
    } finally {
      _downloads.remove(url);
    }
  }

  static Future<File> _download(String url) async {
    final uri = Uri.tryParse(url);
    if (uri == null || !uri.hasScheme || !uri.hasAuthority) {
      throw const FormatException('Référence de photo invalide.');
    }

    final documents = await getApplicationDocumentsDirectory();
    final directory = Directory('${documents.path}/eventlink_media');
    await directory.create(recursive: true);

    final extension = _safeExtension(uri.path);
    final filename = '${sha256.convert(utf8.encode(url))}$extension';
    final destination = File('${directory.path}/$filename');

    if (await destination.exists() && await destination.length() > 0) {
      return destination;
    }

    final bytes = await _api.getBytes(uri);
    if (bytes.isEmpty) {
      throw HttpException(
        'Le serveur a renvoyé une photo vide.',
        uri: uri,
      );
    }

    final temporary = File('${destination.path}.part');
    await temporary.writeAsBytes(bytes, flush: true);
    if (await destination.exists()) {
      await destination.delete();
    }
    return temporary.rename(destination.path);
  }

  static String _safeExtension(String path) {
    final dot = path.lastIndexOf('.');
    if (dot < 0) return '.img';
    final extension = path.substring(dot).toLowerCase();
    return const {'.jpg', '.jpeg', '.png', '.webp'}.contains(extension)
        ? extension
        : '.img';
  }
}
