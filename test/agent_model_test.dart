import 'package:flutter_test/flutter_test.dart';
import 'package:eventlink/models/agent_model.dart';

void main() {
  group('AgentTurnResponse', () {
    test('decodes execution steps and source-backed results', () {
      final response = AgentTurnResponse.fromJson({
        'conversation_id': '0123456789abcdef01234567',
        'user_message': 'Trouve des bourses',
        'assistant_message': 'J’ai trouvé une annonce.',
        'animation_state': 'success',
        'execution': {
          'id': 'run-1',
          'status': 'completed',
          'intent': 'FIND_BY_CATEGORY',
          'planning_mode': 'gemini',
          'started_at': '2026-12-21T10:00:00Z',
          'completed_at': '2026-12-21T10:00:02Z',
          'steps': [
            {
              'id': 'catalog',
              'title': 'Interroger le catalogue',
              'detail': '13 annonces examinées.',
              'tool': 'opportunity_catalog.list',
              'status': 'completed',
            },
          ],
          'tools_used': ['opportunity_catalog.list'],
          'result_count': 1,
        },
        'results': [
          {
            'title': 'University scholarship support',
            'external_id': '12345',
            'publication_url': 'https://example.org/opportunity/12345',
            'opportunity_type': 'SCHOLARSHIP',
            'target_audience': 'ORGANIZATIONS',
            'audience_segments': ['HIGHER_EDUCATION_INSTITUTIONS'],
            'student_relevance': 'INDIRECT_INSTITUTIONAL',
            'student_relevance_score': 30,
            'international_individual_eligibility': 'NOT_STATED',
            'funding_coverage': 'AWARD_AMOUNT_PUBLISHED',
            'confidence': 'HIGH',
            'evidence': [
              {
                'field': 'applicant_types',
                'explanation':
                    'The source lists higher education institutions.',
              },
            ],
            'applicant_types': ['Universities'],
            'attribution': 'Original source attribution.',
          },
        ],
        'result_summary': {'catalog_count': 13, 'matched_count': 1},
      });

      expect(response.conversationId, '0123456789abcdef01234567');
      expect(response.execution.steps, hasLength(1));
      expect(response.execution.planningMode, 'gemini');
      expect(response.execution.toolsUsed, ['opportunity_catalog.list']);
      expect(response.results, hasLength(1));
      expect(response.results.single.targetAudience, 'ORGANIZATIONS');
      expect(response.results.single.internationalEligibility, 'NOT_STATED');
      expect(
        response.results.single.evidence.single['field'],
        'applicant_types',
      );
      expect(response.resultSummary['catalog_count'], 13);
    });

    test('decodes a clarification turn without pretending a search ran', () {
      final response = AgentTurnResponse.fromJson({
        'conversation_id': '0123456789abcdef01234567',
        'user_message': 'Trouve-moi un financement',
        'assistant_message': 'Tu recherches une bourse individuelle ou un financement de projet ?',
        'animation_state': 'listening',
        'execution': {
          'id': 'run-clarify',
          'status': 'needs_input',
          'intent': 'FIND_BY_CATEGORY',
          'planning_mode': 'gemini',
          'started_at': '2026-12-21T10:00:00Z',
          'completed_at': '2026-12-21T10:00:01Z',
          'steps': [],
          'tools_used': [],
          'result_count': 0,
        },
        'results': [],
        'result_summary': {'requires_clarification': true},
      });

      expect(response.execution.status, 'needs_input');
      expect(response.execution.planningMode, 'gemini');
      expect(response.animationState, 'listening');
      expect(response.resultSummary['requires_clarification'], isTrue);
      expect(response.execution.toolsUsed, isEmpty);
      expect(response.results, isEmpty);
    });
  });

  group('AgentOpportunityResult', () {
    test(
      'identifies unverified Web discovery leads and preserves attribution',
      () {
        final result = AgentOpportunityResult.fromJson({
          'title': 'Artificial Intelligence Research Fellowship',
          'source_item_id': 'web-search:source:tavily-search-v1:abc123',
          'discovery_family': 'linkedin_public',
          'publication_url': 'https://example.org/opportunity',
          'match_level': 'POTENTIAL',
          'title_signals': [
            'Thème mentionné : intelligence artificielle.',
            'Format annoncé : école d’été.',
          ],
          'warnings': [
            'Piste découverte par recherche Web, pas encore vérifiée.',
          ],
          'attribution': 'Piste découverte via Tavily Search.',
        });

        expect(result.isWebSearchLead, isTrue);
        expect(result.discoveryFamily, 'linkedin_public');
        expect(result.sourceItemId, startsWith('web-search:'));
        expect(result.attribution, 'Piste découverte via Tavily Search.');
        expect(result.titleSignals, [
          'Thème mentionné : intelligence artificielle.',
          'Format annoncé : école d’été.',
        ]);
        expect(result.warnings, hasLength(1));
      },
    );

    test('decodes closed Web leads and source family for display', () {
      final result = AgentOpportunityResult.fromJson({
        'title': 'Clôturé · Transient Web discovery lead',
        'source_item_id': 'web-search:source-1:tavily-search-v1:abc123',
        'publication_url': 'https://example.org/transient',
        'application_status': 'CLOSED',
        'application_status_label':
            'Candidatures clôturées selon les informations de la source',
        'discovery_family': 'international_organizations_humanitarian',
        'match_level': 'POTENTIAL',
        'warnings': [
          'Piste découverte par recherche Web, pas encore vérifiée.',
        ],
        'attribution': 'Lien découvert via Tavily Search.',
      });

      expect(result.isWebSearchLead, isTrue);
      expect(result.applicationStatus, 'CLOSED');
      expect(
        result.applicationStatusLabel,
        'Candidatures clôturées selon les informations de la source',
      );
      expect(
        result.discoveryFamily,
        'international_organizations_humanitarian',
      );
      expect(result.matchLevel, 'POTENTIAL');
      expect(result.warnings, isNotEmpty);
      expect(result.attribution, 'Lien découvert via Tavily Search.');
    });

    test('decodes facts extracted from an approved official page', () {
      final result = AgentOpportunityResult.fromJson({
        'title': 'École d’été sur l’intelligence artificielle',
        'source_item_id': 'web-search:source:tavily-search-v1:abc123',
        'official_page_inspection_status': 'INSPECTED',
        'official_page_title': 'EEIA 2026',
        'official_page_description': 'Programme officiel.',
        'official_page_url': 'https://eeia.bj/programme',
        'official_page_fetched_at': '2026-12-30T12:00:00Z',
        'official_page_facts': [
          {
            'field_path': 'opportunity.organizer',
            'value': 'Fondation Vallet',
            'quote': 'Organisé par : Fondation Vallet.',
            'source_url': 'https://eeia.bj/programme',
            'observed_at': '2026-12-30T12:00:00Z',
            'locator': 'body_text',
          },
        ],
      });

      expect(result.isWebSearchLead, isTrue);
      expect(result.isOfficialPageInspected, isTrue);
      expect(result.officialPageTitle, 'EEIA 2026');
      expect(result.officialPageFacts, hasLength(1));
      expect(result.officialPageFacts.single['value'], 'Fondation Vallet');
    });

    test('decodes Benin, applicant and published award details', () {
      final result = AgentOpportunityResult.fromJson({
        'title': 'Example research opportunity',
        'target_audience': 'ORGANIZATIONS',
        'individual_application_eligibility': 'EXPLICITLY_RESTRICTED',
        'student_target_eligibility': 'NOT_STATED',
        'benin_specific_eligibility': 'NOT_STATED',
        'international_individual_eligibility': 'NOT_STATED',
        'funding_coverage': 'AWARD_AMOUNT_PUBLISHED',
        'award_floor': '15,000',
        'award_ceiling': '75,000',
        'award_amount_text': 'Up to 75,000',
        'funding_benefits': ['Research materials'],
      });

      expect(result.targetAudience, 'ORGANIZATIONS');
      expect(result.individualApplicationEligibility, 'EXPLICITLY_RESTRICTED');
      expect(result.studentTargetEligibility, 'NOT_STATED');
      expect(result.beninSpecificEligibility, 'NOT_STATED');
      expect(result.awardFloor, '15,000');
      expect(result.awardCeiling, '75,000');
      expect(result.awardAmountText, 'Up to 75,000');
      expect(result.fundingBenefits, ['Research materials']);
    });

    test(
      'does not classify official catalog results as Web discovery leads',
      () {
        final result = AgentOpportunityResult.fromJson({
          'title': 'Official scholarship',
          'source_item_id': 'catalog:official:123',
        });

        expect(result.isWebSearchLead, isFalse);
      },
    );
  });

  test('decodes application availability and publication freshness', () {
    final result = AgentOpportunityResult.fromJson({
      'title': 'Upcoming research fellowship',
      'open_date': '15/01/2027',
      'close_date': '07/05/2027',
      'cohort_label': '2027 intake',
      'program_start_date': '01/09/2027',
      'program_end_date': '30/06/2028',
      'application_status': 'UPCOMING',
      'application_status_label':
          'Candidatures pas encore ouvertes selon les dates de la source',
      'publication_freshness': 'RECENT_PUBLICATION',
    });

    expect(result.openDate, '15/01/2027');
    expect(result.closeDate, '07/05/2027');
    expect(result.cohortLabel, '2027 intake');
    expect(result.programStartDate, '01/09/2027');
    expect(result.programEndDate, '30/06/2028');
    expect(result.applicationStatus, 'UPCOMING');
    expect(
      result.applicationStatusLabel,
      'Candidatures pas encore ouvertes selon les dates de la source',
    );
    expect(result.publicationFreshness, 'RECENT_PUBLICATION');
  });

  group('AgentConversationDetail', () {
    test('restores messages and the latest persisted results', () {
      final detail = AgentConversationDetail.fromJson({
        'id': '0123456789abcdef01234567',
        'title': 'Trouve des bourses',
        'updated_at': '2026-12-21T10:00:00Z',
        'message_count': 2,
        'messages': [
          {'id': 'message-1', 'role': 'user', 'content': 'Trouve des bourses'},
          {
            'id': 'message-2',
            'role': 'assistant',
            'content': 'Aucune annonce vérifiable.',
            'execution_id': 'run-1',
          },
        ],
        'executions': [
          {
            'id': 'run-1',
            'status': 'completed',
            'intent': 'FIND_BY_CATEGORY',
            'started_at': '2026-12-21T10:00:00Z',
            'completed_at': '2026-12-21T10:00:02Z',
            'steps': [],
            'tools_used': ['opportunity_catalog.list'],
            'result_count': 1,
            'results': [
              {
                'title': 'Bourse de recherche internationale',
                'opportunity_type': 'SCHOLARSHIP',
                'audience_segments': [],
                'evidence': [],
                'applicant_types': [],
              },
            ],
            'result_summary': {'catalog_count': 13, 'matched_count': 1},
          },
        ],
      });

      expect(detail.messages, hasLength(2));
      expect(detail.messages.first.isUser, isTrue);
      expect(detail.messages.last.executionId, 'run-1');
      expect(detail.executions, hasLength(1));
      expect(
        detail.executions.single.results.single.title,
        'Bourse de recherche internationale',
      );
      expect(
        detail.latestResults.single.title,
        'Bourse de recherche internationale',
      );
      expect(detail.id, '0123456789abcdef01234567');
    });
  });
}
