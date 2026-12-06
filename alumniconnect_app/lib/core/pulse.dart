import 'dart:async';

import 'package:material_ui/material_ui.dart';

import 'alerts.dart';
import 'api.dart';

/// Badge numbers and new notifications, checked every half minute while
/// the app is open and in front, and every minute for a while after it
/// goes to the background. New notes show as a banner in the app, or in
/// the phone's notification bar when the app is not in front.
class Pulse extends ChangeNotifier with WidgetsBindingObserver {
  Pulse(this.api);

  final Api api;

  int messages = 0;
  int notifications = 0;
  int invitations = 0;

  int _latest = 0;
  bool _started = false;
  Timer? _timer;
  bool _gone = false;
  bool _away = false;
  final _fresh = StreamController<Map<String, dynamic>>.broadcast();

  /// Notifications that arrived since the last check.
  Stream<Map<String, dynamic>> get fresh => _fresh.stream;

  void start() {
    WidgetsBinding.instance.addObserver(this);
    Alerts.clearShown();
    check();
    _timer = Timer.periodic(const Duration(seconds: 30), (_) => check());
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      _timer?.cancel();
      _away = false;
      Alerts.clearShown();
      check();
      _timer = Timer.periodic(const Duration(seconds: 30), (_) => check());
    } else if (state == AppLifecycleState.paused && !_away) {
      // Android keeps the app alive for a while in the background. Until
      // it stops, check every minute and use the notification bar.
      _timer?.cancel();
      _away = true;
      _timer = Timer.periodic(const Duration(minutes: 1), (_) => check());
    }
  }

  Future<void> check() async {
    if (_gone) return;
    try {
      final (_, msg) = await Alerts.marks();
      final data = await api.get('/pulse/', query: {if (_latest > 0) 'after': '$_latest', if (msg > 0) 'msg': '$msg'});
      if (_gone) return;
      await Alerts.showFrom(data, background: _away);
      final first = !_started;
      _started = true;
      messages = (data['messages'] as int?) ?? messages;
      notifications = (data['notifications'] as int?) ?? notifications;
      invitations = (data['invitations'] as int?) ?? invitations;
      final latest = (data['latest'] as int?) ?? 0;
      if (latest > _latest) _latest = latest;
      if (!first && !_away) {
        for (final n in (data['fresh'] as List?) ?? const []) {
          _fresh.add(Map<String, dynamic>.from(n as Map));
        }
      }
      notifyListeners();
    } on ApiError {
      // The numbers stay as they were until the next check.
    }
  }

  void seenNotifications() {
    notifications = 0;
    notifyListeners();
  }

  @override
  void dispose() {
    _gone = true;
    _timer?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    _fresh.close();
    super.dispose();
  }
}

class PulseScope extends InheritedNotifier<Pulse> {
  const PulseScope({super.key, required Pulse pulse, required super.child}) : super(notifier: pulse);

  static Pulse? of(BuildContext context) => context.dependOnInheritedWidgetOfExactType<PulseScope>()?.notifier;

  static Pulse? read(BuildContext context) => context.getInheritedWidgetOfExactType<PulseScope>()?.notifier;
}
