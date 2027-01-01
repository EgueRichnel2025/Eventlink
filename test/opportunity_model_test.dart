import 'package:flutter_test/flutter_test.dart';
import 'package:eventlink/models/opportunity_model.dart';

void main() {
  group('OpportunityModel', () {
    test('reads Grants.gov metadata without inferring missing eligibility', () {
      final opportunity = OpportunityModel.fromJson({
        'source_item_id': '01a29233-74a7-7608-9f93-3483853fa4d5',
        'source_id': '01a29239-ab13-711b-80ca-3e70db600b5a',
        'external_id': '365001',
        'title': 'AI research opportunity',
        'agency': 'National Science Foundation',
        'publication_url':
            'https://www.grants.gov/search-results-detail/365001',
        'published_at': '2026-12-01',
        'source_updated_at': '2026-12-03',
        'retrieved_at': '2026-12-20T08:35:00Z',
        'metadata': {
          'applicant_types': ['Individuals'],
          'eligibility_text': 'Foreign applicants may apply.',
          'close_date': '02/15/2027',
          'funding_categories': ['Science and Technology'],
          'award_floor': r'$10,000',
          'award_ceiling': r'$100,000',
        },
        'classification': {
          'classifier_version': '1.0.0',
          'opportunity_type': 'SCHOLARSHIP',
          'target_audience': 'INDIVIDUALS',
          'audience_segments': ['INDIVIDUALS', 'STUDENTS'],
          'student_relevance': 'DIRECT',
          'student_relevance_score': 90,
          'international_individual_eligibility': 'EXPLICITLY_ALLOWED',
          'international_organization_eligibility': 'NOT_STATED',
          'foreign_components_allowed': null,
          'funding_coverage': 'FULLY_FUNDED_EXPLICIT',
          'confidence': 'HIGH',
          'evidence': [
            {
              'field': 'applicant_types',
              'explanation': 'The source lists individual applicants.',
            },
          ],
        },
        'attribution': 'This product uses the Grants.gov API but is not endorsed or certified by the U.S. Department of Health and Human Services.',
      });

      expect(opportunity.titreAffiche, 'AI research opportunity');
      expect(opportunity.agency, 'National Science Foundation');
      expect(opportunity.externalId, '365001');
      expect(opportunity.sourceId, '01a29239-ab13-711b-80ca-3e70db600b5a');
      expect(opportunity.dateLimite, '02/15/2027');
      expect(opportunity.typesCandidats, ['Individuals']);
      expect(opportunity.eligibilite, 'Foreign applicants may apply.');
      expect(opportunity.montantMinimum, r'$10,000');
      expect(opportunity.montantMaximum, r'$100,000');
      expect(opportunity.publicationUrl, contains('grants.gov'));
      expect(opportunity.attribution, contains('not endorsed or certified'));
      expect(opportunity.classification.opportunityTypeLabel, 'Bourse');
      expect(
        opportunity.classification.targetAudienceLabel,
        'Candidats individuels',
      );
      expect(opportunity.classification.studentRelevanceScore, 90);
      expect(
        opportunity.classification.individualEligibilityLabel,
        contains('candidats internationaux'),
      );
      expect(
        opportunity.classification.fundingCoverageLabel,
        contains('Financement intégral'),
      );
    });

    test('decodes nested HTML entities and keeps eligibility source-based', () {
      final opportunity = OpportunityModel.fromJson({
        'source_item_id': 'item-html',
        'external_id': 'grant-html',
        'title': 'Research &amp; Development &#8212; Fellowship',
        'agency': 'National Institutes of Health',
        'metadata': {
          'applicant_types': [
            'Individuals',
            'Public and State controlled institutions of higher education',
          ],
          'eligibility_text':
              'Must be a U.S. citizen, U.S. national, or U.S. permanent resident. '
              'Non-domestic (non-U.S.) Entities (Foreign Organizations) are not eligible to apply. '
              'Foreign components, as defined by the source, are allowed. '
              'Nested encoding: &amp;#64257; and &quot;quoted&quot;.',
        },
      });

      expect(opportunity.titreAffiche, 'Research & Development — Fellowship');
      expect(opportunity.eligibilite, contains('ﬁ'));
      expect(opportunity.eligibilite, contains('"quoted"'));
      expect(opportunity.publicCibleResume, 'Public cible non précisé');
    });

    test('handles optional source metadata without fabricating values', () {
      final opportunity = OpportunityModel.fromJson({
        'source_item_id': 'item-2',
        'source_id': 'source-1',
        'external_id': '2',
        'title': null,
        'agency': null,
        'publication_url': null,
        'published_at': null,
        'source_updated_at': null,
        'retrieved_at': null,
        'metadata': {},
        'attribution': 'Attribution notice',
      });

      expect(opportunity.titreAffiche, 'Titre non communiqué');
      expect(opportunity.dateLimite, isNull);
      expect(opportunity.typesCandidats, isEmpty);
      expect(opportunity.eligibilite, isNull);
      expect(opportunity.publicationUrl, isNull);
    });
  });

  group('OpportunityCatalogPage', () {
    test('parses pagination metadata', () {
      final page = OpportunityCatalogPage.fromJson({
        'items': [],
        'limit': 20,
        'offset': 40,
        'has_more': true,
      });

      expect(page.items, isEmpty);
      expect(page.limit, 20);
      expect(page.offset, 40);
      expect(page.hasMore, isTrue);
    });
  });
}
