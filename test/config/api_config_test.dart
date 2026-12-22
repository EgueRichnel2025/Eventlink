import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:eventlink/config/api_config.dart';

void main() {
  test('uses a local API endpoint in browser builds', () {
    if (kIsWeb) {
      expect(ApiConfig.baseUrl, 'http://127.0.0.1:8000');
    }
  });

  test('uses the LAN endpoint only for Android development builds', () {
    if (!kIsWeb) {
      if (defaultTargetPlatform == TargetPlatform.android) {
        expect(ApiConfig.baseUrl, 'http://192.168.1.67:8000');
      } else {
        expect(ApiConfig.baseUrl, 'http://127.0.0.1:8000');
      }
    }
  });

  test('does not include a trailing slash in the default endpoint', () {
    expect(ApiConfig.baseUrl.endsWith('/'), isFalse);
  });
}
