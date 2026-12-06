import 'dart:convert';
import 'dart:io';

import 'package:path_provider/path_provider.dart';

/// The last copy of a few screens (feed, inbox, events, careers) kept in the
/// app's private folder, so the app opens on them at once and refreshes
/// behind. Signing out deletes everything here.
class Saved {
  Saved._();

  static Directory? _dir;

  static Future<Directory> _folder() async {
    final found = _dir;
    if (found != null) return found;
    final base = await getApplicationSupportDirectory();
    final dir = Directory('${base.path}/saved');
    if (!await dir.exists()) await dir.create(recursive: true);
    return _dir = dir;
  }

  static String _safe(String key) => key.replaceAll(RegExp(r'[^a-zA-Z0-9_-]'), '_');

  static Future<Object?> read(String key) async {
    try {
      final file = File('${(await _folder()).path}/${_safe(key)}.json');
      if (!await file.exists()) return null;
      return jsonDecode(await file.readAsString());
    } catch (_) {
      return null;
    }
  }

  static Future<void> write(String key, Object? value) async {
    try {
      final dir = await _folder();
      final file = File('${dir.path}/${_safe(key)}.json');
      final temp = File('${file.path}.part');
      await temp.writeAsString(jsonEncode(value), flush: true);
      await temp.rename(file.path);
    } catch (_) {
      // Saving is only a help for the next start; a failure changes nothing.
    }
  }

  static Future<void> clear() async {
    try {
      final dir = await _folder();
      if (await dir.exists()) await dir.delete(recursive: true);
      _dir = null;
    } catch (_) {}
  }
}
