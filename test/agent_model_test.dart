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
            'international_eligibility_evidence_status': 'MISSING',
            'benin_specific_eligibility': 'EXPLICITLY_CONFIRMED',
            'benin_eligibility_evidence_status': 'CONFIRMED',
            'individual_application_eligibility': 'EXPLICITLY_CONFIRMED',
            'individual_application_evidence_status': 'CONFIRMED',
            'student_target_eligibility': 'NOT_STATED',
            'student_target_evidence_status': 'MISSING',
            'funding_coverage': 'AWARD_AMOUNT_PUBLISHED',
            'funding_evidence_status': 'CONFIRMED',
            'funding_evidence_source': 'CATALOGUE_CLASSIFICATION',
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
        response.results.single.internationalEligibilityEvidenceStatus,
        'MISSING',
      );
      expect(
        response.results.single.beninEligibilityEvidenceStatus,
        'CONFIRMED',
      );
      expect(
        response.results.single.individualApplicationEvidenceStatus,
        'CONFIRMED',
      );
      expect(response.results.single.studentTargetEvidenceStatus, 'MISSING');
      expect(response.results.single.fundingEvidenceStatus, 'CONFIRMED');
      expect(
        response.results.single.fundingEvidenceSource,
        'CATALOGUE_CLASSIFICATION',
      );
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

  test('decodes the catalogue-opportunity conversation memory marker', () {
    final execution = AgentExecution.fromJson({
      'id': 'catalog-memory-run',
      'status': 'completed',
      'intent': 'REFERENCE_PRIOR_CATALOG_OPPORTUNITY',
      'planning_mode': 'conversation_catalog_memory',
      'steps': [],
      'tools_used': ['conversation.catalog_opportunity_memory'],
      'result_count': 0,
      'result_summary': {
        'conversation_memory_used': true,
        'catalog_opportunities_reused': 2,
        'new_search_performed': false,
      },
    });

    expect(execution.planningMode, 'conversation_catalog_memory');
    expect(execution.resultSummary['catalog_opportunities_reused'], 2);
    expect(execution.resultSummary['new_search_performed'], isFalse);
  });

  test('decodes the catalogue comparison conversation memory marker', () {
    final execution = AgentExecution.fromJson({
      'id': 'catalog-comparison-run',
      'status': 'completed',
      'intent': 'COMPARE_PRIOR_CATALOG_OPPORTUNITIES',
      'planning_mode': 'conversation_catalog_comparison',
      'steps': [],
      'tools_used': ['conversation.catalog_opportunity_memory'],
      'result_count': 0,
      'result_summary': {
        'conversation_memory_used': true,
        'catalog_opportunities_compared': 3,
        'comparison_criteria_count': 11,
        'new_search_performed': false,
      },
    });

    expect(execution.planningMode, 'conversation_catalog_comparison');
    expect(execution.intent, 'COMPARE_PRIOR_CATALOG_OPPORTUNITIES');
    expect(execution.resultSummary['catalog_opportunities_compared'], 3);
    expect(execution.resultSummary['new_search_performed'], isFalse);
  });

  test('decodes the catalogue and official-evidence comparison marker', () {
    final execution = AgentExecution.fromJson({
      'id': 'catalog-official-comparison-run',
      'status': 'completed',
      'intent': 'COMPARE_CATALOG_AND_OFFICIAL_EVIDENCE',
      'planning_mode': 'conversation_catalog_official_evidence_comparison',
      'steps': [],
      'tools_used': ['conversation.catalog_and_official_page_memory'],
      'result_count': 0,
      'result_summary': {
        'conversation_memory_used': true,
        'catalog_opportunities_compared': 2,
        'official_evidence_sources_reused': 1,
        'official_evidence_catalogue_links': 1,
        'new_search_performed': false,
      },
    });

    expect(
      execution.planningMode,
      'conversation_catalog_official_evidence_comparison',
    );
    expect(execution.intent, 'COMPARE_CATALOG_AND_OFFICIAL_EVIDENCE');
    expect(execution.resultSummary['official_evidence_catalogue_links'], 1);
    expect(execution.resultSummary['new_search_performed'], isFalse);
  });

  test('decodes the official-evidence conversation memory marker', () {
    final execution = AgentExecution.fromJson({
      'id': 'memory-run',
      'status': 'completed',
      'intent': 'REFERENCE_PRIOR_OFFICIAL_EVIDENCE',
      'planning_mode': 'conversation_evidence_memory',
      'steps': [],
      'tools_used': ['conversation.official_page_evidence'],
      'result_count': 0,
      'result_summary': {
        'conversation_memory_used': true,
        'official_evidence_sources_reused': 1,
        'new_search_performed': false,
      },
    });

    expect(execution.planningMode, 'conversation_evidence_memory');
    expect(execution.resultSummary['conversation_memory_used'], isTrue);
    expect(execution.resultSummary['new_search_performed'], isFalse);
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
        'official_page_field_statuses': [
          {'field_path': 'eligibility.countries', 'status': 'MISSING'},
          {'field_path': 'application.deadline', 'status': 'CONFLICTING'},
        ],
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
      expect(result.officialPageFieldStatuses, hasLength(2));
      expect(result.officialPageFieldStatuses.first['status'], 'MISSING');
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

    test('decodes ANPE job details and job classification', () {
      final result = AgentOpportunityResult.fromJson({
        'title': 'Directeur d’agence',
        'opportunity_type': 'JOB',
        'agency': 'ANPE Bénin — SIC@',
        'employer': 'BOa',
        'location': 'Cotonou',
        'contract_type': 'Contrat à durée indéterminée',
        'experience': '3 ans',
        'education_levels': ['Licence'],
        'professional_fields': ['Banque'],
        'number_of_positions': 2,
      });

      expect(result.opportunityType, 'JOB');
      expect(result.agency, 'ANPE Bénin — SIC@');
      expect(result.employer, 'BOa');
      expect(result.location, 'Cotonou');
      expect(result.contractType, 'Contrat à durée indéterminée');
      expect(result.experience, '3 ans');
      expect(result.educationLevels, ['Licence']);
      expect(result.professionalFields, ['Banque']);
      expect(result.numberOfPositions, 2);
    });

    test(
      'decodes Jobicy geographic eligibility and salary without losing caveats',
      () {
        final result = AgentOpportunityResult.fromJson({
          'title': 'Data Engineer — Remote',
          'agency': 'Jobicy',
          'employer': 'Example Remote Inc.',
          'geographic_eligibility': 'USA',
          'eligibility_notice':
              'La zone géographique est reprise telle que publiée par Jobicy.',
          'contract_type': 'Full-Time, Contract',
          'experience': 'Midweight',
          'professional_fields': ['Engineering', 'Data Science'],
          'salary_min': 50000,
          'salary_max': 70000,
          'salary_currency': 'USD',
          'salary_period': 'yearly',
          'close_date': null,
        });

        expect(result.agency, 'Jobicy');
        expect(result.employer, 'Example Remote Inc.');
        expect(result.geographicEligibility, 'USA');
        expect(result.eligibilityNotice, contains('Jobicy'));
        expect(result.contractType, 'Full-Time, Contract');
        expect(result.experience, 'Midweight');
        expect(result.professionalFields, ['Engineering', 'Data Science']);
        expect(result.salaryMin, 50000);
        expect(result.salaryMax, 70000);
        expect(result.salaryLabel, '50000–70000 USD / yearly');
        expect(result.closeDate, isNull);
      },
    );

    test('decodes Remote OK metadata for Akin result cards', () {
      final result = AgentOpportunityResult.fromJson({
        'title': 'Sales Engineering Director - Emerging Markets',
        'agency': 'Remote OK',
        'employer': 'Zscaler',
        'location': 'EMEA',
        'eligibility_notice': "La localisation est reprise telle que publiée. Elle ne confirme pas à elle seule l'éligibilité d'un candidat au Bénin.",
        'professional_fields': ['programming'],
        'salary_min': null,
        'salary_max': null,
        'salary_currency': null,
        'salary_period': null,
        'publication_url': 'https://remoteok.com/remote-jobs/remote-sales-engineering-director-emerging-markets-zscaler-1139589',
        'benin_specific_eligibility': 'NOT_STATED',
      });

      expect(result.agency, 'Remote OK');
      expect(result.employer, 'Zscaler');
      expect(result.location, 'EMEA');
      expect(result.eligibilityNotice, contains('Bénin'));
      expect(result.professionalFields, ['programming']);
      expect(result.salaryLabel, isNull);
      expect(result.beninSpecificEligibility, 'NOT_STATED');
      expect(
        result.publicationUrl,
        startsWith('https://remoteok.com/remote-jobs/'),
      );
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

    test(
      'decodes edX course metadata and separates audit from paid certificates',
      () {
        final result = AgentOpportunityResult.fromJson({
          'title': 'Introduction to Computer Science',
          'provider': 'edX',
          'agency': 'Harvard University',
          'opportunity_type': 'LEARNING_RESOURCE',
          'course_languages': ['en', 'fr'],
          'course_level': 'introductory',
          'course_enrollment_start': '2026-12-01T00:00:00Z',
          'course_enrollment_end': '2027-03-01T00:00:00Z',
          'has_audit_track': true,
          'has_free_audit_track': true,
          'has_paid_or_verified_track': true,
          'course_runs': [
            {
              'language': 'en',
              'pacing': 'self-paced',
              'min_effort_hours_per_week': 4,
              'max_effort_hours_per_week': 8,
              'seats': [
                {'type': 'audit', 'price': '0.00', 'currency': 'USD'},
                {'type': 'verified', 'price': '149.00', 'currency': 'USD'},
              ],
            },
          ],
        });

        expect(result.provider, 'edX');
        expect(result.agency, 'Harvard University');
        expect(result.opportunityType, 'LEARNING_RESOURCE');
        expect(result.courseLanguages, ['en', 'fr']);
        expect(result.courseLevel, 'introductory');
        expect(result.courseEnrollmentStart, '2026-12-01T00:00:00Z');
        expect(result.courseEnrollmentEnd, '2027-03-01T00:00:00Z');
        expect(result.hasAuditTrack, isTrue);
        expect(result.hasFreeAuditTrack, isTrue);
        expect(result.hasPaidOrVerifiedTrack, isTrue);
        expect(result.courseRuns, hasLength(1));
        expect(result.courseRuns.single['seats'], hasLength(2));
      },
    );

    test('decodes JubaJobs provider, attribution and listing link', () {
      final result = AgentOpportunityResult.fromJson({
        'title': 'WASH Programme Officer',
        'provider': 'JubaJobs',
        'agency': 'Example Relief Organisation',
        'opportunity_type': 'JOB',
        'publication_url': 'https://jubajobs.com/listings/401',
        'attribution':
            'Source : JubaJobs. Consultez la fiche JubaJobs pour les détails.',
      });

      expect(result.provider, 'JubaJobs');
      expect(result.agency, 'Example Relief Organisation');
      expect(result.opportunityType, 'JOB');
      expect(result.publicationUrl, 'https://jubajobs.com/listings/401');
      expect(result.attribution, contains('JubaJobs'));
    });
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

  test(
    'decodes The Stack employer application URL separately from listing URL',
    () {
      final result = AgentOpportunityResult.fromJson({
        'title': 'Machine Learning Engineer',
        'provider': 'The Stack',
        'agency': 'Example AI',
        'opportunity_type': 'JOB',
        'publication_url': 'https://jobs.trythestack.co/jobs/machine-learning-engineer-example-ai',
        'application_url': 'https://careers.example.org/jobs/ml-engineer',
        'attribution': 'Jobs from The Stack — https://jobs.trythestack.co',
      });

      expect(result.provider, 'The Stack');
      expect(result.agency, 'Example AI');
      expect(
        result.publicationUrl,
        'https://jobs.trythestack.co/jobs/machine-learning-engineer-example-ai',
      );
      expect(
        result.applicationUrl,
        'https://careers.example.org/jobs/ml-engineer',
      );
      expect(result.attribution, contains('Jobs from The Stack'));
    },
  );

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
            'official_page_evidence': [
              {
                'provider_source_id': '01a2b801-67ad-7476-8a49-deb5da6da4ac',
                'page_url': 'https://provider.example.test/fellowship',
                'fetched_at': '2027-01-01T08:05:00Z',
                'field_statuses': [
                  {
                    'field_path': 'funding.description',
                    'status': 'EXPLICIT',
                    'evidence_status': 'CONFIRMED',
                  },
                ],
                'facts': [
                  {
                    'field_path': 'funding.description',
                    'status': 'EXPLICIT',
                    'value': 'USD 5,000 / month; stipend support stated',
                    'source_url': 'https://provider.example.test/fellowship',
                    'observed_at': '2027-01-01T08:05:00Z',
                    'locator': 'body_text',
                    'evidence_status': 'CONFIRMED',
                  },
                ],
              },
            ],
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
      expect(detail.executions.single.officialPageEvidence, hasLength(1));
      expect(
        detail
            .executions
            .single
            .officialPageEvidence
            .single['facts'][0]['value'],
        'USD 5,000 / month; stipend support stated',
      );
      expect(detail.id, '0123456789abcdef01234567');
    });
  });
}
