import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../providers/auth_provider.dart';
import '../../widgets/password_field.dart';

class ForgotPasswordScreen extends StatefulWidget {
  const ForgotPasswordScreen({super.key});

  @override
  State<ForgotPasswordScreen> createState() => _ForgotPasswordScreenState();
}

class _ForgotPasswordScreenState extends State<ForgotPasswordScreen> {
  final _emailController = TextEditingController();
  final _nouveauMotDePasseController = TextEditingController();

  static final RegExp _emailRegex = RegExp(r'^[\w\.\-]+@[\w\-]+\.[a-zA-Z]{2,}$');
  static final RegExp _motDePasseRegex =
      RegExp(r'^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[!@#\$%\^&*(),.?":{}|<>]).{8,}$');

  bool _emailVerifie = false;
  bool _isLoading = false;
  String? _erreur;
  String? _succesMessage;

  bool get _emailValide => _emailRegex.hasMatch(_emailController.text.trim());
  bool get _motDePasseValide => _motDePasseRegex.hasMatch(_nouveauMotDePasseController.text);

  @override
  void initState() {
    super.initState();
    _emailController.addListener(() => setState(() {}));
    _nouveauMotDePasseController.addListener(() => setState(() {}));
  }

  @override
  void dispose() {
    _emailController.dispose();
    _nouveauMotDePasseController.dispose();
    super.dispose();
  }

  Future<void> _verifierEmail() async {
    setState(() {
      _isLoading = true;
      _erreur = null;
    });

    final existe = await context
        .read<AuthProvider>()
        .demanderReinitialisationMotDePasse(_emailController.text.trim());

    if (!mounted) return;
    setState(() {
      _isLoading = false;
      if (existe) {
        _emailVerifie = true;
      } else {
        _erreur = "Aucun compte associé à cet email";
      }
    });
  }

  Future<void> _reinitialiser() async {
    setState(() {
      _isLoading = true;
      _erreur = null;
    });

    final succes = await context.read<AuthProvider>().reinitialiserMotDePasse(
          _emailController.text.trim(),
          _nouveauMotDePasseController.text,
        );

    if (!mounted) return;
    setState(() {
      _isLoading = false;
      if (succes) {
        _succesMessage = "Mot de passe mis à jour. Vous pouvez vous reconnecter.";
      } else {
        _erreur = "Erreur lors de la réinitialisation";
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text("Mot de passe oublié")),
      body: Padding(
        padding: const EdgeInsets.all(24.0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            if (_succesMessage != null) ...[
              Text(_succesMessage!, style: const TextStyle(color: Colors.green)),
              const SizedBox(height: 16),
              ElevatedButton(
                onPressed: () => Navigator.pop(context),
                child: const Text("Retour à la connexion"),
              ),
            ] else if (!_emailVerifie) ...[
              const Text("Entrez l'email associé à votre compte"),
              const SizedBox(height: 16),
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
              if (_erreur != null)
                Padding(
                  padding: const EdgeInsets.only(bottom: 16),
                  child: Text(_erreur!, style: const TextStyle(color: Colors.red)),
                ),
              _isLoading
                  ? const Center(child: CircularProgressIndicator())
                  : ElevatedButton(
                      onPressed: _emailValide ? _verifierEmail : null,
                      child: const Text("Continuer"),
                    ),
            ] else ...[
              Text("Nouveau mot de passe pour ${_emailController.text.trim()}"),
              const SizedBox(height: 16),
              PasswordField(
                controller: _nouveauMotDePasseController,
                label: "Nouveau mot de passe",
                helperText: "8+ caractères, 1 majuscule, 1 minuscule, 1 chiffre, 1 symbole",
                errorText: _nouveauMotDePasseController.text.isEmpty || _motDePasseValide
                    ? null
                    : "Mot de passe pas assez sécurisé",
              ),
              const SizedBox(height: 16),
              if (_erreur != null)
                Padding(
                  padding: const EdgeInsets.only(bottom: 16),
                  child: Text(_erreur!, style: const TextStyle(color: Colors.red)),
                ),
              _isLoading
                  ? const Center(child: CircularProgressIndicator())
                  : ElevatedButton(
                      onPressed: _motDePasseValide ? _reinitialiser : null,
                      child: const Text("Réinitialiser"),
                    ),
            ],
          ],
        ),
      ),
    );
  }
}