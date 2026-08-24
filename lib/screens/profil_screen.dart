import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../providers/auth_provider.dart';
import '../services/api_service.dart';
import '../models/groupe_model.dart';
import 'auth/login_screen.dart';

class ProfilScreen extends StatefulWidget {
  const ProfilScreen({super.key});

  @override
  State<ProfilScreen> createState() => _ProfilScreenState();
}

class _ProfilScreenState extends State<ProfilScreen> {
  final ApiService _apiService = ApiService();
  GroupeModel? _groupe;
  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _chargerGroupe();
  }

  Future<void> _chargerGroupe() async {
    final groupeId = context.read<AuthProvider>().groupeId;
    if (groupeId != null) {
      try {
        final groupe = await _apiService.getGroupe(groupeId);
        if (mounted) setState(() => _groupe = groupe);
      } catch (e) {
        // Silencieux — l'écran affiche juste les infos utilisateur sans le groupe
      }
    }
    if (mounted) setState(() => _isLoading = false);
  }

  Future<void> _seDeconnecter() async {
    await context.read<AuthProvider>().deconnecter();
    if (!mounted) return;
    Navigator.pushAndRemoveUntil(
      context,
      MaterialPageRoute(builder: (_) => const LoginScreen()),
      (route) => false,
    );
  }

  @override
  Widget build(BuildContext context) {
    final utilisateur = context.watch<AuthProvider>().utilisateurConnecte;

    return Scaffold(
      appBar: AppBar(title: const Text("Profil")),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : Padding(
              padding: const EdgeInsets.all(24.0),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const CircleAvatar(radius: 40, child: Icon(Icons.person, size: 40)),
                  const SizedBox(height: 20),
                  Text("Nom", style: Theme.of(context).textTheme.labelMedium),
                  Text(utilisateur?.nom ?? '', style: const TextStyle(fontSize: 18)),
                  const SizedBox(height: 16),
                  Text("Email", style: Theme.of(context).textTheme.labelMedium),
                  Text(utilisateur?.email ?? '', style: const TextStyle(fontSize: 18)),
                  if (_groupe != null) ...[
                    const SizedBox(height: 16),
                    Text("Groupe", style: Theme.of(context).textTheme.labelMedium),
                    Text(_groupe!.nom, style: const TextStyle(fontSize: 18)),
                    const SizedBox(height: 8),
                    Text("Code d'invitation", style: Theme.of(context).textTheme.labelMedium),
                    Text(
                      _groupe!.codeInvitation,
                      style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
                    ),
                  ],
                  const Spacer(),
                  ElevatedButton(
                    onPressed: _seDeconnecter,
                    child: const Text("Se déconnecter"),
                  ),
                ],
              ),
            ),
    );
  }
}