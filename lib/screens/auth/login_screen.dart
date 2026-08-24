import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../providers/auth_provider.dart';
import '../../widgets/password_field.dart';
import 'groupe_choice_screen.dart';
import 'forgot_password_screen.dart';
import 'register_screen.dart';
import '../events/event_list_screen.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _emailController = TextEditingController();
  final _motDePasseController = TextEditingController();

  bool _isLoading = false;
  String? _erreur;

  static final RegExp _emailRegex = RegExp(r'^[\w\.\-]+@[\w\-]+\.[a-zA-Z]{2,}$');
  static final RegExp _motDePasseRegex =
      RegExp(r'^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[!@#\$%\^&*(),.?":{}|<>]).{8,}$');

  bool get _emailValide => _emailRegex.hasMatch(_emailController.text.trim());
  bool get _motDePasseValide => _motDePasseRegex.hasMatch(_motDePasseController.text);
  bool get _formulaireValide => _emailValide && _motDePasseValide;

  @override
  void initState() {
    super.initState();
    _emailController.addListener(() => setState(() {}));
    _motDePasseController.addListener(() => setState(() {}));
    _prefillEmail();
  }

  Future<void> _prefillEmail() async {
    final email = await context.read<AuthProvider>().emailSauvegarde();
    if (email != null && mounted) {
      _emailController.text = email;
    }
  }

  @override
  void dispose() {
    _emailController.dispose();
    _motDePasseController.dispose();
    super.dispose();
  }

  Future<void> _seConnecter() async {
    setState(() {
      _isLoading = true;
      _erreur = null;
    });

    final authProvider = context.read<AuthProvider>();
    final succes = await authProvider.connecter(
      _emailController.text.trim(),
      _motDePasseController.text,
    );

    if (!mounted) return;
    setState(() => _isLoading = false);

    if (!succes) {
      setState(() => _erreur = "Email ou mot de passe incorrect");
      return;
    }

    if (authProvider.groupeId == null) {
      Navigator.pushReplacement(context, MaterialPageRoute(builder: (_) => const GroupeChoiceScreen()));
    } else {
      Navigator.pushReplacement(
        context,
        MaterialPageRoute(builder: (_) => EventListScreen(groupeId: authProvider.groupeId!)),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text("Connexion")),
      body: Padding(
        padding: const EdgeInsets.all(24.0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            const Icon(Icons.link, size: 56),
            const SizedBox(height: 24),
            TextField(
              controller: _emailController,
              decoration: InputDecoration(
                labelText: "Email",
                errorText: _emailController.text.isEmpty || _emailValide
                    ? null
                    : "Format d'email invalide",
              ),
              keyboardType: TextInputType.emailAddress,
            ),
            const SizedBox(height: 16),
            PasswordField(
              controller: _motDePasseController,
              label: "Mot de passe",
            ),
            Align(
              alignment: Alignment.centerRight,
              child: TextButton(
                onPressed: () => Navigator.push(
                  context,
                  MaterialPageRoute(builder: (_) => const ForgotPasswordScreen()),
                ),
                child: const Text("Mot de passe oublié ?"),
              ),
            ),
            if (_erreur != null)
              Padding(
                padding: const EdgeInsets.only(bottom: 16),
                child: Text(_erreur!, style: const TextStyle(color: Colors.red)),
              ),
            _isLoading
                ? const Center(child: CircularProgressIndicator())
                : ElevatedButton(
                    onPressed: _formulaireValide ? _seConnecter : null,
                    child: const Text("Se connecter"),
                  ),
            const SizedBox(height: 12),
            TextButton(
              onPressed: () => Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => const RegisterScreen()),
              ),
              child: const Text("Pas encore de compte ? S'inscrire"),
            ),
          ],
        ),
      ),
    );
  }
}