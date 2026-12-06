import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/paging.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../messages/chat_screen.dart';
import '../people/connect_button.dart';
import '../people/person_tap.dart';

typedef Person = Map<String, dynamic>;

/// Network, as on the portal: people you may know, invitations waiting for
/// you, your connections and the member directory with its filters.
class NetworkTab extends StatefulWidget {
  const NetworkTab({super.key});

  @override
  State<NetworkTab> createState() => _NetworkTabState();
}

class _NetworkTabState extends State<NetworkTab> {
  String _view = 'suggested';
  int _connections = 0;
  int _invitations = 0;
  Map<String, dynamic>? _choices;

  final _mineQ = TextEditingController();
  final _allQ = TextEditingController();
  Timer? _wait;
  final Map<String, String> _filters = {};
  String _suggestQ = '';
  String _inviteQ = '';

  late final Pager<Person> _suggested = Pager((page) => _people('/members/suggested/', 'people', {'page': '$page', if (_suggestQ.isNotEmpty) 'q': _suggestQ}));
  late final Pager<Person> _invites = Pager((page) => _people('/members/invitations/', 'invitations', {'page': '$page', if (_inviteQ.isNotEmpty) 'q': _inviteQ}));
  late final Pager<Person> _mine = Pager((page) => _people('/members/', 'people', {
        'show': 'connections',
        'page': '$page',
        if (_mineQ.text.trim().isNotEmpty) 'q': _mineQ.text.trim(),
      }));
  late final Pager<Person> _all = Pager((page) => _people('/members/', 'people', {
        'page': '$page',
        if (_allQ.text.trim().isNotEmpty) 'q': _allQ.text.trim(),
        ..._filters,
      }));

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _loadCounts();
      _suggested.reload();
    });
  }

  @override
  void dispose() {
    _wait?.cancel();
    _mineQ.dispose();
    _allQ.dispose();
    for (final p in [_suggested, _invites, _mine, _all]) {
      p.dispose();
    }
    super.dispose();
  }

  Future<(List<Person>, bool)> _people(String path, String key, Map<String, String> query) async {
    final data = await SessionScope.read(context).api.get(path, query: query);
    final rows = [for (final r in (data[key] as List?) ?? const []) Map<String, dynamic>.from(r as Map)];
    return (rows, data['has_more'] == true);
  }

  Future<void> _loadCounts() async {
    try {
      final data = await SessionScope.read(context).api.get('/members/filters/');
      if (!mounted) return;
      setState(() {
        _choices = data;
        _connections = (data['connections'] as int?) ?? 0;
        _invitations = (data['invitations'] as int?) ?? 0;
      });
    } on ApiError {
      // The counts simply stay as they were.
    }
  }

  Pager<Person> get _current => switch (_view) {
        'invitations' => _invites,
        'connections' => _mine,
        'directory' => _all,
        _ => _suggested,
      };

  void _show(String view) {
    setState(() => _view = view);
    if (_current.items == null && !_current.busy) _current.reload();
  }

  void _search(Pager<Person> pager) {
    _wait?.cancel();
    _wait = Timer(const Duration(milliseconds: 380), pager.reload);
  }

  void _changed() {
    _loadCounts();
    if (_mine.items != null) _mine.reload();
  }

  Future<void> _answer(Person p, String action) async {
    final state = await connectionAction(context, p, action);
    if (state == null || !mounted) return;
    _invites.change((rows) => rows.remove(p));
    _changed();
  }

  Future<void> _remove(Person p) async {
    final yes = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text('Remove ${p['first_name'] ?? ''}?'),
        content: const Text('You will no longer be connected. You can connect again later.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Keep')),
          FilledButton(style: FilledButton.styleFrom(backgroundColor: Brand.red), onPressed: () => Navigator.pop(context, true), child: const Text('Remove')),
        ],
      ),
    );
    if (yes != true || !mounted) return;
    final state = await connectionAction(context, p, 'remove');
    if (state == null || !mounted) return;
    _mine.change((rows) => rows.remove(p));
    _loadCounts();
  }

  Future<void> _openFilters() async {
    final choices = _choices;
    if (choices == null) {
      await _loadCounts();
      if (!mounted || _choices == null) return;
    }
    final picked = await showModalBottomSheet<Map<String, String>>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _FilterSheet(choices: _choices!, current: Map.of(_filters)),
    );
    if (picked == null || !mounted) return;
    setState(() {
      _filters
        ..clear()
        ..addAll(picked);
    });
    _all.reload();
  }

  @override
  Widget build(BuildContext context) {
    final pad = Layout.page(context, top: 0, bottom: 0);
    return SafeArea(
      bottom: false,
      child: Column(
        children: [
          Padding(
            padding: Layout.page(context, top: 12, bottom: 0),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Expanded(child: Text('Network', style: Theme.of(context).textTheme.headlineMedium)),
                Padding(
                  padding: const EdgeInsets.only(bottom: 4),
                  child: Text(_connections == 1 ? '1 connection' : '$_connections connections', style: Theme.of(context).textTheme.bodySmall),
                ),
              ],
            ),
          ),
          Padding(
            padding: pad.copyWith(top: 12, bottom: 4),
            child: Segments(
              value: _view,
              onChanged: _show,
              items: [
                ('suggested', 'For you', 0),
                ('invitations', 'Invitations', _invitations),
                ('connections', 'Connections', 0),
                ('directory', 'Directory', 0),
              ],
            ),
          ),
          Expanded(
            child: AnimatedSwitcher(
              duration: const Duration(milliseconds: 240),
              child: KeyedSubtree(key: ValueKey(_view), child: _body(pad)),
            ),
          ),
        ],
      ),
    );
  }

  Widget _body(EdgeInsets pad) {
    switch (_view) {
      case 'invitations':
        return PagedList<Person>(
          pager: _invites,
          errorTitle: 'Could not load invitations',
          header: [
            Padding(
              padding: pad.copyWith(top: 10),
              child: ListSearch(
                hint: 'Search invitations by name',
                initial: _inviteQ,
                onSearch: (q) {
                  _inviteQ = q;
                  _invites.reload();
                },
              ),
            ),
          ],
          empty: Glass(
            child: EmptyState(
              icon: Icons.mail_outline_rounded,
              title: _inviteQ.isEmpty ? 'No invitations' : 'No invitations match',
              text: _inviteQ.isEmpty ? 'Invitations from other members show here.' : 'Try another name.',
            ),
          ),
          itemBuilder: (context, p, i) => Reveal(
            delay: Reveal.step(i % 20),
            offset: 10,
            child: _PersonRow(
              person: p,
              line: '${p['line'] ?? ''}',
              below: Row(
                children: [
                  Expanded(child: SmallButton(label: 'Ignore', outlined: true, onPressed: () => _answer(p, 'ignore'))),
                  const SizedBox(width: 10),
                  Expanded(child: SmallButton(label: 'Accept', onPressed: () => _answer(p, 'accept'))),
                ],
              ),
            ),
          ),
        );
      case 'connections':
        return PagedList<Person>(
          pager: _mine,
          errorTitle: 'Could not load your connections',
          header: [
            Padding(
              padding: pad.copyWith(top: 10),
              child: SearchBox(controller: _mineQ, hint: 'Search your connections', onChanged: (_) => _search(_mine)),
            ),
          ],
          empty: Glass(
            child: EmptyState(
              icon: Icons.people_outline_rounded,
              title: _mineQ.text.isEmpty ? 'No connections yet' : 'No connections match',
              text: _mineQ.text.isEmpty ? 'Connect with classmates from For you or the Directory.' : 'Try another name.',
            ),
          ),
          itemBuilder: (context, p, i) => _PersonRow(
            person: p,
            trailing: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                IconButton(
                  tooltip: 'Message',
                  icon: const Icon(Icons.chat_bubble_outline_rounded, size: 20, color: Brand.maroon),
                  onPressed: () => Navigator.of(context).push(GlassRoute(builder: (_) => ChatScreen(person: p))),
                ),
                PopupMenuButton<String>(
                  tooltip: 'More',
                  icon: const Icon(Icons.more_vert_rounded, size: 20, color: Brand.muted),
                  onSelected: (_) => _remove(p),
                  itemBuilder: (_) => const [PopupMenuItem(value: 'remove', child: Text('Remove connection'))],
                ),
              ],
            ),
          ),
        );
      case 'directory':
        final active = _filters.length;
        return PagedList<Person>(
          pager: _all,
          errorTitle: 'Could not load members',
          header: [
            Padding(
              padding: pad.copyWith(top: 10),
              child: SearchBox(
                controller: _allQ,
                hint: 'Name, workplace or city',
                onChanged: (_) => _search(_all),
                trailing: IconButton(
                  tooltip: 'Filters',
                  onPressed: _openFilters,
                  icon: Badge(
                    isLabelVisible: active > 0,
                    label: Text('$active'),
                    backgroundColor: Brand.maroon,
                    child: const Icon(Icons.tune_rounded, size: 20, color: Brand.maroon),
                  ),
                ),
              ),
            ),
          ],
          empty: Glass(
            child: EmptyState(
              icon: Icons.search_off_rounded,
              title: 'No members match',
              text: 'Try another name or fewer filters.',
              action: active > 0 ? 'Clear filters' : null,
              onAction: active > 0
                  ? () {
                      setState(_filters.clear);
                      _all.reload();
                    }
                  : null,
            ),
          ),
          itemBuilder: (context, p, i) => _PersonRow(person: p, trailing: ConnectButton(person: p, onChanged: (_) => _changed())),
        );
      default:
        return PagedList<Person>(
          pager: _suggested,
          errorTitle: 'Could not load suggestions',
          header: [
            Padding(
              padding: pad.copyWith(top: 10),
              child: ListSearch(
                hint: 'Search people you may know',
                initial: _suggestQ,
                onSearch: (q) {
                  _suggestQ = q;
                  _suggested.reload();
                },
              ),
            ),
            Padding(
              padding: pad.copyWith(top: 10),
              child: Text('People you may know, starting with your class.', style: Theme.of(context).textTheme.bodySmall),
            ),
          ],
          empty: const Glass(child: EmptyState(icon: Icons.people_outline_rounded, title: 'No suggestions right now', text: 'Find members in the Directory.')),
          itemBuilder: (context, p, i) => Reveal(
            delay: Reveal.step(i % 20),
            offset: 10,
            child: _PersonRow(person: p, trailing: ConnectButton(person: p, onChanged: (_) => _changed())),
          ),
        );
    }
  }
}

class _PersonRow extends StatelessWidget {
  const _PersonRow({required this.person, this.trailing, this.below, this.line = ''});

  final Person person;
  final Widget? trailing;
  final Widget? below;
  final String line;

  @override
  Widget build(BuildContext context) {
    final tt = Theme.of(context).textTheme;
    final sub = [person['class_label'], person['headline']].where((v) => '${v ?? ''}'.isNotEmpty).join('. ');
    final reason = '${person['reason'] ?? ''}';
    final city = reason.isNotEmpty ? reason : '${person['city'] ?? ''}';
    return Glass(
      blur: false,
      padding: const EdgeInsets.fromLTRB(12, 12, 8, 12),
      child: Column(
        children: [
          Row(
            children: [
              PersonAvatar(person: person, size: 48),
              const SizedBox(width: 12),
              Expanded(
                child: GestureDetector(
                  behavior: HitTestBehavior.opaque,
                  onTap: () => openPerson(context, person, askFirst: false),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('${person['name'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis, style: tt.titleSmall),
                      if (sub.isNotEmpty) Text(sub, maxLines: 1, overflow: TextOverflow.ellipsis, style: tt.bodySmall),
                      if (line.isNotEmpty)
                        Text(line, maxLines: 1, overflow: TextOverflow.ellipsis, style: tt.bodySmall?.copyWith(color: Brand.teal))
                      else if (city.isNotEmpty)
                        Text(city, maxLines: 1, overflow: TextOverflow.ellipsis, style: tt.bodySmall?.copyWith(color: Brand.grey)),
                    ],
                  ),
                ),
              ),
              if (trailing != null) ...[const SizedBox(width: 8), trailing!],
            ],
          ),
          if (below != null) Padding(padding: const EdgeInsets.fromLTRB(0, 12, 4, 0), child: below),
        ],
      ),
    );
  }
}

class _FilterSheet extends StatefulWidget {
  const _FilterSheet({required this.choices, required this.current});

  final Map<String, dynamic> choices;
  final Map<String, String> current;

  @override
  State<_FilterSheet> createState() => _FilterSheetState();
}

class _FilterSheetState extends State<_FilterSheet> {
  late final Map<String, String> _f = widget.current;

  Widget _pick(String key, String label, List<(String, String)> options) {
    final value = _f[key];
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: DropdownButtonFormField<String>(
        initialValue: options.any((o) => o.$1 == value) ? value : '',
        isExpanded: true,
        decoration: InputDecoration(labelText: label),
        items: [
          DropdownMenuItem(value: '', child: Text('Any ${label.toLowerCase()}')),
          for (final (v, l) in options) DropdownMenuItem(value: v, child: Text(l, maxLines: 1, overflow: TextOverflow.ellipsis)),
        ],
        onChanged: (v) => setState(() {
          if (v == null || v.isEmpty) {
            _f.remove(key);
          } else {
            _f[key] = v;
          }
        }),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final c = widget.choices;
    List<(String, String)> named(String key) => [
          for (final r in (c[key] as List?) ?? const []) ('${(r as Map)['id']}', '${r['name']}'),
        ];
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Glass(
          tint: .88,
          child: ConstrainedBox(
            constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * .8),
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text('Filter members', style: Theme.of(context).textTheme.titleLarge),
                  const SizedBox(height: 14),
                  _pick('school', 'School', named('schools')),
                  _pick('year', 'Class year', [for (final y in (c['years'] as List?) ?? const []) ('$y', '$y')]),
                  _pick('country', 'Country', [for (final n in (c['countries'] as List?) ?? const []) ('$n', '$n')]),
                  _pick('field', 'Field', named('fields')),
                  Row(
                    children: [
                      Expanded(
                        child: OutlinedButton(onPressed: () => Navigator.pop(context, <String, String>{}), child: const Text('Clear')),
                      ),
                      const SizedBox(width: 10),
                      Expanded(child: FilledButton(onPressed: () => Navigator.pop(context, _f), child: const Text('Show members'))),
                    ],
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
