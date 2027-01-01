class AgentChatMessage {
  final String id;
  final String role;
  final String content;
  final DateTime? createdAt;
  final String? executionId;

  const AgentChatMessage({
    required this.id,
    required this.role,
    required this.content,
    this.createdAt,
    this.executionId,
  });

  bool get isUser => role == 'user';

  factory AgentChatMessage.fromJson(Map<String, dynamic> json) {
    return AgentChatMessage(
      id: (json['id'] ?? '').toString(),
      role: (json['role'] ?? 'assistant').toString(),
      content: (json['content'] ?? '').toString(),
      createdAt: DateTime.tryParse((json['created_at'] ?? '').toString()),
      executionId: json['execution_id']?.toString(),
    );
  }
}

class AgentExecutionStep {
  final String id;
  final String title;
  final String detail;
  final String? tool;
  final String status;

  const AgentExecutionStep({
    required this.id,
    required this.title,
    required this.detail,
    required this.status,
    this.tool,
  });

  factory AgentExecutionStep.fromJson(Map<String, dynamic> json) {
    return AgentExecutionStep(
      id: (json['id'] ?? '').toString(),
      title: (json['title'] ?? '').toString(),
      detail: (json['detail'] ?? '').toString(),
      tool: json['tool']?.toString(),
      status: (json['status'] ?? 'pending').toString(),
    );
  }
}

class AgentExecution {
  final String id;
  final String status;
  final String intent;
  final String planningMode;
  final DateTime? startedAt;
  final DateTime? completedAt;
  final List<AgentExecutionStep> steps;
  final List<String> toolsUsed;
  final int resultCount;
  final List<AgentOpportunityResult> results;
  final List<Map<String, dynamic>> officialPageEvidence;
  final Map<String, dynamic> resultSummary;

  const AgentExecution({
    required this.id,
    required this.status,
    required this.intent,
    this.planningMode = 'rules',
    required this.steps,
    required this.toolsUsed,
    required this.resultCount,
    this.results = const [],
    this.officialPageEvidence = const [],
    this.resultSummary = const {},
    this.startedAt,
    this.completedAt,
  });

  factory AgentExecution.fromJson(Map<String, dynamic> json) {
    final rawSteps = json['steps'];
    final rawTools = json['tools_used'];
    final rawResults = json['results'];
    final rawOfficialPageEvidence = json['official_page_evidence'];
    final rawSummary = json['result_summary'];
    return AgentExecution(
      id: (json['id'] ?? '').toString(),
      status: (json['status'] ?? 'unknown').toString(),
      intent: (json['intent'] ?? '').toString(),
      planningMode: (json['planning_mode'] ?? 'rules').toString(),
      startedAt: DateTime.tryParse((json['started_at'] ?? '').toString()),
      completedAt: DateTime.tryParse((json['completed_at'] ?? '').toString()),
      steps: rawSteps is List
          ? rawSteps
                .whereType<Map>()
                .map(
                  (item) => AgentExecutionStep.fromJson(
                    Map<String, dynamic>.from(item),
                  ),
                )
                .toList()
          : const [],
      toolsUsed: rawTools is List
          ? rawTools.map((item) => item.toString()).toList()
          : const [],
      resultCount: (json['result_count'] as num?)?.toInt() ?? 0,
      results: rawResults is List
          ? rawResults
                .whereType<Map>()
                .map(
                  (item) => AgentOpportunityResult.fromJson(
                    Map<String, dynamic>.from(item),
                  ),
                )
                .toList()
          : const [],
      officialPageEvidence: rawOfficialPageEvidence is List
          ? rawOfficialPageEvidence
                .whereType<Map>()
                .map((item) => Map<String, dynamic>.from(item))
                .toList()
          : const [],
      resultSummary: rawSummary is Map<String, dynamic> ? rawSummary : const {},
    );
  }
}

class AgentOpportunityResult {
  final String title;
  final String? sourceItemId;
  final String? externalId;
  final String? agency;
  final String? employer;
  final String? location;
  final String? geographicEligibility;
  final String? eligibilityNotice;
  final num? salaryMin;
  final num? salaryMax;
  final String? salaryCurrency;
  final String? salaryPeriod;
  final String? contractType;
  final String? experience;
  final List<String> educationLevels;
  final List<String> professionalFields;
  final int? numberOfPositions;
  final String? publicationUrl;
  final String? applicationUrl;
  final String? publishedAt;
  final String? openDate;
  final String? closeDate;
  final String? programStartDate;
  final String? programEndDate;
  final String? cohortLabel;
  final String? applicationStatus;
  final String? applicationStatusLabel;
  final String? publicationFreshness;
  final String? provider;
  final List<String> courseLanguages;
  final String? courseLevel;
  final List<Map<String, dynamic>> courseRuns;
  final String? courseEnrollmentStart;
  final String? courseEnrollmentEnd;
  final bool? hasAuditTrack;
  final bool? hasFreeAuditTrack;
  final bool? hasPaidOrVerifiedTrack;
  final String? opportunityType;
  final String? targetAudience;
  final List<String> audienceSegments;
  final String? studentRelevance;
  final int? studentRelevanceScore;
  final String? internationalEligibility;
  final String? internationalEligibilityEvidenceStatus;
  final String? beninSpecificEligibility;
  final String? beninEligibilityEvidenceStatus;
  final String? individualApplicationEligibility;
  final String? individualApplicationEvidenceStatus;
  final String? studentTargetEligibility;
  final String? studentTargetEvidenceStatus;
  final String? fundingCoverage;
  final String? fundingEvidenceStatus;
  final String? fundingEvidenceSource;
  final String? awardAmountText;
  final String? awardFloor;
  final String? awardCeiling;
  final List<String> fundingBenefits;
  final String? confidence;
  final String? matchLevel;
  final List<String> matchReasons;
  final List<String> warnings;
  final List<Map<String, dynamic>> evidence;
  final List<String> titleSignals;
  final String? officialPageInspectionStatus;
  final String? officialPageTitle;
  final String? officialPageDescription;
  final String? officialPageUrl;
  final String? officialPageFetchedAt;
  final List<Map<String, dynamic>> officialPageFacts;
  final List<Map<String, dynamic>> officialPageFieldStatuses;
  final List<String> applicantTypes;
  final String? attribution;
  final String? discoveryFamily;

  const AgentOpportunityResult({
    required this.title,
    required this.audienceSegments,
    this.sourceItemId,
    required this.evidence,
    this.titleSignals = const [],
    this.officialPageInspectionStatus,
    this.officialPageTitle,
    this.officialPageDescription,
    this.officialPageUrl,
    this.officialPageFetchedAt,
    this.officialPageFacts = const [],
    this.officialPageFieldStatuses = const [],
    required this.applicantTypes,
    this.externalId,
    this.agency,
    this.employer,
    this.location,
    this.geographicEligibility,
    this.eligibilityNotice,
    this.salaryMin,
    this.salaryMax,
    this.salaryCurrency,
    this.salaryPeriod,
    this.contractType,
    this.experience,
    this.educationLevels = const [],
    this.professionalFields = const [],
    this.numberOfPositions,
    this.publicationUrl,
    this.applicationUrl,
    this.publishedAt,
    this.openDate,
    this.closeDate,
    this.programStartDate,
    this.programEndDate,
    this.cohortLabel,
    this.applicationStatus,
    this.applicationStatusLabel,
    this.publicationFreshness,
    this.provider,
    this.courseLanguages = const [],
    this.courseLevel,
    this.courseRuns = const [],
    this.courseEnrollmentStart,
    this.courseEnrollmentEnd,
    this.hasAuditTrack,
    this.hasFreeAuditTrack,
    this.hasPaidOrVerifiedTrack,
    this.opportunityType,
    this.targetAudience,
    this.studentRelevance,
    this.studentRelevanceScore,
    this.internationalEligibility,
    this.internationalEligibilityEvidenceStatus,
    this.beninSpecificEligibility,
    this.beninEligibilityEvidenceStatus,
    this.individualApplicationEligibility,
    this.individualApplicationEvidenceStatus,
    this.studentTargetEligibility,
    this.studentTargetEvidenceStatus,
    this.fundingCoverage,
    this.fundingEvidenceStatus,
    this.fundingEvidenceSource,
    this.awardAmountText,
    this.awardFloor,
    this.awardCeiling,
    this.fundingBenefits = const [],
    this.confidence,
    this.matchLevel,
    this.matchReasons = const [],
    this.warnings = const [],
    this.attribution,
    this.discoveryFamily,
  });

  bool get isWebSearchLead => sourceItemId?.startsWith('web-search:') ?? false;

  bool get isOfficialPageInspected =>
      officialPageInspectionStatus == 'INSPECTED';

  String? get salaryLabel {
    if (salaryMin == null && salaryMax == null) return null;
    final bounds = salaryMin != null && salaryMax != null
        ? '$salaryMin–$salaryMax'
        : '${salaryMin ?? salaryMax}';
    final currency = salaryCurrency?.trim();
    final period = salaryPeriod?.trim();
    return [
      bounds,
      if (currency?.isNotEmpty == true) currency!,
      if (period?.isNotEmpty == true) '/ $period',
    ].join(' ');
  }

  factory AgentOpportunityResult.fromJson(Map<String, dynamic> json) {
    List<String> strings(Object? value) => value is List
        ? value.map((item) => item.toString()).toList()
        : const <String>[];
    List<Map<String, dynamic>> maps(Object? value) => value is List
        ? value
              .whereType<Map>()
              .map((item) => Map<String, dynamic>.from(item))
              .toList()
        : const <Map<String, dynamic>>[];
    bool? boolean(Object? value) => value is bool ? value : null;
    final rawEvidence = json['evidence'];
    final rawOfficialPageFacts = json['official_page_facts'];
    final rawOfficialPageFieldStatuses = json['official_page_field_statuses'];
    return AgentOpportunityResult(
      title: (json['title'] ?? 'Opportunité sans titre').toString(),
      sourceItemId: json['source_item_id']?.toString(),
      externalId: json['external_id']?.toString(),
      agency: json['agency']?.toString(),
      employer: json['employer']?.toString(),
      location: json['location']?.toString(),
      geographicEligibility: json['geographic_eligibility']?.toString(),
      eligibilityNotice: json['eligibility_notice']?.toString(),
      salaryMin: json['salary_min'] as num?,
      salaryMax: json['salary_max'] as num?,
      salaryCurrency: json['salary_currency']?.toString(),
      salaryPeriod: json['salary_period']?.toString(),
      contractType: json['contract_type']?.toString(),
      experience: json['experience']?.toString(),
      educationLevels: strings(json['education_levels']),
      professionalFields: strings(json['professional_fields']),
      numberOfPositions: (json['number_of_positions'] as num?)?.toInt(),
      publicationUrl: json['publication_url']?.toString(),
      applicationUrl: json['application_url']?.toString(),
      publishedAt: json['published_at']?.toString(),
      openDate: json['open_date']?.toString(),
      closeDate: json['close_date']?.toString(),
      programStartDate: json['program_start_date']?.toString(),
      programEndDate: json['program_end_date']?.toString(),
      cohortLabel: json['cohort_label']?.toString(),
      applicationStatus: json['application_status']?.toString(),
      applicationStatusLabel: json['application_status_label']?.toString(),
      publicationFreshness: json['publication_freshness']?.toString(),
      provider: json['provider']?.toString(),
      courseLanguages: strings(json['course_languages']),
      courseLevel: json['course_level']?.toString(),
      courseRuns: maps(json['course_runs']),
      courseEnrollmentStart: json['course_enrollment_start']?.toString(),
      courseEnrollmentEnd: json['course_enrollment_end']?.toString(),
      hasAuditTrack: boolean(json['has_audit_track']),
      hasFreeAuditTrack: boolean(json['has_free_audit_track']),
      hasPaidOrVerifiedTrack: boolean(json['has_paid_or_verified_track']),
      opportunityType: json['opportunity_type']?.toString(),
      targetAudience: json['target_audience']?.toString(),
      audienceSegments: strings(json['audience_segments']),
      studentRelevance: json['student_relevance']?.toString(),
      studentRelevanceScore: (json['student_relevance_score'] as num?)?.toInt(),
      internationalEligibility: json['international_individual_eligibility']
          ?.toString(),
      internationalEligibilityEvidenceStatus:
          json['international_eligibility_evidence_status']?.toString(),
      beninSpecificEligibility: json['benin_specific_eligibility']?.toString(),
      beninEligibilityEvidenceStatus: json['benin_eligibility_evidence_status']
          ?.toString(),
      individualApplicationEligibility:
          json['individual_application_eligibility']?.toString(),
      individualApplicationEvidenceStatus:
          json['individual_application_evidence_status']?.toString(),
      studentTargetEligibility: json['student_target_eligibility']?.toString(),
      studentTargetEvidenceStatus: json['student_target_evidence_status']
          ?.toString(),
      fundingCoverage: json['funding_coverage']?.toString(),
      fundingEvidenceStatus: json['funding_evidence_status']?.toString(),
      fundingEvidenceSource: json['funding_evidence_source']?.toString(),
      awardAmountText: json['award_amount_text']?.toString(),
      awardFloor: json['award_floor']?.toString(),
      awardCeiling: json['award_ceiling']?.toString(),
      fundingBenefits: strings(json['funding_benefits']),
      confidence: json['confidence']?.toString(),
      matchLevel: json['match_level']?.toString(),
      matchReasons: strings(json['match_reasons']),
      warnings: strings(json['warnings']),
      evidence: rawEvidence is List
          ? rawEvidence
                .whereType<Map>()
                .map((item) => Map<String, dynamic>.from(item))
                .toList()
          : const [],
      applicantTypes: strings(json['applicant_types']),
      titleSignals: strings(json['title_signals']),
      officialPageInspectionStatus: json['official_page_inspection_status']
          ?.toString(),
      officialPageTitle: json['official_page_title']?.toString(),
      officialPageDescription: json['official_page_description']?.toString(),
      officialPageUrl: json['official_page_url']?.toString(),
      officialPageFetchedAt: json['official_page_fetched_at']?.toString(),
      officialPageFacts: rawOfficialPageFacts is List
          ? rawOfficialPageFacts
                .whereType<Map>()
                .map((item) => Map<String, dynamic>.from(item))
                .toList()
          : const [],
      officialPageFieldStatuses: rawOfficialPageFieldStatuses is List
          ? rawOfficialPageFieldStatuses
                .whereType<Map>()
                .map((item) => Map<String, dynamic>.from(item))
                .toList()
          : const [],
      attribution: json['attribution']?.toString(),
      discoveryFamily: json['discovery_family']?.toString(),
    );
  }
}

class AgentTurnResponse {
  final String conversationId;
  final String userMessage;
  final String assistantMessage;
  final String animationState;
  final AgentExecution execution;
  final List<AgentOpportunityResult> results;
  final Map<String, dynamic> resultSummary;

  const AgentTurnResponse({
    required this.conversationId,
    required this.userMessage,
    required this.assistantMessage,
    required this.animationState,
    required this.execution,
    required this.results,
    required this.resultSummary,
  });

  factory AgentTurnResponse.fromJson(Map<String, dynamic> json) {
    final rawResults = json['results'];
    final rawSummary = json['result_summary'];
    return AgentTurnResponse(
      conversationId: (json['conversation_id'] ?? '').toString(),
      userMessage: (json['user_message'] ?? '').toString(),
      assistantMessage: (json['assistant_message'] ?? '').toString(),
      animationState: (json['animation_state'] ?? 'speaking').toString(),
      execution: AgentExecution.fromJson(
        Map<String, dynamic>.from(json['execution'] as Map? ?? const {}),
      ),
      results: rawResults is List
          ? rawResults
                .whereType<Map>()
                .map(
                  (item) => AgentOpportunityResult.fromJson(
                    Map<String, dynamic>.from(item),
                  ),
                )
                .toList()
          : const [],
      resultSummary: rawSummary is Map<String, dynamic> ? rawSummary : const {},
    );
  }
}

class AgentConversationSummary {
  final String id;
  final String title;
  final DateTime? updatedAt;
  final int messageCount;

  const AgentConversationSummary({
    required this.id,
    required this.title,
    required this.messageCount,
    this.updatedAt,
  });

  factory AgentConversationSummary.fromJson(Map<String, dynamic> json) {
    return AgentConversationSummary(
      id: (json['id'] ?? '').toString(),
      title: (json['title'] ?? 'Nouvelle conversation').toString(),
      updatedAt: DateTime.tryParse((json['updated_at'] ?? '').toString()),
      messageCount: (json['message_count'] as num?)?.toInt() ?? 0,
    );
  }
}

class AgentConversationDetail extends AgentConversationSummary {
  final List<AgentChatMessage> messages;
  final List<AgentExecution> executions;
  final List<AgentOpportunityResult> latestResults;

  const AgentConversationDetail({
    required super.id,
    required super.title,
    required super.messageCount,
    required this.messages,
    required this.executions,
    required this.latestResults,
    super.updatedAt,
  });

  factory AgentConversationDetail.fromJson(Map<String, dynamic> json) {
    final rawMessages = json['messages'];
    final rawExecutions = json['executions'];
    final messages = rawMessages is List
        ? rawMessages
              .whereType<Map>()
              .map(
                (item) =>
                    AgentChatMessage.fromJson(Map<String, dynamic>.from(item)),
              )
              .toList()
        : <AgentChatMessage>[];
    final executions = rawExecutions is List
        ? rawExecutions
              .whereType<Map>()
              .map(
                (item) =>
                    AgentExecution.fromJson(Map<String, dynamic>.from(item)),
              )
              .toList()
        : <AgentExecution>[];
    final lastExecution = rawExecutions is List && rawExecutions.isNotEmpty
        ? Map<String, dynamic>.from(rawExecutions.last as Map)
        : const <String, dynamic>{};
    final rawResults = lastExecution['results'];
    final latestResults = rawResults is List
        ? rawResults
              .whereType<Map>()
              .map(
                (item) => AgentOpportunityResult.fromJson(
                  Map<String, dynamic>.from(item),
                ),
              )
              .toList()
        : <AgentOpportunityResult>[];

    return AgentConversationDetail(
      id: (json['id'] ?? '').toString(),
      title: (json['title'] ?? 'Nouvelle conversation').toString(),
      updatedAt: DateTime.tryParse((json['updated_at'] ?? '').toString()),
      messageCount: (json['message_count'] as num?)?.toInt() ?? messages.length,
      messages: messages,
      executions: executions,
      latestResults: latestResults,
    );
  }
}
