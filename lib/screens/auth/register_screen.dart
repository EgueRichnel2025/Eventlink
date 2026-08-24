import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../providers/auth_provider.dart';
import '../../widgets/password_field.dart';
import 'login_screen.dart';

class RegisterScreen extends StatefulWidget {
  const RegisterScreen({super.key});

  @override
  State<RegisterScreen> createState() => _RegisterScreenState();
}

class _RegisterScreenState extends State<RegisterScreen> {
  final _nomController = TextEditingController();
  final _emailController = TextEditingController();
  final _motDePasseController = TextEditingController();

  bool _isLoading = false;
  String? _erreur;

  static final RegExp _emailRegex = RegExp(r'^[\w\.\-]+@[\w\-]+\.[a-zA-Z]{2,}$');
  static final RegExp _motDePasseRegex =
      RegExp(r'^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[!@#\$%\^&*(),.?":{}|<>]).{8,}$');

  bool get _emailValide => _emailRegex.hasMatch(_emailController.text.trim());
  bool get _motDePasseValide => _motDePasseRegex.hasMatch(_motDePasseController.text);
  bool get _formulaireValide =>
      _nomController.text.trim().isNotEmpty && _emailValide && _motDePasseValide;

  @override
  void initState() {
    super.initState();
    _nomController.addListener(() => setState(() {}));
    _emailController.addListener(() => setState(() {}));
    _motDePasseController.addListener(() => setState(() {}));
  }

  @override
  void dispose() {
    _nomController.dispose();
    _emailController.dispose();
    _motDePasseController.dispose();
    super.dispose();
  }

  Future<void> _sInscrire() async {
    setState(() {
      _isLoading = true;
      _erreur = null;
    });

    final succes = await context.read<AuthProvider>().inscrire(
          _nomController.text.trim(),
          _emailController.text.trim(),
          _motDePasseController.text,
        );

    if (!mounted) return;
    setState(() => _isLoading = false);

    if (!succes) {
      setState(() => _erreur = "Erreur lors de l'inscription (email déjà utilisé ?)");
      return;
    }

    Navigator.pushReplacement(context, MaterialPageRoute(builder: (_) => const LoginScreen()));
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text("Créer un compte")),
      body: Padding(
        padding: const EdgeInsets.all(24.0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            const Icon(Icons.link, size: 56),
            const SizedBox(height: 24),
            TextField(
              controller: _nomController,
              decoration: const InputDecoration(labelText: "Nom"),
            ),
            const SizedBox(height: 16),
            TextField(
              controller: _emailController,
              decoration: InputDecoration(
                labelText: "Email",
                errorText: _emailController.text.isEmpty || _emailValide
                    ? null
                    : "Format d'email invalide (ex: nom@domaine.com)",
              ),
              keyboardType: TextInputType.emailAddress,
            ),
            const SizedBox(height: 16),
            PasswordField(
              controller: _motDePasseController,
              label: "Mot de passe",
              helperText: "8+ caractères, 1 majuscule, 1 minuscule, 1 chiffre, 1 symbole",
              errorText: _motDePasseController.text.isEmpty || _motDePasseValide
                  ? null
                  : "Mot de passe pas assez sécurisé",
            ),
            const SizedBox(height: 20),
            if (_erreur != null)
              Padding(
                padding: const EdgeInsets.only(bottom: 16),
                child: Text(_erreur!, style: const TextStyle(color: Colors.red)),
              ),
            _isLoading
                ? const Center(child: CircularProgressIndicator())
                : ElevatedButton(
                    onPressed: _formulaireValide ? _sInscrire : null,
                    child: const Text("S'inscrire"),
                  ),
          ],
        ),
      ),
    );
  }
}