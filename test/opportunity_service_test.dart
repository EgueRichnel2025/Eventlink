import 'package:eventlink/models/opportunity_model.dart';
import 'package:eventlink/services/api_service.dart';
import 'package:eventlink/services/opportunity_service.dart';
import 'package:flutter_test/flutter_test.dart';

class FakeApiService extends ApiService {
  final List<Map<String, Object?>> posts = [];
  final List<String> gets = [];
  final List<String> deletes = [];
  dynamic getResponse = const [];
  dynamic postResponse;

  @override
  Future<dynamic> get(
    String path, {
    Map<String, dynamic>? query,
    bool auth = true,
  }) async {
    gets.add(path);
    return getResponse;
  }

  @override
  Future<dynamic> post(
    String path, {
    Object? body,
    Map<String, dynamic>? query,
    bool auth = true,
    Duration? timeout,
  }) async {
    posts.add({'path': path, 'body': body});
    return postResponse;
  }

  @override
  Future<dynamic> delete(
    String path, {
    Map<String, dynamic>? query,
    bool auth = true,
  }) async {
    deletes.add(path);
    return null;
  }
}

OpportunityModel _opportunity() => OpportunityModel.fromJson({
  'source_item_id': 'catalog-item-1',
  'source_id': 'grants-gov',
  'title': 'Bourse IA',
  'metadata': {},
});

void main() {
  test(
    'service sends only stable source identifiers when saving a follow',
    () async {
      final api = FakeApiService()
        ..postResponse = {
          'id': 'watch-1',
          'source_item_id': 'catalog-item-1',
          'source_id': 'grants-gov',
          'created_at': '2027-01-01T00:00:00+00:00',
          'state': 'saved_waiting_for_monitoring',
          'monitoring_available': false,
        };
      final service = OpportunityService(api: api);

      final saved = await service.suivre(_opportunity());

      expect(api.posts.single, {
        'path': '/opportunities/watchlist',
        'body': {'source_item_id': 'catalog-item-1', 'source_id': 'grants-gov'},
      });
      expect(saved.monitoringAvailable, isFalse);
    },
  );

  test('service loads and removes the authenticated user watchlist', () async {
    final api = FakeApiService()
      ..getResponse = [
        {
          'id': 'watch-1',
          'source_item_id': 'catalog-item-1',
          'source_id': 'grants-gov',
          'created_at': '2027-01-01T00:00:00+00:00',
          'state': 'saved_waiting_for_monitoring',
          'monitoring_available': false,
        },
      ];
    final service = OpportunityService(api: api);

    final watches = await service.mesSuivis();
    await service.retirerSuivi('watch-1');

    expect(api.gets, ['/opportunities/watchlist']);
    expect(watches.single.sourceItemId, 'catalog-item-1');
    expect(api.deletes, ['/opportunities/watchlist/watch-1']);
  });
}
