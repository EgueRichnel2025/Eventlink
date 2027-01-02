import 'package:eventlink/models/user_model.dart';
import 'package:eventlink/providers/auth_provider.dart';
import 'package:eventlink/services/api_exception.dart';
import 'package:eventlink/services/auth_service.dart';
import 'package:eventlink/services/storage_service.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

class _MemorySecureStorage extends FlutterSecureStorage {
  final Map<String, String> values = {};

  @override
  Future<String?> read({
    String? key,
    AndroidOptions? aOptions,
    AppleOptions? iOptions,
    LinuxOptions? lOptions,
    AppleOptions? mOptions,
    WindowsOptions? wOptions,
    WebOptions? webOptions,
  }) async =>
      values[key];

  @override
  Future<void> write({
    required String key,
    String? value,
    AndroidOptions? aOptions,
    AppleOptions? iOptions,
    LinuxOptions? lOptions,
    AppleOptions? mOptions,
    WindowsOptions? wOptions,
    WebOptions? webOptions,
  }) async {
    if (value == null) {
      values.remove(key);
    } else {
      values[key] = value;
    }
  }

  @override
  Future<void> delete({
    String? key,
    AndroidOptions? aOptions,
    AppleOptions? iOptions,
    LinuxOptions? lOptions,
    AppleOptions? mOptions,
    WindowsOptions? wOptions,
    WebOptions? webOptions,
  }) async {
    values.remove(key);
  }
}

class _FailingAuthService extends AuthService {
  _FailingAuthService({
    required StorageService storage,
    required this.failure,
  }) : super(storage: storage);

  final ApiException failure;
  bool deconnexionAppelee = false;

  @override
  Future<bool> aUneSessionLocale() async => true;

  @override
  Future<UserModel> monProfil() async => throw failure;

  @override
  Future<void> deconnexion() async {
    deconnexionAppelee = true;
    await super.deconnexion();
  }
}

void main() {
  group('AuthProvider - reprise de session au démarrage', () {
    late StorageService storage;
    late _MemorySecureStorage secureStorage;
    late UserModel user;

    setUp(() async {
      secureStorage = _MemorySecureStorage();
      storage = StorageService(storage: secureStorage);
      user = UserModel(
        id: 'user-123',
        prenom: 'Richnel',
        nom: 'EGUE',
        accountCode: 'EL-ABC234',
        email: 'richnel@example.com',
      );

      await storage.saveTokens(
        accessToken: 'access-token',
        refreshToken: 'refresh-token',
      );
      await storage.saveAccount(
        user: user,
        accessToken: 'access-token',
        refreshToken: 'refresh-token',
      );
    });

    test('une erreur réseau conserve et restaure la session locale', () async {
      final authService = _FailingAuthService(
        storage: storage,
        failure: ApiException('Serveur temporairement inaccessible'),
      );
      final provider = AuthProvider(
        authService: authService,
        storageService: storage,
      );

      await provider.verifierSessionAuDemarrage();

      expect(provider.estConnecte, isTrue);
      expect(provider.currentUser?.id, user.id);
      expect(await storage.getRefreshToken(), 'refresh-token');
      expect(authService.deconnexionAppelee, isFalse);

      provider.dispose();
    });

    test('une session réellement refusée est supprimée', () async {
      final authService = _FailingAuthService(
        storage: storage,
        failure: ApiException(
          'Session invalide',
          statusCode: 401,
        ),
      );
      final provider = AuthProvider(
        authService: authService,
        storageService: storage,
      );

      await provider.verifierSessionAuDemarrage();

      expect(provider.estConnecte, isFalse);
      expect(await storage.getAccessToken(), isNull);
      expect(await storage.getRefreshToken(), isNull);
      expect(authService.deconnexionAppelee, isTrue);

      provider.dispose();
    });
  });
}
