import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/forms.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/money.dart';
import '../../core/paging.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../messages/chat_screen.dart';
import '../messages/pick_person.dart';
import '../people/person_tap.dart';
import 'eventdesk_screen.dart';
import 'session_detail.dart';
import 'session_form.dart';

const _kinds = [('programme', 'Programme'), ('webinar', 'Webinar'), ('training', 'Training'), ('session', 'Session')];

/// Mentorship: the people you mentor, the programmes you run for them and
/// your mentoring offer.
class MentorshipScreen extends StatefulWidget {
  const MentorshipScreen({super.key});

  @override
  State<MentorshipScreen> createState() => _MentorshipScreenState();
}

class _MentorshipScreenState extends State<MentorshipScreen> {
  String _view = 'mentees';
  String _q = '';
  Map<String, dynamic>? _meta;
  List<(String, String)> _types = _kinds;
  late final Pager<Map<String, dynamic>> _mentees = Pager((page) async {
    final data = await SessionScope.read(context).api.get('/mentorship/', query: {'page': '$page', if (_q.isNotEmpty) 'q': _q});
    if (mounted && page == 1) {
      setState(() {
        _meta = data;
        final k = [for (final x in (data['kinds'] as List?) ?? const []) ('${(x as Map)['key']}', '${x['label']}')];
        if (k.isNotEmpty) _types = k;
      });
    }
    return ([for (final m in (data['mentees'] as List?) ?? const []) Map<String, dynamic>.from(m as Map)], data['has_more'] == true);
  });
  late final Pager<Map<String, dynamic>> _programmes = Pager((page) async {
    final data = await SessionScope.read(context).api.get('/mentorship/', query: {'page': '$page', 'view': 'programmes', if (_q.isNotEmpty) 'q': _q});
    return ([for (final p in (data['programmes'] as List?) ?? const []) Map<String, dynamic>.from(p as Map)], data['has_more'] == true);
  });

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _mentees.reload());
  }

  @override
  void dispose() {
    _mentees.dispose();
    _programmes.dispose();
    super.dispose();
  }

  void _show(String v) {
    setState(() => _view = v);
    if (v == 'programmes' && _programmes.items == null && !_programmes.busy) _programmes.reload();
    if (v == 'mentees' && _mentees.items == null && !_mentees.busy) _mentees.reload();
  }

  Future<void> _newProgramme() async {
    final saved = await Navigator.of(context).push<Map<String, dynamic>>(GlassRoute(builder: (_) => SessionForm(path: '/mentorship/programmes/', kinds: _types)));
    if (saved == null || !mounted) return;
    _show('programmes');
    await _programmes.reload();
    final id = (saved['session'] as Map?)?['id'];
    if (id is int && mounted) {
      await Navigator.of(context).push(GlassRoute(builder: (_) => SessionDetailScreen(id: id, programme: true, kinds: _types)));
      if (mounted) await _programmes.reload();
    }
  }

  /// The mentor picks any member and sends a note. The member becomes a
  /// mentee after saying yes in Careers, Requests.
  Future<void> _addMentee() async {
    final picked = await pickConnection(context, title: 'Add a mentee', withNote: true, anyone: true, noteHint: 'Say why you would like to mentor them');
    if (picked == null || !mounted) return;
    try {
      final data = await SessionScope.read(context).api.post('/mentorship/mentees/add/', body: {'member': picked['id'], 'message': picked['note'] ?? ''});
      if (mounted) toast(context, '${data['message'] ?? 'Sent.'}');
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final pad = Layout.page(context, top: 0, bottom: 0);
    final reports = (_meta?['reports'] as Map?)?.cast<String, dynamic>();
    final waiting = (_meta?['waiting'] as int?) ?? 0;
    return GlassScaffold(
      title: 'Mentorship',
      actions: [if (reports != null) ReportMenu(reports: {'People I mentor as PDF': '${reports['pdf']}', 'People I mentor as Excel': '${reports['excel']}'})],
      body: Column(
        children: [
          Padding(
            padding: pad.copyWith(top: 10, bottom: 4),
            child: Segments(value: _view, onChanged: _show, items: const [('mentees', 'I mentor', 0), ('programmes', 'Programmes', 0), ('offer', 'My offer', 0)]),
          ),
          if (_view != 'offer')
            Padding(
              padding: pad.copyWith(top: 8, bottom: 2),
              child: ListSearch(
                hint: _view == 'programmes' ? 'Search programmes' : 'Search people you mentor',
                initial: _q,
                onSearch: (q) {
                  _q = q;
                  (_view == 'programmes' ? _mentees : _programmes).clear();
                  (_view == 'programmes' ? _programmes : _mentees).reload();
                },
              ),
            ),
          if (_view == 'mentees')
            Padding(
              padding: pad.copyWith(top: 8),
              child: Align(
                alignment: Alignment.centerLeft,
                child: ActionChip(
                  avatar: const Icon(Icons.person_add_alt_1_rounded, size: 18, color: Brand.maroon),
                  label: const Text('Add a mentee'),
                  onPressed: _addMentee,
                ),
              ),
            ),
          if (waiting > 0 && _view == 'mentees')
            Padding(
              padding: pad.copyWith(top: 8),
              child: Notice('$waiting request${waiting == 1 ? '' : 's'} waiting for your answer in Mentoring.', error: false),
            ),
          Expanded(
            child: switch (_view) {
              'programmes' => PagedList<Map<String, dynamic>>(
                  key: const ValueKey('programmes'),
                  pager: _programmes,
                  errorTitle: 'Could not load programmes',
                  header: [
                    Padding(
                      padding: pad.copyWith(top: 10),
                      child: OutlinedButton.icon(onPressed: _newProgramme, icon: const Icon(Icons.add_rounded, size: 18), label: const Text('Plan a programme')),
                    ),
                  ],
                  empty: const Glass(child: EmptyState(icon: Icons.event_note_outlined, title: 'No programmes yet', text: 'Plan a webinar, training or session for the people you mentor.')),
                  itemBuilder: (context, p, i) => Pressable(
                    onTap: () async {
                      await Navigator.of(context).push(GlassRoute(builder: (_) => SessionDetailScreen(id: p['id'] as int, programme: true, kinds: _types)));
                      if (mounted) await _programmes.reload();
                    },
                    child: Glass(
                      blur: false,
                      padding: const EdgeInsets.all(14),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(children: [
                            Expanded(child: Text('${p['title']}', maxLines: 1, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.titleSmall)),
                            StatusPill('${p['kind_label']}', color: Brand.teal),
                          ]),
                          Text(
                            [if (p['first'] != null) whenLabel('${p['first']}'), '${p['booked']} of ${p['invited']} booked', if (p['cancelled'] == true) 'Cancelled'].join('. '),
                            style: Theme.of(context).textTheme.bodySmall,
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              'offer' => const _OfferForm(),
              _ => PagedList<Map<String, dynamic>>(
                  key: const ValueKey('mentees'),
                  pager: _mentees,
                  gap: 8,
                  errorTitle: 'Could not load the people you mentor',
                  empty: const Glass(child: EmptyState(icon: Icons.people_outline_rounded, title: 'No one yet', text: 'People whose requests you accept, and members who say yes when you add them, show here.')),
                  itemBuilder: (context, m, i) => Glass(
                    blur: false,
                    padding: const EdgeInsets.all(12),
                    child: Row(children: [
                      PersonAvatar(person: m, size: 44),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          Text('${m['name']}', maxLines: 1, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.titleSmall),
                          Text(
                            [List<String>.from((m['topics'] as List?) ?? const []).join(', '), if (m['since'] != null) 'Since ${dateLabel('${m['since']}')}']
                                .where((v) => v.isNotEmpty)
                                .join('. '),
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis,
                            style: Theme.of(context).textTheme.bodySmall,
                          ),
                        ]),
                      ),
                      IconButton(
                        tooltip: 'Message',
                        onPressed: () => Navigator.of(context).push(GlassRoute(builder: (_) => ChatScreen(person: m))),
                        icon: const Icon(Icons.chat_bubble_outline_rounded, color: Brand.maroon, size: 20),
                      ),
                    ]),
                  ),
                ),
            },
          ),
        ],
      ),
    );
  }
}

class _OfferForm extends StatefulWidget {
  const _OfferForm();

  @override
  State<_OfferForm> createState() => _OfferFormState();
}

class _OfferFormState extends State<_OfferForm> {
  final _topics = TextEditingController();
  final _about = TextEditingController();
  final _available = TextEditingController();
  final _places = TextEditingController(text: '3');
  String _mode = 'online';
  bool _open = true;
  bool _loaded = false;
  bool _exists = false;
  Map<String, String> _errors = const {};
  String? _notice;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  @override
  void dispose() {
    for (final c in [_topics, _about, _available, _places]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final data = await SessionScope.read(context).api.get('/mentoring/offer/');
      if (!mounted) return;
      final o = (data['offer'] as Map?)?.cast<String, dynamic>();
      setState(() {
        _loaded = true;
        _exists = o != null;
        if (o != null) {
          _topics.text = List<String>.from((o['topics'] as List?) ?? const []).join(', ');
          _about.text = '${o['about'] ?? ''}';
          _available.text = '${o['available'] ?? ''}';
          _places.text = '${o['places'] ?? 3}';
          _mode = '${o['mode'] ?? 'online'}';
          _open = o['open'] == true;
        }
      });
    } on ApiError catch (e) {
      if (mounted) setState(() => _notice = e.message);
    }
  }

  Future<void> _save() async {
    setState(() {
      _errors = const {};
      _notice = null;
    });
    try {
      final data = await SessionScope.read(context).api.post('/mentoring/offer/', body: {
        'topics': _topics.text.trim(),
        'about': _about.text.trim(),
        'mode': _mode,
        'available': _available.text.trim(),
        'places': _places.text.trim(),
        if (_open) 'is_open': 'on',
      });
      if (!mounted) return;
      setState(() => _exists = true);
      toast(context, '${data['message'] ?? 'Saved.'}');
    } on ApiError catch (e) {
      if (mounted) {
        setState(() {
          _errors = e.fields;
          _notice = e.message;
        });
      }
    }
  }

  Future<void> _stop() async {
    final yes = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Stop mentoring?'),
        content: const Text('Your offer is removed from Find a mentor. You can offer it again any time.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Keep')),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Stop')),
        ],
      ),
    );
    if (yes != true || !mounted) return;
    try {
      final data = await SessionScope.read(context).api.delete('/mentoring/offer/');
      if (!mounted) return;
      toast(context, '${data['message'] ?? ''}');
      setState(() => _exists = false);
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (!_loaded && _notice == null) return const Center(child: CircularProgressIndicator(strokeWidth: 2));
    const gap = SizedBox(height: 12);
    return ListView(
      padding: Layout.page(context, top: 12, max: 560, bottom: MediaQuery.paddingOf(context).bottom + 28),
      keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
      children: [
        Glass(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (_notice != null) ...[Notice(_notice!), gap],
              AppField(controller: _topics, label: 'Topics', hint: 'Careers, Medicine, Starting a business', error: _errors['topics'], maxLength: 200),
              gap,
              AreaField(controller: _about, label: 'What you can help with', error: _errors['about'], lines: 4, maxLength: 2000),
              gap,
              PickField(
                label: 'How you meet',
                value: _mode,
                options: const [('online', 'Online'), ('in_person', 'In person'), ('both', 'Online or in person')],
                error: _errors['mode'],
                onChanged: (v) => setState(() => _mode = v ?? 'online'),
              ),
              gap,
              AppField(controller: _available, label: 'When you are free (optional)', hint: 'Weekday evenings', error: _errors['available'], maxLength: 120),
              gap,
              AppField(
                controller: _places,
                label: 'Mentees you can take each month',
                keyboard: TextInputType.number,
                formatters: [FilteringTextInputFormatter.digitsOnly],
                error: _errors['places'],
                maxLength: 2,
              ),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                value: _open,
                onChanged: (v) => setState(() => _open = v),
                title: const Text('Taking new requests'),
              ),
              const SizedBox(height: 6),
              BusyButton(label: 'Save my offer', onPressed: _save),
              if (_exists) TextButton(onPressed: _stop, child: const Text('Stop mentoring', style: TextStyle(color: Brand.red))),
            ],
          ),
        ),
      ],
    );
  }
}
