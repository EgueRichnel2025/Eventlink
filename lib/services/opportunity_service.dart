import '../models/opportunity_model.dart';
import 'api_service.dart';

/// Accès au catalogue d'opportunités via le backend authentifié EventLink.
class OpportunityService {
  final ApiService _api;

  OpportunityService({ApiService? api}) : _api = api ?? ApiService();

  Future<OpportunityCatalogPage> lister({
    String? recherche,
    int offset = 0,
    int limit = 20,
  }) async {
    final data = await _api.get(
      '/opportunities',
      query: {
        'q': recherche?.trim().isEmpty == true ? null : recherche?.trim(),
        'offset': offset,
        'limit': limit,
      },
    );

    if (data is! Map<String, dynamic>) {
      throw const FormatException(
          'Réponse invalide du catalogue d’opportunités.');
    }

    return OpportunityCatalogPage.fromJson(data);
  }
}
