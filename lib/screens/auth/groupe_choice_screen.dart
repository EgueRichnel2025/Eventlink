import 'package:flutter/material.dart';
import 'join_groupe_screen.dart';
import 'create_groupe_screen.dart';

class GroupeChoiceScreen extends StatelessWidget {
  const GroupeChoiceScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text("Votre groupe"),
      ),
      body: Padding(
        padding: const EdgeInsets.all(24.0),
        child: Column(
          mainAxisAlignment:
              MainAxisAlignment.center,
          crossAxisAlignment:
              CrossAxisAlignment.stretch,
          children: [
            const Icon(
              Icons.group,
              size: 56,
            ),

            const SizedBox(height: 16),

            const Text(
              "Bienvenue 👋",
              textAlign: TextAlign.center,
              style: TextStyle(
                fontSize: 24,
                fontWeight: FontWeight.bold,
              ),
            ),

            const SizedBox(height: 12),

            const Text(
              "Rejoignez un groupe existant ou créez votre propre groupe.",
              textAlign: TextAlign.center,
            ),

            const SizedBox(height: 32),

            ElevatedButton(
              onPressed: () {
                Navigator.push(
                  context,
                  MaterialPageRoute(
                    builder: (_) =>
                        const JoinGroupeScreen(),
                  ),
                );
              },
              child: const Text(
                "Rejoindre le groupe",
              ),
            ),

            const SizedBox(height: 12),

            OutlinedButton(
              onPressed: () {
                Navigator.push(
                  context,
                  MaterialPageRoute(
                    builder: (_) =>
                        const CreateGroupeScreen(),
                  ),
                );
              },
              child: const Text(
                "Créer un groupe",
              ),
            ),
          ],
        ),
      ),
    );
  }
}