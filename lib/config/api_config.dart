import 'package:flutter/foundation.dart'
    show TargetPlatform, defaultTargetPlatform, kIsWeb;

/// Configuration de connexion à l'API EventLink.
///
/// En développement local :
/// - Web / iOS simulator / desktop -> http://127.0.0.1:8000
/// - Android (configuration réseau locale du projet) -> http://192.168.1.67:8000
/// - Appareil physique iOS ou autre réseau -> définir l'hôte via API_BASE_URL.
///
/// En production, définir cette valeur via `--dart-define=API_BASE_URL=...`.
class ApiConfig {
  ApiConfig._();

  static const String _configuredBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
  );

  static final String baseUrl = _configuredBaseUrl.isNotEmpty
      ? _configuredBaseUrl
      : !kIsWeb && defaultTargetPlatform == TargetPlatform.android
      ? 'http://192.168.1.67:8000'
      : 'http://127.0.0.1:8000';

  static const Duration timeout = Duration(seconds: 15);
}
