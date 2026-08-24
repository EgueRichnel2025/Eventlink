import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../providers/auth_provider.dart';
import '../events/event_list_screen.dart';

class JoinGroupeScreen extends StatefulWidget {
  const JoinGroupeScreen({super.key});

  @override
  State<JoinGroupeScreen> createState() =>
      _JoinGroupeScreenState();
}

class _JoinGroupeScreenState
    extends State<JoinGroupeScreen> {
  final _codeController =
      TextEditingController();

  bool _isLoading = false;
  String? _erreur;

  @override
  void initState() {
    super.initState();

    _chargerDernierCode();
  }

  Future<void> _chargerDernierCode() async {
    final authProvider =
        context.read<AuthProvider>();

    final dernierCode =
        await authProvider.dernierCodeGroupe();

    if (!mounted) return;

    if (dernierCode != null &&
        dernierCode.isNotEmpty) {
      _codeController.text =
          dernierCode;
    }
  }

  @override
  void dispose() {
    _codeController.dispose();
    super.dispose();
  }

  Future<void> _rejoindre() async {
    final code =
        _codeController.text.trim();

    if (code.isEmpty) {
      setState(() {
        _erreur =
            "Veuillez saisir un code d'invitation";
      });
      return;
    }

    setState(() {
      _isLoading = true;
      _erreur = null;
    });

    final authProvider =
        context.read<AuthProvider>();

    final succes =
        await authProvider.rejoindreGroupe(
      code,
    );

    if (!mounted) return;

    setState(() {
      _isLoading = false;
    });

    if (!succes) {
      setState(() {
        _erreur =
            "Code d'invitation invalide";
      });
      return;
    }

    Navigator.pushReplacement(
      context,
      MaterialPageRoute(
        builder: (_) => EventListScreen(
          groupeId:
              authProvider.groupeId!,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text(
          "Rejoindre le groupe",
        ),
      ),
      body: Padding(
        padding:
            const EdgeInsets.all(24.0),
        child: Column(
          crossAxisAlignment:
              CrossAxisAlignment.stretch,
          mainAxisAlignment:
              MainAxisAlignment.center,
          children: [
            const Text(
              "Entrez le code d'invitation partagé par votre groupe",
              textAlign: TextAlign.center,
            ),

            const SizedBox(height: 20),

            TextField(
              controller:
                  _codeController,
              decoration:
                  const InputDecoration(
                labelText:
                    "Saisir le code partagé",
                border:
                    OutlineInputBorder(),
              ),
              textCapitalization:
                  TextCapitalization
                      .characters,
            ),

            const SizedBox(height: 16),

            if (_erreur != null)
              Padding(
                padding:
                    const EdgeInsets.only(
                  bottom: 16,
                ),
                child: Text(
                  _erreur!,
                  style:
                      const TextStyle(
                    color: Colors.red,
                  ),
                  textAlign:
                      TextAlign.center,
                ),
              ),

            _isLoading
                ? const Center(
                    child:
                        CircularProgressIndicator(),
                  )
                : ElevatedButton(
                    onPressed:
                        _rejoindre,
                    child:
                        const Text(
                      "Rejoindre",
                    ),
                  ),
          ],
        ),
      ),
    );
  }
}