import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';

import 'alerts.dart';
import 'api.dart';
import 'config.dart';

/// Push notifications through Firebase, for Android and iPhone.
///
/// The Firebase project's values come in at build time as dart-defines
/// (see PUSH_SETUP.md), so the build never needs google-services.json or
/// GoogleService-Info.plist. Without them, or when the server has push
/// off, the app keeps its background checks as before.
class Push {
  Push._();

  static const _apiKey = String.fromEnvironment('AC_FB_API_KEY');
  static const _sender = String.fromEnvironment('AC_FB_SENDER_ID');
  static const _project = String.fromEnvironment('AC_FB_PROJECT_ID');
  static const _androidApp = String.fromEnvironment('AC_FB_ANDROID_APP_ID');
  static const _iosApp = String.fromEnvironment('AC_FB_IOS_APP_ID');
  static const _iosBundle = String.fromEnvironment('AC_IOS_BUNDLE_ID', defaultValue: 'tz.co.alumniconnect.app');

  static bool _started = false;
  static String? _token;
  static StreamSubscription<String>? _refresh;

  static String get _appId => Platform.isIOS ? _iosApp : _androidApp;

  /// True when this build carries the Firebase values.
  static bool get built => _apiKey.isNotEmpty && _sender.isNotEmpty && _project.isNotEmpty && _appId.isNotEmpty;

  static Future<bool> _init() async {
    if (!built || !(Platform.isAndroid || Platform.isIOS)) return false;
    if (Firebase.apps.isEmpty) {
      await Firebase.initializeApp(
        options: FirebaseOptions(apiKey: _apiKey, appId: _appId, messagingSenderId: _sender, projectId: _project, iosBundleId: _iosBundle),
      );
    }
    return true;
  }

  /// After signing in, when the server says push is on: asks permission,
  /// registers this phone and opens the screen of a tapped notification.
  static Future<void> start(Api api, {required bool serverOn}) async {
    if (_started) return;
    try {
      if (!serverOn || !await _init()) {
        await Alerts.setPushOn(false);
        return;
      }
      _started = true;
      final messaging = FirebaseMessaging.instance;
      final settings = await messaging.requestPermission();
      if (settings.authorizationStatus == AuthorizationStatus.denied) {
        await Alerts.setPushOn(false);
        return;
      }
      // While the app is open its own banner shows new things, so Firebase stays quiet.
      await messaging.setForegroundNotificationPresentationOptions(alert: false, badge: true, sound: false);
      if (Platform.isIOS) {
        // Apple hands over its token a moment after permission is given.
        for (var i = 0; i < 5 && await messaging.getAPNSToken() == null; i++) {
          await Future<void>.delayed(const Duration(seconds: 1));
        }
      }
      final token = await messaging.getToken();
      if (token != null) await _register(api, token);
      _refresh = messaging.onTokenRefresh.listen((t) => _register(api, t));
      FirebaseMessaging.onMessageOpenedApp.listen(_opened);
      final first = await messaging.getInitialMessage();
      if (first != null) _opened(first);
    } catch (_) {
      // Push is a bonus: the background checks still run.
      await Alerts.setPushOn(false);
    }
  }

  static Future<void> _register(Api api, String token) async {
    try {
      await api.post('/push/', body: {'token': token, 'platform': AppConfig.platform});
      _token = token;
      await Alerts.setPushOn(true);
    } on ApiError {
      await Alerts.setPushOn(false);
    }
  }

  static void _opened(RemoteMessage message) {
    final raw = message.data['target'];
    try {
      final target = raw is String ? jsonDecode(raw) : raw;
      if (target is Map) Alerts.tapped.value = {'target': target.cast<String, dynamic>(), 'id': message.data['id']};
    } catch (_) {}
  }

  /// Before signing out: this phone stops getting the member's pushes.
  static Future<void> stop(Api api) async {
    final token = _token;
    _token = null;
    _started = false;
    await _refresh?.cancel();
    _refresh = null;
    await Alerts.setPushOn(false);
    if (token == null) return;
    try {
      await api.delete('/push/?token=${Uri.encodeQueryComponent(token)}');
    } catch (_) {}
    try {
      await FirebaseMessaging.instance.deleteToken();
    } catch (_) {}
  }
}
