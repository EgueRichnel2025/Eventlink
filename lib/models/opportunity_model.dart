import 'package:html/parser.dart' show parseFragment;

import '../utils/opportunity_illustrations.dart';

/// Nettoie le texte HTML fourni par Grants.gov sans modifier les données source.
String decodeOpportunityText(String source) {
  var value = source
      .replaceAll(RegExp(r'<\s*br\s*/?\s*>', caseSensitive: false), '\n')
      .replaceAll(
        RegExp(r'</\s*(?:p|div|li|tr|h[1-6])\s*>', caseSensitive: false),
        '\n',
      )
      .replaceAll(RegExp(r'<\s*li\b[^>]*>', caseSensitive: false), '• ');

  // Certains contenus Grants.gov sont encodés plusieurs fois (ex. &amp;#...;).
  for (var pass = 0; pass < 3; pass++) {
    final decoded = parseFragment(value).text ?? value;
    if (decoded == value) break;
    value = decoded;
  }

  return value
      .replaceAll('\r\n', '\n')
      .replaceAll(RegExp(r'[ \t]+\n'), '\n')
      .replaceAll(RegExp(r'\n{3,}'), '\n\n')
      .trim();
}

Object? _decodeMetadataValue(Object? value) {
  if (value is String) return decodeOpportunityText(value);
  if (value is List) {
    return value.map(_decodeMetadataValue).toList(growable: false);
  }
  if (value is Map) {
    return value.map(
      (key, nested) => MapEntry(key.toString(), _decodeMetadataValue(nested)),
    );
  }
  return value;
}

class OpportunityClassificationEvidenceModel {
  final String field;
  final String explanation;

  const OpportunityClassificationEvidenceModel({
    required this.field,
    required this.explanation,
  });

  factory OpportunityClassificationEvidenceModel.fromJson(
    Map<String, dynamic> json,
  ) {
    return OpportunityClassificationEvidenceModel(
      field: json['field'] is String ? json['field'] as String : '',
      explanation: decodeOpportunityText(
        json['explanation'] is String ? json['explanation'] as String : '',
      ),
    );
  }
}

class OpportunityClassificationModel {
  final String classifierVersion;
  final String opportunityType;
  final String targetAudience;
  final List<String> audienceSegments;
  final String studentRelevance;
  final int? studentRelevanceScore;
  final String internationalIndividualEligibility;
  final String internationalOrganizationEligibility;
  final bool? foreignComponentsAllowed;
  final String fundingCoverage;
  final String confidence;
  final List<OpportunityClassificationEvidenceModel> evidence;

  const OpportunityClassificationModel({
    required this.classifierVersion,
    required this.opportunityType,
    required this.targetAudience,
    required this.audienceSegments,
    required this.studentRelevance,
    required this.studentRelevanceScore,
    required this.internationalIndividualEligibility,
    required this.internationalOrganizationEligibility,
    required this.foreignComponentsAllowed,
    required this.fundingCoverage,
    required this.confidence,
    required this.evidence,
  });

  factory OpportunityClassificationModel.empty() {
    return const OpportunityClassificationModel(
      classifierVersion: 'unknown',
      opportunityType: 'UNCLASSIFIED',
      targetAudience: 'NOT_SPECIFIED',
      audienceSegments: [],
      studentRelevance: 'UNKNOWN',
      studentRelevanceScore: null,
      internationalIndividualEligibility: 'NOT_STATED',
      internationalOrganizationEligibility: 'NOT_STATED',
      foreignComponentsAllowed: null,
      fundingCoverage: 'NOT_SPECIFIED',
      confidence: 'LOW',
      evidence: [],
    );
  }

  factory OpportunityClassificationModel.fromJson(Map<String, dynamic> json) {
    final rawEvidence = json['evidence'];
    final rawScore = json['student_relevance_score'];
    final rawForeignComponents = json['foreign_components_allowed'];

    return OpportunityClassificationModel(
      classifierVersion: _value(json['classifier_version'], 'unknown'),
      opportunityType: _value(json['opportunity_type'], 'UNCLASSIFIED'),
      targetAudience: _value(json['target_audience'], 'NOT_SPECIFIED'),
      audienceSegments: _strings(json['audience_segments']),
      studentRelevance: _value(json['student_relevance'], 'UNKNOWN'),
      studentRelevanceScore: rawScore is int ? rawScore : null,
      internationalIndividualEligibility: _value(
        json['international_individual_eligibility'],
        'NOT_STATED',
      ),
      internationalOrganizationEligibility: _value(
        json['international_organization_eligibility'],
        'NOT_STATED',
      ),
      foreignComponentsAllowed: rawForeignComponents is bool
          ? rawForeignComponents
          : null,
      fundingCoverage: _value(json['funding_coverage'], 'NOT_SPECIFIED'),
      confidence: _value(json['confidence'], 'LOW'),
      evidence: rawEvidence is List
          ? rawEvidence
                .whereType<Map>()
                .map(
                  (item) => OpportunityClassificationEvidenceModel.fromJson(
                    Map<String, dynamic>.from(item),
                  ),
                )
                .toList(growable: false)
          : const [],
    );
  }

  static String _value(Object? raw, String fallback) {
    if (raw is! String || raw.trim().isEmpty) return fallback;
    return decodeOpportunityText(raw);
  }

  static List<String> _strings(Object? raw) {
    if (raw is! List) return const [];
    return raw
        .whereType<String>()
        .map(decodeOpportunityText)
        .where((value) => value.isNotEmpty)
        .toList(growable: false);
  }

  String get opportunityTypeLabel => switch (opportunityType) {
    'JOB' => 'Emploi',
    'TENDER' => 'Marché public / appel d’offres',
    'COMPETITION' => 'Concours / compétition',
    'SCHOLARSHIP' => 'Bourse',
    'FELLOWSHIP' => 'Fellowship',
    'INTERNSHIP' => 'Stage',
    'TRAINING' => 'Formation',
    'RESEARCH_FUNDING' => 'Financement de recherche',
    'BUSINESS_SUPPORT' => 'Soutien aux entreprises',
    'OTHER_FUNDING' => 'Autre financement',
    _ => 'Type non classé',
  };

  String get targetAudienceLabel => switch (targetAudience) {
    'INDIVIDUALS' => 'Candidats individuels',
    'ORGANIZATIONS' => 'Organisations et institutions',
    'INDIVIDUALS_AND_ORGANIZATIONS' => 'Individus et organisations',
    'UNRESTRICTED_ENTITY_TYPES' => 'Types de demandeurs non restreints',
    _ => 'Public cible non précisé',
  };

  String get studentRelevanceLabel => switch (studentRelevance) {
    'DIRECT' => 'Ciblage étudiant explicite',
    'POTENTIALLY_DIRECT' => 'Ciblage étudiant possible, à vérifier',
    'EARLY_CAREER_RESEARCH' => 'Recherche / début de carrière',
    'INDIVIDUAL_RELEVANT' => 'Candidature individuelle possible',
    'INDIRECT_INSTITUTIONAL' => 'Financement via une institution',
    'INSTITUTIONAL' => 'Candidature par une organisation',
    _ => 'Pertinence étudiante non déterminée',
  };

  String get individualEligibilityLabel =>
      switch (internationalIndividualEligibility) {
        'EXPLICITLY_ALLOWED' =>
          'La source mentionne explicitement les candidats internationaux.',
        'EXPLICITLY_RESTRICTED' => 'La source impose une condition de citoyenneté ou de résidence américaine.',
        'CONFLICTING_SIGNALS' => 'Les indications sur les candidats internationaux sont contradictoires.',
        _ =>
          'L’éligibilité des candidats hors des États-Unis n’est pas précisée.',
      };

  String get organizationEligibilityLabel =>
      switch (internationalOrganizationEligibility) {
        'EXPLICITLY_ALLOWED' =>
          'La source autorise explicitement les organisations étrangères.',
        'EXPLICITLY_RESTRICTED' =>
          'La source exclut explicitement les organisations étrangères.',
        'US_BASED_ORGANIZATION_REQUIRED' => 'La source exige une organisation ou institution située aux États-Unis.',
        'CONFLICTING_SIGNALS' => 'Les indications géographiques pour les organisations sont contradictoires.',
        _ => 'L’éligibilité géographique des organisations n’est pas précisée.',
      };

  String get fundingCoverageLabel => switch (fundingCoverage) {
    'FULLY_FUNDED_EXPLICIT' => 'Financement intégral annoncé explicitement',
    'PARTIAL_FUNDING_EXPLICIT' => 'Financement partiel annoncé explicitement',
    'COST_SHARING_REQUIRED' => 'Cofinancement exigé',
    'AWARD_AMOUNT_PUBLISHED' => 'Montant indicatif publié',
    'NO_COST_SHARING_REPORTED' =>
      'Aucun partage des coûts indiqué par la source',
    _ => 'Modalités de financement non précisées',
  };

  String get confidenceLabel => switch (confidence) {
    'HIGH' => 'Données source détaillées',
    'MEDIUM' => 'Données source partielles',
    _ => 'Données source limitées',
  };
}

/// Donnée d'opportunité publique synchronisée depuis le catalogue Grants.gov.
class OpportunityModel {
  final String sourceItemId;
  final String sourceId;
  final String externalId;
  final String? title;
  final String? agency;
  final String? publicationUrl;
  final String? publishedAt;
  final String? sourceUpdatedAt;
  final DateTime? retrievedAt;
  final Map<String, dynamic> metadata;
  final OpportunityClassificationModel classification;
  final String attribution;

  const OpportunityModel({
    required this.sourceItemId,
    required this.sourceId,
    required this.externalId,
    required this.title,
    required this.agency,
    required this.publicationUrl,
    required this.publishedAt,
    required this.sourceUpdatedAt,
    required this.retrievedAt,
    required this.metadata,
    required this.classification,
    required this.attribution,
  });

  static String _stringValue(Object? value) {
    return value is String ? decodeOpportunityText(value) : '';
  }

  static String? _optionalString(Object? value) {
    final normalized = _stringValue(value);
    return normalized.isEmpty ? null : normalized;
  }

  static List<String> _stringList(Object? value) {
    if (value is! List) return const [];
    return value
        .whereType<String>()
        .map(decodeOpportunityText)
        .where((item) => item.isNotEmpty)
        .toList(growable: false);
  }

  factory OpportunityModel.fromJson(Map<String, dynamic> json) {
    final rawMetadata = json['metadata'];
    final decodedMetadata = rawMetadata is Map
        ? _decodeMetadataValue(rawMetadata)
        : null;
    final metadata = decodedMetadata is Map<String, dynamic>
        ? decodedMetadata
        : <String, dynamic>{};
    final rawRetrievedAt = _optionalString(json['retrieved_at']);

    return OpportunityModel(
      sourceItemId: _stringValue(json['source_item_id']),
      sourceId: _stringValue(json['source_id']),
      externalId: _optionalString(json['external_id']) ?? '',
      title: _optionalString(json['title']),
      agency: _optionalString(json['agency']),
      publicationUrl: _optionalString(json['publication_url']),
      publishedAt: _optionalString(json['published_at']),
      sourceUpdatedAt: _optionalString(json['source_updated_at']),
      retrievedAt: rawRetrievedAt == null
          ? null
          : DateTime.tryParse(rawRetrievedAt),
      metadata: metadata,
      classification: json['classification'] is Map
          ? OpportunityClassificationModel.fromJson(
              Map<String, dynamic>.from(json['classification'] as Map),
            )
          : OpportunityClassificationModel.empty(),
      attribution: _stringValue(json['attribution']),
    );
  }

  String? get dateLimite => _optionalString(metadata['close_date']);

  String? get dateOuverture => _optionalString(metadata['open_date']);

  String? get eligibilite => _optionalString(metadata['eligibility_text']);

  List<String> get typesCandidats => _stringList(metadata['applicant_types']);

  List<String> get categoriesFinancement =>
      _stringList(metadata['funding_categories']);

  String? get montantMinimum => _optionalString(metadata['award_floor']);

  String? get montantMaximum => _optionalString(metadata['award_ceiling']);

  bool? get partageDesCouts {
    final value = metadata['cost_sharing'];
    return value is bool ? value : null;
  }

  bool get exigeCitoyenneteOuResidenceAmericaine =>
      classification.internationalIndividualEligibility ==
      'EXPLICITLY_RESTRICTED';

  bool get exclutOrganisationsEtrangeres =>
      classification.internationalOrganizationEligibility ==
      'EXPLICITLY_RESTRICTED';

  String get publicCibleResume => classification.targetAudienceLabel;

  String get titreAffiche => title ?? 'Titre non communiqué';

  /// Illustration éditoriale locale, sélectionnée uniquement par URL officielle.
  String? get illustrationAsset =>
      OpportunityIllustrations.assetForPublicationUrl(publicationUrl);
}

class OpportunityCatalogPage {
  final List<OpportunityModel> items;
  final int limit;
  final int offset;
  final bool hasMore;

  const OpportunityCatalogPage({
    required this.items,
    required this.limit,
    required this.offset,
    required this.hasMore,
  });

  factory OpportunityCatalogPage.fromJson(Map<String, dynamic> json) {
    final rawItems = json['items'];
    final items = rawItems is List
        ? rawItems
              .whereType<Map>()
              .map(
                (item) =>
                    OpportunityModel.fromJson(Map<String, dynamic>.from(item)),
              )
              .toList(growable: false)
        : const <OpportunityModel>[];

    return OpportunityCatalogPage(
      items: items,
      limit: json['limit'] is int ? json['limit'] as int : 20,
      offset: json['offset'] is int ? json['offset'] as int : 0,
      hasMore: json['has_more'] == true,
    );
  }
}

/// Demande de suivi persistante, sans prétendre qu'une veille automatique tourne.
class OpportunityWatchModel {
  final String id;
  final String sourceItemId;
  final String sourceId;
  final String createdAt;
  final String state;
  final bool monitoringAvailable;

  const OpportunityWatchModel({
    required this.id,
    required this.sourceItemId,
    required this.sourceId,
    required this.createdAt,
    required this.state,
    required this.monitoringAvailable,
  });

  factory OpportunityWatchModel.fromJson(Map<String, dynamic> json) {
    return OpportunityWatchModel(
      id: json['id'] is String ? json['id'] as String : '',
      sourceItemId: json['source_item_id'] is String
          ? json['source_item_id'] as String
          : '',
      sourceId: json['source_id'] is String ? json['source_id'] as String : '',
      createdAt: json['created_at'] is String
          ? json['created_at'] as String
          : '',
      state: json['state'] is String ? json['state'] as String : '',
      monitoringAvailable: json['monitoring_available'] == true,
    );
  }
}
