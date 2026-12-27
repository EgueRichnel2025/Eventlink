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
          'warnings': [
            'Piste découverte par recherche Web, pas encore vérifiée.',
          ],
          'attribution': 'Piste découverte via Tavily Search.',
        });

        expect(result.isWebSearchLead, isTrue);
        expect(result.discoveryFamily, 'linkedin_public');
        expect(result.sourceItemId, startsWith('web-search:'));
        expect(result.attribution, 'Piste découverte via Tavily Search.');
        expect(result.warnings, hasLength(1));
      },
    );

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
