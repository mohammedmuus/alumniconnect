import 'package:material_ui/material_ui.dart';
import 'package:share_plus/share_plus.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';

/// Sends a post, job or mentor into up to five chats or groups, with a note.
Future<void> sendInChat(BuildContext context, String kind, String id) {
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    backgroundColor: Colors.transparent,
    builder: (_) => _ShareSheet(kind: kind, id: id),
  );
}

/// Opens the phone's share sheet with a link to the item.
Future<void> shareLink(BuildContext context, String kind, String id) async {
  try {
    final data = await SessionScope.read(context).api.get('/share/', query: {'kind': kind, 'id': id});
    final card = (data['card'] as Map?)?.cast<String, dynamic>() ?? const {};
    final title = '${card['title'] ?? ''}';
    await SharePlus.instance.share(ShareParams(text: '$title\n${card['link'] ?? ''}', subject: title));
  } on ApiError catch (e) {
    if (context.mounted) toast(context, e.message);
  }
}

/// The share and send buttons in one menu, for places with little room.
Future<void> shareOptions(BuildContext context, {required String kind, required String id}) async {
  final pick = await showModalBottomSheet<String>(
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
              ListTile(
                leading: const Icon(Icons.send_outlined, color: Brand.maroon),
                title: const Text('Send in a chat'),
                onTap: () => Navigator.pop(context, 'chat'),
              ),
              ListTile(
                leading: const Icon(Icons.ios_share_rounded, color: Brand.maroon),
                title: const Text('Share outside the app'),
                onTap: () => Navigator.pop(context, 'out'),
              ),
            ],
          ),
        ),
      ),
    ),
  );
  if (pick == null || !context.mounted) return;
  if (pick == 'chat') {
    await sendInChat(context, kind, id);
  } else {
    await shareLink(context, kind, id);
  }
}

class _ShareSheet extends StatefulWidget {
  const _ShareSheet({required this.kind, required this.id});

  final String kind;
  final String id;

  @override
  State<_ShareSheet> createState() => _ShareSheetState();
}

class _ShareSheetState extends State<_ShareSheet> {
  final _note = TextEditingController();
  final _q = TextEditingController();
  Map<String, dynamic>? _card;
  List<Map<String, dynamic>>? _targets;
  final Set<String> _to = {};
  int _max = 5;
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  @override
  void dispose() {
    _note.dispose();
    _q.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final data = await SessionScope.read(context).api.get('/share/', query: {'kind': widget.kind, 'id': widget.id});
      if (!mounted) return;
      setState(() {
        _card = (data['card'] as Map?)?.cast<String, dynamic>();
        _targets = [for (final t in (data['targets'] as List?) ?? const []) (t as Map).cast<String, dynamic>()];
        _max = (data['max'] as int?) ?? 5;
      });
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _send() async {
    if (_to.isEmpty) {
      setState(() => _error = 'Choose where to send it.');
      return;
    }
    try {
      final data = await SessionScope.read(context).api
          .post('/share/', body: {'kind': widget.kind, 'id': widget.id, 'to': _to.toList(), 'note': _note.text.trim()});
      if (!mounted) return;
      final nav = Navigator.of(context);
      toast(context, '${data['message'] ?? 'Sent.'}');
      nav.pop();
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final q = _q.text.trim().toLowerCase();
    final rows = [
      for (final t in _targets ?? const <Map<String, dynamic>>[])
        if (q.isEmpty || '${t['name']}'.toLowerCase().contains(q)) t,
    ];
    final height = MediaQuery.sizeOf(context).height;
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: ConstrainedBox(
            constraints: BoxConstraints(maxHeight: height * .85, maxWidth: 640),
            child: Glass(
              tint: .94,
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text('Send in a chat', style: Theme.of(context).textTheme.titleLarge),
                  const SizedBox(height: 10),
                  if (_error != null) ...[Notice(_error!), const SizedBox(height: 8)],
                  if (_card != null)
                    Container(
                      padding: const EdgeInsets.fromLTRB(10, 8, 10, 8),
                      decoration: BoxDecoration(
                        color: Brand.cream,
                        borderRadius: BorderRadius.circular(10),
                        border: const Border(left: BorderSide(color: Brand.gold, width: 3)),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            '${_card!['title'] ?? ''}',
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(fontWeight: FontWeight.w700),
                          ),
                          if ('${_card!['line'] ?? ''}'.isNotEmpty)
                            Text(
                              '${_card!['line']}',
                              maxLines: 2,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(fontSize: 12.5, color: Brand.muted),
                            ),
                        ],
                      ),
                    ),
                  const SizedBox(height: 10),
                  AppField(controller: _note, label: 'Add a note', hint: 'Optional', maxLength: 2000),
                  const SizedBox(height: 8),
                  SearchBox(controller: _q, hint: 'Search chats and groups', onChanged: (_) => setState(() {})),
                  const SizedBox(height: 6),
                  Text(_to.isEmpty ? 'Up to $_max' : '${_to.length} of $_max chosen', style: const TextStyle(fontSize: 12.5, color: Brand.muted)),
                  Flexible(
                    child: _targets == null
                        ? const Padding(
                            padding: EdgeInsets.all(20),
                            child: Center(child: CircularProgressIndicator(color: Brand.maroon)),
                          )
                        : rows.isEmpty
                        ? const Padding(
                            padding: EdgeInsets.all(16),
                            child: Text('No chats or groups to show.', textAlign: TextAlign.center),
                          )
                        : ListView.builder(
                            shrinkWrap: true,
                            itemCount: rows.length,
                            itemBuilder: (context, i) {
                              final t = rows[i];
                              final key = '${t['to']}';
                              final on = _to.contains(key);
                              return CheckboxListTile(
                                value: on,
                                onChanged: !on && _to.length >= _max ? null : (v) => setState(() => v == true ? _to.add(key) : _to.remove(key)),
                                secondary: Avatar(photo: '${t['photo'] ?? ''}', initials: '${t['initials'] ?? ''}', size: 36),
                                title: Text('${t['name'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis),
                                subtitle: Text('${t['line'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis),
                                activeColor: Brand.maroon,
                                contentPadding: EdgeInsets.zero,
                                controlAffinity: ListTileControlAffinity.trailing,
                              );
                            },
                          ),
                  ),
                  const SizedBox(height: 8),
                  BusyButton(label: 'Send', onPressed: _send),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
