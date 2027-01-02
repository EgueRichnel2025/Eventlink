import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';

import '../config/theme.dart';
import '../services/api_service.dart';
import '../services/media_cache_service.dart';

/// Loads a private EventLink image with the current session.
/// Native devices keep a persistent local copy; Web loads authenticated bytes.
class CachedMediaImage extends StatefulWidget {
  final String imageUrl;
  final double? width;
  final double? height;
  final BoxFit fit;

  const CachedMediaImage({
    super.key,
    required this.imageUrl,
    this.width,
    this.height,
    this.fit = BoxFit.cover,
  });

  @override
  State<CachedMediaImage> createState() => _CachedMediaImageState();
}

class _CachedMediaImageState extends State<CachedMediaImage> {
  late Future<Object> _imageFuture;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void didUpdateWidget(covariant CachedMediaImage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.imageUrl != widget.imageUrl) {
      _load();
    }
  }

  void _load() {
    final uri = Uri.tryParse(widget.imageUrl);
    if (uri == null || !uri.hasScheme || !uri.hasAuthority) {
      _imageFuture = Future<Object>.error(
        const FormatException('Référence d’image invalide.'),
      );
    } else if (kIsWeb) {
      _imageFuture = ApiService().getBytes(uri);
    } else {
      _imageFuture = MediaCacheService.localCopyFor(widget.imageUrl);
    }
  }

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: widget.width,
      height: widget.height,
      child: FutureBuilder<Object>(
        future: _imageFuture,
        builder: (context, snapshot) {
          if (snapshot.hasData) {
            final image = kIsWeb
                ? Image.memory(
                    Uint8List.fromList(snapshot.data! as List<int>),
                    width: double.infinity,
                    height: double.infinity,
                    fit: widget.fit,
                    errorBuilder: (_, __, ___) => _unavailable(),
                  )
                : Image.file(
                    snapshot.data! as File,
                    width: double.infinity,
                    height: double.infinity,
                    fit: widget.fit,
                    errorBuilder: (_, __, ___) => _unavailable(),
                  );
            return image;
          }

          if (snapshot.hasError) return _unavailable();

          return Container(
            color: AppColors.surfaceMuted,
            alignment: Alignment.center,
            child: const SizedBox(
              width: 22,
              height: 22,
              child: CircularProgressIndicator(
                strokeWidth: 2,
                color: AppColors.primary,
              ),
            ),
          );
        },
      ),
    );
  }

  Widget _unavailable() {
    return Container(
      color: AppColors.surfaceMuted,
      alignment: Alignment.center,
      child: const Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(Icons.image_not_supported_outlined, color: Colors.grey),
          SizedBox(height: 6),
          Text(
            'Image indisponible',
            style: TextStyle(color: Colors.grey, fontSize: 12),
          ),
        ],
      ),
    );
  }
}
