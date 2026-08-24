import 'dart:convert';
import 'package:http/http.dart' as http;
import '../config/constants.dart';
import '../models/event_model.dart';
import '../models/groupe_model.dart';
import '../models/user_model.dart';

class ApiService {
  Future<UserModel> register(String nom, String email, String motDePasse) async {
    final url = Uri.parse('${AppConstants.baseUrl}/auth/register');
    final response = await http.post(
      url,
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'nom': nom, 'email': email, 'mot_de_passe': motDePasse}),
    );

    if (response.statusCode == 200 || response.statusCode == 201) {
      return UserModel.fromJson(jsonDecode(response.body));
    } else {
      throw Exception('Erreur lors de l\'inscription (${response.statusCode})');
    }
  }

  Future<UserModel> login(String email, String motDePasse) async {
    final url = Uri.parse('${AppConstants.baseUrl}/auth/login');
    final response = await http.post(
      url,
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'email': email, 'mot_de_passe': motDePasse}),
    );

    if (response.statusCode == 200) {
      return UserModel.fromJson(jsonDecode(response.body));
    } else {
      throw Exception('Email ou mot de passe incorrect (${response.statusCode})');
    }
  }

  Future<bool> motDePasseOublie(String email) async {
    final url = Uri.parse('${AppConstants.baseUrl}/auth/mot-de-passe-oublie');
    final response = await http.post(
      url,
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'email': email}),
    );
    return response.statusCode == 200;
  }

  Future<void> reinitialiserMotDePasse(String email, String nouveauMotDePasse) async {
    final url = Uri.parse('${AppConstants.baseUrl}/auth/reinitialiser-mot-de-passe');
    final response = await http.post(
      url,
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'email': email, 'nouveau_mot_de_passe': nouveauMotDePasse}),
    );
    if (response.statusCode != 200) {
      throw Exception('Erreur lors de la réinitialisation (${response.statusCode})');
    }
  }

  Future<GroupeModel> rejoindreGroupe(String codeInvitation, String userId) async {
    final url = Uri.parse('${AppConstants.baseUrl}/groupes/rejoindre');
    final response = await http.post(
      url,
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'code_invitation': codeInvitation, 'user_id': userId}),
    );

    if (response.statusCode == 200) {
      return GroupeModel.fromJson(jsonDecode(response.body));
    } else {
      throw Exception('Code d\'invitation invalide (${response.statusCode})');
    }
  }

  Future<GroupeModel> creerGroupe(String nom, String userId) async {
    final url = Uri.parse('${AppConstants.baseUrl}/groupes/creer?user_id=$userId');
    final response = await http.post(
      url,
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'nom': nom}),
    );

    if (response.statusCode == 200 || response.statusCode == 201) {
      return GroupeModel.fromJson(jsonDecode(response.body));
    } else {
      throw Exception('Erreur lors de la création du groupe (${response.statusCode})');
    }
  }

  Future<GroupeModel> getGroupe(String groupeId) async {
    final url = Uri.parse('${AppConstants.baseUrl}/groupes/$groupeId');
    final response = await http.get(url);

    if (response.statusCode == 200) {
      return GroupeModel.fromJson(jsonDecode(response.body));
    } else {
      throw Exception('Erreur lors du chargement du groupe (${response.statusCode})');
    }
  }

  Future<List<EventModel>> getEvents(String groupeId) async {
    final url = Uri.parse('${AppConstants.baseUrl}/events?groupe_id=$groupeId');
    final response = await http.get(url);

    if (response.statusCode == 200) {
      final List<dynamic> data = jsonDecode(response.body);
      return data.map((e) => EventModel.fromJson(e)).toList();
    } else {
      throw Exception('Erreur lors du chargement des events (${response.statusCode})');
    }
  }

  Future<EventModel> getEvent(String eventId) async {
    final url = Uri.parse('${AppConstants.baseUrl}/events/$eventId');
    final response = await http.get(url);

    if (response.statusCode == 200) {
      return EventModel.fromJson(jsonDecode(response.body));
    } else {
      throw Exception('Erreur lors du chargement de l\'event (${response.statusCode})');
    }
  }

  Future<EventModel> creerEvent({
    required String groupeId,
    required String userId,
    required String lien,
    required String description,
    String? imageUrl,
  }) async {
    final url = Uri.parse('${AppConstants.baseUrl}/events?groupe_id=$groupeId&user_id=$userId');
    final response = await http.post(
      url,
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({
        'lien': lien,
        'description': description,
        'image_url': imageUrl,
      }),
    );

    if (response.statusCode == 200 || response.statusCode == 201) {
      return EventModel.fromJson(jsonDecode(response.body));
    } else {
      throw Exception('Erreur lors de la création de l\'event (${response.statusCode})');
    }
  }

  Future<void> changerStatut(String eventId, String userId, String nouveauStatut) async {
    final url = Uri.parse('${AppConstants.baseUrl}/events/$eventId/statut?user_id=$userId');
    final response = await http.patch(
      url,
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'nouveau_statut': nouveauStatut}),
    );

    if (response.statusCode != 200) {
      throw Exception('Erreur lors du changement de statut (${response.statusCode})');
    }
  }

  Future<void> ajouterCommentaire(String eventId, String userId, String texte) async {
    final url = Uri.parse('${AppConstants.baseUrl}/events/$eventId/commentaires?user_id=$userId');
    final response = await http.post(
      url,
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'texte': texte}),
    );

    if (response.statusCode != 200 && response.statusCode != 201) {
      throw Exception('Erreur lors de l\'ajout du commentaire (${response.statusCode})');
    }
  }
}