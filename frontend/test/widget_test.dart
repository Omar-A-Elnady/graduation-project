import 'package:flutter_test/flutter_test.dart';

import 'package:graduation_project_app/app/app.dart';

void main() {
  testWidgets('App renders smoke test', (WidgetTester tester) async {
    await tester.pumpWidget(const GraduationProjectApp());
    expect(find.text('Graduation Project'), findsOneWidget);
  });
}
