import 'package:flutter/foundation.dart';
import 'package:freerasp/freerasp.dart';
import 'package:material_ui/material_ui.dart';

/// Protection for store builds: a rooted or jailbroken phone, a changed
/// copy of the app, hooking tools, a debugger, an emulator or a copy from
/// outside the official stores closes the session and shows a notice.
///
/// Store builds pass the signing certificate hash and the Apple team ID:
/// --dart-define=AC_CERT_SHA256=... --dart-define=AC_TEAM_ID=...
/// A build for testing on a phone directly can switch it off with
/// --dart-define=AC_SHIELD=false.
class Shield {
  Shield._();

  static const bool enabled = bool.fromEnvironment('AC_SHIELD', defaultValue: kReleaseMode);
  static const String _certHash = String.fromEnvironment('AC_CERT_SHA256');
  static const String _teamId = String.fromEnvironment('AC_TEAM_ID');
  static const String _watcher = String.fromEnvironment('AC_WATCHER_MAIL');

  /// Set when the phone or the app copy cannot be trusted.
  static final ValueNotifier<String?> blocked = ValueNotifier(null);

  static int _secure = 0;

  static Future<void> start() async {
    if (!enabled || _certHash.isEmpty) return;
    void stop(String reason) {
      if (blocked.value == null) blocked.value = reason;
    }

    try {
      await Talsec.instance.attachListener(ThreatCallback(
        onPrivilegedAccess: () => stop('This phone is rooted or jailbroken.'),
        onAppIntegrity: () => stop('This copy of the app has been changed.'),
        onHooks: () => stop('A tool is changing how the app runs.'),
        onDebug: () => stop('A debugger is attached to the app.'),
        onSimulator: () => stop('The app is running on an emulator.'),
        onUnofficialStore: () => stop('This copy did not come from the App Store or Google Play.'),
        onDeviceBinding: () => stop('The app was moved to another device.'),
        onAutomation: () => stop('The app is being controlled by another tool.'),
      ));
      await Talsec.instance.start(TalsecConfig(
        watcherMail: _watcher,
        isProd: kReleaseMode,
        killOnBypass: true,
        androidConfig: AndroidConfig(packageName: 'tz.co.alumniconnect.app', certificateHashes: [_certHash]),
        iosConfig: IOSConfig(appBundleIds: ['tz.co.alumniconnect.app'], appTeamId: _teamId),
      ));
    } catch (_) {
      // The rest of the app keeps working if the protection cannot start.
    }
  }

  /// Hides the screen from screenshots and screen recordings while a
  /// password or code screen is open.
  static Future<void> secure(bool on) async {
    _secure = (_secure + (on ? 1 : -1)).clamp(0, 99);
    if (!enabled) return;
    try {
      await Talsec.instance.blockScreenCapture(enabled: _secure > 0);
    } catch (_) {
      // Not every phone supports it.
    }
  }
}

/// Wraps a sign in, password or code screen so it cannot be captured.
class SecureView extends StatefulWidget {
  const SecureView({super.key, required this.child});

  final Widget child;

  @override
  State<SecureView> createState() => _SecureViewState();
}

class _SecureViewState extends State<SecureView> {
  @override
  void initState() {
    super.initState();
    Shield.secure(true);
  }

  @override
  void dispose() {
    Shield.secure(false);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => widget.child;
}
