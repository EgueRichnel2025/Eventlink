import '../models/agent_model.dart';
import 'api_service.dart';

/// Authenticated API client for Akin conversations and task execution.
class AgentService {
  final ApiService _api;

  AgentService({ApiService? api}) : _api = api ?? ApiService();

  Future<AgentTurnResponse> envoyerMessage(
    String message, {
    String? conversationId,
  }) async {
    final data = await _api.post(
      '/agent/messages',
      body: {
        'message': message,
        if (conversationId != null) 'conversation_id': conversationId,
      },
    );

    if (data is! Map<String, dynamic>) {
      throw const FormatException('Réponse invalide du moteur Akin.');
    }
    return AgentTurnResponse.fromJson(data);
  }

  Future<List<AgentConversationSummary>> listerConversations({
    int limit = 20,
  }) async {
    final data = await _api.get(
      '/agent/conversations',
      query: {'limit': limit},
    );
    if (data is! List) {
      throw const FormatException('Historique Akin invalide.');
    }
    return data
        .whereType<Map>()
        .map((item) =>
            AgentConversationSummary.fromJson(Map<String, dynamic>.from(item)))
        .toList();
  }

  Future<AgentConversationDetail> lireConversation(String id) async {
    final data = await _api.get('/agent/conversations/$id');
    if (data is! Map<String, dynamic>) {
      throw const FormatException('Conversation Akin invalide.');
    }
    return AgentConversationDetail.fromJson(data);
  }
}
