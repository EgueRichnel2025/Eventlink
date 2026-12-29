import 'package:eventlink/models/agent_model.dart';
import 'package:eventlink/screens/agent/akin_agent_screen.dart';
import 'package:eventlink/services/agent_service.dart';
import 'package:eventlink/services/api_exception.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class _FakeAgentService extends AgentService {
  _FakeAgentService() : super();

  int sentCount = 0;
  Object? sendError;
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

  testWidgets('Akin restores a response already saved by the backend', (
    tester,
  ) async {
    _setDesktopViewport(tester);
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    const prompt = 'Retrouve ma dernière recherche';
    const conversationId = '0123456789abcdef01234567';
    final execution = const AgentExecution(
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
      ..savedDetails[conversationId] = AgentConversationDetail(
        id: conversationId,
        title: prompt,
        messageCount: 2,
        messages: const [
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
