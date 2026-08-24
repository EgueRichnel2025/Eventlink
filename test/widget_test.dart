import 'package:flutter_test/flutter_test.dart';
import 'package:eventlink/main.dart';

void main() {
  testWidgets('EventLinkApp se lance sans erreur', (WidgetTester tester) async {
    await tester.pumpWidget(const EventLinkApp());
    await tester.pump();
  });
}