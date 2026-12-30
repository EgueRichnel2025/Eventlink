import 'package:eventlink/models/opportunity_model.dart';
import 'package:eventlink/utils/opportunity_illustrations.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('OpportunityIllustrations', () {
    test('recognizes only the canonical official CYAC HTTPS host', () {
      expect(
        OpportunityIllustrations.matchesOfficialSourceUrl(
          'https://cyaclive.quiviveglobal.org/',
        ),
        isTrue,
      );
      expect(
        OpportunityIllustrations.matchesOfficialSourceUrl(
          'https://cyaclive.quiviveglobal.org/challenge/?source=eventlink',
        ),
        isTrue,
      );
      expect(
        OpportunityIllustrations.matchesOfficialSourceUrl(
          'http://cyaclive.quiviveglobal.org/',
        ),
        isFalse,
      );
      expect(
        OpportunityIllustrations.matchesOfficialSourceUrl(
          'https://cyaclive.quiviveglobal.org.example.com/',
        ),
        isFalse,
      );
      expect(
        OpportunityIllustrations.matchesOfficialSourceUrl(
          'https://quiviveglobal.org/',
        ),
        isFalse,
      );
      expect(
        OpportunityIllustrations.matchesOfficialSourceUrl(
          'https://www.grants.gov/search-results-detail/363481',
        ),
        isFalse,
      );
      expect(OpportunityIllustrations.matchesOfficialSourceUrl(null), isFalse);
    });

    test('does not publish the asset while its release gate is closed', () {
      expect(OpportunityIllustrations.cyacPublicationApproved, isFalse);
      expect(
        OpportunityIllustrations.assetForPublicationUrl(
          'https://cyaclive.quiviveglobal.org/',
        ),
        isNull,
      );
    });

    test('opportunity model exposes no image before publication approval', () {
      final opportunity = OpportunityModel.fromJson({
        'source_item_id': 'catalog:cyac-2027',
        'title': 'Continental Youth AI Challenge 2026–2027',
        'publication_url': 'https://cyaclive.quiviveglobal.org/',
        'metadata': {},
      });

      expect(opportunity.illustrationAsset, isNull);
    });
  });
}
