import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../models/event_model.dart';
import '../../services/api_service.dart';
import '../../providers/event_provider.dart';
import '../../providers/auth_provider.dart';

class EventDetailScreen extends StatefulWidget {
  final String eventId;

  const EventDetailScreen({super.key, required this.eventId});

  @override
  State<EventDetailScreen> createState() => _EventDetailScreenState();
}

class _EventDetailScreenState extends State<EventDetailScreen> {
  final ApiService _apiService = ApiService();
  final TextEditingController _commentaireController = TextEditingController();

  EventModel? _event;
  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _chargerEvent();
  }

  @override
  void dispose() {
    _commentaireController.dispose();
    super.dispose();
  }

  Future<void> _chargerEvent() async {
    setState(() => _isLoading = true);
    try {
      final event = await _apiService.getEvent(widget.eventId);
      if (!mounted) return;
      setState(() => _event = event);
    } catch (e) {
      // Erreur silencieuse pour l'instant
    }
    if (!mounted) return;
    setState(() => _isLoading = false);
  }

  Future<void> _changerStatut(String nouveauStatut) async {
    final userId = context.read<AuthProvider>().utilisateurConnecte?.id ?? '';
    await context.read<EventProvider>().changerStatutEvent(widget.eventId, userId, nouveauStatut);
    _chargerEvent();
  }

  Future<void> _envoyerCommentaire() async {
    final texte = _commentaireController.text.trim();
    if (texte.isEmpty) return;

    final userId = context.read<AuthProvider>().utilisateurConnecte?.id ?? '';
    await _apiService.ajouterCommentaire(widget.eventId, userId, texte);
    _commentaireController.clear();
    _chargerEvent();
  }

  @override
  Widget build(BuildContext context) {
    if (_isLoading) {
      return const Scaffold(body: Center(child: CircularProgressIndicator()));
    }

    if (_event == null) {
      return const Scaffold(body: Center(child: Text("Event introuvable")));
    }

    final event = _event!;

    return Scaffold(
      appBar: AppBar(title: const Text("Détail de l'event")),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.all(16.0),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (event.imageUrl != null)
                  ClipRRect(
                    borderRadius: BorderRadius.circular(10),
                    child: Image.network(event.imageUrl!, height: 180, width: double.infinity, fit: BoxFit.cover),
                  ),
                const SizedBox(height: 12),
                Text(event.description, style: const TextStyle(fontSize: 16)),
                const SizedBox(height: 8),
                Text(event.lien, style: const TextStyle(color: Colors.blue)),
                const SizedBox(height: 16),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                  children: [
                    ElevatedButton(onPressed: () => _changerStatut("a_voir"), child: const Text("À voir")),
                    ElevatedButton(onPressed: () => _changerStatut("inscrit"), child: const Text("Inscrit")),
                    ElevatedButton(onPressed: () => _changerStatut("passe"), child: const Text("Passé")),
                  ],
                ),
              ],
            ),
          ),
          const Divider(height: 1),
          Expanded(
            child: event.commentaires.isEmpty
                ? const Center(child: Text("Aucun commentaire pour l'instant"))
                : ListView.builder(
                    itemCount: event.commentaires.length,
                    itemBuilder: (context, index) {
                      final c = event.commentaires[index];
                      return ListTile(
                        title: Text(c.texte),
                        subtitle: Text(c.userId),
                      );
                    },
                  ),
          ),
          Padding(
            padding: const EdgeInsets.all(8.0),
            child: Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _commentaireController,
                    decoration: const InputDecoration(hintText: "Écrire un commentaire..."),
                  ),
                ),
                IconButton(
                  icon: const Icon(Icons.send),
                  onPressed: _envoyerCommentaire,
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}