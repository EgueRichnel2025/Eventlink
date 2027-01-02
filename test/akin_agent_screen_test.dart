import 'package:eventlink/models/agent_model.dart';
import 'package:eventlink/screens/agent/akin_agent_screen.dart';
import 'package:eventlink/services/agent_service.dart';
import 'package:eventlink/services/api_exception.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';

class _FakeAgentService extends AgentService {
  _FakeAgentService() : super();

  int sentCount = 0;
  Object? sendError;
  AgentTurnResponse? sendResponse;
  List<AgentConversationSummary> savedConversations = [];
  final Map<String, AgentConversationDetail> savedDetails = {};

  @override
  Future<List<AgentConversationSummary>> listerConversations({
    int limit = 20,
  }) async => savedConversations;

  @override
  Future<AgentConversationDetail> lireConversation(String id) async =>
      savedDetails[id]!;

  @override
  Future<AgentTurnResponse> envoyerMessage(
    String message, {
    String? conversationId,
  }) async {
    sentCount++;
    if (sendError != null) throw sendError!;
    if (sendResponse != null) return sendResponse!;
    return AgentTurnResponse(
      conversationId: 'conversation-test',
      userMessage: message,
      assistantMessage: 'Réponse de test d’Akin.',
      animationState: 'speaking',
      execution: const AgentExecution(
        id: 'execution-test',
        status: 'completed',
        intent: 'BROWSE_OPPORTUNITIES',
        steps: [],
        toolsUsed: [],
        resultCount: 0,
      ),
      results: const [],
      resultSummary: const {},
    );
  }
}

void _setDesktopViewport(WidgetTester tester) {
  tester.view.physicalSize = const Size(1496, 523);
  tester.view.devicePixelRatio = 1;
}

void main() {
  testWidgets('Akin identity is visible and the composer stays at the bottom', (
    tester,
  ) async {
    _setDesktopViewport(tester);
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(
      const MaterialApp(home: AkinAgentScreen(previewMode: true)),
    );
    await tester.pump(const Duration(milliseconds: 100));

    expect(find.text('Akin'), findsOneWidget);
    expect(find.text('Salut, moi c’est Akin.'), findsOneWidget);
    expect(
      find.text('Ton assistant pour explorer les opportunités'),
      findsOneWidget,
    );
    expect(find.byTooltip('Retour à EventLink'), findsOneWidget);
    expect(find.byType(TextField), findsOneWidget);

    final sendButton = find.byTooltip('Envoyer');
    expect(sendButton, findsOneWidget);
    expect(tester.getRect(sendButton).bottom, greaterThan(450));

    await tester.enterText(
      find.byType(TextField),
      'Je cherche une bourse de recherche.',
    );
    expect(find.text('Je cherche une bourse de recherche.'), findsOneWidget);
  });

  testWidgets(
    'compact layout keeps history, back navigation and input accessible',
    (tester) async {
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      await tester.pumpWidget(
        const MaterialApp(home: AkinAgentScreen(previewMode: true)),
      );
      await tester.pump(const Duration(milliseconds: 100));

      expect(find.text('Akin'), findsOneWidget);
      expect(find.text('Salut, moi c’est Akin.'), findsOneWidget);
      expect(find.byTooltip('Retour à EventLink'), findsOneWidget);
      expect(find.byTooltip('Ouvrir l’historique'), findsOneWidget);
      expect(find.byType(TextField), findsOneWidget);

      await tester.tap(find.byTooltip('Ouvrir l’historique'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 250));
      expect(find.text('Historique'), findsOneWidget);
      expect(find.text('Nouvelle conversation'), findsOneWidget);
    },
  );

  testWidgets(
    'Akin displays the actual API error instead of claiming it is offline',
    (tester) async {
      _setDesktopViewport(tester);
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final service = _FakeAgentService()
        ..sendError = ApiException(
          'La recherche prend plus de temps que prévu.',
        );
      await tester.pumpWidget(
        MaterialApp(
          home: AkinAgentScreen(previewMode: true, agentService: service),
        ),
      );
      await tester.pump(const Duration(milliseconds: 100));

      await tester.enterText(find.byType(TextField), 'Trouve des bourses');
      await tester.tap(find.byTooltip('Envoyer'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 100));

      expect(
        find.text('La recherche prend plus de temps que prévu.'),
        findsOneWidget,
      );
      expect(
        find.text(
          'Je n’arrive pas à joindre le moteur Akin pour le moment. Vérifie ta connexion et réessaie.',
        ),
        findsNothing,
      );
    },
  );

  testWidgets('Akin labels answers reused from catalogue memory', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    final service = _FakeAgentService()
      ..sendResponse = const AgentTurnResponse(
        conversationId: 'conversation-test',
        userMessage: 'Et le logement ?',
        assistantMessage: 'La fiche conservée indique une aide au logement.',
        animationState: 'speaking',
        execution: AgentExecution(
          id: 'memory-run',
          status: 'completed',
          intent: 'REFERENCE_PRIOR_CATALOG_OPPORTUNITY',
          planningMode: 'conversation_catalog_memory',
          steps: [],
          toolsUsed: ['conversation.catalog_opportunity_memory'],
          resultCount: 0,
        ),
        results: [],
        resultSummary: {
          'conversation_memory_used': true,
          'catalog_opportunities_reused': 1,
          'new_search_performed': false,
        },
      );

    await tester.pumpWidget(
      MaterialApp(
        home: AkinAgentScreen(previewMode: true, agentService: service),
      ),
    );
    await tester.pump(const Duration(milliseconds: 100));

    await tester.enterText(find.byType(TextField), 'Et le logement ?');
    await tester.tap(find.byTooltip('Envoyer'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 150));

    expect(
      find.text('Mémoire de la conversation · sans nouvelle recherche'),
      findsOneWidget,
    );
    expect(
      find.text('La fiche conservée indique une aide au logement.'),
      findsOneWidget,
    );

    service.sendResponse = const AgentTurnResponse(
      conversationId: 'conversation-test',
      userMessage: 'Compare ces deux opportunités',
      assistantMessage: 'Voici la comparaison des deux fiches.',
      animationState: 'speaking',
      execution: AgentExecution(
        id: 'comparison-run',
        status: 'completed',
        intent: 'COMPARE_PRIOR_CATALOG_OPPORTUNITIES',
        planningMode: 'conversation_catalog_comparison',
        steps: [],
        toolsUsed: ['conversation.catalog_opportunity_memory'],
        resultCount: 0,
      ),
      results: [],
      resultSummary: {
        'conversation_memory_used': true,
        'catalog_opportunities_compared': 2,
        'comparison_criteria_count': 11,
        'new_search_performed': false,
      },
    );
    await tester.enterText(
      find.byType(TextField),
      'Compare ces deux opportunités',
    );
    await tester.tap(find.byTooltip('Envoyer'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 150));

    expect(
      find.text('Comparaison depuis la mémoire · sans nouvelle recherche'),
      findsOneWidget,
    );
    expect(find.text('Voici la comparaison des deux fiches.'), findsOneWidget);

    expect(tester.takeException(), isNull);
  });

  testWidgets(
    'Akin labels catalogue and official-evidence comparisons as conversation memory',
    (tester) async {
      _setDesktopViewport(tester);
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final service = _FakeAgentService()
        ..sendResponse = const AgentTurnResponse(
          conversationId: 'conversation-test',
          userMessage: 'Compare la fiche aux preuves officielles',
          assistantMessage:
              'Voici le rapprochement des fiches et des preuves officielles.',
          animationState: 'speaking',
          execution: AgentExecution(
            id: 'catalog-official-comparison-run',
            status: 'completed',
            intent: 'COMPARE_CATALOG_AND_OFFICIAL_EVIDENCE',
            planningMode: 'conversation_catalog_official_evidence_comparison',
            steps: [],
            toolsUsed: ['conversation.catalog_and_official_page_memory'],
            resultCount: 0,
          ),
          results: [],
          resultSummary: {
            'conversation_memory_used': true,
            'catalog_opportunities_compared': 1,
            'official_evidence_sources_reused': 1,
            'official_evidence_catalogue_links': 1,
            'new_search_performed': false,
          },
        );

      await tester.pumpWidget(
        MaterialApp(
          home: AkinAgentScreen(previewMode: true, agentService: service),
        ),
      );
      await tester.pump(const Duration(milliseconds: 100));
      await tester.enterText(
        find.byType(TextField),
        'Compare la fiche aux preuves officielles',
      );
      await tester.tap(find.byTooltip('Envoyer'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 150));

      expect(
        find.text('Comparaison depuis la mémoire · sans nouvelle recherche'),
        findsOneWidget,
      );
      expect(
        find.text(
          'Voici le rapprochement des fiches et des preuves officielles.',
        ),
        findsOneWidget,
      );
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets('Akin renders an official evidence history timeline', (
    tester,
  ) async {
    _setDesktopViewport(tester);
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    final service = _FakeAgentService()
      ..sendResponse = const AgentTurnResponse(
        conversationId: 'conversation-history',
        userMessage: 'Montre les changements',
        assistantMessage: 'Voici les différences observées.',
        animationState: 'speaking',
        execution: AgentExecution(
          id: 'official-history-run',
          status: 'completed',
          intent: 'REVIEW_OFFICIAL_EVIDENCE_HISTORY',
          planningMode: 'conversation_official_evidence_change_history',
          steps: [],
          toolsUsed: ['conversation.official_page_evidence_history'],
          resultCount: 0,
        ),
        results: [],
        resultSummary: {
          'conversation_memory_used': true,
          'official_evidence_pages_compared': 1,
          'new_search_performed': false,
          'official_evidence_history_timeline': [
            {
              'page_url': 'https://provider.example.test/fellowship',
              'previous_at': '2026-12-01T08:00:00Z',
              'latest_at': '2027-01-01T08:00:00Z',
              'changes': [
                {
                  'field': 'Montant de la bourse',
                  'kind': 'changed',
                  'previous': 'USD 5,000',
                  'latest': 'USD 6,000',
                },
                {
                  'field': 'Hébergement',
                  'kind': 'not_observed',
                  'previous': 'Inclus',
                  'latest': 'Non retrouvé',
                },
              ],
            },
          ],
        },
      );

    await tester.pumpWidget(
      MaterialApp(
        home: AkinAgentScreen(previewMode: true, agentService: service),
      ),
    );
    await tester.pump(const Duration(milliseconds: 100));
    await tester.enterText(find.byType(TextField), 'Montre les changements');
    await tester.tap(find.byTooltip('Envoyer'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 200));

    expect(find.text('Évolution des observations'), findsOneWidget);
    expect(find.text('Montant de la bourse'), findsOneWidget);
    expect(find.text('USD 5,000  →  USD 6,000'), findsOneWidget);
    expect(find.textContaining('Non retrouvé'), findsOneWidget);
    expect(
      find.text(
        'Comparaison des instantanés conservés, pas une vérification en direct.',
      ),
      findsOneWidget,
    );
    expect(tester.takeException(), isNull);
  });

  testWidgets('Akin restores a response already saved by the backend', (
    tester,
  ) async {
    _setDesktopViewport(tester);
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    const prompt = 'Retrouve ma dernière recherche';
    const conversationId = '0123456789abcdef01234567';
    const execution = AgentExecution(
      id: 'saved-execution',
      status: 'completed',
      intent: 'BROWSE_OPPORTUNITIES',
      steps: [],
      toolsUsed: [],
      resultCount: 0,
    );
    final service = _FakeAgentService()
      ..sendError = ApiException('La recherche prend plus de temps que prévu.')
      ..savedConversations = const [
        AgentConversationSummary(
          id: conversationId,
          title: prompt,
          messageCount: 2,
        ),
      ]
      ..savedDetails[conversationId] = const AgentConversationDetail(
        id: conversationId,
        title: prompt,
        messageCount: 2,
        messages: [
          AgentChatMessage(id: 'user-1', role: 'user', content: prompt),
          AgentChatMessage(
            id: 'assistant-1',
            role: 'assistant',
            content:
                'La recherche est terminée et la réponse a été sauvegardée.',
          ),
        ],
        executions: [execution],
        latestResults: [],
      );

    await tester.pumpWidget(
      MaterialApp(
        home: AkinAgentScreen(previewMode: true, agentService: service),
      ),
    );
    await tester.pump(const Duration(milliseconds: 100));

    await tester.enterText(find.byType(TextField), prompt);
    await tester.tap(find.byTooltip('Envoyer'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 100));

    expect(
      find.text('La recherche est terminée et la réponse a été sauvegardée.'),
      findsOneWidget,
    );
    expect(
      find.text('La recherche prend plus de temps que prévu.'),
      findsNothing,
    );
    expect(find.byTooltip('Nouvelle conversation'), findsOneWidget);
  });

  testWidgets(
    'Akin restores governed official evidence from conversation history',
    (tester) async {
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      const conversationId = '0123456789abcdef01234567';
      final service = _FakeAgentService()
        ..savedConversations = const [
          AgentConversationSummary(
            id: conversationId,
            title: 'Trouve une bourse de recherche',
            messageCount: 2,
          ),
        ]
        ..savedDetails[conversationId] = const AgentConversationDetail(
          id: conversationId,
          title: 'Trouve une bourse de recherche',
          messageCount: 2,
          messages: [
            AgentChatMessage(
              id: 'user-1',
              role: 'user',
              content: 'Trouve une bourse de recherche',
            ),
            AgentChatMessage(
              id: 'assistant-1',
              role: 'assistant',
              content: 'J’ai trouvé une page officielle à consulter.',
              executionId: 'run-1',
            ),
          ],
          executions: [
            AgentExecution(
              id: 'run-1',
              status: 'completed',
              intent: 'FIND_BY_CATEGORY',
              steps: [],
              toolsUsed: ['official_page.inspect'],
              resultCount: 1,
              officialPageEvidence: [
                {
                  'provider_source_id': '01a2b801-67ad-7476-8a49-deb5da6da4ac',
                  'page_url': 'https://provider.example.test/fellowship',
                  'fetched_at': '2027-01-01T08:05:00Z',
                  'field_statuses': [
                    {
                      'field_path': 'eligibility.countries',
                      'status': 'MISSING',
                      'evidence_status': 'MISSING',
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
                    {
                      'field_path': 'application.deadline',
                      'status': 'EXPLICIT',
                      'value': '15 March 2027',
                      'source_url': 'https://provider.example.test/fellowship',
                      'observed_at': '2027-01-01T08:05:00Z',
                      'locator': 'body_text',
                      'evidence_status': 'CONTRADICTORY',
                    },
                  ],
                },
              ],
            ),
          ],
          latestResults: [],
        );

      await tester.pumpWidget(
        MaterialApp(
          home: AkinAgentScreen(previewMode: false, agentService: service),
        ),
      );
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 100));

      await tester.tap(find.byTooltip('Ouvrir l’historique'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 250));
      expect(find.text('Trouve une bourse de recherche'), findsOneWidget);

      await tester.tap(find.text('Trouve une bourse de recherche'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 300));

      expect(find.text('Preuves officielles conservées'), findsOneWidget);
      expect(find.textContaining('provider.example.test'), findsOneWidget);
      expect(find.text('Financement annoncé'), findsOneWidget);
      expect(find.text('Date limite'), findsOneWidget);
      expect(find.text('Contradiction à vérifier'), findsOneWidget);
      expect(
        find.text('USD 5,000 / month; stipend support stated'),
        findsOneWidget,
      );
      expect(find.textContaining('Non précisé par la page'), findsOneWidget);
      expect(find.text('TRANSIENT_WEB_TITLE_MUST_NOT_BE_STORED'), findsNothing);
    },
  );

  testWidgets(
    'Akin restores the conversation-memory marker after reopening a thread',
    (tester) async {
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      const conversationId = '0123456789abcdef01234567';
      final service = _FakeAgentService()
        ..savedConversations = const [
          AgentConversationSummary(
            id: conversationId,
            title: 'Et pour le logement ?',
            messageCount: 2,
          ),
        ]
        ..savedDetails[conversationId] = const AgentConversationDetail(
          id: conversationId,
          title: 'Et pour le logement ?',
          messageCount: 2,
          messages: [
            AgentChatMessage(
              id: 'user-1',
              role: 'user',
              content: 'Et pour le logement ?',
            ),
            AgentChatMessage(
              id: 'assistant-1',
              role: 'assistant',
              content:
                  'La fiche catalogue conservée indique une aide au logement.',
              executionId: 'memory-run',
            ),
          ],
          executions: [
            AgentExecution(
              id: 'memory-run',
              status: 'completed',
              intent: 'REFERENCE_PRIOR_CATALOG_OPPORTUNITY',
              planningMode: 'conversation_catalog_memory',
              steps: [],
              toolsUsed: ['conversation.catalog_opportunity_memory'],
              resultCount: 0,
              resultSummary: {
                'conversation_memory_used': true,
                'catalog_opportunities_reused': 1,
                'new_search_performed': false,
              },
            ),
          ],
          latestResults: [],
        );

      await tester.pumpWidget(
        MaterialApp(
          home: AkinAgentScreen(previewMode: false, agentService: service),
        ),
      );
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 100));
      await tester.tap(find.byTooltip('Ouvrir l’historique'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 250));
      await tester.tap(find.text('Et pour le logement ?'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 300));

      expect(
        find.text('Mémoire de la conversation · sans nouvelle recherche'),
        findsOneWidget,
      );
      expect(
        find.text('La fiche catalogue conservée indique une aide au logement.'),
        findsOneWidget,
      );
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets('sending a message does not depend on audio playback', (
    tester,
  ) async {
    _setDesktopViewport(tester);
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    final service = _FakeAgentService();
    await tester.pumpWidget(
      MaterialApp(
        home: AkinAgentScreen(previewMode: true, agentService: service),
      ),
    );
    await tester.pump(const Duration(milliseconds: 100));

    await tester.enterText(find.byType(TextField), 'Bonjour Akin');
    await tester.tap(find.byTooltip('Envoyer'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 100));

    expect(service.sentCount, 1);
    expect(find.text('Bonjour Akin'), findsOneWidget);
    expect(find.text('Réponse de test d’Akin.'), findsOneWidget);
  });

  testWidgets('Akin always provides a working way back to EventLink', (
    tester,
  ) async {
    _setDesktopViewport(tester);
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: Center(
            child: Builder(
              builder: (context) => FilledButton(
                onPressed: () => Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => const AkinAgentScreen(previewMode: true),
                  ),
                ),
                child: const Text('Ouvrir Akin'),
              ),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('Ouvrir Akin'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 400));

    expect(find.text('Salut, moi c’est Akin.'), findsOneWidget);
    await tester.tap(find.byTooltip('Retour à EventLink'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 400));

    expect(find.text('Ouvrir Akin'), findsOneWidget);
  });
}
