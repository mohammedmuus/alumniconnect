import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';

import 'app.dart';
import 'core/alerts.dart';
import 'core/session.dart';
import 'core/shield.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  SystemChrome.setSystemUIOverlayStyle(const SystemUiOverlayStyle(
    statusBarColor: Colors.transparent,
    statusBarIconBrightness: Brightness.dark,
    statusBarBrightness: Brightness.light,
    systemNavigationBarColor: Colors.transparent,
    systemNavigationBarIconBrightness: Brightness.dark,
  ));
  SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
  final session = Session();
  Shield.blocked.addListener(() {
    if (Shield.blocked.value != null) session.endLocally('Signed out to keep your account safe.');
  });
  runApp(AlumniApp(session: session));
  await Future.wait([Shield.start(), session.start(), Alerts.init()]);
}
