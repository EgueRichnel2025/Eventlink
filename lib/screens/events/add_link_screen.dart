import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../providers/event_provider.dart';
import '../../providers/auth_provider.dart';

class AddLinkScreen extends StatefulWidget {
  final String groupeId;

  const AddLinkScreen({super.key, required this.groupeId});

  @override
  State<AddLinkScreen> createState() => _AddLinkScreenState();
}

class _AddLinkScreenState extends State<AddLinkScreen> {
  final TextEditingController _lienController = TextEditingController();
  final TextEditingController _descriptionController = TextEditingController();
  bool _isLoading = false;

  @override
  void dispose() {
    _lienController.dispose();
    _descriptionController.dispose();
    super.dispose();
  }

  Future<void> _valider() async {
    final lien = _lienController.text.trim();
    final description = _descriptionController.text.trim();

    if (lien.isEmpty || description.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text("Le lien et la description sont obligatoires")),
      );
      return;
    }

    setState(() => _isLoading = true);

    final authProvider = context.read<AuthProvider>();
    final eventProvider = context.read<EventProvider>();
    final userId = authProvider.utilisateurConnecte?.id ?? '';

    final succes = await eventProvider.ajouterEvent(
      groupeId: widget.groupeId,
      userId: userId,
      lien: lien,
      description: description,
      imageUrl: null,
    );

    if (!mounted) return;
    setState(() => _isLoading = false);

    if (succes) {
      Navigator.pop(context);
    } else {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text("Erreur lors de l'ajout de l'event")),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text("Ajouter un event")),
      body: Padding(
        padding: const EdgeInsets.all(16.0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            TextField(
              controller: _lienController,
              decoration: const InputDecoration(labelText: "Lien"),
            ),
            const SizedBox(height: 16),
            TextField(
              controller: _descriptionController,
              decoration: const InputDecoration(labelText: "Description"),
              maxLines: 4,
            ),
            const SizedBox(height: 24),
            _isLoading
                ? const Center(child: CircularProgressIndicator())
                : ElevatedButton(
                    onPressed: _valider,
                    child: const Text("Valider"),
                  ),
          ],
        ),
      ),
    );
  }
}