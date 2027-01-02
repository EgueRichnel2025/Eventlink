import 'package:eventlink/providers/group_provider.dart';
import 'package:eventlink/routes/app_routes.dart';
import 'package:eventlink/screens/groups/groupes_screen.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

class _EmptyGroupProvider extends GroupProvider {
  @override
  Future<void> chargerMesGroupes() async {}
}

void main() {
  testWidgets(
    'opens opportunities directly from Mes groupes with no group joined',
    (tester) async {
      tester.view.physicalSize = const Size(1000, 800);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final provider = _EmptyGroupProvider();
      await tester.pumpWidget(
        ChangeNotifierProvider<GroupProvider>.value(
          value: provider,
          child: MaterialApp(
            home: const GroupesScreen(),
            onGenerateRoute: (settings) => MaterialPageRoute<void>(
              settings: settings,
              builder: (_) => Scaffold(
                body: Text('Route ${settings.name}'),
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text("Aucun groupe pour l'instant"), findsOneWidget);
      expect(find.text('Opportunités'), findsOneWidget);

      await tester.tap(find.text('Opportunités'));
      await tester.pumpAndSettle();

      expect(
        find.text('Route ${AppRoutes.opportunities}'),
        findsOneWidget,
      );
    },
  );

  testWidgets(
    'keeps the direct opportunities shortcut on compact screens',
    (tester) async {
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final provider = _EmptyGroupProvider();
      await tester.pumpWidget(
        ChangeNotifierProvider<GroupProvider>.value(
          value: provider,
          child: MaterialApp(
            home: const GroupesScreen(),
            onGenerateRoute: (settings) => MaterialPageRoute<void>(
              settings: settings,
              builder: (_) => Scaffold(
                body: Text('Route ${settings.name}'),
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      final shortcut = find.byTooltip('Explorer les opportunités');
      expect(shortcut, findsOneWidget);
      await tester.tap(shortcut);
      await tester.pumpAndSettle();

      expect(
        find.text('Route ${AppRoutes.opportunities}'),
        findsOneWidget,
      );
    },
  );
}
