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
        'Réponse invalide du catalogue d’opportunités.',
      );
    }

    return OpportunityCatalogPage.fromJson(data);
  }

  Future<List<OpportunityWatchModel>> mesSuivis() async {
    final data = await _api.get('/opportunities/watchlist');
    if (data is! List) {
      throw const FormatException('Réponse invalide de la liste de suivi.');
    }
    return data
        .whereType<Map>()
        .map(
          (item) =>
              OpportunityWatchModel.fromJson(Map<String, dynamic>.from(item)),
        )
        .toList(growable: false);
  }

  Future<OpportunityWatchModel> suivre(OpportunityModel opportunity) async {
    final data = await _api.post(
      '/opportunities/watchlist',
      body: {
        'source_item_id': opportunity.sourceItemId,
        'source_id': opportunity.sourceId,
      },
    );
    if (data is! Map<String, dynamic>) {
      throw const FormatException('Réponse invalide lors de l’ajout au suivi.');
    }
    return OpportunityWatchModel.fromJson(data);
  }

  Future<void> retirerSuivi(String watchId) async {
    await _api.delete('/opportunities/watchlist/$watchId');
  }
}
