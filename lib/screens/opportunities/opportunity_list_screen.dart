import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../config/theme.dart';
import '../../models/agent_model.dart';
import '../../models/opportunity_model.dart';
import '../../services/api_exception.dart';
import '../../services/opportunity_service.dart';

class OpportunityListNavigationArgs {
  final String? initialQuery;
  final List<AgentOpportunityResult> akinResults;

  const OpportunityListNavigationArgs({
    this.initialQuery,
    this.akinResults = const [],
  });
}

class OpportunityListScreen extends StatefulWidget {
  final OpportunityListNavigationArgs? navigationArgs;

  final OpportunityService? service;

  const OpportunityListScreen({super.key, this.navigationArgs, this.service});

  @override
  State<OpportunityListScreen> createState() => _OpportunityListScreenState();
}

class _OpportunityListScreenState extends State<OpportunityListScreen> {
  final _searchController = TextEditingController();
  late final OpportunityService _service =
      widget.service ?? OpportunityService();
  final Map<String, OpportunityWatchModel> _savedWatches = {};
  final Set<String> _savingWatchIds = {};

  final List<OpportunityModel> _items = [];
  late final List<AgentOpportunityResult> _akinResults;
  String? _akinPrompt;
  bool _showAkinResults = false;

  bool _isLoading = false;
  bool _isLoadingMore = false;
  bool _hasMore = false;
  String? _errorMessage;
  int _nextOffset = 0;

  @override
  void initState() {
    super.initState();
    final arguments = widget.navigationArgs;
    _akinResults = arguments?.akinResults ?? const [];
    _akinPrompt = arguments?.initialQuery;
    _showAkinResults = _akinResults.isNotEmpty;

    if (!_showAkinResults) {
      final query = _akinPrompt?.trim() ?? '';
      if (query.isNotEmpty) _searchController.text = query;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        _load();
        _loadSavedWatches();
      });
    }
  }

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  Future<void> _load({bool reset = true}) async {
    if (_isLoading || _isLoadingMore) return;

    if (reset) {
      setState(() {
        _isLoading = true;
        _errorMessage = null;
        _showAkinResults = false;
      });
    } else {
      setState(() {
        _isLoadingMore = true;
        _errorMessage = null;
      });
    }

    try {
      final page = await _service.lister(
        recherche: _searchController.text,
        offset: reset ? 0 : _nextOffset,
        limit: 20,
      );

      if (!mounted) return;

      setState(() {
        if (reset) {
          _items
            ..clear()
            ..addAll(page.items);
        } else {
          _items.addAll(page.items);
        }
        _nextOffset = _items.length;
        _hasMore = page.hasMore;
      });
    } on ApiException catch (error) {
      if (!mounted) return;
      setState(() => _errorMessage = error.message);
    } on FormatException {
      if (!mounted) return;
      setState(() => _errorMessage = 'La réponse du catalogue est invalide.');
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _errorMessage = 'Impossible de charger les opportunités. Réessayez.';
      });
    } finally {
      if (mounted) {
        setState(() {
          _isLoading = false;
          _isLoadingMore = false;
        });
      }
    }
  }

  Future<void> _loadSavedWatches() async {
    try {
      final watches = await _service.mesSuivis();
      if (!mounted) return;
      setState(() {
        _savedWatches
          ..clear()
          ..addEntries(
            watches.map((watch) => MapEntry(watch.sourceItemId, watch)),
          );
      });
    } catch (_) {
      // La consultation du catalogue reste disponible si la liste de suivi
      // ne peut pas être chargée. L'état sera réessayé à la prochaine visite.
    }
  }

  Future<void> _toggleOpportunityWatch(OpportunityModel opportunity) async {
    final sourceItemId = opportunity.sourceItemId;
    if (sourceItemId.isEmpty || _savingWatchIds.contains(sourceItemId)) return;
    final existing = _savedWatches[sourceItemId];
    setState(() => _savingWatchIds.add(sourceItemId));
    try {
      if (existing == null) {
        final watch = await _service.suivre(opportunity);
        if (!mounted) return;
        setState(() => _savedWatches[sourceItemId] = watch);
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text(
              'Opportunité ajoutée à ton suivi. Les vérifications automatiques ne sont pas encore actives.',
            ),
          ),
        );
      } else {
        await _service.retirerSuivi(existing.id);
        if (!mounted) return;
        setState(() => _savedWatches.remove(sourceItemId));
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Opportunité retirée du suivi.')),
        );
      }
    } on ApiException catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(error.message)));
    } on FormatException {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Réponse de suivi invalide. Réessaie.')),
      );
    } catch (_) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Impossible de modifier le suivi. Réessaie.'),
        ),
      );
    } finally {
      if (mounted) setState(() => _savingWatchIds.remove(sourceItemId));
    }
  }

  Future<void> _openOfficialNotice(OpportunityModel opportunity) async {
    final rawUrl = opportunity.publicationUrl;
    if (rawUrl == null) return;

    final uri = Uri.tryParse(rawUrl);
    if (uri == null || !{'http', 'https'}.contains(uri.scheme)) return;

    try {
      await launchUrl(uri, mode: LaunchMode.externalApplication);
    } catch (_) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Impossible d’ouvrir cette page.')),
      );
    }
  }

  Widget _buildAttributionNotice() {
    return Container(
      width: double.infinity,
      margin: const EdgeInsets.fromLTRB(
        AppSpacing.md,
        AppSpacing.sm,
        AppSpacing.md,
        AppSpacing.sm,
      ),
      padding: const EdgeInsets.all(AppSpacing.md),
      decoration: BoxDecoration(
        color: AppColors.primarySurface,
        borderRadius: BorderRadius.circular(AppRadius.button),
        border: Border.all(
          color: AppColors.primaryLight.withValues(alpha: 0.75),
        ),
      ),
      child: const Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(
            Icons.info_outline_rounded,
            color: AppColors.primaryDark,
            size: 19,
          ),
          SizedBox(width: AppSpacing.sm),
          Expanded(
            child: Text(
              'Ce produit utilise l’API Grants.gov. Il n’est ni approuvé ni '
              'certifié par le département américain de la Santé et des Services sociaux.',
              style: TextStyle(
                color: AppColors.textPrimary,
                fontSize: 12,
                height: 1.4,
                fontWeight: FontWeight.w600,
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildSearchField() {
    return Padding(
      padding: const EdgeInsets.fromLTRB(
        AppSpacing.md,
        AppSpacing.xs,
        AppSpacing.md,
        AppSpacing.sm,
      ),
      child: TextField(
        controller: _searchController,
        textInputAction: TextInputAction.search,
        onSubmitted: (_) => _load(),
        decoration: InputDecoration(
          hintText: 'Rechercher une bourse, une formation, un appel…',
          prefixIcon: const Icon(Icons.search_rounded),
          suffixIcon: IconButton(
            tooltip: 'Lancer la recherche',
            onPressed: _isLoading ? null : _load,
            icon: const Icon(Icons.arrow_forward_rounded),
          ),
          filled: true,
          fillColor: AppColors.surfaceMuted,
          border: OutlineInputBorder(
            borderRadius: BorderRadius.circular(AppRadius.button),
            borderSide: const BorderSide(color: AppColors.divider),
          ),
          enabledBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(AppRadius.button),
            borderSide: const BorderSide(color: AppColors.divider),
          ),
          focusedBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(AppRadius.button),
            borderSide: const BorderSide(color: AppColors.primary, width: 1.4),
          ),
        ),
      ),
    );
  }

  Widget _buildEmptyState() {
    final hasSearch = _searchController.text.trim().isNotEmpty;
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(AppSpacing.xl),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              hasSearch
                  ? Icons.search_off_rounded
                  : Icons.travel_explore_rounded,
              size: 48,
              color: AppColors.textSecondary,
            ),
            const SizedBox(height: AppSpacing.md),
            Text(
              hasSearch
                  ? 'Aucun résultat pour cette recherche'
                  : 'Aucune opportunité disponible pour le moment',
              textAlign: TextAlign.center,
              style: const TextStyle(
                fontSize: 16,
                fontWeight: FontWeight.w700,
                color: AppColors.textPrimary,
              ),
            ),
            const SizedBox(height: AppSpacing.sm),
            const Text(
              'Les annonces sont récupérées depuis Grants.gov. '
              'Vérifiez toujours les conditions sur la fiche officielle.',
              textAlign: TextAlign.center,
              style: TextStyle(color: AppColors.textSecondary, height: 1.4),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildErrorState() {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(AppSpacing.xl),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(
              Icons.cloud_off_rounded,
              size: 42,
              color: AppColors.textSecondary,
            ),
            const SizedBox(height: AppSpacing.md),
            Text(
              _errorMessage ?? 'Le catalogue est indisponible.',
              textAlign: TextAlign.center,
              style: const TextStyle(color: AppColors.textPrimary, height: 1.4),
            ),
            const SizedBox(height: AppSpacing.md),
            OutlinedButton.icon(
              onPressed: _load,
              icon: const Icon(Icons.refresh_rounded),
              label: const Text('Réessayer'),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildEligibilitySection(OpportunityModel opportunity) {
    final classification = opportunity.classification;
    final eligibility = opportunity.eligibilite;
    final applicantTypes = opportunity.typesCandidats;

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(AppSpacing.sm),
      decoration: BoxDecoration(
        color: AppColors.surfaceMuted,
        borderRadius: BorderRadius.circular(AppRadius.button),
      ),
      child: Material(
        color: Colors.transparent,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'Pertinence et éligibilité',
              style: TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w700,
                color: AppColors.textPrimary,
              ),
            ),
            const SizedBox(height: 7),
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [
                _metadataChip(
                  classification.opportunityTypeLabel,
                  icon: Icons.category_outlined,
                ),
                _metadataChip(
                  classification.targetAudienceLabel,
                  icon: Icons.people_alt_outlined,
                ),
                _metadataChip(
                  classification.studentRelevanceLabel,
                  icon: Icons.school_outlined,
                ),
                if (classification.studentRelevanceScore != null)
                  _metadataChip(
                    'Indice étudiant indicatif : '
                    '${classification.studentRelevanceScore}/100',
                    icon: Icons.insights_outlined,
                  ),
                _metadataChip(
                  classification.fundingCoverageLabel,
                  icon: Icons.payments_outlined,
                ),
                if (opportunity.partageDesCouts == true)
                  _metadataChip(
                    'Partage des coûts exigé',
                    icon: Icons.account_balance_wallet_outlined,
                  ),
              ],
            ),
            const SizedBox(height: 9),
            if (classification.targetAudience == 'INDIVIDUALS' ||
                classification.targetAudience ==
                    'INDIVIDUALS_AND_ORGANIZATIONS' ||
                classification.targetAudience == 'UNRESTRICTED_ENTITY_TYPES')
              _classificationStatusLine(
                'Candidats individuels hors États-Unis',
                classification.individualEligibilityLabel,
              ),
            if (classification.targetAudience == 'ORGANIZATIONS' ||
                classification.targetAudience ==
                    'INDIVIDUALS_AND_ORGANIZATIONS' ||
                classification.targetAudience ==
                    'UNRESTRICTED_ENTITY_TYPES') ...[
              const SizedBox(height: 5),
              _classificationStatusLine(
                'Organisations étrangères',
                classification.organizationEligibilityLabel,
              ),
            ],
            if (classification.foreignComponentsAllowed == true) ...[
              const SizedBox(height: 5),
              _classificationStatusLine(
                'Composantes étrangères',
                'Certaines composantes peuvent être autorisées. Cela ne rend pas '
                    'automatiquement une organisation étrangère admissible.',
              ),
            ],
            if (eligibility != null && eligibility.isNotEmpty) ...[
              const SizedBox(height: 4),
              ExpansionTile(
                tilePadding: EdgeInsets.zero,
                childrenPadding: const EdgeInsets.only(bottom: AppSpacing.xs),
                visualDensity: VisualDensity.compact,
                title: Text(
                  eligibility,
                  maxLines: 3,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 12,
                    height: 1.4,
                    color: AppColors.textSecondary,
                  ),
                ),
                subtitle: const Text(
                  'Déplier pour lire les conditions intégrales de la source',
                  style: TextStyle(fontSize: 10),
                ),
                children: [
                  Align(
                    alignment: Alignment.centerLeft,
                    child: Text(
                      eligibility,
                      style: const TextStyle(
                        fontSize: 12,
                        height: 1.45,
                        color: AppColors.textPrimary,
                      ),
                    ),
                  ),
                ],
              ),
            ],
            if (applicantTypes.isNotEmpty) ...[
              const SizedBox(height: 3),
              ExpansionTile(
                tilePadding: EdgeInsets.zero,
                childrenPadding: const EdgeInsets.only(bottom: AppSpacing.xs),
                visualDensity: VisualDensity.compact,
                title: Text(
                  'Types de demandeurs indiqués (${applicantTypes.length})',
                  style: const TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w600,
                    color: AppColors.primaryDark,
                  ),
                ),
                children: [
                  Align(
                    alignment: Alignment.centerLeft,
                    child: Wrap(
                      spacing: 6,
                      runSpacing: 6,
                      children: applicantTypes
                          .map(
                            (type) => _metadataChip(
                              type,
                              icon: Icons.person_outline_rounded,
                            ),
                          )
                          .toList(growable: false),
                    ),
                  ),
                ],
              ),
            ],
            if (classification.evidence.isNotEmpty) ...[
              const SizedBox(height: 3),
              ExpansionTile(
                tilePadding: EdgeInsets.zero,
                childrenPadding: const EdgeInsets.only(bottom: AppSpacing.xs),
                visualDensity: VisualDensity.compact,
                title: Text(
                  'Pourquoi ce classement ? (${classification.evidence.length} indices)',
                  style: const TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w600,
                    color: AppColors.primaryDark,
                  ),
                ),
                children: classification.evidence
                    .map(
                      (item) => Padding(
                        padding: const EdgeInsets.only(bottom: 6),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Icon(
                              Icons.check_circle_outline_rounded,
                              size: 14,
                              color: AppColors.primaryDark,
                            ),
                            const SizedBox(width: 6),
                            Expanded(
                              child: Text(
                                item.explanation,
                                style: const TextStyle(
                                  fontSize: 11,
                                  height: 1.35,
                                  color: AppColors.textSecondary,
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                    )
                    .toList(growable: false),
              ),
            ],
            const SizedBox(height: 3),
            Text(
              'Classement ${classification.classifierVersion} · '
              '${classification.confidenceLabel}. '
              'Ces repères reposent sur les champs publiés par la source ; '
              'ils ne constituent pas une décision d’éligibilité ni une garantie '
              'de financement. Vérifiez toujours l’annonce officielle.',
              style: const TextStyle(
                fontSize: 10,
                height: 1.35,
                color: AppColors.textSecondary,
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _classificationStatusLine(String label, String value) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Icon(
          Icons.public_outlined,
          size: 15,
          color: AppColors.primaryDark,
        ),
        const SizedBox(width: 6),
        Expanded(
          child: RichText(
            text: TextSpan(
              style: const TextStyle(
                fontSize: 11,
                height: 1.35,
                color: AppColors.textSecondary,
              ),
              children: [
                TextSpan(
                  text: '$label : ',
                  style: const TextStyle(
                    color: AppColors.textPrimary,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                TextSpan(text: value),
              ],
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildOpportunityIllustration(OpportunityModel opportunity) {
    final asset = opportunity.illustrationAsset;
    if (asset == null) return const SizedBox.shrink();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        ClipRRect(
          borderRadius: BorderRadius.circular(AppRadius.card),
          child: AspectRatio(
            aspectRatio: 16 / 9,
            child: Image.asset(
              asset,
              width: double.infinity,
              fit: BoxFit.cover,
              excludeFromSemantics: true,
            ),
          ),
        ),
        const SizedBox(height: AppSpacing.xs),
        const Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(
              Icons.info_outline_rounded,
              size: 14,
              color: AppColors.textSecondary,
            ),
            SizedBox(width: 5),
            Expanded(
              child: Text(
                'Illustration éditoriale : elle ne représente ni les participants réels ni le lieu du concours.',
                style: TextStyle(
                  fontSize: 11,
                  height: 1.35,
                  color: AppColors.textSecondary,
                ),
              ),
            ),
          ],
        ),
      ],
    );
  }

  Widget _buildOpportunityCard(OpportunityModel opportunity) {
    final fundingCategories = opportunity.categoriesFinancement;
    final awardFloor = opportunity.montantMinimum;
    final awardCeiling = opportunity.montantMaximum;

    return Card(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.all(AppSpacing.md),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Container(
                  width: 38,
                  height: 38,
                  decoration: BoxDecoration(
                    color: AppColors.primarySurface,
                    borderRadius: BorderRadius.circular(11),
                  ),
                  child: const Icon(
                    Icons.workspace_premium_outlined,
                    color: AppColors.primaryDark,
                    size: 20,
                  ),
                ),
                const SizedBox(width: AppSpacing.sm),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        opportunity.titreAffiche,
                        style: const TextStyle(
                          fontSize: 16,
                          height: 1.3,
                          fontWeight: FontWeight.w700,
                          color: AppColors.textPrimary,
                        ),
                      ),
                      if (opportunity.agency != null) ...[
                        const SizedBox(height: 4),
                        Text(
                          opportunity.agency!,
                          style: const TextStyle(
                            fontSize: 12,
                            color: AppColors.textSecondary,
                          ),
                        ),
                      ],
                    ],
                  ),
                ),
              ],
            ),
            if (opportunity.illustrationAsset != null) ...[
              const SizedBox(height: AppSpacing.md),
              _buildOpportunityIllustration(opportunity),
            ],
            if (fundingCategories.isNotEmpty) ...[
              const SizedBox(height: AppSpacing.sm),
              Wrap(
                spacing: 6,
                runSpacing: 6,
                children: fundingCategories
                    .take(3)
                    .map(
                      (category) => _metadataChip(
                        category,
                        icon: Icons.category_outlined,
                      ),
                    )
                    .toList(growable: false),
              ),
            ],
            const SizedBox(height: AppSpacing.md),
            if (opportunity.dateLimite != null)
              _detailLine(
                icon: Icons.event_busy_outlined,
                label: 'Date limite',
                value: opportunity.dateLimite!,
              ),
            const SizedBox(height: AppSpacing.sm),
            _buildEligibilitySection(opportunity),
            if (awardFloor != null || awardCeiling != null) ...[
              const SizedBox(height: AppSpacing.sm),
              _detailLine(
                icon: Icons.payments_outlined,
                label: 'Montant indicatif',
                value: [
                  if (awardFloor != null) 'Min. $awardFloor',
                  if (awardCeiling != null) 'Max. $awardCeiling',
                ].join(' · '),
              ),
            ],
            const SizedBox(height: AppSpacing.md),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: opportunity.publicationUrl == null
                        ? null
                        : () => _openOfficialNotice(opportunity),
                    icon: const Icon(Icons.open_in_new_rounded, size: 17),
                    label: const Text('Annonce officielle'),
                  ),
                ),
                const SizedBox(width: AppSpacing.sm),
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed:
                        _savingWatchIds.contains(opportunity.sourceItemId)
                        ? null
                        : () => _toggleOpportunityWatch(opportunity),
                    icon: _savingWatchIds.contains(opportunity.sourceItemId)
                        ? const SizedBox(
                            width: 16,
                            height: 16,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : Icon(
                            _savedWatches.containsKey(opportunity.sourceItemId)
                                ? Icons.bookmark_added_rounded
                                : Icons.bookmark_add_outlined,
                            size: 17,
                          ),
                    label: Text(
                      _savedWatches.containsKey(opportunity.sourceItemId)
                          ? 'Suivi activé'
                          : 'Suivre',
                    ),
                  ),
                ),
              ],
            ),
            if (_savedWatches.containsKey(opportunity.sourceItemId)) ...[
              const SizedBox(height: AppSpacing.xs),
              Text(
                _savedWatches[opportunity.sourceItemId]?.monitoringAvailable ==
                        true
                    ? 'Surveillance active · les changements vérifiés seront signalés'
                    : 'Enregistrée · activation de la surveillance en attente',
                style: const TextStyle(
                  fontSize: 11,
                  color: AppColors.textSecondary,
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _metadataChip(String label, {required IconData icon}) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
      decoration: BoxDecoration(
        color: AppColors.surfaceMuted,
        borderRadius: BorderRadius.circular(AppRadius.chip),
        border: Border.all(color: AppColors.divider),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 13, color: AppColors.textSecondary),
          const SizedBox(width: 5),
          Flexible(
            child: Text(
              label,
              style: const TextStyle(
                fontSize: 11,
                color: AppColors.textSecondary,
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _detailLine({
    required IconData icon,
    required String label,
    required String value,
  }) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(icon, size: 17, color: AppColors.primaryDark),
        const SizedBox(width: 7),
        Text(
          '$label : ',
          style: const TextStyle(
            fontSize: 12,
            fontWeight: FontWeight.w700,
            color: AppColors.textPrimary,
          ),
        ),
        Expanded(
          child: Text(
            value,
            style: const TextStyle(
              fontSize: 12,
              color: AppColors.textSecondary,
              height: 1.35,
            ),
          ),
        ),
      ],
    );
  }

  String _agentOpportunityTypeLabel(String? value) => switch (value) {
    'JOB' => 'Emploi',
    'TENDER' => 'Marché public / appel d’offres',
    'COMPETITION' => 'Concours / compétition',
    'SCHOLARSHIP' => 'Bourse',
    'FELLOWSHIP' => 'Bourse de recherche',
    'INTERNSHIP' => 'Stage',
    'TRAINING' => 'Formation',
    'LEARNING_RESOURCE' => 'Cours ou ressource de formation',
    'RESEARCH_FUNDING' => 'Financement de recherche',
    'INSTITUTIONAL_FUNDING' => 'Subvention à une organisation',
    'OTHER_FUNDING' => 'Autre aide financière',
    'BUSINESS_SUPPORT' => 'Soutien à une entreprise',
    _ => 'Opportunité',
  };

  String _agentEligibilityLabel(String? value) => switch (value) {
    'EXPLICITLY_ALLOWED' =>
      'La source autorise explicitement les candidats internationaux.',
    'EXPLICITLY_RESTRICTED' =>
      'La source indique une restriction de nationalité ou de résidence.',
    'CONFLICTING_SIGNALS' =>
      'La source contient des indications contradictoires.',
    _ =>
      'Non précisée par la source — ce n’est ni une autorisation ni un refus.',
  };

  String _agentFundingLabel(String? value) => switch (value) {
    'FULLY_FUNDED_EXPLICIT' => 'Financement intégral explicitement annoncé.',
    'PARTIAL_FUNDING_EXPLICIT' =>
      'Financement partiel annoncé ; couverture intégrale non confirmée.',
    'COST_SHARING_REQUIRED' => 'Cofinancement exigé par la source.',
    'AWARD_AMOUNT_PUBLISHED' => 'Un montant d’aide est publié ; il ne prouve pas une prise en charge intégrale.',
    'NO_COST_SHARING_REPORTED' => 'Aucun cofinancement indiqué dans ce champ ; financement intégral non prouvé.',
    _ => 'Financement non précisé par la source.',
  };

  Future<void> _openAgentNotice(String? rawUrl) async {
    if (rawUrl == null || rawUrl.trim().isEmpty) return;
    final uri = Uri.tryParse(rawUrl);
    if (uri == null || !{'http', 'https'}.contains(uri.scheme)) return;
    try {
      await launchUrl(uri, mode: LaunchMode.externalApplication);
    } catch (_) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Impossible d’ouvrir l’annonce officielle.'),
        ),
      );
    }
  }

  String _webDiscoveryFamilyLabel(String? family) {
    final familyLabel = switch (family) {
      'linkedin_public' => 'LinkedIn public indexé',
      'facebook_public' => 'Facebook public indexé',
      'x_public' => 'X public indexé',
      'institutions_academia_communities' =>
        'Sources institutionnelles et académiques',
      'general_web' => 'Recherche Web générale',
      'african_opportunity_aggregators' => 'Agrégateurs d’opportunités Afrique',
      'benin_west_africa_opportunity_portals' =>
        'Sources régionales et spécialisées',
      'international_organizations_humanitarian' =>
        'Organisations internationales et humanitaire',
      'universities_scholarships_research_training' =>
        'Universités, bourses et recherche',
      _ => 'Piste Web',
    };
    return '$familyLabel · non vérifiée';
  }

  String _agentSourceHost(String? rawUrl) {
    final uri = rawUrl == null ? null : Uri.tryParse(rawUrl);
    final host = uri?.host.toLowerCase().replaceFirst(RegExp(r'^www\.'), '');
    if (host == null ||
        host.isEmpty ||
        !{'http', 'https'}.contains(uri?.scheme)) {
      return 'Hôte de publication non disponible';
    }
    return host;
  }

  String _agentAudienceLabel(String? value) => switch (value) {
    'INDIVIDUALS' => 'Personnes physiques',
    'INDIVIDUALS_AND_ORGANIZATIONS' => 'Personnes physiques et organisations',
    'ORGANIZATIONS' =>
      'Organisations uniquement — pas une candidature étudiante directe',
    'UNRESTRICTED_ENTITY_TYPES' =>
      'Types de demandeurs non restreints selon la source',
    'NOT_SPECIFIED' => 'Non précisé par la source',
    _ => 'Public cible à confirmer auprès de la source',
  };

  String _agentIndividualEligibilityLabel(String? value) => switch (value) {
    'EXPLICITLY_CONFIRMED' =>
      'La candidature individuelle est explicitement identifiée.',
    'EXPLICITLY_RESTRICTED' =>
      'La source indique une candidature réservée aux organisations.',
    'CONFLICTING_SIGNALS' =>
      'La source contient des indications contradictoires.',
    _ => 'La possibilité de candidater en tant que personne physique n’est pas précisée.',
  };

  String _agentStudentTargetLabel(String? value) => switch (value) {
    'EXPLICITLY_CONFIRMED' =>
      'Les étudiants sont explicitement mentionnés comme public candidat.',
    'EXPLICITLY_RESTRICTED' =>
      'La source exclut explicitement les candidatures étudiantes.',
    _ => 'La source ne confirme pas que les étudiants peuvent candidater directement.',
  };

  String _agentBeninEligibilityLabel(String? value) => switch (value) {
    'EXPLICITLY_CONFIRMED' =>
      'Les candidats du Bénin sont explicitement admissibles selon la source.',
    'EXPLICITLY_RESTRICTED' =>
      'La source indique une restriction concernant les candidats béninois.',
    'CONFLICTING_SIGNALS' =>
      'Les indications concernant le Bénin sont contradictoires.',
    _ =>
      'Non précisée par la source — ce n’est ni une autorisation ni un refus.',
  };

  String _agentStudentRelevanceLabel(String? value) => switch (value) {
    'DIRECT' => 'Directe : les étudiants sont identifiés dans les conditions.',
    'POTENTIALLY_DIRECT' =>
      'Potentiellement directe : le public étudiant reste à confirmer.',
    'EARLY_CAREER_RESEARCH' => 'Recherche en début de carrière : le niveau d’études requis reste à vérifier.',
    'INDIVIDUAL_RELEVANT' =>
      'Candidature individuelle identifiée, mais public étudiant non confirmé.',
    'INDIRECT_INSTITUTIONAL' => 'Indirecte : financement destiné à un établissement, pas directement à un étudiant.',
    'INSTITUTIONAL' =>
      'Institutionnelle : la candidature est portée par une organisation.',
    _ => 'Non déterminée à partir des informations structurées disponibles.',
  };

  String? _agentSourceAmount(String? raw) {
    final value = raw?.trim();
    if (value == null ||
        value.isEmpty ||
        {
          'none',
          'n/a',
          'na',
          'not specified',
          'not available',
        }.contains(value.toLowerCase())) {
      return null;
    }
    return value;
  }

  Widget _akinResultSection({required String title, required Widget child}) {
    return SizedBox(
      width: double.infinity,
      child: Padding(
        padding: const EdgeInsets.only(top: AppSpacing.md),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              title,
              textAlign: TextAlign.start,
              style: const TextStyle(
                color: AppColors.textPrimary,
                fontSize: 12,
                fontWeight: FontWeight.w700,
              ),
            ),
            const SizedBox(height: AppSpacing.xs),
            child,
          ],
        ),
      ),
    );
  }

  String _officialPageFactLabel(String? fieldPath) => switch (fieldPath) {
    'opportunity.organizer' => 'Organisateur indiqué',
    'application.opening_date' => 'Ouverture des candidatures',
    'application.deadline' => 'Date limite publiée',
    'application.url' => 'Lien de candidature',
    'eligibility.countries' => 'Pays ou nationalités admissibles',
    'eligibility.description' => 'Conditions d’admission',
    'opportunity.study_level' => 'Niveau d’études',
    'funding.description' => 'Financement annoncé',
    'opportunity.location' => 'Lieu',
    'opportunity.duration' => 'Durée',
    'opportunity.description' => 'Contenu du programme',
    'opportunity.program_start_date' => 'Début du programme',
    'opportunity.program_end_date' => 'Fin du programme',
    'opportunity.cohort_dates' => 'Dates de cohorte',
    'opportunity.dates' => 'Dates du programme',
    'eligibility.age' => 'Âge requis',
    'application.requirements' => 'Documents à fournir',
    'contact.details' => 'Contact',
    _ => 'Information publiée',
  };

  Widget _buildEdxCourseDetails(AgentOpportunityResult result) {
    final hasDetails =
        result.courseLanguages.isNotEmpty ||
        result.courseLevel?.trim().isNotEmpty == true ||
        result.courseEnrollmentStart?.trim().isNotEmpty == true ||
        result.courseEnrollmentEnd?.trim().isNotEmpty == true ||
        result.hasAuditTrack != null ||
        result.courseRuns.isNotEmpty;
    if (!hasDetails) return const SizedBox.shrink();

    String levelLabel(String? level) => switch (level?.toLowerCase()) {
      'introductory' => 'Débutant',
      'beginner' => 'Débutant',
      'intermediate' => 'Intermédiaire',
      'advanced' => 'Avancé',
      'mixed' => 'Tous niveaux',
      _ => level ?? 'Non précisé',
    };

    String dateLabel(Object? value) {
      final raw = value?.toString().trim();
      if (raw == null || raw.isEmpty) return '';
      final parsed = DateTime.tryParse(raw);
      if (parsed == null) return raw;
      final day = parsed.day.toString().padLeft(2, '0');
      final month = parsed.month.toString().padLeft(2, '0');
      return '$day/$month/${parsed.year}';
    }

    final runLines = <String>[];
    for (final run in result.courseRuns.take(3)) {
      final start = dateLabel(run['start']);
      final end = dateLabel(run['end']);
      final language = run['language']?.toString();
      final pacing = run['pacing']?.toString();
      final effortMin = run['min_effort_hours_per_week'];
      final effortMax = run['max_effort_hours_per_week'];
      final details = <String>[
        if (start.isNotEmpty || end.isNotEmpty)
          'Session : ${start.isEmpty ? 'début non indiqué' : start} – ${end.isEmpty ? 'fin non indiquée' : end}',
        if (language?.isNotEmpty == true) 'Langue : $language',
        if (pacing?.isNotEmpty == true) 'Rythme : $pacing',
        if (effortMin is num && effortMax is num)
          'Charge indicative : $effortMin–$effortMax h/semaine',
        if (effortMin is num && effortMax == null)
          'Charge indicative : au moins $effortMin h/semaine',
      ];
      if (details.isNotEmpty) runLines.add(details.join(' · '));

      final seats = run['seats'];
      if (seats is List) {
        for (final rawSeat in seats.whereType<Map>().take(4)) {
          final type = rawSeat['type']?.toString();
          if (type == null || type.isEmpty) continue;
          final price = rawSeat['price']?.toString();
          final currency = rawSeat['currency']?.toString();
          final hasPrice = price?.trim().isNotEmpty == true;
          final priceLabel = hasPrice
              ? ' — $price ${currency ?? ''}'.trimRight()
              : ' — tarif non indiqué';
          runLines.add('Formule $type$priceLabel');
        }
      }
    }

    return _akinResultSection(
      title: 'Détails de la formation edX',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (result.courseLanguages.isNotEmpty)
            _detailLine(
              icon: Icons.language_rounded,
              label: 'Langue(s) d’enseignement',
              value: result.courseLanguages.join(' · '),
            ),
          if (result.courseLevel?.trim().isNotEmpty == true)
            _detailLine(
              icon: Icons.school_outlined,
              label: 'Niveau annoncé',
              value: levelLabel(result.courseLevel),
            ),
          if (result.courseEnrollmentStart?.trim().isNotEmpty == true ||
              result.courseEnrollmentEnd?.trim().isNotEmpty == true)
            _detailLine(
              icon: Icons.event_available_outlined,
              label: 'Période d’inscription au cours',
              value:
                  '${dateLabel(result.courseEnrollmentStart).isEmpty ? 'Début non indiqué' : dateLabel(result.courseEnrollmentStart)} – '
                  '${dateLabel(result.courseEnrollmentEnd).isEmpty ? 'fin non indiquée' : dateLabel(result.courseEnrollmentEnd)}',
            ),
          if (result.hasFreeAuditTrack == true)
            const Padding(
              padding: EdgeInsets.only(top: AppSpacing.xs),
              child: Text(
                'Une formule d’audit est explicitement tarifée à 0 dans au moins une session. Les évaluations ou le certificat peuvent rester payants.',
                style: TextStyle(
                  color: AppColors.textSecondary,
                  fontSize: 11,
                  height: 1.4,
                ),
              ),
            )
          else if (result.hasAuditTrack == true)
            const Padding(
              padding: EdgeInsets.only(top: AppSpacing.xs),
              child: Text(
                'Une formule d’audit est signalée, mais son prix nul n’est pas confirmé dans les données reçues.',
                style: TextStyle(
                  color: AppColors.textSecondary,
                  fontSize: 11,
                  height: 1.4,
                ),
              ),
            ),
          if (result.hasPaidOrVerifiedTrack == true)
            const Padding(
              padding: EdgeInsets.only(top: AppSpacing.xs),
              child: Text(
                'Une formule vérifiée ou payante est également disponible ; son tarif peut varier selon la session.',
                style: TextStyle(
                  color: AppColors.textSecondary,
                  fontSize: 11,
                  height: 1.4,
                ),
              ),
            ),
          if (runLines.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.sm),
            ...runLines.map(
              (line) => Padding(
                padding: const EdgeInsets.only(bottom: AppSpacing.xs),
                child: Text(
                  '• $line',
                  style: const TextStyle(
                    color: AppColors.textSecondary,
                    fontSize: 11,
                    height: 1.4,
                  ),
                ),
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildAkinResultCard(AgentOpportunityResult result) {
    final isWebSearchLead = result.isWebSearchLead;
    final sourceAmounts = <String>[
      if (_agentSourceAmount(result.awardFloor) != null)
        'Plancher : ${_agentSourceAmount(result.awardFloor)}',
      if (_agentSourceAmount(result.awardCeiling) != null)
        'Plafond : ${_agentSourceAmount(result.awardCeiling)}',
      if (_agentSourceAmount(result.awardAmountText) != null)
        'Montant : ${_agentSourceAmount(result.awardAmountText)}',
    ];
    final warnings = result.warnings
        .map((warning) => warning.trim())
        .where((warning) => warning.isNotEmpty)
        .toSet()
        .take(3)
        .toList(growable: false);
    final evidence = result.evidence
        .where(
          (item) => (item['explanation'] ?? '').toString().trim().isNotEmpty,
        )
        .take(3)
        .toList(growable: false);
    final matchReasons = result.matchReasons
        .map((reason) => reason.trim())
        .where((reason) => reason.isNotEmpty)
        .take(3)
        .toList(growable: false);

    return Card(
      margin: EdgeInsets.zero,
      child: ExpansionTile(
        tilePadding: const EdgeInsets.symmetric(
          horizontal: AppSpacing.md,
          vertical: AppSpacing.xs,
        ),
        childrenPadding: const EdgeInsets.fromLTRB(
          AppSpacing.md,
          0,
          AppSpacing.md,
          AppSpacing.md,
        ),
        leading: Container(
          width: 38,
          height: 38,
          decoration: BoxDecoration(
            color: AppColors.primarySurface,
            borderRadius: BorderRadius.circular(11),
          ),
          child: const Icon(
            Icons.workspace_premium_outlined,
            color: AppColors.primaryDark,
            size: 20,
          ),
        ),
        title: Text(
          result.title,
          maxLines: 3,
          overflow: TextOverflow.ellipsis,
          style: const TextStyle(
            color: AppColors.textPrimary,
            fontSize: 14,
            height: 1.3,
            fontWeight: FontWeight.w700,
          ),
        ),
        subtitle: Padding(
          padding: const EdgeInsets.only(top: 5),
          child: Text(
            [
              if (isWebSearchLead)
                _webDiscoveryFamilyLabel(result.discoveryFamily)
              else
                _agentOpportunityTypeLabel(result.opportunityType),
              if (result.publicationFreshness ==
                  'OLD_PUBLICATION_STATUS_UNCONFIRMED')
                'Publication ancienne · statut à confirmer'
              else if (result.applicationStatus == 'DEADLINE_NOT_SPECIFIED')
                isWebSearchLead
                    ? 'Date limite non examinée par Akin'
                    : 'Date limite non précisée par la source'
              else if (result.applicationStatus == 'UPCOMING')
                'Candidatures à venir'
              else if (result.applicationStatus == 'OPEN_UNTIL_DATE')
                'Date limite connue · ouverture à confirmer',
              if (result.provider?.trim().isNotEmpty == true)
                'Source : ${result.provider}',
              if (result.agency?.trim().isNotEmpty == true)
                result.agency!.replaceAll('\n', ' · '),
              if (result.matchLevel == 'POTENTIAL') 'Piste à vérifier',
            ].join(' · '),
            maxLines: 3,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(
              color: AppColors.textSecondary,
              fontSize: 11,
              height: 1.35,
            ),
          ),
        ),
        children: [
          SizedBox(
            width: double.infinity,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                _detailLine(
                  icon: Icons.source_outlined,
                  label: 'Source de publication',
                  value: result.provider?.trim().isNotEmpty == true
                      ? result.provider!
                      : _agentSourceHost(result.publicationUrl),
                ),
                if (result.agency?.trim().isNotEmpty == true) ...[
                  const SizedBox(height: AppSpacing.sm),
                  _detailLine(
                    icon: Icons.account_balance_outlined,
                    label: 'Organisme ou contact indiqué',
                    value: result.agency!.replaceAll('\n', ' · '),
                  ),
                ],
                if (result.attribution?.trim().isNotEmpty == true) ...[
                  const SizedBox(height: AppSpacing.sm),
                  _detailLine(
                    icon: Icons.info_outline_rounded,
                    label: 'Attribution',
                    value: result.attribution!,
                  ),
                ],
                if (!isWebSearchLead &&
                    result.provider == 'edX' &&
                    (result.courseRuns.isNotEmpty ||
                        result.courseLanguages.isNotEmpty ||
                        result.hasAuditTrack != null))
                  _buildEdxCourseDetails(result),
                if (isWebSearchLead &&
                    !result.isOfficialPageInspected &&
                    result.titleSignals.isNotEmpty)
                  _akinResultSection(
                    title: 'Ce que le titre annonce (à confirmer)',
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: result.titleSignals
                          .map(
                            (signal) => Padding(
                              padding: const EdgeInsets.only(
                                bottom: AppSpacing.xs,
                              ),
                              child: Text(
                                '• $signal',
                                style: const TextStyle(
                                  color: AppColors.textSecondary,
                                  fontSize: 11,
                                  height: 1.4,
                                ),
                              ),
                            ),
                          )
                          .toList(growable: false),
                    ),
                  ),
                if (isWebSearchLead && !result.isOfficialPageInspected)
                  _akinResultSection(
                    title: 'Vérification',
                    child: Text(
                      result.officialPageInspectionStatus ==
                              'REPORTING_NOT_APPROVED'
                          ? 'La page officielle a été consultée par Akin, mais l’AUF n’a pas autorisé le partage des faits extraits dans cette réponse. Ouvre la page officielle pour consulter les informations directement.'
                          : 'Piste découverte par recherche Web. La page d’origine n’a pas encore été consultée.',
                      style: const TextStyle(
                        color: AppColors.textSecondary,
                        fontSize: 11,
                        height: 1.4,
                      ),
                    ),
                  ),
                if ((result.isOfficialPageInspected ||
                        result.officialPageInspectionStatus ==
                            'REPORTING_NOT_APPROVED') &&
                    result.officialPageUrl?.isNotEmpty == true)
                  _akinResultSection(
                    title: 'Source officielle consultée',
                    child: TextButton.icon(
                      onPressed: () =>
                          _openAgentNotice(result.officialPageUrl!),
                      icon: const Icon(Icons.open_in_new_rounded, size: 15),
                      label: const Text('Ouvrir la page officielle'),
                      style: TextButton.styleFrom(
                        padding: EdgeInsets.zero,
                        alignment: Alignment.centerLeft,
                        visualDensity: VisualDensity.compact,
                      ),
                    ),
                  ),
                if (result.isOfficialPageInspected &&
                    result.officialPageFacts.isEmpty)
                  _akinResultSection(
                    title: 'Page officielle consultée',
                    child: Text(
                      result.officialPageFieldStatuses.any(
                            (field) =>
                                field['evidence_status']
                                    ?.toString()
                                    .toUpperCase() ==
                                'UNVERIFIED',
                          )
                          ? 'La page a été consultée, mais certaines mentions ne contiennent pas de fait structuré pouvant être restitué de façon fiable. Les champs concernés restent à vérifier.'
                          : 'La page a bien été consultée, mais aucun des champs recherchés n’y était explicitement indiqué.',
                      style: const TextStyle(
                        color: AppColors.textSecondary,
                        fontSize: 11,
                        height: 1.4,
                      ),
                    ),
                  ),
                if (result.isOfficialPageInspected &&
                    result.officialPageFacts.isNotEmpty &&
                    result.officialPageFieldStatuses.any(
                      (field) =>
                          field['evidence_status']?.toString().toUpperCase() ==
                          'UNVERIFIED',
                    ))
                  _akinResultSection(
                    title: 'Mentions non exploitables',
                    child: Text(
                      result.officialPageFieldStatuses
                              .where(
                                (field) =>
                                    field['evidence_status']
                                        ?.toString()
                                        .toUpperCase() ==
                                    'UNVERIFIED',
                              )
                              .map(
                                (field) => _officialPageFactLabel(
                                  field['field_path']?.toString(),
                                ),
                              )
                              .toSet()
                              .join(' · ') +
                          ' : la page comporte une mention, mais Akin ne la présente pas comme un fait confirmé.',
                      style: const TextStyle(
                        color: AppColors.textSecondary,
                        fontSize: 11,
                        height: 1.4,
                      ),
                    ),
                  ),
                if (result.isOfficialPageInspected &&
                    result.officialPageFieldStatuses.any(
                      (field) =>
                          field['status']?.toString().toUpperCase() ==
                          'CONFLICTING',
                    ))
                  _akinResultSection(
                    title: 'Informations contradictoires',
                    child: Text(
                      result.officialPageFieldStatuses
                              .where(
                                (field) =>
                                    field['status']?.toString().toUpperCase() ==
                                    'CONFLICTING',
                              )
                              .map(
                                (field) => _officialPageFactLabel(
                                  field['field_path']?.toString(),
                                ),
                              )
                              .toSet()
                              .join(' · ') +
                          ' : aucune valeur unique retenue. Consulte la page officielle.',
                      style: const TextStyle(
                        color: AppColors.textSecondary,
                        fontSize: 11,
                        height: 1.4,
                      ),
                    ),
                  ),
                if (result.isOfficialPageInspected &&
                    result.officialPageFieldStatuses.any(
                      (field) =>
                          field['status']?.toString().toUpperCase() ==
                          'MISSING',
                    ))
                  _akinResultSection(
                    title: 'Informations non précisées par la page',
                    child: Text(
                      result.officialPageFieldStatuses
                          .where(
                            (field) =>
                                field['status']?.toString().toUpperCase() ==
                                'MISSING',
                          )
                          .map(
                            (field) => _officialPageFactLabel(
                              field['field_path']?.toString(),
                            ),
                          )
                          .toSet()
                          .join(' · '),
                      style: const TextStyle(
                        color: AppColors.textSecondary,
                        fontSize: 11,
                        height: 1.4,
                      ),
                    ),
                  ),
                if (result.isOfficialPageInspected &&
                    result.officialPageFacts.isNotEmpty)
                  _akinResultSection(
                    title: 'Faits relevés sur la page officielle',
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: result.officialPageFacts
                          .map((fact) {
                            final fieldPath = fact['field_path']?.toString();
                            final label = _officialPageFactLabel(fieldPath);
                            final value = fact['value']?.toString() ?? '';
                            final factStatus = fact['status']
                                ?.toString()
                                .toUpperCase();
                            final sourceUrl =
                                fact['source_url']?.toString() ?? '';
                            final requirementItems =
                                fieldPath == 'application.requirements'
                                ? value
                                      .split(';')
                                      .map((item) => item.trim())
                                      .where((item) => item.isNotEmpty)
                                      .toList(growable: false)
                                : const <String>[];
                            final parsedApplicationUri = Uri.tryParse(value);
                            final isApplicationUrl =
                                fieldPath == 'application.url' &&
                                parsedApplicationUri != null &&
                                {
                                  'http',
                                  'https',
                                }.contains(parsedApplicationUri.scheme);
                            return Padding(
                              padding: const EdgeInsets.only(
                                bottom: AppSpacing.sm,
                              ),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    label,
                                    style: const TextStyle(
                                      color: AppColors.textPrimary,
                                      fontSize: 11,
                                      fontWeight: FontWeight.w700,
                                    ),
                                  ),
                                  const SizedBox(height: 2),
                                  if (factStatus == 'CONFLICTING')
                                    Padding(
                                      padding: const EdgeInsets.only(bottom: 2),
                                      child: Text(
                                        'Éléments contradictoires : aucune valeur unique retenue',
                                        style: TextStyle(
                                          color: AppColors.textSecondary,
                                          fontSize: 10,
                                          fontWeight: FontWeight.w600,
                                        ),
                                      ),
                                    ),
                                  if (isApplicationUrl)
                                    TextButton.icon(
                                      onPressed: () => _openAgentNotice(value),
                                      icon: const Icon(
                                        Icons.open_in_new_rounded,
                                        size: 15,
                                      ),
                                      label: const Text(
                                        'Accéder au portail AUF',
                                      ),
                                      style: TextButton.styleFrom(
                                        padding: EdgeInsets.zero,
                                        alignment: Alignment.centerLeft,
                                        visualDensity: VisualDensity.compact,
                                      ),
                                    )
                                  else if (requirementItems.length > 1)
                                    Column(
                                      crossAxisAlignment:
                                          CrossAxisAlignment.start,
                                      children: requirementItems
                                          .map(
                                            (item) => Padding(
                                              padding: const EdgeInsets.only(
                                                bottom: 2,
                                              ),
                                              child: Text(
                                                '• $item',
                                                style: const TextStyle(
                                                  color: AppColors.textPrimary,
                                                  fontSize: 12,
                                                  height: 1.35,
                                                ),
                                              ),
                                            ),
                                          )
                                          .toList(growable: false),
                                    )
                                  else
                                    Text(
                                      value,
                                      style: const TextStyle(
                                        color: AppColors.textPrimary,
                                        fontSize: 12,
                                        height: 1.35,
                                      ),
                                    ),
                                  if (sourceUrl.isNotEmpty)
                                    Text(
                                      'Source : ${_agentSourceHost(sourceUrl)}',
                                      style: const TextStyle(
                                        color: AppColors.textSecondary,
                                        fontSize: 10,
                                      ),
                                    ),
                                ],
                              ),
                            );
                          })
                          .toList(growable: false),
                    ),
                  ),
                if (isWebSearchLead &&
                    result.isOfficialPageInspected &&
                    result.fundingEvidenceStatus == 'CONFIRMED' &&
                    (result.fundingCoverage == null ||
                        result.fundingCoverage == 'NOT_SPECIFIED'))
                  _akinResultSection(
                    title: 'Interprétation du financement',
                    child: const Text(
                      'La page officielle fournit des éléments financiers, mais ceux-ci ne prouvent pas que tous les frais sont couverts. Le financement intégral reste à confirmer.',
                      style: TextStyle(
                        color: AppColors.textSecondary,
                        fontSize: 11,
                        height: 1.4,
                      ),
                    ),
                  ),
                if (result.applicationStatusLabel?.isNotEmpty == true) ...[
                  const SizedBox(height: AppSpacing.sm),
                  _detailLine(
                    icon: Icons.event_available_outlined,
                    label: 'Candidatures',
                    value: result.applicationStatusLabel!,
                  ),
                ],
                if (!isWebSearchLead) ...[
                  if (result.openDate?.isNotEmpty == true) ...[
                    const SizedBox(height: AppSpacing.sm),
                    _detailLine(
                      icon: Icons.event_available_outlined,
                      label: 'Ouverture',
                      value: result.openDate!,
                    ),
                  ],
                  if (result.closeDate?.isNotEmpty == true) ...[
                    const SizedBox(height: AppSpacing.sm),
                    _detailLine(
                      icon: Icons.event_busy_outlined,
                      label: 'Date limite',
                      value: result.closeDate!,
                    ),
                  ],
                  if (result.cohortLabel?.isNotEmpty == true) ...[
                    const SizedBox(height: AppSpacing.sm),
                    _detailLine(
                      icon: Icons.groups_2_outlined,
                      label: 'Cohorte / rentrée',
                      value: result.cohortLabel!,
                    ),
                  ],
                  if (result.programStartDate?.isNotEmpty == true) ...[
                    const SizedBox(height: AppSpacing.sm),
                    _detailLine(
                      icon: Icons.play_circle_outline,
                      label: 'Début du programme',
                      value: result.programStartDate!,
                    ),
                  ],
                  if (result.programEndDate?.isNotEmpty == true) ...[
                    const SizedBox(height: AppSpacing.sm),
                    _detailLine(
                      icon: Icons.flag_outlined,
                      label: 'Fin du programme',
                      value: result.programEndDate!,
                    ),
                  ],
                  const SizedBox(height: AppSpacing.sm),
                  _detailLine(
                    icon: Icons.people_outline_rounded,
                    label: 'Public cible',
                    value:
                        isWebSearchLead &&
                            (result.targetAudience == null ||
                                result.targetAudience == 'NOT_SPECIFIED')
                        ? 'Non vérifié : la page d’origine n’a pas été consultée.'
                        : _agentAudienceLabel(result.targetAudience),
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  _detailLine(
                    icon: Icons.person_outline_rounded,
                    label: 'Candidature individuelle',
                    value:
                        isWebSearchLead &&
                            result.individualApplicationEligibility ==
                                'NOT_STATED'
                        ? 'Non vérifié : les modalités de candidature individuelle n’ont pas été consultées.'
                        : _agentIndividualEligibilityLabel(
                            result.individualApplicationEligibility,
                          ),
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  _detailLine(
                    icon: Icons.school_outlined,
                    label: 'Public étudiant',
                    value:
                        isWebSearchLead &&
                            result.studentTargetEligibility == 'NOT_STATED'
                        ? 'Non vérifié : les conditions visant les étudiants n’ont pas été consultées.'
                        : _agentStudentTargetLabel(
                            result.studentTargetEligibility,
                          ),
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  _detailLine(
                    icon: Icons.public_rounded,
                    label: 'Admissibilité au Bénin',
                    value:
                        isWebSearchLead &&
                            result.beninSpecificEligibility == 'NOT_STATED'
                        ? 'Non vérifié : les conditions liées à la nationalité béninoise n’ont pas été consultées.'
                        : _agentBeninEligibilityLabel(
                            result.beninSpecificEligibility,
                          ),
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  _detailLine(
                    icon: Icons.language_rounded,
                    label: 'Éligibilité internationale',
                    value:
                        isWebSearchLead &&
                            result.internationalEligibility == 'NOT_STATED'
                        ? 'Non vérifié : les conditions d’éligibilité internationale n’ont pas été consultées.'
                        : _agentEligibilityLabel(
                            result.internationalEligibility,
                          ),
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  _detailLine(
                    icon: Icons.school_outlined,
                    label: 'Pertinence étudiante',
                    value:
                        isWebSearchLead &&
                            (result.studentRelevance == null ||
                                result.studentRelevance == 'UNKNOWN')
                        ? 'Non déterminée : la page du programme n’a pas été consultée.'
                        : _agentStudentRelevanceLabel(result.studentRelevance),
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  _detailLine(
                    icon: Icons.payments_outlined,
                    label: 'Financement',
                    value:
                        isWebSearchLead &&
                            (result.fundingCoverage == null ||
                                result.fundingCoverage == 'NOT_SPECIFIED')
                        ? 'Non vérifié : gratuité, frais annexes et frais de certification non contrôlés.'
                        : _agentFundingLabel(result.fundingCoverage),
                  ),
                  if (sourceAmounts.isNotEmpty) ...[
                    const SizedBox(height: AppSpacing.sm),
                    _detailLine(
                      icon: Icons.currency_exchange_rounded,
                      label: 'Montants publiés par la source',
                      value: sourceAmounts.join(' · '),
                    ),
                  ],
                  if (result.fundingBenefits.isNotEmpty) ...[
                    const SizedBox(height: AppSpacing.sm),
                    _detailLine(
                      icon: Icons.card_giftcard_outlined,
                      label: 'Aides mentionnées',
                      value: result.fundingBenefits.join(' · '),
                    ),
                  ],
                ],
                if (!isWebSearchLead && matchReasons.isNotEmpty)
                  _akinResultSection(
                    title: 'Pourquoi cette piste apparaît',
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: matchReasons
                          .map(
                            (reason) => Padding(
                              padding: const EdgeInsets.only(
                                bottom: AppSpacing.xs,
                              ),
                              child: Text(
                                '• $reason',
                                textAlign: TextAlign.start,
                                style: const TextStyle(
                                  color: AppColors.textSecondary,
                                  fontSize: 11,
                                  height: 1.4,
                                ),
                              ),
                            ),
                          )
                          .toList(growable: false),
                    ),
                  ),
                if (!isWebSearchLead && warnings.isNotEmpty)
                  _akinResultSection(
                    title: 'À vérifier avant de postuler',
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: warnings
                          .map(
                            (warning) => Padding(
                              padding: const EdgeInsets.only(
                                bottom: AppSpacing.xs,
                              ),
                              child: Text(
                                '• $warning',
                                textAlign: TextAlign.start,
                                style: const TextStyle(
                                  color: AppColors.textSecondary,
                                  fontSize: 11,
                                  height: 1.4,
                                ),
                              ),
                            ),
                          )
                          .toList(growable: false),
                    ),
                  ),
                if (!isWebSearchLead && evidence.isNotEmpty)
                  _akinResultSection(
                    title: 'Éléments source utilisés pour le classement',
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: evidence
                          .map(
                            (item) => Padding(
                              padding: const EdgeInsets.only(
                                bottom: AppSpacing.xs,
                              ),
                              child: Text(
                                '• ${item['explanation']}',
                                textAlign: TextAlign.start,
                                style: const TextStyle(
                                  color: AppColors.textSecondary,
                                  fontSize: 11,
                                  height: 1.4,
                                ),
                              ),
                            ),
                          )
                          .toList(growable: false),
                    ),
                  ),
                if (!isWebSearchLead &&
                    result.attribution?.trim().isNotEmpty == true) ...[
                  const SizedBox(height: AppSpacing.md),
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(AppSpacing.sm),
                    decoration: BoxDecoration(
                      color: AppColors.surfaceMuted,
                      borderRadius: BorderRadius.circular(AppRadius.card),
                    ),
                    child: result.provider == 'The Stack'
                        ? Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Text(
                                'Mention d’attribution du fournisseur :',
                                style: TextStyle(
                                  color: AppColors.textSecondary,
                                  fontSize: 10,
                                  height: 1.35,
                                ),
                              ),
                              TextButton(
                                onPressed: () => _openAgentNotice(
                                  'https://jobs.trythestack.co',
                                ),
                                style: TextButton.styleFrom(
                                  padding: EdgeInsets.zero,
                                  minimumSize: Size.zero,
                                  tapTargetSize:
                                      MaterialTapTargetSize.shrinkWrap,
                                ),
                                child: const Text('Jobs from The Stack'),
                              ),
                            ],
                          )
                        : Text(
                            'Mention d’attribution du fournisseur : ${result.attribution!.trim()}',
                            textAlign: TextAlign.start,
                            style: const TextStyle(
                              color: AppColors.textSecondary,
                              fontSize: 10,
                              height: 1.35,
                            ),
                          ),
                  ),
                ],
                const SizedBox(height: AppSpacing.md),
                SizedBox(
                  width: double.infinity,
                  child: OutlinedButton.icon(
                    onPressed: result.publicationUrl == null
                        ? null
                        : () => _openAgentNotice(result.publicationUrl),
                    icon: const Icon(Icons.open_in_new_rounded, size: 17),
                    label: Text(
                      isWebSearchLead
                          ? 'Ouvrir la page trouvée'
                          : 'Consulter l’annonce officielle',
                    ),
                  ),
                ),
                if (result.applicationUrl?.trim().isNotEmpty == true) ...[
                  const SizedBox(height: AppSpacing.sm),
                  SizedBox(
                    width: double.infinity,
                    child: FilledButton.icon(
                      onPressed: () => _openAgentNotice(result.applicationUrl),
                      icon: const Icon(Icons.launch_rounded, size: 17),
                      label: const Text('Candidater auprès de l’employeur'),
                    ),
                  ),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }

  String _displayAkinPromptSummary(String? prompt) {
    final value = prompt?.trim() ?? '';
    if (value.isEmpty) return '';
    final firstSentence = value
        .split(RegExp(r'(?<=[.!?])\s+|[\r\n]+'))
        .first
        .trim();
    final concise = firstSentence.replaceFirst(
      RegExp(
        r'^(?:(?:je\s+)?(?:recherche|cherche|trouve)|find|search for)\s+',
        caseSensitive: false,
      ),
      '',
    );
    final summary = concise.isEmpty ? firstSentence : concise;
    return summary.length > 180
        ? '${summary.substring(0, 177).trimRight()}…'
        : summary;
  }

  Widget _buildAkinResultsContent() {
    return ListView.separated(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.fromLTRB(
        AppSpacing.md,
        AppSpacing.md,
        AppSpacing.md,
        AppSpacing.xl,
      ),
      itemCount: _akinResults.length + 2,
      separatorBuilder: (_, __) => const SizedBox(height: AppSpacing.md),
      itemBuilder: (context, index) {
        if (index == 0) {
          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'Résultats trouvés par Akin',
                style: Theme.of(context).textTheme.titleMedium,
              ),
              if (_akinPrompt?.isNotEmpty == true) ...[
                const SizedBox(height: AppSpacing.xs),
                Text(
                  'Recherche : ${_displayAkinPromptSummary(_akinPrompt)}',
                  style: const TextStyle(
                    color: AppColors.textSecondary,
                    fontSize: 12,
                  ),
                ),
              ],
              const SizedBox(height: AppSpacing.xs),
              Text(
                '${_akinResults.length} piste(s) préparée(s). Ouvre chaque fiche pour consulter les informations disponibles, les avertissements et la source.',
                style: const TextStyle(
                  color: AppColors.textSecondary,
                  fontSize: 12,
                  height: 1.45,
                ),
              ),
            ],
          );
        }
        if (index == _akinResults.length + 1) {
          return OutlinedButton.icon(
            onPressed: () => _load(),
            icon: const Icon(Icons.travel_explore_rounded),
            label: const Text('Explorer tout le catalogue'),
          );
        }
        return _buildAkinResultCard(_akinResults[index - 1]);
      },
    );
  }

  Widget _buildContent() {
    if (_isLoading && _items.isEmpty) {
      return const Center(child: CircularProgressIndicator());
    }

    if (_errorMessage != null && _items.isEmpty) {
      return _buildErrorState();
    }

    if (_items.isEmpty) {
      return _buildEmptyState();
    }

    return RefreshIndicator(
      onRefresh: () => _load(),
      child: ListView.separated(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(
          AppSpacing.md,
          AppSpacing.sm,
          AppSpacing.md,
          AppSpacing.xl,
        ),
        itemCount: _items.length + (_hasMore ? 1 : 0),
        separatorBuilder: (_, __) => const SizedBox(height: AppSpacing.md),
        itemBuilder: (context, index) {
          if (index == _items.length) {
            return Center(
              child: Padding(
                padding: const EdgeInsets.symmetric(vertical: AppSpacing.sm),
                child: OutlinedButton.icon(
                  onPressed: _isLoadingMore ? null : () => _load(reset: false),
                  icon: _isLoadingMore
                      ? const SizedBox(
                          width: 15,
                          height: 15,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : const Icon(Icons.expand_more_rounded),
                  label: Text(_isLoadingMore ? 'Chargement…' : 'Afficher plus'),
                ),
              ),
            );
          }
          return _buildOpportunityCard(_items[index]);
        },
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text(
          'Opportunités',
          style: TextStyle(fontWeight: FontWeight.w700),
        ),
        actions: [
          IconButton(
            tooltip: 'Actualiser',
            onPressed: _isLoading ? null : _load,
            icon: const Icon(Icons.refresh_rounded),
          ),
        ],
      ),
      body: Column(
        children: [
          _buildAttributionNotice(),
          _buildSearchField(),
          Expanded(
            child: _showAkinResults
                ? _buildAkinResultsContent()
                : _buildContent(),
          ),
        ],
      ),
    );
  }
}
