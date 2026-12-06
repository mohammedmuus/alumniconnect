import 'package:flutter/widgets.dart';
import 'package:package_info_plus/package_info_plus.dart';

import 'api.dart';
import 'biometrics.dart';
import 'alerts.dart';
import 'config.dart';
import 'saved.dart';
import 'store.dart';
import 'push.dart';

enum Stage { starting, offline, update, signedOut, locked, signedIn }

/// Who is signed in and what the app shows first. Screens listen to this.
class Session extends ChangeNotifier with WidgetsBindingObserver {
  Session({Store? store, Biometrics? biometrics}) : store = store ?? Store(), biometrics = biometrics ?? Biometrics() {
    api = Api(this.store)
      ..onSessionEnded = _ended
      ..onUpdateRequired = _mustUpdate;
  }

  final Store store;
  final Biometrics biometrics;
  late final Api api;

  Stage stage = Stage.starting;
  Map<String, dynamic> config = const {};
  Map<String, dynamic> user = const {};
  String? notice;
  bool unlockOn = false;
  bool offerUnlock = false;
  DateTime? _leftAt;

  String get name => '${user['name'] ?? ''}';
  String get firstName => '${user['first_name'] ?? ''}';
  bool get joiningOpen => config['joining_open'] != false;

  // ─────────────────────────────────────────────────────────────
  // OPENING THE APP
  // ─────────────────────────────────────────────────────────────
  Future<void> start() async {
    WidgetsBinding.instance.addObserver(this);
    try {
      AppConfig.version = (await PackageInfo.fromPlatform()).version;
    } catch (_) {}
    await _open();
  }

  Future<void> retry() async {
    _go(Stage.starting);
    await _open();
  }

  Future<void> _open() async {
    try {
      config = await api.get('/config/', auth: false);
    } on ApiError catch (e) {
      if (e.status == 426) return;
      if (e.offline && await store.refreshToken() == null) {
        _go(Stage.offline);
        return;
      }
    }
    if (_tooOld()) {
      _go(Stage.update);
      return;
    }
    if (await store.refreshToken() == null) {
      _go(Stage.signedOut);
      return;
    }
    user = await store.user() ?? const {};
    unlockOn = await store.unlockOn();
    if (unlockOn) {
      _go(Stage.locked);
      return;
    }
    await _resume();
  }

  bool _tooOld() {
    final lowest = '${config[AppConfig.platform == 'ios' ? 'min_ios' : 'min_android'] ?? ''}';
    return _compare(AppConfig.version, lowest) < 0;
  }

  static int _compare(String a, String b) {
    List<int> parts(String v) => RegExp(r'\d+').allMatches(v).take(3).map((m) => int.parse(m.group(0)!)).toList();
    final x = parts(a), y = parts(b);
    if (y.length < 3 || x.length < 3) return 0;
    for (var i = 0; i < 3; i++) {
      if (x[i] != y[i]) return x[i] - y[i];
    }
    return 0;
  }

  /// Picks the stored session back up.
  Future<void> _resume() async {
    try {
      final ok = await api.refresh();
      if (!ok) {
        await _signedOutLocally('Please sign in again.');
        return;
      }
      _go(Stage.signedIn);
    } on ApiError catch (e) {
      if (e.status == 426) return;
      // No connection: the tabs show their own offline notes and retry.
      if (e.offline && user.isNotEmpty) {
        _go(Stage.signedIn);
        return;
      }
      _go(Stage.offline);
    }
  }

  // ─────────────────────────────────────────────────────────────
  // SIGNING IN
  // ─────────────────────────────────────────────────────────────

  /// What every sign in sends, so the server can label this phone.
  Future<Map<String, dynamic>> deviceFields() async => {
    'platform': AppConfig.platform,
    'device_name': AppConfig.deviceName,
    'install_id': await store.installId(),
  };

  /// Takes a successful sign in, join or code check from the server.
  Future<void> accept(Map<String, dynamic> data) async {
    await api.acceptTokens(data);
    final person = data['user'];
    if (person is Map<String, dynamic>) {
      user = person;
      await store.saveUser(person);
    }
    notice = null;
    offerUnlock = !await store.unlockAsked() && await biometrics.available();
    _go(Stage.signedIn);
  }

  Future<void> updateUser(Map<String, dynamic> person) async {
    user = {...user, ...person};
    await store.saveUser(user);
    notifyListeners();
  }

  // ─────────────────────────────────────────────────────────────
  // FINGERPRINT OR FACE UNLOCK
  // ─────────────────────────────────────────────────────────────
  Future<void> answerUnlockOffer(bool yes) async {
    offerUnlock = false;
    await store.markUnlockAsked();
    if (yes && await biometrics.check()) {
      unlockOn = true;
      await store.setUnlock(true);
    }
    notifyListeners();
  }

  Future<bool> setUnlock(bool on) async {
    if (on && !await biometrics.check()) return false;
    unlockOn = on;
    await store.setUnlock(on);
    await store.markUnlockAsked();
    notifyListeners();
    return true;
  }

  Future<bool> unlock() async {
    if (!await biometrics.check()) return false;
    await _resume();
    return true;
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.paused || state == AppLifecycleState.hidden) {
      _leftAt ??= DateTime.now();
    } else if (state == AppLifecycleState.resumed) {
      final left = _leftAt;
      _leftAt = null;
      if (stage == Stage.signedIn && unlockOn && left != null && DateTime.now().difference(left) >= AppConfig.lockAfter) {
        api.clearTokens();
        _go(Stage.locked);
      }
    }
  }

  // ─────────────────────────────────────────────────────────────
  // SIGNING OUT
  // ─────────────────────────────────────────────────────────────
  Future<void> signOut({bool everywhere = false}) async {
    await Push.stop(api);
    try {
      await api.post(everywhere ? '/auth/signout/everywhere/' : '/auth/signout/');
    } catch (_) {
      // Signing out on the phone still works without a connection.
    }
    await _signedOutLocally(everywhere ? 'Signed out on every device.' : null);
  }

  /// For when the server already ended every session, for example after a
  /// password change or closing the account.
  Future<void> endLocally(String message) => _signedOutLocally(message);

  Future<void> _signedOutLocally(String? message) async {
    api.clearTokens();
    await Alerts.disable();
    await Saved.clear();
    await store.forgetAccount();
    user = const {};
    unlockOn = false;
    offerUnlock = false;
    notice = message;
    _go(Stage.signedOut);
  }

  void _ended() {
    if (stage == Stage.signedIn || stage == Stage.locked) {
      _signedOutLocally('Please sign in again.');
    }
  }

  void _mustUpdate() => _go(Stage.update);

  void _go(Stage next) {
    stage = next;
    notifyListeners();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }
}

/// Makes the session reachable from any screen with Session.of(context).
class SessionScope extends InheritedNotifier<Session> {
  const SessionScope({super.key, required Session session, required super.child}) : super(notifier: session);

  static Session of(BuildContext context) => context.dependOnInheritedWidgetOfExactType<SessionScope>()!.notifier!;

  static Session read(BuildContext context) => context.getInheritedWidgetOfExactType<SessionScope>()!.notifier!;
}
