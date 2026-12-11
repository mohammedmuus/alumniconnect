import 'dart:async';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/format.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/paging.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import 'chat_prefs.dart';
import 'chat_screen.dart';
import 'group_screens.dart';
import 'pick_person.dart';

/// Your conversations, newest first, twenty at a time, with a search that
/// finds a name or a line in the messages.
class MessagesScreen extends StatefulWidget {
  const MessagesScreen({super.key});

  @override
  State<MessagesScreen> createState() => _MessagesScreenState();
}

class _MessagesScreenState extends State<MessagesScreen> {
  final _q = TextEditingController();
  Timer? _wait;
  Timer? _refresh;
  String _tab = 'chats';
  late final Pager<Map<String, dynamic>> _pager = Pager((page) async {
    final q = _q.text.trim();
    final api = SessionScope.read(context).api;
    if (_tab != 'chats') {
      final data = await api.get('/groups/', query: {'page': '$page', 'kind': _tab, if (q.isNotEmpty) 'q': q});
      final rows = [
        for (final r in (data['groups'] as List?) ?? const [])
          {
            ...Map<String, dynamic>.from(r as Map),
            'group': true,
            'member': {'id': r['id'], 'name': r['name'], 'first_name': r['name'], 'initials': r['initials'], 'photo': r['photo'] ?? ''},
          },
      ];
      return (rows, data['has_more'] == true);
    }
    final data = await api.get('/messages/', query: {'page': '$page', if (q.isNotEmpty) 'q': q});
    final rows = [for (final r in (data['conversations'] as List?) ?? const []) Map<String, dynamic>.from(r as Map)];
    return (rows, data['has_more'] == true);
  }, saveAs: () => _q.text.trim().isEmpty ? 'inbox_$_tab' : null);

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _pager.reload());
    // The first page stays fresh while the list is open.
    _refresh = Timer.periodic(const Duration(seconds: 20), (_) {
      if ((_pager.items?.length ?? 0) <= 20 && !_pager.busy) _pager.reload();
    });
  }

  @override
  void dispose() {
    _wait?.cancel();
    _refresh?.cancel();
    _q.dispose();
    _pager.dispose();
    super.dispose();
  }

  Future<void> _open(Map<String, dynamic> person, {bool group = false}) async {
    await Navigator.of(context).push(
      GlassRoute(
        builder: (_) => ChatScreen(person: person, group: group),
      ),
    );
    if (mounted) await _pager.reload();
  }

  /// Long press on a conversation: pin it to the top or mute it.
  Future<void> _options(Map<String, dynamic> c) async {
    final m = (c['member'] as Map?)?.cast<String, dynamic>() ?? const {};
    final id = '${m['id'] ?? ''}';
    final pinned = c['pinned'] == true, muted = c['muted'] == true;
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
                  leading: Icon(pinned ? Icons.push_pin_outlined : Icons.push_pin_rounded, color: Brand.maroon),
                  title: Text(pinned ? 'Unpin' : 'Pin to the top'),
                  onTap: () => Navigator.pop(context, 'pin'),
                ),
                ListTile(
                  leading: Icon(muted ? Icons.notifications_active_outlined : Icons.notifications_off_outlined, color: Brand.maroon),
                  title: Text(muted ? 'Turn notifications on' : 'Mute'),
                  onTap: () => Navigator.pop(context, 'mute'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
    if (pick == null || !mounted) return;
    final scope = c['group'] == true ? 'groups' : 'messages';
    final done = pick == 'pin' ? await pinChat(context, id, !pinned, scope: scope) : await muteChat(context, id, muted, scope: scope);
    if (done != null && mounted) await _pager.reload();
  }

  Future<void> _new() async {
    if (_tab != 'chats') {
      final group = await Navigator.of(context).push<Map<String, dynamic>>(GlassRoute(builder: (_) => NewGroupScreen(kind: _tab)));
      if (group != null && mounted) {
        final link = '${group['link'] ?? ''}';
        if (link.isNotEmpty) await showInviteLink(context, '${group['name'] ?? ''}', link);
        if (mounted) await _open({'id': group['id'], 'name': group['name'], 'initials': group['initials']}, group: true);
      }
      if (mounted) await _pager.reload();
      return;
    }
    final person = await pickConnection(context, title: 'New message');
    if (person != null && mounted) await _open(person);
  }

  /// Opens an invite link someone sent, pasted from the clipboard or typed.
  Future<void> _joinLink() async {
    final clip = (await Clipboard.getData(Clipboard.kTextPlain))?.text ?? '';
    if (!mounted) return;
    final text = await showDialog<String>(
      context: context,
      builder: (_) => _LinkDialog(initial: clip.contains('/join/') ? clip.trim() : ''),
    );
    final code = RegExp(r'/join/([A-Za-z0-9_-]{6,20})').firstMatch(text ?? '')?.group(1);
    if (!mounted || text == null) return;
    if (code == null) {
      toast(context, 'That does not look like a group invite link.');
      return;
    }
    final g = await Navigator.of(context).push<Map<String, dynamic>>(GlassRoute(builder: (_) => JoinGroupScreen(code: code)));
    if (g != null && mounted) await _open({'id': g['id'], 'name': g['name'], 'initials': g['initials'], 'photo': g['photo'] ?? ''}, group: true);
  }

  void _switch(String tab) {
    if (tab == _tab) return;
    setState(() => _tab = tab);
    _pager.reload();
  }

  @override
  Widget build(BuildContext context) {
    final pad = Layout.page(context, top: 0, bottom: 0);
    return GlassScaffold(
      title: 'Messages',
      actions: [
        if (_tab != 'chats')
          IconButton(
            tooltip: 'Join with a link',
            onPressed: _joinLink,
            icon: const Icon(Icons.link_rounded, color: Brand.maroon),
          ),
        IconButton(
          tooltip: _tab == 'chats' ? 'New message' : 'New group',
          onPressed: _new,
          icon: Icon(_tab == 'chats' ? Icons.edit_square : Icons.group_add_outlined, color: Brand.maroon),
        ),
      ],
      body: PagedList<Map<String, dynamic>>(
        pager: _pager,
        gap: 8,
        skeletonHeight: 68,
        errorTitle: 'Could not load your messages',
        header: [
          Padding(
            padding: pad.copyWith(top: 10),
            child: SegmentedButton<String>(
              expandedInsets: EdgeInsets.zero,
              showSelectedIcon: false,
              style: const ButtonStyle(visualDensity: VisualDensity.compact),
              segments: const [
                ButtonSegment(
                  value: 'chats',
                  label: Text('Chats', maxLines: 1, overflow: TextOverflow.ellipsis),
                ),
                ButtonSegment(
                  value: 'classmates',
                  label: Text('Classmates', maxLines: 1, overflow: TextOverflow.ellipsis),
                ),
                ButtonSegment(
                  value: 'connections',
                  label: Text('Groups', maxLines: 1, overflow: TextOverflow.ellipsis),
                ),
              ],
              selected: {_tab},
              onSelectionChanged: (v) => _switch(v.first),
            ),
          ),
          Padding(
            padding: pad.copyWith(top: 10),
            child: SearchBox(
              controller: _q,
              hint: _tab == 'chats' ? 'Search messages' : 'Search groups',
              onChanged: (_) {
                _wait?.cancel();
                _wait = Timer(const Duration(milliseconds: 380), _pager.reload);
              },
            ),
          ),
        ],
        empty: Glass(
          child: EmptyState(
            icon: _tab == 'chats' ? Icons.chat_bubble_outline_rounded : Icons.groups_outlined,
            title: _q.text.isNotEmpty
                ? 'Nothing matches'
                : _tab == 'chats'
                ? 'No conversations yet'
                : 'No groups yet',
            text: _q.text.isNotEmpty
                ? 'Try another name or word.'
                : _tab == 'chats'
                ? 'Message a connection to start one.'
                : _tab == 'classmates'
                ? 'Start a group for your class, up to 50 people.'
                : 'Start a group with people you are connected to, up to 20.',
            action: _q.text.isEmpty ? (_tab == 'chats' ? 'New message' : 'New group') : null,
            onAction: _q.text.isEmpty ? _new : null,
          ),
        ),
        itemBuilder: (context, c, i) {
          final m = (c['member'] as Map?)?.cast<String, dynamic>() ?? const {};
          final unread = (c['unread'] as int?) ?? 0;
          return GestureDetector(
            onLongPress: () => _options(c),
            child: Pressable(
              onTap: () => _open(m, group: c['group'] == true),
              child: Glass(
                blur: false,
                padding: const EdgeInsets.all(12),
                child: Row(
                  children: [
                    Avatar(photo: '${m['photo'] ?? ''}', initials: '${m['initials'] ?? ''}', size: 46),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text('${m['name'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.titleSmall),
                          Text(
                            '${c['preview'] ?? ''}',
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: Theme.of(context).textTheme.bodySmall
                                ?.copyWith(color: unread > 0 ? Brand.ink : Brand.muted, fontWeight: unread > 0 ? FontWeight.w600 : FontWeight.w400),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(width: 8),
                    Column(
                      crossAxisAlignment: CrossAxisAlignment.end,
                      children: [
                        Text(timeAgo('${c['last_at'] ?? ''}'), style: const TextStyle(fontSize: 11, color: Brand.grey)),
                        const SizedBox(height: 4),
                        Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            if (c['muted'] == true)
                              const Padding(
                                padding: EdgeInsets.only(right: 4),
                                child: Icon(Icons.notifications_off_outlined, size: 15, color: Brand.grey),
                              ),
                            if (c['pinned'] == true)
                              const Padding(
                                padding: EdgeInsets.only(right: 4),
                                child: Icon(Icons.push_pin_rounded, size: 15, color: Brand.grey),
                              ),
                            if (unread > 0)
                              Container(
                                padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                                decoration: BoxDecoration(color: Brand.maroon, borderRadius: BorderRadius.circular(10)),
                                child: Text(
                                  unread > 99 ? '99+' : '$unread',
                                  style: const TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.w700),
                                ),
                              )
                            else
                              const SizedBox(height: 18),
                          ],
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
          );
        },
      ),
    );
  }
}

class _LinkDialog extends StatefulWidget {
  const _LinkDialog({required this.initial});

  final String initial;

  @override
  State<_LinkDialog> createState() => _LinkDialogState();
}

class _LinkDialogState extends State<_LinkDialog> {
  late final _text = TextEditingController(text: widget.initial);

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: const Text('Join with a link'),
      content: TextField(
        controller: _text,
        autofocus: true,
        decoration: const InputDecoration(hintText: 'Paste the invite link'),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
        TextButton(onPressed: () => Navigator.pop(context, _text.text.trim()), child: const Text('Open')),
      ],
    );
  }
}
