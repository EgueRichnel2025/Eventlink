import 'package:eventlink/services/agent_service.dart';
import 'package:eventlink/services/api_service.dart';
import 'package:flutter_test/flutter_test.dart';

class _RecordingApiService extends ApiService {
  Duration? requestTimeout;

  @override
  Future<dynamic> post(
    String path, {
    Object? body,
    Map<String, dynamic>? query,
    bool auth = true,
    Duration? timeout,
  }) async {
    expect(path, '/agent/messages');
    requestTimeout = timeout;
    return {
      'conversation_id': '0123456789abcdef01234567',
      'user_message': body is Map ? body['message'] : '',
      'assistant_message': 'Réponse de test.',
      'animation_state': 'speaking',
      'execution': {
        'id': 'execution-1',
        'status': 'completed',
        'intent': 'BROWSE_OPPORTUNITIES',
        'planning_mode': 'rules',
        'started_at': '2026-12-28T12:00:00Z',
        'completed_at': '2026-12-28T12:00:01Z',
        'steps': [],
        'tools_used': [],
        'result_count': 0,
      },
      'results': [],
      'result_summary': {},
    };
  }
}

void main() {
  test(
    'Akin conversation requests allow enough time for paginated discovery',
    () async {
      final api = _RecordingApiService();
      final service = AgentService(api: api);

      final response = await service.envoyerMessage('Trouve des bourses');

      expect(response.assistantMessage, 'Réponse de test.');
      expect(api.requestTimeout, const Duration(seconds: 120));
    },
  );
}
