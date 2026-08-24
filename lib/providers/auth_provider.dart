import 'package:flutter/foundation.dart';
import '../models/user_model.dart';
import '../services/auth_service.dart';
import '../services/api_service.dart';

class AuthProvider extends ChangeNotifier {
  UserModel? _utilisateurConnecte;

  String? _dernierCodeGroupeCree;

  final AuthService _authService =
      AuthService();

  final ApiService _apiService =
      ApiService();


  // GETTERS

  UserModel? get utilisateurConnecte =>
      _utilisateurConnecte;

  bool get estConnecte =>
      _utilisateurConnecte != null;

  String? get groupeId =>
      _utilisateurConnecte?.groupeId;

  String? get dernierCodeGroupeCree =>
      _dernierCodeGroupeCree;

  // CONNEXION


  Future<bool> connecter(
    String email,
    String motDePasse,
  ) async {
    final utilisateur =
        await _authService.login(
      email,
      motDePasse,
    );

    if (utilisateur == null) {
      return false;
    }

    _utilisateurConnecte =
        utilisateur;

    _dernierCodeGroupeCree =
        await _authService
            .recupererDernierCodeGroupe();

    notifyListeners();

    return true;
  }
  // INSCRIPTION


  Future<bool> inscrire(
    String nom,
    String email,
    String motDePasse,
  ) async {
    final utilisateur =
        await _authService.inscrire(
      nom,
      email,
      motDePasse,
    );

    if (utilisateur == null) {
      return false;
    }

    _utilisateurConnecte =
        utilisateur;

    _dernierCodeGroupeCree =
        await _authService
            .recupererDernierCodeGroupe();

    notifyListeners();

    return true;
  }
  // SESSION LOCALE

  Future<void> chargerSessionLocale() async {
    final utilisateur =
        await _authService
            .recupererSessionLocale();

    _utilisateurConnecte =
        utilisateur;

    _dernierCodeGroupeCree =
        await _authService
            .recupererDernierCodeGroupe();

    notifyListeners();
  }

  Future<bool> compteDejaCree() =>
      _authService.compteDejaCree();

  Future<bool> sessionValide() =>
      _authService.sessionValide();

  Future<void> rafraichirSession() =>
      _authService.rafraichirSession();

  Future<String?> emailSauvegarde() =>
      _authService.emailSauvegarde();

  // DERNIER CODE DE GROUPE


  Future<String?> dernierCodeGroupe() async {
    _dernierCodeGroupeCree =
        await _authService
            .recupererDernierCodeGroupe();

    return _dernierCodeGroupeCree;
  }

  // REJOINDRE UN GROUPE

  Future<bool> rejoindreGroupe(
    String codeInvitation,
  ) async {
    final userId =
        _utilisateurConnecte?.id;

    if (userId == null) {
      return false;
    }

    final code =
        codeInvitation.trim();

    if (code.isEmpty) {
      return false;
    }

    try {
      final groupe =
          await _apiService.rejoindreGroupe(
        code,
        userId,
      );

      _utilisateurConnecte =
          UserModel(
        id: _utilisateurConnecte!.id,
        nom: _utilisateurConnecte!.nom,
        email: _utilisateurConnecte!.email,
        groupeId: groupe.id,
      );

      await _authService
          .mettreAJourGroupeId(
        groupe.id,
      );

      // Mémorise le dernier code utilisé
      await _authService
          .sauvegarderDernierCodeGroupe(
        code,
      );

      _dernierCodeGroupeCree =
          code;

      notifyListeners();

      return true;
    } catch (e) {
      return false;
    }
  }

  // CRÉER UN GROUPE


  Future<bool> creerGroupe(
    String nom,
  ) async {
    final userId =
        _utilisateurConnecte?.id;

    if (userId == null) {
      return false;
    }

    try {
      final groupe =
          await _apiService.creerGroupe(
        nom,
        userId,
      );

      _utilisateurConnecte =
          UserModel(
        id: _utilisateurConnecte!.id,
        nom: _utilisateurConnecte!.nom,
        email: _utilisateurConnecte!.email,
        groupeId: groupe.id,
      );

      _dernierCodeGroupeCree =
          groupe.codeInvitation;

      await _authService
          .mettreAJourGroupeId(
        groupe.id,
      );

      // Sauvegarde le code généré
      await _authService
          .sauvegarderDernierCodeGroupe(
        groupe.codeInvitation,
      );

      notifyListeners();

      return true;
    } catch (e) {
      return false;
    }
  }

  
  // MOT DE PASSE OUBLIÉ

  Future<bool> demanderReinitialisationMotDePasse(
    String email,
  ) async {
    try {
      return await _authService
          .demanderReinitialisationMotDePasse(
        email,
      );
    } catch (e) {
      return false;
    }
  }

  // RÉINITIALISER LE MOT DE PASSE

  Future<bool> reinitialiserMotDePasse(
    String email,
    String nouveauMotDePasse,
  ) async {
    try {
      return await _authService
          .reinitialiserMotDePasse(
        email,
        nouveauMotDePasse,
      );
    } catch (e) {
      return false;
    }
  }

  
  // DÉCONNEXION

  Future<void> deconnecter() async {
    await _authService.logout();

    _utilisateurConnecte = null;

    notifyListeners();
  }
}