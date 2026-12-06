import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/format.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/paging.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';

/// Pins or unpins a conversation. Returns the new state, or null if it failed.
Future<bool?> pinChat(BuildContext context, String id, bool pin, {String scope = 'messages'}) async {
  try {
    final data = await SessionScope.read(context).api.post('/$scope/$id/pin/', body: {'pin': pin});
    if (context.mounted) toast(context, '${data['message'] ?? (pin ? 'Pinned.' : 'Unpinned.')}');
    return data['pinned'] == true;
  } on ApiError catch (e) {
    if (context.mounted) toast(context, e.message);
    return null;
  }
}

/// Asks how long to mute, or turns notifications back on. Returns the new
/// state, or null if nothing changed.
Future<bool?> muteChat(BuildContext context, String id, bool muted, {String scope = 'messages'}) async {
  final pick = muted
      ? 'off'
      : await showModalBottomSheet<String>(
          context: context,
          backgroundColor: Colors.transparent,
          builder: (context) => SafeArea(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Glass(
                padding: const EdgeInsets.symmetric(vertical: 6),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const Padding(
                      padding: EdgeInsets.fromLTRB(16, 10, 16, 6),
                      child: Text('Mute notifications', style: TextStyle(fontWeight: FontWeight.w600)),
                    ),
                    ListTile(
                      leading: const Icon(Icons.schedule_rounded, color: Brand.maroon),
                      title: const Text('For 8 hours'),
                      onTap: () => Navigator.pop(context, '8h'),
                    ),
                    ListTile(
                      leading: const Icon(Icons.date_range_rounded, color: Brand.maroon),
                      title: const Text('For a week'),
                      onTap: () => Navigator.pop(context, 'week'),
                    ),
                  ],
                ),
              ),
            ),
          ),
        );
  if (pick == null || !context.mounted) return null;
  try {
    final data = await SessionScope.read(context).api.post('/$scope/$id/mute/', body: {'for': pick});
    if (context.mounted) toast(context, '${data['message'] ?? ''}');
    return data['muted'] == true;
  } on ApiError catch (e) {
    if (context.mounted) toast(context, e.message);
    return null;
  }
}

/// Finds words in one conversation. Tapping a result returns its message id.
class ChatSearchScreen extends StatefulWidget {
  const ChatSearchScreen({super.key, required this.id, required this.name, this.scope = 'messages'});

  final String id;
  final String scope;
  final String name;

  @override
  State<ChatSearchScreen> createState() => _ChatSearchScreenState();
}

class _ChatSearchScreenState extends State<ChatSearchScreen> {
  final _q = TextEditingController();
  Timer? _wait;
  late final Pager<Map<String, dynamic>> _pager = Pager((page) async {
    final q = _q.text.trim();
    if (q.isEmpty) return (<Map<String, dynamic>>[], false);
    final data = await SessionScope.read(context).api.get('/${widget.scope}/${widget.id}/search/', query: {'q': q, 'page': '$page'});
    final rows = [for (final r in (data['results'] as List?) ?? const []) Map<String, dynamic>.from(r as Map)];
    return (rows, data['has_more'] == true);
  });

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _pager.reload());
  }

  @override
  void dispose() {
    _wait?.cancel();
    _q.dispose();
    _pager.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final pad = Layout.page(context, top: 0, bottom: 0);
    final empty = _q.text.trim().isEmpty;
    return GlassScaffold(
      title: 'Search in chat',
      body: PagedList<Map<String, dynamic>>(
        pager: _pager,
        gap: 8,
        skeletonHeight: 58,
        errorTitle: 'Could not search',
        header: [
          Padding(
            padding: pad.copyWith(top: 10),
            child: SearchBox(
              controller: _q,
              hint: 'Type a word from a message',
              onChanged: (_) {
                _wait?.cancel();
                _wait = Timer(const Duration(milliseconds: 380), () {
                  if (mounted) setState(() {});
                  _pager.reload();
                });
              },
            ),
          ),
        ],
        empty: Glass(
          child: EmptyState(
            icon: Icons.search_rounded,
            title: empty ? 'Search your messages' : 'No messages match',
            text: empty ? 'Find something you and ${widget.name} wrote.' : 'Try another word.',
          ),
        ),
        itemBuilder: (context, m, i) => Pressable(
          onTap: () => Navigator.pop(context, m['id'] as int),
          child: Glass(
            blur: false,
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${m['mine'] == true ? 'You' : widget.name}, ${timeAgo('${m['created_at'] ?? ''}')}',
                  style: const TextStyle(fontSize: 11.5, color: Brand.muted),
                ),
                const SizedBox(height: 3),
                Text('${m['body'] ?? ''}', maxLines: 3, overflow: TextOverflow.ellipsis),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
