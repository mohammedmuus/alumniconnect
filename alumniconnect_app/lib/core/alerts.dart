import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:app_badge_plus/app_badge_plus.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';
import 'package:workmanager/workmanager.dart';

import 'api.dart';
import 'config.dart';
import 'theme.dart';

/// The background check's name. On iPhone it must match Info.plist and
/// AppDelegate.swift.
const alertsTask = 'tz.co.alumniconnect.app.check';

/// Runs in its own isolate when the phone wakes the app in the background.
@pragma('vm:entry-point')
void alertsDispatcher() {
  Workmanager().executeTask((task, input) async {
    try {
      await Alerts.check();
    } catch (_) {
      // A failed check simply waits for the next one.
    }
    return true;
  });
}

/// Notifications in the phone's notification bar and the number on the
/// app icon. While the app is open the shell shows its own banner; when it
/// is in the background or closed, new messages, invitations and notes
/// show here.
///
/// The background check uses a separate read-only key from the server, so
/// it never touches the sign in tokens.
class Alerts {
  Alerts._();

  static final _plugin = FlutterLocalNotificationsPlugin();
  static const _box = FlutterSecureStorage();
  // Readable after the first unlock, so checks work while the screen is off.
  static const _ios = IOSOptions(accessibility: KeychainAccessibility.first_unlock);
  static const _key = 'pulse_key';
  static const _note = 'pulse_note';
  static const _msg = 'pulse_msg';
  static const _push = 'push_on';

  static bool _ready = false;

  /// A notification the person tapped, waiting for the shell to open it.
  static final tapped = ValueNotifier<Map<String, dynamic>?>(null);

  static Future<void> init() async {
    if (_ready || !(Platform.isAndroid || Platform.isIOS)) return;
    _ready = true;
    await _plugin.initialize(
      settings: const InitializationSettings(
        android: AndroidInitializationSettings('@drawable/ic_stat_alumni'),
        iOS: DarwinInitializationSettings(requestAlertPermission: false, requestBadgePermission: false, requestSoundPermission: false),
      ),
      onDidReceiveNotificationResponse: (r) => _open(r.payload),
    );
    if (Platform.isAndroid) {
      // Firebase pushes use these channels too, so they exist from the start.
      final android = _plugin.resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>();
      await android?.createNotificationChannel(
        const AndroidNotificationChannel('messages', 'Messages', description: 'New messages from members', importance: Importance.high),
      );
      await android?.createNotificationChannel(
        const AndroidNotificationChannel(
          'activity',
          'Invitations and updates',
          description: 'Connection invitations, comments, events and jobs',
          importance: Importance.high,
        ),
      );
    }
    final launch = await _plugin.getNotificationAppLaunchDetails();
    if (launch?.didNotificationLaunchApp == true) _open(launch?.notificationResponse?.payload);
    await Workmanager().initialize(alertsDispatcher);
  }

  static void _open(String? payload) {
    if (payload == null || payload.isEmpty) return;
    try {
      final data = jsonDecode(payload);
      if (data is Map<String, dynamic>) tapped.value = data;
    } catch (_) {}
  }

  /// After signing in: asks once for permission, gets a background key and
  /// schedules the checks. [minutes] comes from the site settings; phones
  /// never check more often than every fifteen minutes.
  static Future<void> enable(Api api, {int minutes = 15}) async {
    if (!_ready) return;
    try {
      if (Platform.isAndroid) {
        await _plugin.resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>()?.requestNotificationsPermission();
      } else {
        await _plugin.resolvePlatformSpecificImplementation<IOSFlutterLocalNotificationsPlugin>()?.requestPermissions(alert: true, badge: true, sound: true);
      }
      if (await _read(_key) == null) {
        final data = await api.post('/pulse/key/');
        final key = data['key'];
        if (key is String) await _box.write(key: _key, value: key, iOptions: _ios);
      }
      await Workmanager().registerPeriodicTask(
        alertsTask,
        alertsTask,
        frequency: Duration(minutes: minutes < 15 ? 15 : minutes),
        constraints: Constraints(networkType: NetworkType.connected),
        existingWorkPolicy: ExistingPeriodicWorkPolicy.update,
      );
    } on ApiError {
      // Tried again the next time the app opens.
    } catch (_) {}
  }

  /// After signing out: no more checks, notifications or badge.
  static Future<void> disable() async {
    if (!_ready) return;
    try {
      await Workmanager().cancelByUniqueName(alertsTask);
      await _plugin.cancelAll();
      await AppBadgePlus.updateBadge(0);
      for (final k in [_key, _note, _msg, _push]) {
        await _box.delete(key: k, iOptions: _ios);
      }
    } catch (_) {}
  }

  /// What the app has already shown, so the background check does not
  /// repeat it.
  static Future<void> mark({int note = 0, int msg = 0}) async {
    if (note > 0 && note > (int.tryParse(await _read(_note) ?? '') ?? 0)) await _box.write(key: _note, value: '$note', iOptions: _ios);
    if (msg > 0 && msg > (int.tryParse(await _read(_msg) ?? '') ?? 0)) await _box.write(key: _msg, value: '$msg', iOptions: _ios);
  }

  /// When Firebase delivers pushes, the background check only keeps the badge right.
  static Future<void> setPushOn(bool on) async {
    try {
      if (on) {
        await _box.write(key: _push, value: '1', iOptions: _ios);
      } else {
        await _box.delete(key: _push, iOptions: _ios);
      }
    } catch (_) {}
  }

  static Future<(int, int)> marks() async => (int.tryParse(await _read(_note) ?? '') ?? 0, int.tryParse(await _read(_msg) ?? '') ?? 0);

  /// The number on the app icon: unread messages, notes and invitations.
  static Future<void> badge(int count) async {
    if (!_ready) return;
    try {
      await AppBadgePlus.updateBadge(count < 0 ? 0 : count);
    } catch (_) {}
  }

  /// Clears the bar when the person opens the app.
  static Future<void> clearShown() async {
    if (!_ready) return;
    try {
      await _plugin.cancelAll();
    } catch (_) {}
  }

  /// The background check: counts and anything new since the last marks.
  static Future<void> check() async {
    await init();
    final key = await _read(_key);
    if (key == null) return;
    final (note, msg) = await marks();
    final uri = Uri.parse('${AppConfig.api}/pulse/peek/').replace(queryParameters: {'after': '$note', 'msg': '$msg'});
    final response = await http
        .get(uri, headers: {'Accept': 'application/json', 'X-Pulse-Key': key, 'X-App-Platform': AppConfig.platform})
        .timeout(const Duration(seconds: 20));
    if (response.statusCode == 401) {
      await disable();
      return;
    }
    if (response.statusCode != 200) return;
    final data = jsonDecode(utf8.decode(response.bodyBytes));
    if (data is! Map<String, dynamic>) return;
    await showFrom(data, background: true);
  }

  /// Shows what [data] from /pulse/ or /pulse/peek/ holds and moves the
  /// marks on. The first check after signing in only sets the marks.
  static Future<void> showFrom(Map<String, dynamic> data, {bool background = false}) async {
    final (note, msg) = await marks();
    final latest = (data['latest'] as int?) ?? 0;
    final latestMsg = (data['latest_message'] as int?) ?? 0;
    final total = ((data['messages'] as int?) ?? 0) + ((data['notifications'] as int?) ?? 0) + ((data['invitations'] as int?) ?? 0);
    if (background && await _read(_push) == '1') background = false;
    if (background && note > 0) {
      for (final n in [...?(data['notes'] as List?), ...?(data['fresh'] as List?)]) {
        final m = (n as Map).cast<String, dynamic>();
        await _show(
          1000 + ((m['id'] as int?) ?? 0) % 100000,
          'Alumni Connect',
          '${m['text'] ?? ''}',
          {'target': m['target'], 'id': m['id']},
          total,
          channel: 'activity',
        );
      }
    }
    if (background && msg > 0) {
      for (final c in (data['chats'] as List?) ?? const []) {
        final m = (c as Map).cast<String, dynamic>();
        final group = '${m['group'] ?? ''}';
        final person = '${m['person'] ?? ''}';
        final key = group.isNotEmpty ? group : person;
        await _show(
          key.hashCode & 0x7ffffff,
          '${m['from'] ?? 'New message'}',
          '${m['preview'] ?? ''}',
          {
            'target': {'screen': group.isNotEmpty ? 'group' : 'chat', 'id': key},
          },
          total,
          channel: 'messages',
        );
      }
    }
    await mark(note: latest, msg: latestMsg);
    await badge(total);
  }

  static Future<void> _show(int id, String title, String body, Map<String, dynamic> payload, int badgeCount, {required String channel}) async {
    if (body.isEmpty) return;
    final messages = channel == 'messages';
    await _plugin.show(
      id: id,
      title: title,
      body: body,
      payload: jsonEncode(payload),
      notificationDetails: NotificationDetails(
        android: AndroidNotificationDetails(
          messages ? 'messages' : 'activity',
          messages ? 'Messages' : 'Invitations and updates',
          channelDescription: messages ? 'New messages from members' : 'Connection invitations, comments, events and jobs',
          importance: Importance.high,
          priority: Priority.high,
          number: badgeCount,
          color: Brand.maroon,
          groupKey: 'tz.co.alumniconnect.$channel',
          styleInformation: BigTextStyleInformation(body),
        ),
        iOS: DarwinNotificationDetails(badgeNumber: badgeCount, threadIdentifier: channel),
      ),
    );
  }

  static Future<String?> _read(String key) async {
    try {
      return await _box.read(key: key, iOptions: _ios);
    } catch (_) {
      return null;
    }
  }
}
