import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../config/theme.dart';
import '../providers/auth_provider.dart';
import 'auth/login_screen.dart';
import 'auth/register_screen.dart';
import 'auth/groupe_choice_screen.dart';

class SplashScreen extends StatefulWidget {
  const SplashScreen({super.key});

  @override
  State<SplashScreen> createState() => _SplashScreenState();
}

class _SplashScreenState
    extends State<SplashScreen>
    with SingleTickerProviderStateMixin {
  static const Duration _dureeAttente =
      Duration(milliseconds: 2500);

  static const Duration _dureeEffet =
      Duration(milliseconds: 450);

  static const String _texteBas =
      "Ne ratez plus jamais un évènement";

  late final AnimationController _controller;
  late final Animation<double> _scaleAnim;
  late final Animation<double> _fadeAnim;

  @override
  void initState() {
    super.initState();

    _controller = AnimationController(
      vsync: this,
      duration: _dureeEffet,
    );

    _scaleAnim = Tween<double>(
      begin: 1.0,
      end: 9.0,
    ).animate(
      CurvedAnimation(
        parent: _controller,
        curve: Curves.easeIn,
      ),
    );

    _fadeAnim = Tween<double>(
      begin: 1.0,
      end: 0.0,
    ).animate(
      CurvedAnimation(
        parent: _controller,
        curve: const Interval(
          0.35,
          1.0,
        ),
      ),
    );

    _demarrerSequence();
  }

  Future<void> _demarrerSequence() async {
    await Future.delayed(_dureeAttente);

    if (!mounted) return;

    await _controller.forward();

    if (!mounted) return;

    await _rediriger();
  }

  Future<void> _rediriger() async {
    final authProvider =
        context.read<AuthProvider>();

    // Vérifie si un compte a déjà été créé
    final dejaCree =
        await authProvider.compteDejaCree();

    if (!dejaCree) {
      _allerVers(
        const RegisterScreen(),
      );
      return;
    }

    // Vérifie si la session est encore valide
    final sessionOk =
        await authProvider.sessionValide();

    if (sessionOk) {
      // Recharge les informations locales
      await authProvider
          .chargerSessionLocale();

      // Prolonge la session
      await authProvider
          .rafraichirSession();

      if (!mounted) return;

      // IMPORTANT :
      // Même si l'utilisateur possède déjà
      // un groupe, on affiche toujours cet écran.
      _allerVers(
        const GroupeChoiceScreen(),
      );
    } else {
      // Session expirée
      _allerVers(
        const LoginScreen(),
      );
    }
  }

  void _allerVers(Widget page) {
    if (!mounted) return;

    Navigator.pushReplacement(
      context,
      MaterialPageRoute(
        builder: (_) => page,
      ),
    );
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor:
          AppTheme.couleurPrincipale,
      body: AnimatedBuilder(
        animation: _controller,
        builder: (context, child) {
          return Opacity(
            opacity: _fadeAnim.value,
            child: Column(
              mainAxisAlignment:
                  MainAxisAlignment.spaceBetween,
              children: [
                const SizedBox(
                  height: 80,
                ),

                Expanded(
                  child: Center(
                    child: Transform.scale(
                      scale: _scaleAnim.value,
                      child: const Text(
                        "EVENTLINK",
                        style: TextStyle(
                          color: Colors.white,
                          fontSize: 36,
                          fontWeight:
                              FontWeight.bold,
                          letterSpacing: 2.0,
                        ),
                      ),
                    ),
                  ),
                ),

                Padding(
                  padding:
                      const EdgeInsets.only(
                    bottom: 40,
                  ),
                  child: Text(
                    _texteBas,
                    textAlign:
                        TextAlign.center,
                    style:
                        const TextStyle(
                      color:
                          Colors.white70,
                      fontSize: 14,
                    ),
                  ),
                ),
              ],
            ),
          );
        },
      ),
    );
  }
}