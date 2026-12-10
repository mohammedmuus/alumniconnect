import 'dart:io';

import 'package:flutter/foundation.dart';

/// Where the app talks to and how it names itself to the server.
///
/// Debug builds point at the Django server on this PC: 10.0.2.2 is the PC
/// as seen from the Android emulator. For a real phone on the same Wi-Fi,
/// run with `--dart-define=AC_API=http://192.168.2.194:8000`
class AppConfig {
  AppConfig._();

  static const String _override = String.fromEnvironment('AC_API');
  static const String _live = 'https://alumniconnect.co.tz';

  static String get server {
    if (_override.isNotEmpty) return _override.replaceAll(RegExp(r'/+$'), '');
    if (kReleaseMode) return _live;
    return Platform.isAndroid ? 'http://10.0.2.2:8000' : 'http://127.0.0.1:8000';
  }

  static String get api => '$server/api/v1';

  static String get platform => Platform.isIOS ? 'ios' : 'android';

  static String get deviceName => Platform.isIOS ? 'iPhone or iPad' : 'Android phone';

  /// Filled from the installed package when the app starts.
  static String version = '1.0.0';

  static const Duration timeout = Duration(seconds: 25);

  /// Sign in with Google. The web client ID from Google Cloud makes the ID
  /// token the server checks. The iPhone also needs its own client ID.
  /// Without these at build time the Google button does not show.
  static const String googleServerClientId = String.fromEnvironment('AC_GOOGLE_SERVER_CLIENT_ID');
  static const String googleIosClientId = String.fromEnvironment('AC_GOOGLE_IOS_CLIENT_ID');

  /// Ask for fingerprint or face again after this long in the background.
  static const Duration lockAfter = Duration(minutes: 5);
}
