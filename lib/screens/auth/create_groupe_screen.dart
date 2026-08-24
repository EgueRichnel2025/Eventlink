import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:provider/provider.dart';
import '../../providers/auth_provider.dart';
import '../events/event_list_screen.dart';

class CreateGroupeScreen extends StatefulWidget {
  const CreateGroupeScreen({super.key});

  @override
  State<CreateGroupeScreen> createState() => _CreateGroupeScreenState();
}

class _CreateGroupeScreenState extends State<CreateGroupeScreen> {
  final _nomController = TextEditingController();
  bool _isLoading = false;
  String? _erreur;

  @override
  void dispose() {
    _nomController.dispose();
    super.dispose();
  }

  Future<void> _creer() async {
    final nom = _nomController.text.trim();
    if (nom.isEmpty) return;

    setState(() {
      _isLoading = true;
      _erreur = null;
    });

    final authProvider = context.read<AuthProvider>();
    final succes = await authProvider.creerGroupe(nom);

    if (!mounted) return;
    setState(() => _isLoading = false);

    if (!succes) {
      setState(() => _erreur = "Erreur lors de la création du groupe");
      return;
    }

    _afficherCode(authProvider);
  }

  void _afficherCode(AuthProvider authProvider) {
    final code = authProvider.dernierCodeGroupeCree ?? '';

    showDialog(
      context: context,
      barrierDismissible: false,
      builder: (_) => AlertDialog(
        title: const Text("Groupe créé 🎉"),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text("Partagez ce code avec vos amis pour qu'ils rejoignent le groupe :"),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: Text(
                    code,
                    style: const TextStyle(fontSize: 24, fontWeight: FontWeight.bold),
                  ),
                ),
                IconButton(
                  icon: const Icon(Icons.copy),
                  onPressed: () {
                    Clipboard.setData(ClipboardData(text: code));
                    ScaffoldMessenger.of(context).showSnackBar(
                      const SnackBar(content: Text("Code copié !")),
                    );
                  },
                ),
              ],
            ),
          ],
        ),
        actions: [
          ElevatedButton(
            onPressed: () {
              Navigator.pop(context);
              Navigator.pushReplacement(
                context,
                MaterialPageRoute(
                  builder: (_) => EventListScreen(groupeId: authProvider.groupeId!),
                ),
              );
            },
            child: const Text("Continuer"),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text("Créer un groupe")),
      body: Padding(
        padding: const EdgeInsets.all(24.0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            const Text("Donnez un nom à votre groupe (ex: Les 5 fantastiques)"),
            const SizedBox(height: 16),
            TextField(
              controller: _nomController,
              decoration: const InputDecoration(labelText: "Nom du groupe"),
            ),
            const SizedBox(height: 20),
            if (_erreur != null)
              Padding(
                padding: const EdgeInsets.only(bottom: 16),
                child: Text(_erreur!, style: const TextStyle(color: Colors.red)),
              ),
            _isLoading
                ? const Center(child: CircularProgressIndicator())
                : ElevatedButton(onPressed: _creer, child: const Text("Créer le groupe")),
          ],
        ),
      ),
    );
  }
}