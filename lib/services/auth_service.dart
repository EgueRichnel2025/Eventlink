import 'package:shared_preferences/shared_preferences.dart';
import '../models/user_model.dart';
import 'api_service.dart';

class AuthService {
  final ApiService _apiService = ApiService();

  static const int _dureeSessionJours = 4;

  static const String _cleDernierCodeGroupe =
      'dernier_code_groupe';

  Future<UserModel?> login(
    String email,
    String motDePasse,
  ) async {
    try {
      final utilisateur =
          await _apiService.login(email, motDePasse);

      await _sauvegarderSession(utilisateur);

      return utilisateur;
    } catch (e) {
      return null;
    }
  }

  Future<UserModel?> inscrire(
    String nom,
    String email,
    String motDePasse,
  ) async {
    try {
      final utilisateur =
          await _apiService.register(
        nom,
        email,
        motDePasse,
      );

      await _sauvegarderSession(utilisateur);

      return utilisateur;
    } catch (e) {
      return null;
    }
  }

  Future<void> _sauvegarderSession(
    UserModel utilisateur,
  ) async {
    final prefs = await SharedPreferences.getInstance();

    await prefs.setString(
      'user_id',
      utilisateur.id,
    );

    await prefs.setString(
      'user_nom',
      utilisateur.nom,
    );

    await prefs.setString(
      'user_email',
      utilisateur.email,
    );

    if (utilisateur.groupeId != null) {
      await prefs.setString(
        'groupe_id',
        utilisateur.groupeId!,
      );
    }

    await prefs.setString(
      'derniere_connexion',
      DateTime.now().toIso8601String(),
    );

    await prefs.setBool(
      'compte_deja_cree',
      true,
    );
  }

  Future<void> mettreAJourGroupeId(
    String groupeId,
  ) async {
    final prefs = await SharedPreferences.getInstance();

    await prefs.setString(
      'groupe_id',
      groupeId,
    );
  }

  // DERNIER CODE DE GROUPE


  Future<void> sauvegarderDernierCodeGroupe(
    String code,
  ) async {
    final prefs = await SharedPreferences.getInstance();

    await prefs.setString(
      _cleDernierCodeGroupe,
      code.trim(),
    );
  }

  Future<String?> recupererDernierCodeGroupe() async {
    final prefs = await SharedPreferences.getInstance();

    return prefs.getString(
      _cleDernierCodeGroupe,
    );
  }
  // SESSION

  Future<void> rafraichirSession() async {
    final prefs = await SharedPreferences.getInstance();

    await prefs.setString(
      'derniere_connexion',
      DateTime.now().toIso8601String(),
    );
  }

  Future<bool> compteDejaCree() async {
    final prefs = await SharedPreferences.getInstance();

    return prefs.getBool(
          'compte_deja_cree',
        ) ??
        false;
  }

  Future<bool> sessionValide() async {
    final prefs = await SharedPreferences.getInstance();

    final derniereConnexionStr =
        prefs.getString(
      'derniere_connexion',
    );

    if (derniereConnexionStr == null) {
      return false;
    }

    final derniereConnexion =
        DateTime.tryParse(
      derniereConnexionStr,
    );

    if (derniereConnexion == null) {
      return false;
    }

    final difference =
        DateTime.now().difference(
      derniereConnexion,
    );

    return difference.inDays <
        _dureeSessionJours;
  }

  Future<String?> emailSauvegarde() async {
    final prefs = await SharedPreferences.getInstance();

    return prefs.getString(
      'user_email',
    );
  }

  // DECONNEXION

  Future<void> logout() async {
    final prefs = await SharedPreferences.getInstance();

    await prefs.remove('user_id');
    await prefs.remove('groupe_id');
    await prefs.remove('derniere_connexion');

    // On conserve volontairement :
    // - compte_deja_cree
    // - user_email
    // - dernier_code_groupe
  }

  Future<UserModel?> recupererSessionLocale() async {
    final prefs = await SharedPreferences.getInstance();

    final id = prefs.getString(
      'user_id',
    );

    if (id == null) {
      return null;
    }

    return UserModel(
      id: id,
      nom: prefs.getString(
            'user_nom',
          ) ??
          '',
      email: prefs.getString(
            'user_email',
          ) ??
          '',
      groupeId: prefs.getString(
        'groupe_id',
      ),
    );
  }
  // MOT DE PASSE

  Future<bool> demanderReinitialisationMotDePasse(
    String email,
  ) async {
    try {
      return await _apiService
          .motDePasseOublie(email);
    } catch (e) {
      return false;
    }
  }

  Future<bool> reinitialiserMotDePasse(
    String email,
    String nouveauMotDePasse,
  ) async {
    try {
      await _apiService
          .reinitialiserMotDePasse(
        email,
        nouveauMotDePasse,
      );

      return true;
    } catch (e) {
      return false;
    }
  }
}