import 'package:material_ui/material_ui.dart';

import 'config/theme.dart';
import 'screens/agent/akin_agent_screen.dart';

/// Lightweight standalone entry point used only to preview Akin's UI.
/// It deliberately bypasses Firebase, onboarding and account authentication.
void main() {
  runApp(const AkinPreviewApp());
}

class AkinPreviewApp extends StatelessWidget {
  const AkinPreviewApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'EventLink · Akin Preview',
      debugShowCheckedModeBanner: false,
      theme: AppTheme.light,
      home: const AkinAgentScreen(previewMode: true),
    );
  }
}
