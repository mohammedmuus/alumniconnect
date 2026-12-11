import 'dart:async';
import 'dart:io';

import 'package:image_picker/image_picker.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:share_plus/share_plus.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/paging.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../people/person_tap.dart';
import 'chat_info_screen.dart';

/// Starts a classmates group (one class, up to 50) or a connections group
/// (people you are connected to, up to 20). Returns the new group.
class NewGroupScreen extends StatefulWidget {
  const NewGroupScreen({super.key, required this.kind});

  final String kind;

  @override
  State<NewGroupScreen> createState() => _NewGroupScreenState();
}

class _NewGroupScreenState extends State<NewGroupScreen> {
  final _name = TextEditingController();
  late String _kind = widget.kind == 'classmates' ? 'classmates' : 'connections';
  List<Map<String, dynamic>> _batches = const [];
  String? _batch;
  final Map<String, Map<String, dynamic>> _chosen = {};
  String? _error;

  int get _limit => _kind == 'classmates' ? 50 : 20;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _loadBatches());
  }

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  Future<void> _loadBatches() async {
    try {
      final data = await SessionScope.read(context).api.get('/groups/', query: {'kind': _kind});
      if (!mounted) return;
      setState(() {
        _batches = [for (final b in (data['batches'] as List?) ?? const []) (b as Map).cast<String, dynamic>()];
        _batch = _batches.isEmpty ? null : '${_batches.first['key']}';
        if (_batches.isEmpty && _kind == 'classmates') _kind = 'connections';
      });
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Map<String, String> get _query => {'kind': _kind, if (_kind == 'classmates' && _batch != null) 'batch': _batch!};

  Future<void> _create() async {
    setState(() => _error = null);
    try {
      final data = await SessionScope.read(context).api
          .post('/groups/', body: {'name': _name.text.trim(), 'kind': _kind, 'batch': ?_batch, 'people': _chosen.keys.toList()});
      if (!mounted) return;
      Navigator.of(context).pop((data['group'] as Map).cast<String, dynamic>());
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final pad = Layout.page(context, top: 10, bottom: 0);
    return GlassScaffold(
      title: 'New group',
      body: PeoplePicker(
        key: ValueKey('$_kind$_batch'),
        query: _query,
        limit: _limit - 1,
        chosen: _chosen,
        onChanged: () => setState(() {}),
        header: [
          Padding(
            padding: pad,
            child: Glass(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (_error != null) ...[Notice(_error!), const SizedBox(height: 10)],
                  SegmentedButton<String>(
                    expandedInsets: EdgeInsets.zero,
                    showSelectedIcon: false,
                    segments: [
                      ButtonSegment(
                        value: 'classmates',
                        label: const Text('Classmates', maxLines: 1, overflow: TextOverflow.ellipsis),
                        enabled: _batches.isNotEmpty,
                      ),
                      const ButtonSegment(
                        value: 'connections',
                        label: Text('Connections', maxLines: 1, overflow: TextOverflow.ellipsis),
                      ),
                    ],
                    selected: {_kind},
                    onSelectionChanged: (v) => setState(() {
                      _kind = v.first;
                      _chosen.clear();
                    }),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    _kind == 'classmates' ? 'Anyone from your class, up to 50 people.' : 'People you are connected to, up to 20.',
                    style: const TextStyle(fontSize: 12.5, color: Brand.muted),
                  ),
                  const SizedBox(height: 12),
                  AppField(controller: _name, label: 'Group name', maxLength: 60),
                  if (_kind == 'classmates' && _batches.length > 1) ...[
                    const SizedBox(height: 12),
                    DropdownButtonFormField<String>(
                      initialValue: _batch,
                      isExpanded: true,
                      decoration: const InputDecoration(labelText: 'Class'),
                      items: [
                        for (final b in _batches)
                          DropdownMenuItem(
                            value: '${b['key']}',
                            child: Text('${b['label']}', maxLines: 1, overflow: TextOverflow.ellipsis),
                          ),
                      ],
                      onChanged: (v) => setState(() {
                        _batch = v;
                        _chosen.clear();
                      }),
                    ),
                  ],
                  const SizedBox(height: 12),
                  BusyButton(label: _chosen.isEmpty ? 'Create group' : 'Create with ${_chosen.length}', onPressed: _create),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// A searchable, paged list of people with tick boxes. [query] is sent to
/// /groups/people/ and decides who can be picked.
class PeoplePicker extends StatefulWidget {
  const PeoplePicker({super.key, required this.query, required this.limit, required this.chosen, required this.onChanged, this.header = const []});

  final Map<String, String> query;
  final int limit;
  final Map<String, Map<String, dynamic>> chosen;
  final VoidCallback onChanged;
  final List<Widget> header;

  @override
  State<PeoplePicker> createState() => _PeoplePickerState();
}

class _PeoplePickerState extends State<PeoplePicker> {
  final _q = TextEditingController();
  Timer? _wait;
  late final Pager<Map<String, dynamic>> _pager = Pager((page) async {
    final data = await SessionScope.read(context).api
        .get('/groups/people/', query: {...widget.query, 'page': '$page', if (_q.text.trim().isNotEmpty) 'q': _q.text.trim()});
    final rows = [for (final r in (data['people'] as List?) ?? const []) Map<String, dynamic>.from(r as Map)];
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
    final pad = Layout.page(context, top: 10, bottom: 0);
    final full = widget.chosen.length >= widget.limit;
    return PagedList<Map<String, dynamic>>(
      pager: _pager,
      gap: 6,
      skeletonHeight: 58,
      errorTitle: 'Could not load people',
      header: [
        ...widget.header,
        Padding(
          padding: pad,
          child: SearchBox(
            controller: _q,
            hint: 'Search by name',
            onChanged: (_) {
              _wait?.cancel();
              _wait = Timer(const Duration(milliseconds: 380), _pager.reload);
            },
          ),
        ),
        Padding(
          padding: pad.copyWith(top: 8, bottom: 4),
          child: Text('${widget.chosen.length} of ${widget.limit} chosen', style: const TextStyle(fontSize: 12.5, color: Brand.muted)),
        ),
      ],
      empty: const Glass(
        child: EmptyState(icon: Icons.person_search_outlined, title: 'No one to add here', text: 'Try another name.'),
      ),
      itemBuilder: (context, p, i) {
        final id = '${p['id']}';
        final on = widget.chosen.containsKey(id);
        return Glass(
          blur: false,
          padding: EdgeInsets.zero,
          child: CheckboxListTile(
            value: on,
            onChanged: !on && full
                ? null
                : (v) {
                    if (v == true) {
                      widget.chosen[id] = p;
                    } else {
                      widget.chosen.remove(id);
                    }
                    widget.onChanged();
                    setState(() {});
                  },
            secondary: Avatar(photo: '${p['photo'] ?? ''}', initials: '${p['initials'] ?? ''}', size: 38),
            title: Text('${p['name'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis),
            subtitle: Text('${p['class_label'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis),
            activeColor: Brand.maroon,
            controlAffinity: ListTileControlAffinity.trailing,
          ),
        );
      },
    );
  }
}

/// The group: its photo, what it is about, the invite link and the people
/// in it, ten at a time with a search. Admins edit, add and remove; anyone can
/// share the link or leave.
class GroupInfoScreen extends StatefulWidget {
  const GroupInfoScreen({super.key, required this.id, required this.name});

  final String id;
  final String name;

  @override
  State<GroupInfoScreen> createState() => _GroupInfoScreenState();
}

class _GroupInfoScreenState extends State<GroupInfoScreen> {
  final _q = TextEditingController();
  Timer? _wait;
  Map<String, dynamic>? _group;
  late final Pager<Map<String, dynamic>> _pager = Pager((page) async {
    final data = await SessionScope.read(context).api
        .get('/groups/${widget.id}/info/', query: {'page': '$page', if (_q.text.trim().isNotEmpty) 'q': _q.text.trim()});
    if (mounted) setState(() => _group = (data['group'] as Map?)?.cast<String, dynamic>());
    final rows = [for (final r in (data['people'] as List?) ?? const []) Map<String, dynamic>.from(r as Map)];
    return (rows, data['has_more'] == true);
  });

  bool get _admin => _group?['admin'] == true;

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

  Future<bool> _act(Map<String, dynamic> body) async {
    try {
      final data = await SessionScope.read(context).api.post('/groups/${widget.id}/info/', body: body);
      if (mounted) toast(context, '${data['message'] ?? ''}');
      return true;
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
      return false;
    }
  }

  Future<bool> _sure(String title, String text, String yes) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(title),
        content: Text(text),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
          TextButton(
            onPressed: () => Navigator.pop(context, true),
            child: Text(yes, style: const TextStyle(color: Brand.red)),
          ),
        ],
      ),
    );
    return ok == true;
  }

  Future<void> _edit() async {
    final g = _group;
    if (g == null) return;
    final saved = await Navigator.of(context).push<bool>(
      GlassRoute(
        builder: (_) => GroupEditScreen(id: widget.id, group: g),
      ),
    );
    if (saved == true && mounted) await _pager.reload();
  }

  Future<void> _shareLink() async {
    final link = '${_group?['link'] ?? ''}';
    if (link.isEmpty) return;
    await SharePlus.instance.share(ShareParams(text: 'Join ${_group?['name'] ?? 'our group'} on Alumni Connect\n$link', subject: '${_group?['name'] ?? ''}'));
  }

  Future<void> _newLink() async {
    if (!await _sure('Make a new link?', 'The old link will stop working.', 'Make new link')) return;
    if (await _act({'action': 'link'})) await _pager.reload();
  }

  Future<void> _add() async {
    final room = ((_group?['limit'] as int?) ?? 20) - ((_group?['size'] as int?) ?? 0);
    final chosen = <String, Map<String, dynamic>>{};
    final done = await Navigator.of(context).push<bool>(
      GlassRoute(
        builder: (context) => StatefulBuilder(
          builder: (context, setLocal) => GlassScaffold(
            title: 'Add people',
            body: PeoplePicker(
              query: {'group': widget.id},
              limit: room,
              chosen: chosen,
              onChanged: () => setLocal(() {}),
              header: [
                Padding(
                  padding: Layout.page(context, top: 10, bottom: 0),
                  child: BusyButton(
                    label: chosen.isEmpty ? 'Add' : 'Add ${chosen.length}',
                    onPressed: () async {
                      if (chosen.isEmpty) return;
                      if (await _act({'action': 'add', 'people': chosen.keys.toList()}) && context.mounted) Navigator.pop(context, true);
                    },
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
    if (done == true && mounted) await _pager.reload();
  }

  Future<void> _person(Map<String, dynamic> p) async {
    if (p['me'] == true) return;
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
                  leading: const Icon(Icons.person_outline_rounded, color: Brand.maroon),
                  title: const Text('View profile'),
                  onTap: () => Navigator.pop(context, 'view'),
                ),
                if (_admin && p['admin'] != true) ...[
                  ListTile(
                    leading: const Icon(Icons.verified_user_outlined, color: Brand.maroon),
                    title: const Text('Make group admin'),
                    onTap: () => Navigator.pop(context, 'admin'),
                  ),
                  ListTile(
                    leading: const Icon(Icons.person_remove_outlined, color: Brand.red),
                    title: const Text('Remove from group', style: TextStyle(color: Brand.red)),
                    onTap: () => Navigator.pop(context, 'remove'),
                  ),
                ],
              ],
            ),
          ),
        ),
      ),
    );
    if (pick == null || !mounted) return;
    if (pick == 'view') {
      await openPerson(context, p, askFirst: false);
      return;
    }
    if (pick == 'remove' && !await _sure('Remove ${p['first_name'] ?? ''}?', 'They will no longer see this group.', 'Remove')) return;
    if (await _act({'action': pick, 'person': p['id']})) await _pager.reload();
  }

  Future<void> _leave() async {
    if (!await _sure('Leave this group?', 'You will stop getting its messages.', 'Leave')) return;
    if (await _act({'action': 'leave'}) && mounted) Navigator.of(context).popUntil((r) => r.isFirst);
  }

  @override
  Widget build(BuildContext context) {
    final g = _group;
    final pad = Layout.page(context, top: 10, bottom: 0);
    final about = '${g?['about'] ?? ''}';
    return GlassScaffold(
      title: 'Group',
      actions: [
        if (_admin)
          IconButton(
            tooltip: 'Edit group',
            onPressed: _edit,
            icon: const Icon(Icons.edit_outlined, color: Brand.maroon),
          ),
      ],
      body: PagedList<Map<String, dynamic>>(
        pager: _pager,
        gap: 6,
        skeletonHeight: 58,
        errorTitle: 'Could not load this group',
        header: [
          Padding(
            padding: pad,
            child: Glass(
              child: Column(
                children: [
                  Avatar(photo: '${g?['photo'] ?? ''}', initials: '${g?['initials'] ?? ''}', size: 72),
                  const SizedBox(height: 10),
                  Text(
                    '${g?['name'] ?? widget.name}',
                    textAlign: TextAlign.center,
                    style: Theme.of(context).textTheme.titleLarge,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                  ),
                  const SizedBox(height: 4),
                  Text(
                    [
                      if (g != null) '${g['kind'] == 'classmates' ? 'Classmates' : 'Connections'} group, ${g['size']} of ${g['limit']} people',
                      if ('${g?['batch'] ?? ''}'.isNotEmpty) '${g!['batch']}',
                    ].join('. '),
                    textAlign: TextAlign.center,
                    style: const TextStyle(fontSize: 12.5, color: Brand.muted),
                  ),
                  if (about.isNotEmpty) ...[
                    const SizedBox(height: 10),
                    Text(about, textAlign: TextAlign.center, style: const TextStyle(fontSize: 14, height: 1.45)),
                  ],
                ],
              ),
            ),
          ),
          Padding(
            padding: pad,
            child: Glass(
              padding: EdgeInsets.zero,
              child: Column(
                children: [
                  ListTile(
                    leading: const Icon(Icons.link_rounded, color: Brand.maroon),
                    title: const Text('Invite with a link'),
                    subtitle: Text(
                      g?['kind'] == 'classmates' ? 'Anyone from this class can join' : 'People connected to someone here can join',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    trailing: _admin ? IconButton(tooltip: 'Make a new link', onPressed: _newLink, icon: const Icon(Icons.refresh_rounded)) : null,
                    onTap: _shareLink,
                  ),
                  ListTile(
                    leading: const Icon(Icons.photo_library_outlined, color: Brand.maroon),
                    title: const Text('Photos, documents and links'),
                    onTap: () => Navigator.of(context).push(
                      GlassRoute(
                        builder: (_) => ChatInfoScreen(
                          person: {
                            'name': g?['name'] ?? widget.name,
                            'initials': g?['initials'] ?? '',
                            'photo': g?['photo'] ?? '',
                            'class_label': '${g?['size'] ?? ''} people',
                          },
                          id: widget.id,
                          scope: 'groups',
                        ),
                      ),
                    ),
                  ),
                  if (_admin && g != null && (g['size'] as int? ?? 0) < (g['limit'] as int? ?? 0))
                    ListTile(
                      leading: const Icon(Icons.group_add_outlined, color: Brand.maroon),
                      title: const Text('Add people'),
                      onTap: _add,
                    ),
                  ListTile(
                    leading: const Icon(Icons.logout_rounded, color: Brand.red),
                    title: const Text('Leave group', style: TextStyle(color: Brand.red)),
                    onTap: _leave,
                  ),
                ],
              ),
            ),
          ),
          Padding(
            padding: pad,
            child: SearchBox(
              controller: _q,
              hint: 'Search people in the group',
              onChanged: (_) {
                _wait?.cancel();
                _wait = Timer(const Duration(milliseconds: 380), _pager.reload);
              },
            ),
          ),
          const SizedBox(height: 6),
        ],
        empty: Glass(
          child: EmptyState(icon: Icons.person_search_outlined, title: _q.text.isEmpty ? 'No one here yet' : 'No one matches'),
        ),
        itemBuilder: (context, p, i) => Pressable(
          onTap: () => _person(p),
          child: Glass(
            blur: false,
            padding: const EdgeInsets.all(10),
            child: Row(
              children: [
                Avatar(photo: '${p['photo'] ?? ''}', initials: '${p['initials'] ?? ''}', size: 40),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('${p['name'] ?? ''}${p['me'] == true ? ' (you)' : ''}', maxLines: 1, overflow: TextOverflow.ellipsis),
                      Text(
                        p['admin'] == true ? 'Group admin' : '${p['class_label'] ?? ''}',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(fontSize: 12, color: p['admin'] == true ? Brand.teal : Brand.muted),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// An admin changes the group's name, what it is about and its photo.
class GroupEditScreen extends StatefulWidget {
  const GroupEditScreen({super.key, required this.id, required this.group});

  final String id;
  final Map<String, dynamic> group;

  @override
  State<GroupEditScreen> createState() => _GroupEditScreenState();
}

class _GroupEditScreenState extends State<GroupEditScreen> {
  late final _name = TextEditingController(text: '${widget.group['name'] ?? ''}');
  late final _about = TextEditingController(text: '${widget.group['about'] ?? ''}');
  String? _photo;
  bool _remove = false;
  String? _error;

  @override
  void dispose() {
    _name.dispose();
    _about.dispose();
    super.dispose();
  }

  Future<void> _pick() async {
    final file = await ImagePicker().pickImage(source: ImageSource.gallery, maxWidth: 1600, maxHeight: 1600, imageQuality: 90);
    if (file != null && mounted) {
      setState(() {
        _photo = file.path;
        _remove = false;
      });
    }
  }

  Future<void> _save() async {
    setState(() => _error = null);
    final fields = {'action': 'profile', 'name': _name.text.trim(), 'about': _about.text.trim(), if (_remove) 'remove_photo': '1'};
    try {
      final api = SessionScope.read(context).api;
      if (_photo != null) {
        await api.multipart('/groups/${widget.id}/info/', fields, [Upload('photo', _photo!)]);
      } else {
        await api.post('/groups/${widget.id}/info/', body: fields);
      }
      if (!mounted) return;
      toast(context, 'Group saved.');
      Navigator.of(context).pop(true);
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final current = _remove ? '' : '${widget.group['photo'] ?? ''}';
    return GlassScaffold(
      title: 'Edit group',
      body: ListView(
        padding: Layout.page(context, top: 10),
        children: [
          Glass(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (_error != null) ...[Notice(_error!), const SizedBox(height: 10)],
                Center(
                  child: GestureDetector(
                    onTap: _pick,
                    child: _photo != null
                        ? ClipOval(child: Image.file(File(_photo!), width: 88, height: 88, fit: BoxFit.cover, cacheWidth: 300))
                        : Avatar(photo: current, initials: '${widget.group['initials'] ?? ''}', size: 88),
                  ),
                ),
                Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    TextButton(onPressed: _pick, child: const Text('Choose a photo')),
                    if (_photo != null || current.isNotEmpty)
                      TextButton(
                        onPressed: () => setState(() {
                          _photo = null;
                          _remove = true;
                        }),
                        child: const Text('Remove', style: TextStyle(color: Brand.red)),
                      ),
                  ],
                ),
                const SizedBox(height: 8),
                AppField(controller: _name, label: 'Group name', maxLength: 60),
                const SizedBox(height: 12),
                TextField(
                  controller: _about,
                  maxLength: 300,
                  minLines: 2,
                  maxLines: 5,
                  textCapitalization: TextCapitalization.sentences,
                  decoration: const InputDecoration(labelText: 'About the group', hintText: 'What the group is for'),
                ),
                const SizedBox(height: 14),
                BusyButton(label: 'Save', onPressed: _save),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// Shown once a group is made: the invite link to copy or share straight away.
Future<void> showInviteLink(BuildContext context, String name, String link) {
  return showDialog<void>(
    context: context,
    builder: (context) {
      final text = Theme.of(context).textTheme;
      return AlertDialog(
        backgroundColor: Colors.white.withValues(alpha: .96),
        title: const Text('Your group is ready'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text('Share this link so people can join $name.', style: text.bodyMedium),
            const SizedBox(height: 12),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
              decoration: BoxDecoration(color: Brand.cream, borderRadius: BorderRadius.circular(12), border: Border.all(color: Brand.line)),
              child: SelectableText(link, style: text.bodySmall),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () async {
              await Clipboard.setData(ClipboardData(text: link));
              if (context.mounted) toast(context, 'Link copied.');
            },
            child: const Text('Copy'),
          ),
          TextButton(
            onPressed: () => SharePlus.instance.share(ShareParams(text: 'Join $name on Alumni Connect\n$link', subject: name)),
            child: const Text('Share'),
          ),
          FilledButton(onPressed: () => Navigator.pop(context), child: const Text('Open group')),
        ],
      );
    },
  );
}

/// Where an invite link opens in the app: the group and a button to join.
class JoinGroupScreen extends StatefulWidget {
  const JoinGroupScreen({super.key, required this.code});

  final String code;

  @override
  State<JoinGroupScreen> createState() => _JoinGroupScreenState();
}

class _JoinGroupScreenState extends State<JoinGroupScreen> {
  Map<String, dynamic>? _data;
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final data = await SessionScope.read(context).api.get('/groups/join/${widget.code}/');
      if (mounted) setState(() => _data = data);
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _join() async {
    try {
      final data = await SessionScope.read(context).api.post('/groups/join/${widget.code}/');
      if (!mounted) return;
      toast(context, '${data['message'] ?? ''}');
      final g = (data['group'] as Map).cast<String, dynamic>();
      Navigator.of(context).pop(g);
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final g = (_data?['group'] as Map?)?.cast<String, dynamic>();
    final reason = '${_data?['reason'] ?? ''}';
    return GlassScaffold(
      title: 'Group invite',
      body: ListView(
        padding: Layout.page(context, top: 10),
        children: [
          Glass(
            child: _error != null
                ? EmptyState(icon: Icons.link_off_rounded, title: 'This link no longer works', text: _error)
                : g == null
                ? const Padding(
                    padding: EdgeInsets.all(24),
                    child: Center(child: CircularProgressIndicator(color: Brand.maroon)),
                  )
                : Column(
                    children: [
                      Avatar(photo: '${g['photo'] ?? ''}', initials: '${g['initials'] ?? ''}', size: 72),
                      const SizedBox(height: 10),
                      Text('${g['name'] ?? ''}', textAlign: TextAlign.center, style: Theme.of(context).textTheme.titleLarge),
                      const SizedBox(height: 4),
                      Text('${g['size']} of ${g['limit']} people', style: const TextStyle(fontSize: 12.5, color: Brand.muted)),
                      if ('${g['about'] ?? ''}'.isNotEmpty) ...[const SizedBox(height: 10), Text('${g['about']}', textAlign: TextAlign.center)],
                      const SizedBox(height: 14),
                      if (_data?['member'] == true)
                        BusyButton(label: 'Open the group', onPressed: () async => Navigator.of(context).pop(g))
                      else if (reason.isNotEmpty)
                        Notice(reason)
                      else
                        BusyButton(label: 'Join the group', onPressed: _join),
                    ],
                  ),
          ),
        ],
      ),
    );
  }
}
