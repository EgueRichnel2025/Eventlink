import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:audioplayers/audioplayers.dart';

import '../../config/theme.dart';
import '../../models/agent_model.dart';
import '../../routes/app_routes.dart';
import '../../services/agent_service.dart';
import '../../services/api_exception.dart';
import '../opportunities/opportunity_list_screen.dart';

class AkinAgentScreen extends StatefulWidget {
  final bool previewMode;
  final AgentService? agentService;

  const AkinAgentScreen({
    super.key,
    this.previewMode = false,
    this.agentService,
  });

  @override
  State<AkinAgentScreen> createState() => _AkinAgentScreenState();
}

class _AkinAgentScreenState extends State<AkinAgentScreen> {
  final _inputController = TextEditingController();
  final _scrollController = ScrollController();
  late final AgentService _agentService;
  final AudioPlayer _speechPlayer = AudioPlayer();
  late final StreamSubscription<void> _speechCompleteSubscription;
  final List<_AkinMessage> _messages = [];
  List<AgentConversationSummary> _conversations = [];

  String? _conversationId;
  bool _isSending = false;
  bool _isHistoryLoading = true;
  bool _historyUnavailable = false;
  bool _isOpeningConversation = false;
  bool _speechEnabled = false;
  bool _isSpeaking = false;
  bool _isDeletingHistory = false;

  @override
  void initState() {
    super.initState();
    _agentService = widget.agentService ?? AgentService();
    _speechCompleteSubscription = _speechPlayer.onPlayerComplete.listen((_) {
      if (mounted) setState(() => _isSpeaking = false);
    });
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
    unawaited(_speechCompleteSubscription.cancel());
    unawaited(_speechPlayer.dispose());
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
      color: const Color(0xF4FFF5EF),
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
                if (_conversations.isNotEmpty)
                  IconButton(
                    tooltip: 'Effacer tout l’historique',
                    onPressed: _isDeletingHistory
                        ? null
                        : _deleteAllConversations,
                    icon: const Icon(Icons.delete_sweep_outlined, size: 19),
                    color: const Color(0xFFAD633D),
                    visualDensity: VisualDensity.compact,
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
                              ? const Color(0xFFFFE8D9)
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
                                  IconButton(
                                    tooltip: 'Supprimer cette conversation',
                                    onPressed: _isDeletingHistory
                                        ? null
                                        : () =>
                                              _deleteConversation(conversation),
                                    icon: const Icon(
                                      Icons.delete_outline_rounded,
                                      size: 16,
                                    ),
                                    color: const Color(0xFFB58A75),
                                    visualDensity: VisualDensity.compact,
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
              ? const Center(child: CircularProgressIndicator(strokeWidth: 2))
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

  Future<void> _speakText(String text) async {
    if (text.trim().isEmpty) return;
    try {
      await _speechPlayer.stop();
      final audio = await _agentService.genererVoix(text);
      if (!mounted) return;
      setState(() => _isSpeaking = true);
      await _speechPlayer.play(
        BytesSource(Uint8List.fromList(audio), mimeType: 'audio/mpeg'),
      );
    } catch (_) {
      if (!mounted) return;
      setState(() => _isSpeaking = false);
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'La voix d’Akin est indisponible. Sa réponse reste visible.',
          ),
          behavior: SnackBarBehavior.floating,
        ),
      );
    }
  }

  Future<void> _stopSpeech() async {
    try {
      await _speechPlayer.stop();
    } catch (_) {
      // Voice playback must never block text conversation.
    }
    if (mounted) setState(() => _isSpeaking = false);
  }

  Future<void> _deleteConversation(
    AgentConversationSummary conversation,
  ) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Supprimer cette conversation ?'),
        content: Text(
          '« ${conversation.title} » sera retirée de ton historique.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: const Text('Annuler'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(dialogContext).pop(true),
            style: FilledButton.styleFrom(
              backgroundColor: const Color(0xFFD96838),
            ),
            child: const Text('Supprimer'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;

    try {
      await _agentService.supprimerConversation(conversation.id);
      if (!mounted) return;
      setState(() {
        _conversations.removeWhere((item) => item.id == conversation.id);
        if (_conversationId == conversation.id) {
          _conversationId = null;
          _messages.clear();
        }
      });
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text('Conversation supprimée.')));
    } catch (_) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Impossible de supprimer cette conversation.'),
        ),
      );
    }
  }

  Future<void> _deleteAllConversations() async {
    if (_conversations.isEmpty || _isDeletingHistory) return;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Effacer tout l’historique ?'),
        content: Text(
          'Les ${_conversations.length} conversation(s) de ton historique seront supprimées.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: const Text('Annuler'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(dialogContext).pop(true),
            style: FilledButton.styleFrom(
              backgroundColor: const Color(0xFFD96838),
            ),
            child: const Text('Tout supprimer'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;

    setState(() => _isDeletingHistory = true);
    try {
      final deletedCount = await _agentService.supprimerToutesConversations();
      if (!mounted) return;
      setState(() {
        _conversations.clear();
        _messages.clear();
        _conversationId = null;
        _isDeletingHistory = false;
      });
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('$deletedCount conversation(s) supprimée(s).')),
      );
    } catch (_) {
      if (!mounted) return;
      setState(() => _isDeletingHistory = false);
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Impossible d’effacer l’historique.')),
      );
    }
  }

  void _leaveAkin() {
    final navigator = Navigator.of(context);
    if (navigator.canPop()) {
      navigator.pop();
    } else {
      navigator.pushReplacementNamed(AppRoutes.eventList);
    }
  }

  Future<AgentTurnResponse?> _recoverPersistedTurn(String prompt) async {
    try {
      final candidates = await _agentService.listerConversations(limit: 50);
      final expectedTitle = prompt.length > 72
          ? prompt.substring(0, 72)
          : prompt;

      for (final candidate in candidates) {
        if (_conversationId != null && candidate.id != _conversationId) {
          continue;
        }
        if (_conversationId == null && candidate.title != expectedTitle) {
          continue;
        }

        final detail = await _agentService.lireConversation(candidate.id);
        if (detail.messages.length < 2 || detail.executions.isEmpty) continue;

        final userMessage = detail.messages[detail.messages.length - 2];
        final assistantMessage = detail.messages.last;
        if (!userMessage.isUser ||
            userMessage.content.trim() != prompt ||
            assistantMessage.role != 'assistant') {
          continue;
        }

        final execution = detail.executions.last;
        return AgentTurnResponse(
          conversationId: detail.id,
          userMessage: prompt,
          assistantMessage: assistantMessage.content,
          animationState: execution.status == 'needs_input'
              ? 'listening'
              : 'speaking',
          execution: execution,
          results: detail.latestResults,
          resultSummary: execution.resultSummary,
        );
      }
    } catch (error, stackTrace) {
      debugPrint('Akin history recovery failed: $error\n$stackTrace');
    }
    return null;
  }

  Future<void> _sendMessage([String? value]) async {
    final message = (value ?? _inputController.text).trim();
    if (message.isEmpty || _isSending) return;

    // Audio playback is optional and must not delay or block text messages.
    unawaited(_stopSpeech());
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
        _messages.add(
          _AkinMessage.assistant(
            content: _assistantSummary(response),
            prompt: message,
            response: response,
          ),
        );
        _isSending = false;
      });
      _scrollToLatest();
      unawaited(_loadConversations());
      if (_speechEnabled) unawaited(_speakText(_assistantSummary(response)));
    } catch (error, stackTrace) {
      if (!mounted) return;
      debugPrint('Akin message request failed: $error\n$stackTrace');

      // The backend may finish and persist a search after the browser request
      // times out or loses its response. Restore that answer instead of telling
      // the user that Akin is offline and encouraging a duplicate request.
      final recovered = await _recoverPersistedTurn(message);
      if (!mounted) return;
      if (recovered != null) {
        _conversationId = recovered.conversationId;
        setState(() {
          _messages.add(
            _AkinMessage.assistant(
              content: _assistantSummary(recovered),
              prompt: message,
              response: recovered,
            ),
          );
          _isSending = false;
        });
        _scrollToLatest();
        unawaited(_loadConversations());
        if (_speechEnabled) {
          unawaited(_speakText(_assistantSummary(recovered)));
        }
        return;
      }

      final errorMessage = error is ApiException
          ? error.message
          : 'Une erreur inattendue a interrompu la demande. Consulte les journaux avant de la renvoyer.';
      setState(() {
        _messages.add(
          _AkinMessage.assistant(content: errorMessage, prompt: message),
        );
        _isSending = false;
      });
      _scrollToLatest();
    }
  }

  String _assistantSummary(AgentTurnResponse response) {
    final summary = response.assistantMessage.trim();
    if (summary.isNotEmpty) return summary;
    if (response.execution.status == 'needs_input') {
      return 'J’ai besoin d’une précision pour lancer la recherche.';
    }
    if (response.results.isNotEmpty) {
      return 'Akin a préparé ${response.results.length} piste(s). '
          'Consulte chaque fiche pour vérifier la pertinence, l’éligibilité et la source.';
    }
    return 'Je n’ai pas trouvé de résultat vérifiable pour cette demande.';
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
      drawer: compact
          ? Drawer(
              width: 300,
              backgroundColor: const Color(0xFFFFF5EF),
              child: SafeArea(child: _buildHistoryPanel(inDrawer: true)),
            )
          : null,
      appBar: AppBar(
        toolbarHeight: 72,
        backgroundColor: const Color(0xFFFFF8F3),
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        automaticallyImplyLeading: false,
        leadingWidth: compact ? 100 : 56,
        leading: compact
            ? Builder(
                builder: (scaffoldContext) => Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    IconButton(
                      tooltip: 'Retour à EventLink',
                      padding: EdgeInsets.zero,
                      constraints: const BoxConstraints.tightFor(width: 44),
                      onPressed: _leaveAkin,
                      icon: const Icon(Icons.arrow_back_rounded, size: 20),
                    ),
                    IconButton(
                      tooltip: 'Ouvrir l’historique',
                      padding: EdgeInsets.zero,
                      constraints: const BoxConstraints.tightFor(width: 44),
                      onPressed: () =>
                          Scaffold.of(scaffoldContext).openDrawer(),
                      icon: const Icon(Icons.menu_rounded, size: 21),
                    ),
                  ],
                ),
              )
            : IconButton(
                tooltip: 'Retour à EventLink',
                onPressed: _leaveAkin,
                icon: const Icon(Icons.arrow_back_rounded, size: 20),
              ),
        titleSpacing: 0,
        title: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              width: 44,
              height: 44,
              padding: const EdgeInsets.all(2),
              decoration: BoxDecoration(
                color: const Color(0xFFFFEADF),
                shape: BoxShape.circle,
                border: Border.all(color: const Color(0xFFE9C6B0)),
              ),
              child: ClipOval(
                child: Image.asset(
                  'assets/agent/akin/akin_chat_avatar.webp',
                  fit: BoxFit.cover,
                  errorBuilder: (_, __, ___) => const Icon(
                    Icons.auto_awesome_rounded,
                    color: Color(0xFFD97843),
                  ),
                ),
              ),
            ),
            const SizedBox(width: 10),
            Column(
              mainAxisAlignment: MainAxisAlignment.center,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Akin',
                  style: TextStyle(
                    color: Color(0xFF493A32),
                    fontSize: 18,
                    fontWeight: FontWeight.w800,
                    letterSpacing: -0.35,
                  ),
                ),
                if (!compact)
                  const Text(
                    'Ton assistant pour explorer les opportunités',
                    style: TextStyle(
                      color: Color(0xFF92796B),
                      fontSize: 10,
                      fontWeight: FontWeight.w500,
                    ),
                  ),
              ],
            ),
          ],
        ),
        actions: [
          IconButton(
            tooltip: 'Nouvelle conversation',
            onPressed: _isSending ? null : _startNewConversation,
            icon: const Icon(Icons.add_comment_outlined),
            color: const Color(0xFF9A6A50),
          ),
          IconButton(
            tooltip: _speechEnabled
                ? 'Désactiver la voix d’Akin'
                : 'Activer la voix d’Akin',
            onPressed: () {
              setState(() => _speechEnabled = !_speechEnabled);
              if (!_speechEnabled) unawaited(_stopSpeech());
            },
            icon: Icon(
              _speechEnabled
                  ? Icons.volume_up_rounded
                  : Icons.volume_off_rounded,
            ),
            color: const Color(0xFF9A6A50),
          ),
          const SizedBox(width: 8),
        ],
        bottom: const PreferredSize(
          preferredSize: Size.fromHeight(1),
          child: Divider(height: 1, thickness: 1, color: Color(0xFFEEDDD1)),
        ),
      ),
      body: Stack(
        fit: StackFit.expand,
        children: [
          Image.asset(
            'assets/images/backgrounds/akin_fullpage_background.jpeg',
            fit: BoxFit.cover,
            errorBuilder: (_, __, ___) =>
                const CustomPaint(painter: _AkinBackdropPainter()),
          ),
          const ColoredBox(color: Color(0x10FFFFFF)),
          SafeArea(
            top: false,
            child: compact
                ? _buildChatWorkspace()
                : Row(
                    children: [
                      SizedBox(
                        width: 264,
                        child: _buildHistoryPanel(inDrawer: false),
                      ),
                      const VerticalDivider(
                        width: 1,
                        thickness: 1,
                        color: Color(0x66EBCDB9),
                      ),
                      Expanded(child: _buildChatWorkspace()),
                    ],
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
        final horizontalPadding = compact ? 18.0 : 34.0;
        final contentWidth = (constraints.maxWidth - horizontalPadding * 2)
            .clamp(0.0, 880.0)
            .toDouble();
        final suggestions = <_AkinWelcomeSuggestion>[
          _AkinWelcomeSuggestion(
            kind: _AkinSuggestionKind.scholarship,
            title: 'Je cherche une bourse',
            detail: 'Financement, études, mobilité',
            prompt: 'Trouve-moi des bourses entièrement financées accessibles aux étudiants béninois.',
          ),
          _AkinWelcomeSuggestion(
            kind: _AkinSuggestionKind.internship,
            title: 'Je veux un stage',
            detail: 'Recherche ou expérience professionnelle',
            prompt: 'Je cherche un stage de recherche en intelligence artificielle ou machine learning.',
          ),
          _AkinWelcomeSuggestion(
            kind: _AkinSuggestionKind.training,
            title: 'Je veux me former',
            detail: 'Programmes, bootcamps, cours',
            prompt: 'Montre-moi des formations et bootcamps gratuits en intelligence artificielle.',
          ),
        ];

        return SingleChildScrollView(
          padding: EdgeInsets.fromLTRB(
            horizontalPadding,
            compact ? 22 : 32,
            horizontalPadding,
            28,
          ),
          child: SizedBox(
            width: contentWidth,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Align(
                  alignment: compact ? Alignment.center : Alignment.centerLeft,
                  child: _AkinAvatar(size: compact ? 82 : 100),
                ),
                const SizedBox(height: 6),
                Align(
                  alignment: Alignment.centerLeft,
                  child: Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 12,
                      vertical: 8,
                    ),
                    decoration: BoxDecoration(
                      color: const Color(0xEFFFFAF6),
                      borderRadius: BorderRadius.circular(30),
                      border: Border.all(color: const Color(0xFFEBD4C4)),
                    ),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        const Icon(
                          Icons.auto_awesome_rounded,
                          size: 14,
                          color: Color(0xFFD97843),
                        ),
                        SizedBox(width: 8),
                        Text(
                          compact
                              ? 'TON ASSISTANT'
                              : 'TON ASSISTANT · BOURSES · STAGES · FORMATIONS',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            color: Color(0xFF9C6547),
                            fontSize: 9,
                            fontWeight: FontWeight.w800,
                            letterSpacing: 0.9,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 19),
                Text(
                  'Salut, moi c’est Akin.',
                  style: TextStyle(
                    color: const Color(0xFF44362F),
                    fontSize: compact ? 29 : 38,
                    height: 1.14,
                    fontWeight: FontWeight.w800,
                    letterSpacing: -1.15,
                  ),
                ),
                const SizedBox(height: 12),
                ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 620),
                  child: Text(
                    'Je suis ton assistant pour explorer les bourses, stages, formations, hackathons et autres opportunités. Raconte-moi ce que tu recherches : je t’accompagne pas à pas, sans inventer les conditions ni les dates.',
                    style: TextStyle(
                      color: const Color(0xFF76665D),
                      fontSize: compact ? 12 : 13,
                      height: 1.75,
                    ),
                  ),
                ),
                const SizedBox(height: 19),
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
                SizedBox(height: compact ? 28 : 38),
                Text(
                  'Qu’est-ce que tu recherches aujourd’hui ?',
                  style: TextStyle(
                    color: const Color(0xFF493A32),
                    fontSize: compact ? 17 : 20,
                    fontWeight: FontWeight.w800,
                    letterSpacing: -0.35,
                  ),
                ),
                const SizedBox(height: 7),
                const Text(
                  'Choisis une piste ou écris directement ta demande.',
                  style: TextStyle(color: Color(0xFF927F73), fontSize: 11),
                ),
                const SizedBox(height: 16),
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
                    // The welcome page is inside a vertical scroll view. Stretching
                    // cards on the unbounded vertical axis throws during layout.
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
                const SizedBox(height: 18),
                const Center(
                  child: Text(
                    'Les conditions et les dates sont à confirmer auprès des organismes.',
                    textAlign: TextAlign.center,
                    style: TextStyle(
                      color: Color(0xFFA18F84),
                      fontSize: 9,
                      height: 1.5,
                    ),
                  ),
                ),
              ],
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

  Widget _buildOfficialEvidenceHistoryTimeline(Map<String, dynamic> entry) {
    final rawChanges = entry['changes'];
    final changes = rawChanges is List
        ? rawChanges
              .whereType<Map>()
              .map((item) => Map<String, dynamic>.from(item))
              .toList()
        : <Map<String, dynamic>>[];
    String dateLabel(dynamic raw) {
      final parsed = DateTime.tryParse(raw?.toString() ?? '')?.toLocal();
      if (parsed == null) return 'Date inconnue';
      return '${parsed.day.toString().padLeft(2, '0')}/${parsed.month.toString().padLeft(2, '0')}/${parsed.year}';
    }

    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: const Color(0xFFFFFAF5),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: const Color(0xFFEBD8C8)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(
                Icons.timeline_rounded,
                size: 17,
                color: Color(0xFFB7653B),
              ),
              const SizedBox(width: 7),
              const Expanded(
                child: Text(
                  'Évolution des observations',
                  style: TextStyle(
                    color: Color(0xFF624A3C),
                    fontSize: 11,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
              Text(
                '${changes.length} changement(s)',
                style: const TextStyle(
                  color: Color(0xFF9A887D),
                  fontSize: 9,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ],
          ),
          const SizedBox(height: 5),
          Text(
            entry['page_url']?.toString() ?? 'Page officielle',
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(color: Color(0xFF9A6847), fontSize: 9),
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              const Icon(
                Icons.history_rounded,
                size: 12,
                color: Color(0xFF9A887D),
              ),
              const SizedBox(width: 5),
              Expanded(
                child: Text(
                  'Avant · ${dateLabel(entry['previous_at'])}',
                  style: const TextStyle(color: Color(0xFF806F64), fontSize: 9),
                ),
              ),
              const Icon(
                Icons.arrow_forward_rounded,
                size: 13,
                color: Color(0xFFB7653B),
              ),
              const SizedBox(width: 5),
              Expanded(
                child: Text(
                  'Après · ${dateLabel(entry['latest_at'])}',
                  textAlign: TextAlign.end,
                  style: const TextStyle(color: Color(0xFF806F64), fontSize: 9),
                ),
              ),
            ],
          ),
          const SizedBox(height: 9),
          ...changes.map((change) {
            final kind = change['kind']?.toString();
            final color = kind == 'changed'
                ? const Color(0xFFB7653B)
                : kind == 'not_observed'
                ? const Color(0xFF9A887D)
                : const Color(0xFF56866A);
            final label = change['field']?.toString() ?? 'Information';
            final previous = change['previous']?.toString() ?? '';
            final latest = change['latest']?.toString() ?? '';
            return Padding(
              padding: const EdgeInsets.only(top: 7),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Container(
                    width: 6,
                    height: 6,
                    margin: const EdgeInsets.only(top: 4),
                    decoration: BoxDecoration(
                      color: color,
                      shape: BoxShape.circle,
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          label,
                          style: const TextStyle(
                            color: Color(0xFF594A41),
                            fontSize: 10,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        Text(
                          '$previous  →  $latest',
                          style: const TextStyle(
                            color: Color(0xFF806F64),
                            fontSize: 9,
                            height: 1.5,
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            );
          }),
          const SizedBox(height: 7),
          const Text(
            'Comparaison des instantanés conservés, pas une vérification en direct.',
            style: TextStyle(
              color: Color(0xFF9A887D),
              fontSize: 8,
              height: 1.4,
            ),
          ),
        ],
      ),
    );
  }

  Future<void> _copyAssistantMessage(_AkinMessage message) async {
    await Clipboard.setData(ClipboardData(text: message.content));
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text('Réponse copiée.'),
        behavior: SnackBarBehavior.floating,
      ),
    );
  }

  Widget _buildAssistantMessage(_AkinMessage message) {
    final results =
        message.response?.results ?? const <AgentOpportunityResult>[];
    final officialEvidence =
        message.response?.execution.officialPageEvidence ??
        const <Map<String, dynamic>>[];
    final usedConversationMemory =
        message.response?.resultSummary['conversation_memory_used'] == true;
    final isMemoryComparison = const {
      'COMPARE_PRIOR_CATALOG_OPPORTUNITIES',
      'COMPARE_CATALOG_AND_OFFICIAL_EVIDENCE',
    }.contains(message.response?.execution.intent);
    final memoryBadgeLabel = isMemoryComparison
        ? 'Comparaison depuis la mémoire · sans nouvelle recherche'
        : 'Mémoire de la conversation · sans nouvelle recherche';
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _AkinAvatar(
          size: 84,
          mood: _isSpeaking ? _AkinAvatarMood.speaking : _AkinAvatarMood.idle,
        ),
        const SizedBox(width: AppSpacing.sm),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsets.only(top: 3, bottom: 7),
                child: Row(
                  children: [
                    const Text(
                      'Akin',
                      style: TextStyle(
                        color: Color(0xFF493A32),
                        fontSize: 12,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                    const SizedBox(width: 9),
                    const Text(
                      'vient de répondre',
                      style: TextStyle(color: Color(0xFF9A887D), fontSize: 10),
                    ),
                    const SizedBox(width: 6),
                    Container(
                      width: 5,
                      height: 5,
                      decoration: const BoxDecoration(
                        color: Color(0xFF70A982),
                        shape: BoxShape.circle,
                      ),
                    ),
                  ],
                ),
              ),
              if (usedConversationMemory)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: DecoratedBox(
                    decoration: BoxDecoration(
                      color: const Color(0xFFFFF5E9),
                      borderRadius: BorderRadius.circular(20),
                      border: Border.all(color: const Color(0xFFEBD2B7)),
                    ),
                    child: Padding(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 9,
                        vertical: 5,
                      ),
                      child: Wrap(
                        crossAxisAlignment: WrapCrossAlignment.center,
                        spacing: 5,
                        children: [
                          const Icon(
                            Icons.history_rounded,
                            size: 12,
                            color: Color(0xFF9A6847),
                          ),
                          Text(
                            memoryBadgeLabel,
                            style: const TextStyle(
                              color: Color(0xFF8A5D40),
                              fontSize: 9,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              Text(
                message.content,
                style: const TextStyle(
                  color: Color(0xFF594A41),
                  fontSize: 13,
                  height: 1.7,
                ),
              ),
              if (message
                      .response
                      ?.resultSummary['official_evidence_history_timeline']
                  case final List timeline when timeline.isNotEmpty) ...[
                const SizedBox(height: AppSpacing.md),
                ...timeline.whereType<Map>().map(
                  (entry) => _buildOfficialEvidenceHistoryTimeline(
                    Map<String, dynamic>.from(entry),
                  ),
                ),
              ],
              if (officialEvidence.isNotEmpty) ...[
                const SizedBox(height: AppSpacing.md),
                ...officialEvidence.map(_buildOfficialPageEvidencePreview),
              ],
              if (results.isNotEmpty) ...[
                const SizedBox(height: AppSpacing.md),
                ...results.take(3).map(_buildResultPreview),
                if (results.length > 3)
                  Padding(
                    padding: const EdgeInsets.only(top: AppSpacing.xs),
                    child: Text(
                      '${results.length - 3} autre(s) piste(s)',
                      style: const TextStyle(
                        color: Color(0xFF927F73),
                        fontSize: 10,
                      ),
                    ),
                  ),
                const SizedBox(height: AppSpacing.md),
                OutlinedButton.icon(
                  onPressed: () => _openOpportunities(message),
                  icon: const Icon(Icons.arrow_outward_rounded, size: 15),
                  label: const Text('Voir les résultats dans EventLink'),
                  style: OutlinedButton.styleFrom(
                    foregroundColor: const Color(0xFFB7653B),
                    backgroundColor: const Color(0xFFFFF8F2),
                    side: const BorderSide(color: Color(0xFFE9C4AA)),
                    padding: const EdgeInsets.symmetric(
                      horizontal: 13,
                      vertical: 10,
                    ),
                    textStyle: const TextStyle(
                      fontSize: 10,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
              ],
              Align(
                alignment: Alignment.centerLeft,
                child: Wrap(
                  spacing: 4,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    TextButton.icon(
                      onPressed: _isSpeaking
                          ? _stopSpeech
                          : () => _speakText(message.content),
                      icon: Icon(
                        _isSpeaking
                            ? Icons.stop_rounded
                            : Icons.volume_up_rounded,
                        size: 13,
                      ),
                      label: Text(_isSpeaking ? 'Arrêter' : 'Écouter'),
                      style: TextButton.styleFrom(
                        foregroundColor: const Color(0xFF9A8173),
                        padding: const EdgeInsets.symmetric(horizontal: 4),
                        textStyle: const TextStyle(fontSize: 10),
                        visualDensity: VisualDensity.compact,
                      ),
                    ),
                    TextButton.icon(
                      onPressed: () => _copyAssistantMessage(message),
                      icon: const Icon(Icons.copy_rounded, size: 13),
                      label: const Text('Copier'),
                      style: TextButton.styleFrom(
                        foregroundColor: const Color(0xFF9A8173),
                        padding: const EdgeInsets.symmetric(horizontal: 4),
                        textStyle: const TextStyle(fontSize: 10),
                        visualDensity: VisualDensity.compact,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }

  String _officialEvidenceFieldLabel(Object? fieldPath) => switch (fieldPath
      ?.toString()) {
    'funding.description' => 'Financement annoncé',
    'eligibility.countries' => 'Pays admissibles',
    'application.deadline' => 'Date limite',
    'application.opening_date' => 'Ouverture des candidatures',
    'application.url' => 'Lien de candidature',
    'opportunity.organizer' => 'Organisateur',
    'opportunity.location' => 'Lieu',
    'opportunity.duration' => 'Durée',
    'opportunity.study_level' => 'Niveau d’études',
    'opportunity.program_start_date' => 'Début du programme',
    'opportunity.program_end_date' => 'Fin du programme',
    'opportunity.cohort_dates' || 'opportunity.dates' => 'Dates du programme',
    'eligibility.age' => 'Conditions d’âge',
    _ => fieldPath?.toString() ?? 'Information officielle',
  };

  String _officialEvidenceStatusLabel(Object? rawStatus) =>
      switch (rawStatus?.toString().toUpperCase()) {
        'CONFIRMED' => 'Confirmé sur la page',
        'CONTRADICTORY' => 'Contradiction à vérifier',
        'STALE' => 'Information possiblement périmée',
        'MISSING' => 'Non précisé par la page',
        _ => 'Mention non exploitable',
      };

  Widget _buildOfficialPageEvidencePreview(Map<String, dynamic> evidence) {
    final rawFacts = evidence['facts'];
    final facts = rawFacts is List
        ? rawFacts.whereType<Map>().map(Map<String, dynamic>.from).toList()
        : <Map<String, dynamic>>[];
    final rawStatuses = evidence['field_statuses'];
    final statuses = rawStatuses is List
        ? rawStatuses.whereType<Map>().map(Map<String, dynamic>.from).toList()
        : <Map<String, dynamic>>[];
    final factPaths = facts
        .map((fact) => fact['field_path']?.toString())
        .toSet();
    final pageUrl = evidence['page_url']?.toString() ?? '';
    final host = Uri.tryParse(pageUrl)?.host ?? pageUrl;
    final fetchedAt = evidence['fetched_at']?.toString() ?? '';
    final displayDate = fetchedAt.replaceFirst('T', ' ').split('.').first;

    return Container(
      width: double.infinity,
      margin: const EdgeInsets.only(bottom: 9),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: const Color(0xFFFFFAF5),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: const Color(0xFFE9C4AA)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Row(
            children: [
              Icon(Icons.verified_outlined, size: 16, color: Color(0xFFB7653B)),
              SizedBox(width: 7),
              Expanded(
                child: Text(
                  'Preuves officielles conservées',
                  style: TextStyle(
                    color: Color(0xFF694633),
                    fontSize: 11,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
            ],
          ),
          if (host.isNotEmpty) ...[
            const SizedBox(height: 5),
            Text(
              'Source : $host',
              style: const TextStyle(color: Color(0xFF927F73), fontSize: 10),
            ),
          ],
          if (displayDate.isNotEmpty) ...[
            const SizedBox(height: 2),
            Text(
              'Consultée le $displayDate',
              style: const TextStyle(color: Color(0xFF927F73), fontSize: 9),
            ),
          ],
          for (final fact in facts) ...[
            const SizedBox(height: 10),
            Text(
              _officialEvidenceFieldLabel(fact['field_path']),
              style: const TextStyle(
                color: Color(0xFF594A41),
                fontSize: 10,
                fontWeight: FontWeight.w700,
              ),
            ),
            const SizedBox(height: 3),
            Text(
              fact['value']?.toString() ?? '',
              style: const TextStyle(
                color: Color(0xFF493A32),
                fontSize: 11,
                height: 1.45,
              ),
            ),
            const SizedBox(height: 2),
            Text(
              _officialEvidenceStatusLabel(fact['evidence_status']),
              style: const TextStyle(color: Color(0xFF9A704F), fontSize: 9),
            ),
          ],
          for (final field in statuses)
            if (!factPaths.contains(field['field_path']?.toString())) ...[
              const SizedBox(height: 7),
              Text(
                '${_officialEvidenceFieldLabel(field['field_path'])} : '
                '${_officialEvidenceStatusLabel(field['evidence_status'])}.',
                style: const TextStyle(
                  color: Color(0xFF927F73),
                  fontSize: 10,
                  height: 1.4,
                ),
              ),
            ],
        ],
      ),
    );
  }

  Widget _buildResultPreview(AgentOpportunityResult result) {
    final type = result.isWebSearchLead
        ? 'Piste à vérifier'
        : switch (result.opportunityType) {
            'JOB' => 'Emploi',
            'TENDER' => 'Marché public',
            'COMPETITION' => 'Concours / compétition',
            'SCHOLARSHIP' => 'Bourse',
            'FELLOWSHIP' => 'Fellowship',
            'INTERNSHIP' => 'Stage',
            'TRAINING' => 'Formation',
            _ => 'Opportunité',
          };
    return Container(
      width: double.infinity,
      margin: const EdgeInsets.only(bottom: 7),
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(
        color: const Color(0xF8FFFFFF),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: const Color(0xFFEEDDD1)),
      ),
      child: Row(
        children: [
          Container(
            width: 29,
            height: 29,
            decoration: BoxDecoration(
              color: const Color(0xFFFFF0E7),
              borderRadius: BorderRadius.circular(9),
            ),
            child: const Icon(
              Icons.auto_awesome_rounded,
              color: Color(0xFFD87948),
              size: 15,
            ),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  result.title,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    color: Color(0xFF514239),
                    fontWeight: FontWeight.w700,
                    fontSize: 11,
                    height: 1.35,
                  ),
                ),
                if (result.agency?.isNotEmpty == true) ...[
                  const SizedBox(height: 3),
                  Text(
                    result.agency!,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      color: Color(0xFF9A887D),
                      fontSize: 9,
                    ),
                  ),
                ],
                if ([
                  result.employer,
                  result.location,
                  result.geographicEligibility,
                  result.salaryLabel,
                  result.contractType,
                  result.experience,
                  if (result.educationLevels.isNotEmpty)
                    result.educationLevels.join(', '),
                ].any((value) => value?.trim().isNotEmpty == true)) ...[
                  const SizedBox(height: 4),
                  Text(
                    [
                      if (result.employer?.trim().isNotEmpty == true)
                        'Employeur : ${result.employer}',
                      if (result.location?.trim().isNotEmpty == true)
                        'Lieu : ' + result.location!,
                      if (result.geographicEligibility?.trim().isNotEmpty ==
                          true)
                        'Zone géographique publiée : ' +
                            result.geographicEligibility!,
                      if (result.salaryLabel?.trim().isNotEmpty == true)
                        'Rémunération publiée : ' + result.salaryLabel!,
                      if (result.contractType?.trim().isNotEmpty == true)
                        result.contractType!,
                      if (result.experience?.trim().isNotEmpty == true)
                        'Expérience : ${result.experience}',
                      if (result.educationLevels.isNotEmpty)
                        'Niveau : ${result.educationLevels.join(', ')}',
                    ].join(' · '),
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      color: Color(0xFF78675D),
                      fontSize: 9,
                      height: 1.35,
                    ),
                  ),
                ],
                if (result.eligibilityNotice?.trim().isNotEmpty == true) ...[
                  const SizedBox(height: 3),
                  Text(
                    result.eligibilityNotice!,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      color: Color(0xFF986D3E),
                      fontSize: 8,
                      height: 1.3,
                    ),
                  ),
                ],
                if (result.warnings.isNotEmpty) ...[
                  const SizedBox(height: 3),
                  Text(
                    result.warnings.take(2).join(' '),
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      color: Color(0xFF986D3E),
                      fontSize: 8,
                      height: 1.3,
                    ),
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(width: 9),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 5),
            decoration: BoxDecoration(
              color: const Color(0xFFFFF0E7),
              borderRadius: BorderRadius.circular(AppRadius.chip),
            ),
            child: Text(
              type,
              style: const TextStyle(
                color: Color(0xFFAE6845),
                fontSize: 9,
                fontWeight: FontWeight.w700,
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
        padding: const EdgeInsets.fromLTRB(16, 10, 16, 18),
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 850),
            child: Container(
              decoration: BoxDecoration(
                color: const Color(0xF9FFFFFF),
                borderRadius: BorderRadius.circular(19),
                border: Border.all(color: const Color(0xFFE9CBB8)),
                boxShadow: const [
                  BoxShadow(
                    color: Color(0x22B96536),
                    blurRadius: 27,
                    offset: Offset(0, 9),
                  ),
                ],
              ),
              padding: const EdgeInsets.fromLTRB(17, 12, 10, 10),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  TextField(
                    controller: _inputController,
                    enabled: true,
                    readOnly: false,
                    keyboardType: TextInputType.multiline,
                    minLines: 1,
                    maxLines: 4,
                    textCapitalization: TextCapitalization.sentences,
                    textInputAction: TextInputAction.send,
                    autocorrect: true,
                    enableSuggestions: true,
                    onSubmitted: (_) {
                      if (!_isSending) _sendMessage();
                    },
                    decoration: const InputDecoration(
                      hintText: 'Écris à Akin… Décris ce que tu recherches.',
                      hintStyle: TextStyle(
                        color: Color(0xFF9A8173),
                        fontSize: 13,
                      ),
                      filled: false,
                      border: InputBorder.none,
                      enabledBorder: InputBorder.none,
                      focusedBorder: InputBorder.none,
                      contentPadding: EdgeInsets.symmetric(vertical: 7),
                      isDense: true,
                    ),
                    style: const TextStyle(
                      color: Color(0xFF493A32),
                      fontSize: 13,
                      height: 1.5,
                    ),
                  ),
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      const Icon(
                        Icons.auto_awesome_rounded,
                        color: Color(0xFFD78355),
                        size: 14,
                      ),
                      const SizedBox(width: 7),
                      const Expanded(
                        child: Text(
                          'Tu peux écrire comme tu parles, Akin comprendra.',
                          style: TextStyle(
                            color: Color(0xFF9B887B),
                            fontSize: 9,
                          ),
                        ),
                      ),
                      IconButton(
                        tooltip: 'Utiliser la dictée du clavier',
                        onPressed: () {
                          ScaffoldMessenger.of(context).showSnackBar(
                            const SnackBar(
                              content: Text(
                                'Tu peux dicter ton message avec le micro de ton clavier.',
                              ),
                              behavior: SnackBarBehavior.floating,
                            ),
                          );
                        },
                        icon: const Icon(Icons.mic_none_rounded, size: 20),
                        color: const Color(0xFF9A7867),
                        visualDensity: VisualDensity.compact,
                      ),
                      const SizedBox(width: 4),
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
                          minimumSize: const Size(45, 45),
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(12),
                          ),
                        ),
                      ),
                    ],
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

enum _AkinSuggestionKind { scholarship, internship, training }

class _AkinWelcomeSuggestion {
  final _AkinSuggestionKind kind;
  final String title;
  final String detail;
  final String prompt;

  const _AkinWelcomeSuggestion({
    required this.kind,
    required this.title,
    required this.detail,
    required this.prompt,
  });
}

class _AkinWelcomeCard extends StatelessWidget {
  final _AkinWelcomeSuggestion suggestion;
  final VoidCallback onTap;

  const _AkinWelcomeCard({required this.suggestion, required this.onTap});

  @override
  Widget build(BuildContext context) {
    return Material(
      color: const Color(0xF7FFFFFF),
      borderRadius: BorderRadius.circular(17),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(17),
        child: Container(
          constraints: const BoxConstraints(minHeight: 112),
          padding: const EdgeInsets.all(15),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(17),
            border: Border.all(color: const Color(0xFFEEDDD1)),
            boxShadow: const [
              BoxShadow(
                color: Color(0x0BC07749),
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
                  Semantics(
                    label: switch (suggestion.kind) {
                      _AkinSuggestionKind.scholarship => 'Bourse',
                      _AkinSuggestionKind.internship => 'Stage',
                      _AkinSuggestionKind.training => 'Formation',
                    },
                    child: Container(
                      width: 35,
                      height: 35,
                      decoration: BoxDecoration(
                        color: const Color(0xFFFFF0E7),
                        borderRadius: BorderRadius.circular(11),
                      ),
                      alignment: Alignment.center,
                      child: CustomPaint(
                        size: const Size(22, 22),
                        painter: _AkinSuggestionIconPainter(suggestion.kind),
                      ),
                    ),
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

class _AkinSuggestionIconPainter extends CustomPainter {
  final _AkinSuggestionKind kind;

  const _AkinSuggestionIconPainter(this.kind);

  @override
  void paint(Canvas canvas, Size size) {
    final scale = size.width / 24;
    canvas.save();
    canvas.scale(scale, scale);
    final stroke = Paint()
      ..color = const Color(0xFFD87948)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.75
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;

    switch (kind) {
      case _AkinSuggestionKind.scholarship:
        final roof = Path()
          ..moveTo(3, 8)
          ..lineTo(12, 3)
          ..lineTo(21, 8);
        canvas.drawPath(roof, stroke);
        canvas.drawLine(const Offset(3, 9), const Offset(21, 9), stroke);
        for (final x in const [6.0, 10.0, 14.0, 18.0]) {
          canvas.drawLine(Offset(x, 10), Offset(x, 17), stroke);
        }
        canvas.drawLine(const Offset(3, 18), const Offset(21, 18), stroke);
        canvas.drawLine(const Offset(2.5, 21), const Offset(21.5, 21), stroke);
        break;
      case _AkinSuggestionKind.internship:
        canvas.drawRRect(
          RRect.fromRectAndRadius(
            const Rect.fromLTRB(3.5, 8, 20.5, 20),
            const Radius.circular(2.2),
          ),
          stroke,
        );
        final handle = Path()
          ..moveTo(8.5, 8)
          ..lineTo(8.5, 5.5)
          ..quadraticBezierTo(8.5, 4, 10, 4)
          ..lineTo(14, 4)
          ..quadraticBezierTo(15.5, 4, 15.5, 5.5)
          ..lineTo(15.5, 8);
        canvas.drawPath(handle, stroke);
        canvas.drawLine(
          const Offset(3.5, 12.5),
          const Offset(20.5, 12.5),
          stroke,
        );
        canvas.drawLine(
          const Offset(10.5, 12.5),
          const Offset(13.5, 12.5),
          stroke,
        );
        break;
      case _AkinSuggestionKind.training:
        final leftPage = Path()
          ..moveTo(3, 5.5)
          ..quadraticBezierTo(7.5, 5, 11.5, 8)
          ..lineTo(11.5, 20)
          ..quadraticBezierTo(7.5, 17, 3, 17.5)
          ..close();
        final rightPage = Path()
          ..moveTo(21, 5.5)
          ..quadraticBezierTo(16.5, 5, 12.5, 8)
          ..lineTo(12.5, 20)
          ..quadraticBezierTo(16.5, 17, 21, 17.5)
          ..close();
        canvas.drawPath(leftPage, stroke);
        canvas.drawPath(rightPage, stroke);
        canvas.drawLine(const Offset(12, 8), const Offset(12, 20), stroke);
        canvas.drawLine(const Offset(5.5, 9.5), const Offset(9, 10.5), stroke);
        canvas.drawLine(const Offset(5.5, 13), const Offset(9, 14), stroke);
        canvas.drawLine(
          const Offset(15, 10.5),
          const Offset(18.5, 9.5),
          stroke,
        );
        canvas.drawLine(const Offset(15, 14), const Offset(18.5, 13), stroke);
        break;
    }
    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant _AkinSuggestionIconPainter oldDelegate) =>
      oldDelegate.kind != kind;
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
        _AkinAvatar(size: 84, mood: _AkinAvatarMood.thinking),
        SizedBox(width: AppSpacing.sm),
        Text(
          'Akin réfléchit…',
          style: TextStyle(color: AppColors.textSecondary, fontSize: 12),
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

enum _AkinAvatarMood { idle, thinking, speaking }

class _AkinAvatar extends StatefulWidget {
  final double size;
  final _AkinAvatarMood mood;

  const _AkinAvatar({required this.size, this.mood = _AkinAvatarMood.idle});

  @override
  State<_AkinAvatar> createState() => _AkinAvatarState();
}

class _AkinAvatarState extends State<_AkinAvatar>
    with SingleTickerProviderStateMixin {
  late final AnimationController _motion;

  Duration _durationFor(_AkinAvatarMood mood) => Duration(
    milliseconds: switch (mood) {
      _AkinAvatarMood.idle => 2300,
      _AkinAvatarMood.thinking => 950,
      _AkinAvatarMood.speaking => 520,
    },
  );

  @override
  void initState() {
    super.initState();
    _motion = AnimationController(
      vsync: this,
      duration: _durationFor(widget.mood),
    )..repeat(reverse: true);
  }

  @override
  void didUpdateWidget(covariant _AkinAvatar oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.mood != widget.mood) {
      _motion
        ..duration = _durationFor(widget.mood)
        ..reset()
        ..repeat(reverse: true);
    }
  }

  @override
  void dispose() {
    _motion.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: widget.size,
      height: widget.size * 1.08,
      child: AnimatedBuilder(
        animation: _motion,
        child: Image.asset(
          'assets/agent/akin/akin_chat_avatar.webp',
          fit: BoxFit.contain,
          errorBuilder: (_, __, ___) => const Icon(
            Icons.auto_awesome_rounded,
            color: AppColors.primary,
            size: 36,
          ),
        ),
        builder: (context, child) {
          final progress = _motion.value;
          final float = math.sin(progress * math.pi);
          final sway = math.sin(progress * math.pi * 2);
          final verticalTravel = switch (widget.mood) {
            _AkinAvatarMood.idle => 7.0,
            _AkinAvatarMood.thinking => 4.5,
            _AkinAvatarMood.speaking => 5.0,
          };
          final horizontalTravel = switch (widget.mood) {
            _AkinAvatarMood.idle => 2.5,
            _AkinAvatarMood.thinking => 4.5,
            _AkinAvatarMood.speaking => 1.5,
          };
          final scaleTravel = switch (widget.mood) {
            _AkinAvatarMood.idle => 0.035,
            _AkinAvatarMood.thinking => 0.018,
            _AkinAvatarMood.speaking => 0.055,
          };
          final tilt = switch (widget.mood) {
            _AkinAvatarMood.idle => 0.07,
            _AkinAvatarMood.thinking => 0.13,
            _AkinAvatarMood.speaking => 0.045,
          };
          return Transform.translate(
            offset: Offset(horizontalTravel * sway, -verticalTravel * float),
            child: Transform.rotate(
              angle: tilt * sway,
              child: Transform.scale(
                scale: 1 + (scaleTravel * float),
                child: child,
              ),
            ),
          );
        },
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
