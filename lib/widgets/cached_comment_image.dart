import 'dart:io';

import 'package:material_ui/material_ui.dart';

import '../config/theme.dart';
import '../services/media_cache_service.dart';

/// Downloads a shared photo once, stores it on this device, then renders the
/// local copy on subsequent visits (including while offline).
class CachedCommentImage extends StatefulWidget {
  final String imageUrl;
  final double width;
  final double height;

  const CachedCommentImage({
    super.key,
    required this.imageUrl,
    this.width = 240,
    this.height = 210,
  });

  @override
  State<CachedCommentImage> createState() => _CachedCommentImageState();
}

class _CachedCommentImageState extends State<CachedCommentImage> {
  late Future<File> _localImage;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void didUpdateWidget(covariant CachedCommentImage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.imageUrl != widget.imageUrl) {
      _load();
    }
  }

  void _load() {
    _localImage = MediaCacheService.localCopyFor(widget.imageUrl);
  }

  @override
  Widget build(BuildContext context) {
    return ClipRRect(
      borderRadius: BorderRadius.circular(12),
      child: SizedBox(
        width: widget.width,
        height: widget.height,
        child: FutureBuilder<File>(
          future: _localImage,
          builder: (context, snapshot) {
            if (snapshot.hasData) {
              return Image.file(
                snapshot.data!,
                width: widget.width,
                height: widget.height,
                fit: BoxFit.cover,
                errorBuilder: (_, __, ___) => _unavailable(),
              );
            }

            if (snapshot.hasError) {
              return Image.network(
                widget.imageUrl,
                width: widget.width,
                height: widget.height,
                fit: BoxFit.cover,
                errorBuilder: (_, __, ___) => _unavailable(),
              );
            }

            return Container(
              color: AppColors.primarySurface,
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
      ),
    );
  }

  Widget _unavailable() {
    return Container(
      color: AppColors.primarySurface,
      alignment: Alignment.center,
      child: const Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(Icons.broken_image_outlined, color: AppColors.primaryDark),
          SizedBox(height: 4),
          Text(
            'Photo indisponible',
            style: TextStyle(color: AppColors.primaryDark, fontSize: 11),
          ),
        ],
      ),
    );
  }
}
