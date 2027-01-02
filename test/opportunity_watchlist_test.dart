import 'package:eventlink/models/opportunity_model.dart';
import 'package:eventlink/screens/opportunities/opportunity_list_screen.dart';
import 'package:eventlink/services/opportunity_service.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';

class FakeOpportunityService extends OpportunityService {
  FakeOpportunityService(this.opportunity);

  final OpportunityModel opportunity;
  final List<OpportunityWatchModel> watches = [];
  int nextId = 1;

  @override
  Future<OpportunityCatalogPage> lister({
    String? recherche,
    int offset = 0,
    int limit = 20,
  }) async {
    return OpportunityCatalogPage(
      items: [opportunity],
      limit: limit,
      offset: offset,
      hasMore: false,
    );
  }

  @override
  Future<List<OpportunityWatchModel>> mesSuivis() async => List.of(watches);

  @override
  Future<OpportunityWatchModel> suivre(OpportunityModel item) async {
    final watch = OpportunityWatchModel(
      id: 'watch-${nextId++}',
      sourceItemId: item.sourceItemId,
      sourceId: item.sourceId,
      createdAt: '2027-01-01T00:00:00+00:00',
      state: 'saved_waiting_for_monitoring',
      monitoringAvailable: false,
    );
    watches.add(watch);
    return watch;
  }

  @override
  Future<void> retirerSuivi(String watchId) async {
    watches.removeWhere((watch) => watch.id == watchId);
  }
}

OpportunityModel _opportunity() => OpportunityModel.fromJson({
  'source_item_id': 'catalog-item-1',
  'source_id': 'grants-gov',
  'external_id': '365001',
  'title': 'Bourse de recherche en intelligence artificielle',
  'agency': 'National Science Foundation',
  'publication_url': 'https://www.grants.gov/search-results-detail/365001',
  'metadata': {
    'applicant_types': ['Individuals'],
  },
  'attribution': 'Source Grants.gov',
});

void main() {
  test('OpportunityWatchModel keeps monitoring availability explicit', () {
    final watch = OpportunityWatchModel.fromJson({
      'id': 'watch-1',
      'source_item_id': 'catalog-item-1',
      'source_id': 'grants-gov',
      'created_at': '2027-01-01T00:00:00+00:00',
      'state': 'saved_waiting_for_monitoring',
      'monitoring_available': false,
    });

    expect(watch.sourceItemId, 'catalog-item-1');
    expect(watch.monitoringAvailable, isFalse);

    final active = OpportunityWatchModel.fromJson({
      'id': 'watch-2',
      'source_item_id': 'catalog-item-1',
      'source_id': 'grants-gov',
      'created_at': '2027-01-01T00:00:00+00:00',
      'state': 'monitoring_active',
      'monitoring_available': true,
    });
    expect(active.monitoringAvailable, isTrue);
  });

  testWidgets(
    'catalogue card can save and remove an opportunity follow request',
    (tester) async {
      tester.view.physicalSize = const Size(1280, 1400);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final service = FakeOpportunityService(_opportunity());
      await tester.pumpWidget(
        MaterialApp(home: OpportunityListScreen(service: service)),
      );
      await tester.pumpAndSettle();

      expect(find.text('Suivre'), findsOneWidget);
      await tester.tap(find.text('Suivre'));
      await tester.pumpAndSettle();

      expect(service.watches, hasLength(1));
      expect(find.text('Suivi activé'), findsOneWidget);
      expect(
        find.textContaining('activation de la surveillance en attente'),
        findsOneWidget,
      );

      await tester.tap(find.text('Suivi activé'));
      await tester.pumpAndSettle();

      expect(service.watches, isEmpty);
      expect(find.text('Suivre'), findsOneWidget);
    },
  );
}
