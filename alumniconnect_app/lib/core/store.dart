import 'dart:convert';
import 'dart:math';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// Everything the app keeps between launches lives in the phone's secure
/// storage (Keystore on Android, Keychain on iPhone). Access tokens are
/// never written down; they live in memory for ten minutes at most.
class Store {
  Store([FlutterSecureStorage? storage]) : _box = storage ?? const FlutterSecureStorage();

  final FlutterSecureStorage _box;

  static const _refresh = 'refresh';
  static const _install = 'install_id';
  static const _unlock = 'unlock_on';
  static const _asked = 'unlock_asked';
  static const _user = 'user';
  static const _pin = 'unlock_pin';
  static const _pinFails = 'unlock_pin_fails';

  Future<String?> refreshToken() => _read(_refresh);

  Future<void> saveRefresh(String value) => _box.write(key: _refresh, value: value);

  /// A random id for this install, so the server only sends a new sign in
  /// alert the first time this phone is used.
  Future<String> installId() async {
    final saved = await _read(_install);
    if (saved != null && saved.length >= 32) return saved;
    final random = Random.secure();
    final value = List.generate(32, (_) => random.nextInt(256).toRadixString(16).padLeft(2, '0')).join();
    await _box.write(key: _install, value: value);
    return value;
  }

  Future<bool> unlockOn() async => await _read(_unlock) == '1';

  Future<void> setUnlock(bool on) => _box.write(key: _unlock, value: on ? '1' : '0');

  Future<bool> unlockAsked() async => await _read(_asked) == '1';

  Future<void> markUnlockAsked() => _box.write(key: _asked, value: '1');

  /// The 4 digit PIN that opens the app on phones without fingerprint or
  /// face unlock. It sits in the Keystore or Keychain like the sign in, and
  /// it only opens the app on this phone: the password stays the account's.
  Future<String?> pin() => _read(_pin);

  Future<void> setPin(String? value) => value == null ? _box.delete(key: _pin) : _box.write(key: _pin, value: value);

  Future<int> pinFails() async => int.tryParse(await _read(_pinFails) ?? '') ?? 0;

  Future<void> setPinFails(int n) => _box.write(key: _pinFails, value: '$n');

  Future<Map<String, dynamic>?> user() async {
    final raw = await _read(_user);
    if (raw == null) return null;
    try {
      final data = jsonDecode(raw);
      return data is Map<String, dynamic> ? data : null;
    } catch (_) {
      return null;
    }
  }

  Future<void> saveUser(Map<String, dynamic> user) => _box.write(key: _user, value: jsonEncode(user));

  /// Signing out forgets the account but keeps the install id.
  Future<void> forgetAccount() async {
    for (final key in [_refresh, _unlock, _asked, _user, _pin, _pinFails]) {
      await _box.delete(key: key);
    }
  }

  Future<String?> _read(String key) async {
    try {
      return await _box.read(key: key);
    } catch (_) {
      // A keystore that cannot be read (for example after a restore to a
      // new phone) is treated as empty, so the person simply signs in again.
      return null;
    }
  }
}
