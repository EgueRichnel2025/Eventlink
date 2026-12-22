import 'package:flutter/material.dart';

import '../../config/theme.dart';
import '../../models/agent_model.dart';
import '../../routes/app_routes.dart';
import '../../services/agent_service.dart';
import '../opportunities/opportunity_list_screen.dart';

class AkinAgentScreen extends StatefulWidget {
  final bool previewMode;

  const AkinAgentScreen({
    super.key,
    this.previewMode = false,
  });

  @override
  State<AkinAgentScreen> createState() => _AkinAgentScreenState();
}

class _AkinAgentScreenState extends State<AkinAgentScreen> {
  final _inputController = TextEditingController();
  final _scrollController = ScrollController();
  final _agentService = AgentService();
  final List<_AkinMessage> _messages = [];
  List<AgentConversationSummary> _conversations = [];

  String? _conversationId;
  bool _isSending = false;
  bool _isHistoryLoading = true;
  bool _historyUnavailable = false;
  bool _isOpeningConversation = false;

  @override
  void initState() {
    super.initState();
    if (widget.previewMode) {
      _isHistoryLoading = false;
    } else {
      _loadConversations(showLoading: true);
    }
  }

  @override
  void dispose() {
    _inputController.dispose();
    _scrollController.dispose();
    super.dispose();
  }

  Future<void> _loadConversations({bool showLoading = false}) async {
    if (showLoading && mounted) {
      setState(() => _isHistoryLoading = true);
    }
    try {
      final conversations = await _agentService.listerConversations(limit: 50);
      if (!mounted) return;
      setState(() {
        _conversations = conversations;
        _isHistoryLoading = false;
        _historyUnavailable = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _isHistoryLoading = false;
        _historyUnavailable = true;
      });
    }
  }

  Future<void> _openConversation(String id) async {
    if (_isSending || _isOpeningConversation) return;
    if (_conversationId == id) return;
    setState(() => _isOpeningConversation = true);
    try {
      final detail = await _agentService.lireConversation(id);
      if (!mounted) return;
      final restoredMessages = <_AkinMessage>[];
      var lastPrompt = '';
      for (final savedMessage in detail.messages) {
        if (savedMessage.isUser) {
          lastPrompt = savedMessage.content;
          restoredMessages.add(_AkinMessage.user(savedMessage.content));
          continue;
        }
        AgentExecution? execution;
        for (final candidate in detail.executions) {
          if (candidate.id == savedMessage.executionId) {
            execution = candidate;
            break;
          }
        }
        final response = execution == null
            ? null
            : AgentTurnResponse(
                conversationId: detail.id,
                userMessage: lastPrompt,
                assistantMessage: savedMessage.content,
                animationState: 'speaking',
                execution: execution,
                results: execution.results,
                resultSummary: execution.resultSummary,
              );
        restoredMessages.add(
          _AkinMessage.assistant(
            content: savedMessage.content,
            prompt: lastPrompt,
            response: response,
          ),
        );
      }
      setState(() {
        _conversationId = detail.id;
        _messages
          ..clear()
          ..addAll(restoredMessages);
        _isOpeningConversation = false;
      });
      _scrollToLatest();
      _loadConversations();
    } catch (_) {
      if (!mounted) return;
      setState(() => _isOpeningConversation = false);
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Impossible de charger cette conversation.'),
        ),
      );
    }
  }

  String _historyDateLabel(DateTime? value) {
    if (value == null) return '';
    final date = value.toLocal();
    final now = DateTime.now();
    if (date.year == now.year &&
        date.month == now.month &&
        date.day == now.day) {
      return 'Aujourd’hui';
    }
    final yesterday = now.subtract(const Duration(days: 1));
    if (date.year == yesterday.year &&
        date.month == yesterday.month &&
        date.day == yesterday.day) {
      return 'Hier';
    }
    return date.day.toString().padLeft(2, '0') +
        '/' +
        date.month.toString().padLeft(2, '0') +
        '/' +
        date.year.toString();
  }

  Widget _buildHistoryPanel({required bool inDrawer}) {
    return Container(
      color: const Color(0xF5FFF4EC),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(18, 22, 18, 14),
            child: Row(
              children: [
                const Icon(
                  Icons.forum_outlined,
                  color: const Color(0xFFBF754F),
                  size: 19,
                ),
                const SizedBox(width: 9),
                const Expanded(
                  child: Text(
                    'Historique',
                    style: TextStyle(
                      color: AppColors.textPrimary,
                      fontSize: 16,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
                if (inDrawer)
                  IconButton(
                    onPressed: () => Navigator.of(context).pop(),
                    tooltip: 'Fermer',
                    icon: const Icon(Icons.close_rounded, size: 19),
                  ),
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 14),
            child: OutlinedButton.icon(
              onPressed: _isSending
                  ? null
                  : () {
                      if (inDrawer) Navigator.of(context).pop();
                      _startNewConversation();
                    },
              icon: const Icon(Icons.add_rounded, size: 18),
              label: const Text('Nouvelle conversation'),
              style: OutlinedButton.styleFrom(
                foregroundColor: const Color(0xFFAD633D),
                backgroundColor: const Color(0xFFFFEDE2),
                side: const BorderSide(color: Color(0xFFEFD1BE)),
                alignment: Alignment.centerLeft,
                padding: const EdgeInsets.symmetric(
                  horizontal: 12,
                  vertical: 13,
                ),
                textStyle: const TextStyle(
                  fontSize: 12,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
          ),
          const Padding(
            padding: EdgeInsets.fromLTRB(18, 23, 18, 9),
            child: Text(
              'CONVERSATIONS RÉCENTES',
              style: TextStyle(
                color: AppColors.textSecondary,
                fontSize: 9,
                letterSpacing: 1,
                fontWeight: FontWeight.w700,
              ),
            ),
          ),
          Expanded(
            child: _isHistoryLoading
                ? const Center(
                    child: SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    ),
                  )
                : _conversations.isEmpty
                    ? Padding(
                        padding: const EdgeInsets.symmetric(horizontal: 20),
                        child: Column(
                          mainAxisAlignment: MainAxisAlignment.start,
                          children: [
                            const SizedBox(height: 24),
                            Icon(
                              _historyUnavailable
                                  ? Icons.cloud_off_outlined
                                  : Icons.chat_bubble_outline_rounded,
                              size: 27,
                              color: AppColors.textSecondary.withValues(
                                alpha: 0.55,
                              ),
                            ),
                            const SizedBox(height: 10),
                            Text(
                              _historyUnavailable
                                  ? 'Impossible de charger l’historique pour le moment.'
                                  : 'Tes conversations apparaîtront ici.',
                              textAlign: TextAlign.center,
                              style: TextStyle(
                                color: AppColors.textSecondary,
                                fontSize: 11,
                                height: 1.5,
                              ),
                            ),
                          ],
                        ),
                      )
                    : ListView.builder(
                        padding: const EdgeInsets.fromLTRB(9, 0, 9, 16),
                        itemCount: _conversations.length,
                        itemBuilder: (context, index) {
                          final conversation = _conversations[index];
                          final selected = conversation.id == _conversationId;
                          return Padding(
                            padding: const EdgeInsets.only(bottom: 4),
                            child: Material(
                              color: selected
                                  ? const Color(0xFFFFE9DB)
                                  : Colors.transparent,
                              borderRadius: BorderRadius.circular(11),
                              child: InkWell(
                                borderRadius: BorderRadius.circular(11),
                                onTap: _isSending
                                    ? null
                                    : () {
                                        if (inDrawer) {
                                          Navigator.of(context).pop();
                                        }
                                        _openConversation(conversation.id);
                                      },
                                child: Padding(
                                  padding: const EdgeInsets.symmetric(
                                    horizontal: 10,
                                    vertical: 11,
                                  ),
                                  child: Row(
                                    children: [
                                      Icon(
                                        Icons.chat_bubble_outline_rounded,
                                        size: 16,
                                        color: selected
                                            ? const Color(0xFFAD633D)
                                            : const Color(0xFFB28A74),
                                      ),
                                      const SizedBox(width: 10),
                                      Expanded(
                                        child: Column(
                                          crossAxisAlignment:
                                              CrossAxisAlignment.start,
                                          children: [
                                            Text(
                                              conversation.title,
                                              maxLines: 2,
                                              overflow: TextOverflow.ellipsis,
                                              style: TextStyle(
                                                color: AppColors.textPrimary,
                                                fontSize: 11,
                                                height: 1.35,
                                                fontWeight: selected
                                                    ? FontWeight.w700
                                                    : FontWeight.w500,
                                              ),
                                            ),
                                            const SizedBox(height: 4),
                                            Text(
                                              _historyDateLabel(
                                                conversation.updatedAt,
                                              ),
                                              style: const TextStyle(
                                                color: AppColors.textSecondary,
                                                fontSize: 9,
                                              ),
                                            ),
                                          ],
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                              ),
                            ),
                          );
                        },
                      ),
          ),
        ],
      ),
    );
  }

  Widget _buildChatWorkspace() {
    return Column(
      children: [
        Expanded(
          child: _isOpeningConversation
              ? const Center(
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              : _messages.isEmpty
                  ? _buildWelcome()
                  : _buildConversation(),
        ),
        _buildComposer(),
      ],
    );
  }

  void _scrollToLatest() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!_scrollController.hasClients) return;
      _scrollController.animateTo(
        _scrollController.position.maxScrollExtent,
        duration: const Duration(milliseconds: 260),
        curve: Curves.easeOut,
      );
    });
  }

  Future<void> _sendMessage([String? value]) async {
    final message = (value ?? _inputController.text).trim();
    if (message.isEmpty || _isSending) return;

    _inputController.clear();
    setState(() {
      _messages.add(_AkinMessage.user(message));
      _isSending = true;
    });
    _scrollToLatest();

    try {
      final response = await _agentService.envoyerMessage(
        message,
        conversationId: _conversationId,
      );
      if (!mounted) return;

      _conversationId = response.conversationId.isEmpty
          ? _conversationId
          : response.conversationId;

      setState(() {
        _messages.add(_AkinMessage.assistant(
          content: _assistantSummary(response),
          prompt: message,
          response: response,
        ));
        _isSending = false;
      });
      _scrollToLatest();
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _messages.add(_AkinMessage.assistant(
          content: 'Je n’arrive pas à joindre le moteur Akin pour le moment. '
              'Vérifie ta connexion et réessaie.',
          prompt: message,
        ));
        _isSending = false;
      });
      _scrollToLatest();
    }
  }

  String _assistantSummary(AgentTurnResponse response) {
    final count = response.results.length;
    if (response.execution.status == 'needs_input') {
      return response.assistantMessage;
    }
    if (count > 0) {
      final plural = count > 1 ? 's' : '';
      return 'J’ai trouvé $count opportunité$plural qui correspondent à ta demande. '
          'Voici un aperçu ; ouvre « Opportunités » pour consulter les conditions '
          'et les liens officiels.';
    }
    return response.assistantMessage.trim().isNotEmpty
        ? response.assistantMessage
        : 'Je n’ai pas trouvé de résultat vérifiable pour cette demande.';
  }

  void _openOpportunities(_AkinMessage message) {
    final response = message.response;
    if (response == null || response.results.isEmpty) return;

    Navigator.of(context).pushNamed(
      AppRoutes.opportunities,
      arguments: OpportunityListNavigationArgs(
        initialQuery: message.prompt,
        akinResults: response.results,
      ),
    );
  }

  void _startNewConversation() {
    setState(() {
      _messages.clear();
      _conversationId = null;
      _isSending = false;
    });
    _inputController.clear();
  }

  @override
  Widget build(BuildContext context) {
    final compact = MediaQuery.sizeOf(context).width < 900;
    return Scaffold(
      backgroundColor: const Color(0xFFFFFAF6),
      extendBodyBehindAppBar: true,
      drawer: compact
          ? Drawer(
              width: 300,
              backgroundColor: const Color(0xFFFFF4EC),
              child: SafeArea(
                child: _buildHistoryPanel(inDrawer: true),
              ),
            )
          : null,
      appBar: AppBar(
        backgroundColor: const Color(0xEFFFF8F3),
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        leadingWidth: compact ? 88 : null,
        leading: compact
            ? Builder(
                builder: (scaffoldContext) => Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    IconButton(
                      tooltip: 'Retour',
                      padding: EdgeInsets.zero,
                      constraints: const BoxConstraints.tightFor(width: 42),
                      onPressed: Navigator.of(context).canPop()
                          ? () => Navigator.of(context).pop()
                          : null,
                      icon: const Icon(Icons.arrow_back_rounded, size: 20),
                    ),
                    IconButton(
                      tooltip: 'Historique',
                      padding: EdgeInsets.zero,
                      constraints: const BoxConstraints.tightFor(width: 42),
                      onPressed: () =>
                          Scaffold.of(scaffoldContext).openDrawer(),
                      icon: const Icon(Icons.menu_rounded, size: 21),
                    ),
                  ],
                ),
              )
            : null,
        titleSpacing: AppSpacing.md,
        title: Row(
          children: [
            const Icon(
              Icons.travel_explore_outlined,
              color: AppColors.primary,
              size: 21,
            ),
            const SizedBox(width: AppSpacing.sm),
            Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Akin',
                  style: TextStyle(fontWeight: FontWeight.w700, fontSize: 17),
                ),
                Text(
                  'EventLink · Opportunités',
                  style: Theme.of(context).textTheme.bodySmall?.copyWith(
                        fontSize: 10,
                      ),
                ),
              ],
            ),
          ],
        ),
      ),
      body: Stack(
        fit: StackFit.expand,
        children: [
          Image.asset(
            'assets/images/backgrounds/akin_fullpage_background.jpeg',
            fit: BoxFit.cover,
            errorBuilder: (_, __, ___) => const CustomPaint(
              painter: _AkinBackdropPainter(),
            ),
          ),
          const ColoredBox(color: Color(0x45FFFFFF)),
          SafeArea(
            child: Padding(
              padding: const EdgeInsets.only(top: kToolbarHeight),
              child: compact
                  ? _buildChatWorkspace()
                  : Row(
                      children: [
                        SizedBox(
                          width: 270,
                          child: _buildHistoryPanel(inDrawer: false),
                        ),
                        const VerticalDivider(
                          width: 1,
                          thickness: 1,
                          color: Color(0xFFEEDCD0),
                        ),
                        Expanded(child: _buildChatWorkspace()),
                      ],
                    ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildWelcome() {
    return LayoutBuilder(
      builder: (context, constraints) {
        final compact = constraints.maxWidth < 600;
        final horizontalPadding = compact ? 18.0 : 32.0;
        final suggestions = <_AkinWelcomeSuggestion>[
          _AkinWelcomeSuggestion(
            icon: Icons.account_balance_outlined,
            title: 'Financer mes études',
            detail: 'Bourses et programmes financés',
            prompt: 'Trouve des bourses en intelligence artificielle',
          ),
          _AkinWelcomeSuggestion(
            icon: Icons.work_outline_rounded,
            title: 'Trouver un stage',
            detail: 'Stages et expériences de recherche',
            prompt: 'Je cherche un stage de recherche en IA',
          ),
          _AkinWelcomeSuggestion(
            icon: Icons.auto_stories_outlined,
            title: 'Développer mes compétences',
            detail: 'Formations et certifications gratuites',
            prompt: 'Quelles formations gratuites sont disponibles ?',
          ),
        ];

        return SingleChildScrollView(
          padding: EdgeInsets.fromLTRB(
            horizontalPadding,
            compact ? 22 : 30,
            horizontalPadding,
            26,
          ),
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 850),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  SizedBox(height: compact ? 8 : 12),
                  Container(
                    width: double.infinity,
                    clipBehavior: Clip.antiAlias,
                    decoration: BoxDecoration(
                      gradient: const LinearGradient(
                        begin: Alignment.topLeft,
                        end: Alignment.bottomRight,
                        colors: [
                          Color(0xFFFFF3EA),
                          Color(0xFFFFFCF9),
                          Color(0xFFFFF7F1),
                        ],
                        stops: [0, 0.58, 1],
                      ),
                      borderRadius: BorderRadius.circular(26),
                      border: Border.all(
                        color: AppColors.primaryLight.withValues(alpha: 0.48),
                      ),
                      boxShadow: [
                        BoxShadow(
                          color: AppColors.primaryDark.withValues(alpha: 0.07),
                          blurRadius: 28,
                          offset: const Offset(0, 12),
                        ),
                      ],
                    ),
                    child: Stack(
                      children: [
                        Padding(
                          padding: EdgeInsets.all(compact ? 22 : 34),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Container(
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 11,
                                  vertical: 7,
                                ),
                                decoration: BoxDecoration(
                                  color: Colors.white.withValues(alpha: 0.78),
                                  borderRadius: BorderRadius.circular(30),
                                  border: Border.all(
                                    color: AppColors.primaryLight.withValues(
                                      alpha: 0.58,
                                    ),
                                  ),
                                ),
                                child: const Row(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    Icon(
                                      Icons.search_rounded,
                                      size: 13,
                                      color: AppColors.primaryDark,
                                    ),
                                    SizedBox(width: 7),
                                    Text(
                                      'RECHERCHE D’OPPORTUNITÉS',
                                      style: TextStyle(
                                        color: AppColors.primaryDark,
                                        fontSize: 9,
                                        fontWeight: FontWeight.w800,
                                        letterSpacing: 0.9,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                              const SizedBox(height: 20),
                              Text(
                                'Bourses, stages et formations.',
                                style: TextStyle(
                                  color: AppColors.textPrimary,
                                  fontSize: compact ? 27 : 35,
                                  height: 1.16,
                                  fontWeight: FontWeight.w800,
                                  letterSpacing: -0.65,
                                ),
                              ),
                              const SizedBox(height: 14),
                              ConstrainedBox(
                                constraints:
                                    const BoxConstraints(maxWidth: 510),
                                child: Text(
                                  'Précisez votre domaine, votre niveau d’études '
                                  'ou vos critères. Akin vous aide à repérer les '
                                  'offres et programmes correspondant à votre recherche.',
                                  style: TextStyle(
                                    color: AppColors.textSecondary,
                                    fontSize: compact ? 12 : 13,
                                    height: 1.7,
                                  ),
                                ),
                              ),
                              const SizedBox(height: 20),
                              Wrap(
                                spacing: 8,
                                runSpacing: 8,
                                children: const [
                                  _WelcomeTag(label: 'Bourses'),
                                  _WelcomeTag(label: 'Stages'),
                                  _WelcomeTag(label: 'Formations'),
                                  _WelcomeTag(label: 'Hackathons'),
                                ],
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ),
                  SizedBox(height: compact ? 25 : 31),
                  Row(
                    children: [
                      Container(
                        width: 34,
                        height: 34,
                        decoration: BoxDecoration(
                          color: AppColors.primarySurface,
                          borderRadius: BorderRadius.circular(11),
                        ),
                        child: const Icon(
                          Icons.explore_outlined,
                          color: AppColors.primaryDark,
                          size: 18,
                        ),
                      ),
                      const SizedBox(width: 11),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              'POUR COMMENCER',
                              style: Theme.of(context)
                                  .textTheme
                                  .labelSmall
                                  ?.copyWith(
                                    color: AppColors.primaryDark,
                                    letterSpacing: 1.15,
                                    fontWeight: FontWeight.w800,
                                  ),
                            ),
                            const SizedBox(height: 2),
                            Text(
                              'Qu’est-ce que tu recherches ?',
                              style: Theme.of(context)
                                  .textTheme
                                  .titleLarge
                                  ?.copyWith(
                                    color: AppColors.textPrimary,
                                    fontSize: compact ? 18 : 21,
                                    fontWeight: FontWeight.w700,
                                  ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 15),
                  if (compact)
                    ...suggestions.map(
                      (suggestion) => Padding(
                        padding: const EdgeInsets.only(bottom: 10),
                        child: _AkinWelcomeCard(
                          suggestion: suggestion,
                          onTap: () => _sendMessage(suggestion.prompt),
                        ),
                      ),
                    )
                  else
                    Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        for (var i = 0; i < suggestions.length; i++) ...[
                          if (i > 0) const SizedBox(width: 12),
                          Expanded(
                            child: _AkinWelcomeCard(
                              suggestion: suggestions[i],
                              onTap: () => _sendMessage(suggestions[i].prompt),
                            ),
                          ),
                        ],
                      ],
                    ),
                  const SizedBox(height: 15),
                  Center(
                    child: Text(
                      'Les fiches détaillées restent accessibles dans Opportunités.',
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        color: AppColors.textSecondary.withValues(alpha: 0.82),
                        fontSize: 10,
                        height: 1.4,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
        );
      },
    );
  }

  Widget _buildConversation() {
    return ListView.separated(
      controller: _scrollController,
      padding: const EdgeInsets.fromLTRB(
        AppSpacing.md,
        AppSpacing.lg,
        AppSpacing.md,
        AppSpacing.lg,
      ),
      itemCount: _messages.length + (_isSending ? 1 : 0),
      separatorBuilder: (_, __) => const SizedBox(height: AppSpacing.lg),
      itemBuilder: (context, index) {
        if (_isSending && index == _messages.length) {
          return const _AkinThinkingRow();
        }
        final message = _messages[index];
        return message.isUser
            ? _buildUserMessage(message)
            : _buildAssistantMessage(message);
      },
    );
  }

  Widget _buildUserMessage(_AkinMessage message) {
    return Align(
      alignment: Alignment.centerRight,
      child: ConstrainedBox(
        constraints: BoxConstraints(
          maxWidth: MediaQuery.sizeOf(context).width * 0.78,
        ),
        child: Container(
          padding: const EdgeInsets.symmetric(
            horizontal: AppSpacing.md,
            vertical: 12,
          ),
          decoration: BoxDecoration(
            color: AppColors.primarySurface,
            borderRadius: const BorderRadius.only(
              topLeft: Radius.circular(18),
              topRight: Radius.circular(4),
              bottomLeft: Radius.circular(18),
              bottomRight: Radius.circular(18),
            ),
            border: Border.all(
              color: AppColors.primaryLight.withValues(alpha: 0.5),
            ),
          ),
          child: Text(
            message.content,
            style: const TextStyle(
              color: AppColors.textPrimary,
              fontSize: 13,
              height: 1.5,
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildAssistantMessage(_AkinMessage message) {
    final results =
        message.response?.results ?? const <AgentOpportunityResult>[];
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const _AkinAvatar(size: 76),
        const SizedBox(width: AppSpacing.sm),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Padding(
                padding: EdgeInsets.only(top: 3, bottom: 6),
                child: Text(
                  'Akin',
                  style: TextStyle(
                    color: AppColors.textPrimary,
                    fontSize: 13,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
              Text(
                message.content,
                style: const TextStyle(
                  color: AppColors.textPrimary,
                  fontSize: 13,
                  height: 1.6,
                ),
              ),
              if (results.isNotEmpty) ...[
                const SizedBox(height: AppSpacing.md),
                ...results.take(3).map(_buildResultPreview),
                if (results.length > 3)
                  Padding(
                    padding: const EdgeInsets.only(top: AppSpacing.xs),
                    child: Text(
                      '${results.length - 3} autre(s) opportunité(s)',
                      style: const TextStyle(
                        color: AppColors.textSecondary,
                        fontSize: 11,
                      ),
                    ),
                  ),
                const SizedBox(height: AppSpacing.md),
                OutlinedButton.icon(
                  onPressed: () => _openOpportunities(message),
                  icon: const Icon(Icons.open_in_new_rounded, size: 16),
                  label: const Text('Voir les résultats dans Opportunités'),
                  style: OutlinedButton.styleFrom(
                    padding: const EdgeInsets.symmetric(
                      horizontal: AppSpacing.md,
                      vertical: 12,
                    ),
                  ),
                ),
              ],
            ],
          ),
        ),
      ],
    );
  }

  Widget _buildResultPreview(AgentOpportunityResult result) {
    final type = switch (result.opportunityType) {
      'SCHOLARSHIP' => 'Bourse',
      'FELLOWSHIP' => 'Fellowship',
      'INTERNSHIP' => 'Stage',
      'TRAINING' => 'Formation',
      _ => 'Opportunité',
    };
    return Container(
      width: double.infinity,
      margin: const EdgeInsets.only(bottom: AppSpacing.xs),
      padding: const EdgeInsets.all(AppSpacing.md),
      decoration: BoxDecoration(
        color: AppColors.surfaceMuted,
        borderRadius: BorderRadius.circular(AppRadius.button),
        border: Border.all(color: AppColors.divider),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            result.title,
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(
              color: AppColors.textPrimary,
              fontWeight: FontWeight.w700,
              fontSize: 12,
              height: 1.35,
            ),
          ),
          if (result.agency?.isNotEmpty == true) ...[
            const SizedBox(height: AppSpacing.xs),
            Text(
              result.agency!,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(
                color: AppColors.textSecondary,
                fontSize: 11,
              ),
            ),
          ],
          const SizedBox(height: AppSpacing.sm),
          Align(
            alignment: Alignment.centerLeft,
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
              decoration: BoxDecoration(
                color: AppColors.primarySurface,
                borderRadius: BorderRadius.circular(AppRadius.chip),
              ),
              child: Text(
                type,
                style: const TextStyle(
                  color: AppColors.primaryDark,
                  fontSize: 10,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildComposer() {
    return SafeArea(
      top: false,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 17),
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 850),
            child: Container(
              decoration: BoxDecoration(
                gradient: const LinearGradient(
                  begin: Alignment.topLeft,
                  end: Alignment.bottomRight,
                  colors: [
                    Color(0xFFFFF5EE),
                    Color(0xFFFFEDE2),
                  ],
                ),
                borderRadius: BorderRadius.circular(21),
                border: Border.all(color: const Color(0xFFEBC8B1)),
                boxShadow: const [
                  BoxShadow(
                    color: Color(0x22C96B38),
                    blurRadius: 22,
                    offset: Offset(0, 7),
                  ),
                ],
              ),
              padding: const EdgeInsets.fromLTRB(15, 8, 8, 8),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.center,
                children: [
                  const Icon(
                    Icons.chat_bubble_outline_rounded,
                    color: Color(0xFFBD754F),
                    size: 20,
                  ),
                  const SizedBox(width: 11),
                  Expanded(
                    child: TextField(
                      controller: _inputController,
                      minLines: 1,
                      maxLines: 4,
                      textCapitalization: TextCapitalization.sentences,
                      textInputAction: TextInputAction.newline,
                      decoration: const InputDecoration(
                        hintText: 'Écrivez votre message à Akin…',
                        hintStyle: TextStyle(
                          color: Color(0xFF9A7867),
                          fontSize: 13,
                        ),
                        filled: false,
                        border: InputBorder.none,
                        enabledBorder: InputBorder.none,
                        focusedBorder: InputBorder.none,
                        contentPadding: EdgeInsets.symmetric(vertical: 12),
                        isDense: true,
                      ),
                      style: const TextStyle(fontSize: 13, height: 1.4),
                    ),
                  ),
                  const SizedBox(width: 10),
                  IconButton.filled(
                    tooltip: 'Envoyer',
                    onPressed: _isSending ? null : () => _sendMessage(),
                    icon: _isSending
                        ? const SizedBox(
                            width: 17,
                            height: 17,
                            child: CircularProgressIndicator(
                              strokeWidth: 2,
                              color: Colors.white,
                            ),
                          )
                        : const Icon(Icons.arrow_upward_rounded, size: 19),
                    style: IconButton.styleFrom(
                      backgroundColor: const Color(0xFFE8753D),
                      foregroundColor: Colors.white,
                      disabledBackgroundColor: const Color(0xFFE6A27F),
                      minimumSize: const Size(46, 46),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _WelcomeTag extends StatelessWidget {
  final String label;

  const _WelcomeTag({required this.label});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 7),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.82),
        borderRadius: BorderRadius.circular(30),
        border: Border.all(
          color: AppColors.primaryLight.withValues(alpha: 0.44),
        ),
      ),
      child: Text(
        label,
        style: const TextStyle(
          color: AppColors.primaryDark,
          fontSize: 10,
          fontWeight: FontWeight.w700,
        ),
      ),
    );
  }
}

class _AkinWelcomeSuggestion {
  final IconData icon;
  final String title;
  final String detail;
  final String prompt;

  const _AkinWelcomeSuggestion({
    required this.icon,
    required this.title,
    required this.detail,
    required this.prompt,
  });
}

class _AkinWelcomeCard extends StatelessWidget {
  final _AkinWelcomeSuggestion suggestion;
  final VoidCallback onTap;

  const _AkinWelcomeCard({
    required this.suggestion,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Material(
      color: Colors.white.withValues(alpha: 0.94),
      borderRadius: BorderRadius.circular(17),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(17),
        child: Container(
          constraints: const BoxConstraints(minHeight: 112),
          padding: const EdgeInsets.all(15),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(17),
            border: Border.all(color: AppColors.divider),
            boxShadow: const [
              BoxShadow(
                color: Color(0x08000000),
                blurRadius: 12,
                offset: Offset(0, 4),
              ),
            ],
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Container(
                    width: 35,
                    height: 35,
                    decoration: BoxDecoration(
                      color: AppColors.primarySurface,
                      borderRadius: BorderRadius.circular(11),
                    ),
                    child: Icon(
                      suggestion.icon,
                      color: AppColors.primaryDark,
                      size: 18,
                    ),
                  ),
                  const Spacer(),
                  const Icon(
                    Icons.north_east_rounded,
                    color: AppColors.primary,
                    size: 17,
                  ),
                ],
              ),
              const SizedBox(height: 12),
              Text(
                suggestion.title,
                style: const TextStyle(
                  color: AppColors.textPrimary,
                  fontSize: 12,
                  fontWeight: FontWeight.w800,
                ),
              ),
              const SizedBox(height: 4),
              Text(
                suggestion.detail,
                style: const TextStyle(
                  color: AppColors.textSecondary,
                  fontSize: 10,
                  height: 1.4,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _AkinBackdropPainter extends CustomPainter {
  const _AkinBackdropPainter();

  @override
  void paint(Canvas canvas, Size size) {
    final fineLine = Paint()
      ..color = AppColors.primary.withValues(alpha: 0.035)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1;
    final softDot = Paint()
      ..color = AppColors.primaryDark.withValues(alpha: 0.055);

    // Cercles fins, partiellement hors cadre, pour donner de la profondeur.
    canvas.drawCircle(
      Offset(size.width * 0.96, size.height * 0.12),
      88,
      fineLine,
    );
    canvas.drawCircle(
      Offset(size.width * 0.96, size.height * 0.12),
      108,
      fineLine,
    );
    canvas.drawCircle(
      Offset(size.width * 0.03, size.height * 0.84),
      72,
      fineLine,
    );

    // Petite trame de points très légère dans les angles.
    for (var row = 0; row < 5; row++) {
      for (var column = 0; column < 5; column++) {
        canvas.drawCircle(
          Offset(
            size.width * 0.82 + column * 11,
            size.height * 0.34 + row * 11,
          ),
          1.15,
          softDot,
        );
      }
    }
    for (var row = 0; row < 4; row++) {
      for (var column = 0; column < 4; column++) {
        canvas.drawCircle(
          Offset(
            size.width * 0.035 + column * 11,
            size.height * 0.67 + row * 11,
          ),
          1,
          softDot,
        );
      }
    }
  }

  @override
  bool shouldRepaint(covariant _AkinBackdropPainter oldDelegate) => false;
}

class _AkinThinkingRow extends StatelessWidget {
  const _AkinThinkingRow();

  @override
  Widget build(BuildContext context) {
    return const Row(
      crossAxisAlignment: CrossAxisAlignment.center,
      children: [
        _AkinAvatar(size: 76),
        SizedBox(width: AppSpacing.sm),
        Text(
          'Akin réfléchit…',
          style: TextStyle(
            color: AppColors.textSecondary,
            fontSize: 12,
          ),
        ),
        SizedBox(width: AppSpacing.sm),
        SizedBox(
          width: 13,
          height: 13,
          child: CircularProgressIndicator(strokeWidth: 1.8),
        ),
      ],
    );
  }
}

class _AkinAvatar extends StatelessWidget {
  final double size;

  const _AkinAvatar({required this.size});

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: size,
      height: size * 1.08,
      child: Image.asset(
        'assets/agent/akin/akin_chat_avatar.webp',
        fit: BoxFit.contain,
        errorBuilder: (_, __, ___) => const Icon(
          Icons.auto_awesome_rounded,
          color: AppColors.primary,
          size: 36,
        ),
      ),
    );
  }
}

class _AkinMessage {
  final String role;
  final String content;
  final String prompt;
  final AgentTurnResponse? response;

  const _AkinMessage({
    required this.role,
    required this.content,
    this.prompt = '',
    this.response,
  });

  factory _AkinMessage.user(String content) {
    return _AkinMessage(role: 'user', content: content);
  }

  factory _AkinMessage.assistant({
    required String content,
    String prompt = '',
    AgentTurnResponse? response,
  }) {
    return _AkinMessage(
      role: 'assistant',
      content: content,
      prompt: prompt,
      response: response,
    );
  }

  bool get isUser => role == 'user';
}
