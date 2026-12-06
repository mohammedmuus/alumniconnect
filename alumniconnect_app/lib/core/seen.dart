import 'dart:async';

import 'api.dart';

/// Posts the member stayed on for a few seconds. Sent in small batches so
/// the feed can show more of what they like to read.
class SeenPosts {
  SeenPosts._();

  static final Set<String> _sent = {};
  static final List<String> _queue = [];
  static Timer? _timer;
  static Api? _api;

  static void add(Api api, String id) {
    if (id.isEmpty || _sent.contains(id)) return;
    _api = api;
    _sent.add(id);
    _queue.add(id);
    if (_queue.length >= 10) {
      flush();
    } else {
      _timer ??= Timer(const Duration(seconds: 15), flush);
    }
  }

  static Future<void> flush() async {
    _timer?.cancel();
    _timer = null;
    final api = _api;
    if (api == null || _queue.isEmpty) return;
    final ids = List<String>.from(_queue.take(30));
    _queue.removeRange(0, ids.length);
    try {
      await api.post('/posts/seen/', body: {'ids': ids});
    } catch (_) {
      // Reading history is a nice to have; a lost batch is fine.
    }
  }
}
