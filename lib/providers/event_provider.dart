import 'package:flutter/foundation.dart';
import '../models/event_model.dart';
import '../services/api_service.dart';

class EventProvider extends ChangeNotifier {
  final ApiService _apiService = ApiService();

  List<EventModel> _events = [];
  bool _isLoading = false;

  List<EventModel> get events => _events;
  bool get isLoading => _isLoading;

  Future<void> chargerEvents(String groupeId) async {
    _isLoading = true;
    notifyListeners();
    try {
      _events = await _apiService.getEvents(groupeId);
    } catch (e) {
      _events = [];
    }
    _isLoading = false;
    notifyListeners();
  }

  Future<bool> ajouterEvent({
    required String groupeId,
    required String userId,
    required String lien,
    required String description,
    String? imageUrl,
  }) async {
    try {
      final nouvelEvent = await _apiService.creerEvent(
        groupeId: groupeId,
        userId: userId,
        lien: lien,
        description: description,
        imageUrl: imageUrl,
      );
      _events.insert(0, nouvelEvent);
      notifyListeners();
      return true;
    } catch (e) {
      return false;
    }
  }

  Future<void> changerStatutEvent(String eventId, String userId, String nouveauStatut) async {
    try {
      await _apiService.changerStatut(eventId, userId, nouveauStatut);
      final index = _events.indexWhere((e) => e.id == eventId);
      if (index != -1) {
        _events[index].statutMembres[userId] = nouveauStatut;
        notifyListeners();
      }
    } catch (e) {
      // Erreur silencieuse pour l'instant
    }
  }
}