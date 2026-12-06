import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/money.dart';
import '../../core/paging.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';

/// Invitations to interviews, programmes and trainings, and the tests you
/// are asked to take.
class InvitesScreen extends StatefulWidget {
  const InvitesScreen({super.key, this.tests = false});

  final bool tests;

  @override
  State<InvitesScreen> createState() => _InvitesScreenState();
}

class _InvitesScreenState extends State<InvitesScreen> {
  late String _view = widget.tests ? 'tests' : 'invites';
  String _q = '';
  late final Pager<Map<String, dynamic>> _invites = Pager((page) async {
    final data = await SessionScope.read(context).api.get('/invites/', query: {'page': '$page', if (_q.isNotEmpty) 'q': _q});
    return ([for (final i in (data['invitations'] as List?) ?? const []) Map<String, dynamic>.from(i as Map)], data['has_more'] == true);
  });
  late final Pager<Map<String, dynamic>> _tests = Pager((page) async {
    final data = await SessionScope.read(context).api.get('/invites/', query: {'page': '$page', 'kind': 'tests', if (_q.isNotEmpty) 'q': _q});
    return ([for (final t in (data['tests'] as List?) ?? const []) Map<String, dynamic>.from(t as Map)], data['has_more'] == true);
  });

  Pager<Map<String, dynamic>> get _current => _view == 'tests' ? _tests : _invites;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _current.reload());
  }

  @override
  void dispose() {
    _invites.dispose();
    _tests.dispose();
    super.dispose();
  }

  void _show(String v) {
    setState(() => _view = v);
    if (_current.items == null && !_current.busy) _current.reload();
  }

  Future<void> _push(Widget screen) async {
    await Navigator.of(context).push(GlassRoute(builder: (_) => screen));
    if (mounted) await _current.reload();
  }

  @override
  Widget build(BuildContext context) {
    final pad = Layout.page(context, top: 0, bottom: 0);
    final tt = Theme.of(context).textTheme;
    return GlassScaffold(
      title: 'Invitations',
      body: Column(
        children: [
          Padding(
            padding: pad.copyWith(top: 10, bottom: 4),
            child: Segments(value: _view, onChanged: _show, items: const [('invites', 'Interviews and sessions', 0), ('tests', 'Tests', 0)]),
          ),
          Padding(
            padding: pad.copyWith(top: 8, bottom: 2),
            child: ListSearch(
              hint: 'Search by title or name',
              initial: _q,
              onSearch: (q) {
                _q = q;
                (_view == 'tests' ? _invites : _tests).clear();
                _current.reload();
              },
            ),
          ),
          Expanded(
            child: _view == 'tests'
                ? PagedList<Map<String, dynamic>>(
                    key: const ValueKey('tests'),
                    pager: _tests,
                    gap: 8,
                    errorTitle: 'Could not load tests',
                    empty: const Glass(child: EmptyState(icon: Icons.quiz_outlined, title: 'No tests', text: 'Tests you are invited to take show here.')),
                    itemBuilder: (context, t, i) => Pressable(
                      onTap: () => _push(TakeTestScreen(id: t['id'] as int)),
                      child: Glass(
                        blur: false,
                        padding: const EdgeInsets.all(14),
                        child: Row(children: [
                          const Icon(Icons.quiz_outlined, color: Brand.maroon),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                              Text('${t['title']}', maxLines: 1, overflow: TextOverflow.ellipsis, style: tt.titleSmall),
                              Text(
                                ['From ${(t['from'] as Map?)?['name'] ?? ''}', if ('${t['job'] ?? ''}'.isNotEmpty) 'for ${t['job']}', '${t['minutes']} minutes'].join('. '),
                                maxLines: 2,
                                overflow: TextOverflow.ellipsis,
                                style: tt.bodySmall,
                              ),
                            ]),
                          ),
                          StatusPill(_testLabel('${t['status']}'), color: t['status'] == 'submitted' ? Brand.teal : Brand.brass),
                        ]),
                      ),
                    ),
                  )
                : PagedList<Map<String, dynamic>>(
                    key: const ValueKey('invites'),
                    pager: _invites,
                    gap: 8,
                    errorTitle: 'Could not load invitations',
                    empty: const Glass(child: EmptyState(icon: Icons.event_available_outlined, title: 'No invitations', text: 'Invitations to interviews, programmes and trainings show here.')),
                    itemBuilder: (context, inv, i) {
                      final s = (inv['session'] as Map?)?.cast<String, dynamic>() ?? const {};
                      final slot = (inv['slot'] as Map?)?.cast<String, dynamic>();
                      final status = '${inv['status']}';
                      return Pressable(
                        onTap: () => _push(InviteScreen(id: inv['id'] as int)),
                        child: Glass(
                          blur: false,
                          padding: const EdgeInsets.all(14),
                          child: Row(children: [
                            const Icon(Icons.event_available_outlined, color: Brand.maroon),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                                Text('${s['title']}', maxLines: 1, overflow: TextOverflow.ellipsis, style: tt.titleSmall),
                                Text(
                                  [
                                    'From ${(s['owner'] as Map?)?['name'] ?? ''}',
                                    if (s['job'] != null) 'for ${(s['job'] as Map)['title']}',
                                    if (slot != null) whenLabel('${slot['starts_at']}'),
                                  ].join('. '),
                                  maxLines: 2,
                                  overflow: TextOverflow.ellipsis,
                                  style: tt.bodySmall,
                                ),
                              ]),
                            ),
                            StatusPill(_inviteLabel(status), color: status == 'accepted' ? Brand.teal : status == 'invited' ? Brand.brass : Brand.red),
                          ]),
                        ),
                      );
                    },
                  ),
          ),
        ],
      ),
    );
  }
}

String _inviteLabel(String s) => switch (s) {
      'accepted' => 'Booked',
      'declined' => 'Declined',
      'cancelled' => 'Cancelled',
      _ => 'Reply',
    };

String _testLabel(String s) => switch (s) {
      'submitted' => 'Done',
      'started' => 'Started',
      _ => 'To take',
    };

/// One invitation: what it is, and choosing a time or declining.
class InviteScreen extends StatefulWidget {
  const InviteScreen({super.key, required this.id});

  final int id;

  @override
  State<InviteScreen> createState() => _InviteScreenState();
}

class _InviteScreenState extends State<InviteScreen> {
  Map<String, dynamic>? _data;
  String? _error;
  String? _slot;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final data = await SessionScope.read(context).api.get('/invites/${widget.id}/');
      if (!mounted) return;
      setState(() {
        _data = data;
        _slot = (data['slot'] as Map?)?['id']?.toString();
      });
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _answer(String answer) async {
    if (answer == 'accept' && _slot == null) {
      toast(context, 'Choose a time.');
      return;
    }
    try {
      final data = await SessionScope.read(context).api.post('/invites/${widget.id}/', body: {'answer': answer, 'slot': ?_slot});
      if (!mounted) return;
      toast(context, '${data['message'] ?? ''}');
      setState(() => _data = data);
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final d = _data;
    final s = (d?['session'] as Map?)?.cast<String, dynamic>() ?? const {};
    final slots = [for (final x in (d?['slots'] as List?) ?? const []) Map<String, dynamic>.from(x as Map)];
    final status = '${d?['status'] ?? ''}';
    final tt = Theme.of(context).textTheme;
    return GlassScaffold(
      title: d == null ? 'Invitation' : '${s['title']}',
      body: d == null
          ? (_error != null
              ? EmptyState(icon: Icons.wifi_off_rounded, title: 'Could not open the invitation', text: _error, action: 'Try again', onAction: _load)
              : const Center(child: CircularProgressIndicator(strokeWidth: 2)))
          : ListView(
              padding: Layout.page(context, top: 12, bottom: MediaQuery.paddingOf(context).bottom + 28),
              children: [
                Glass(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Wrap(spacing: 6, children: [
                        StatusPill('${s['kind_label'] ?? ''}', color: Brand.teal),
                        StatusPill(s['mode'] == 'online' ? 'Online' : 'In person', color: Brand.muted),
                        StatusPill(_inviteLabel(status), color: status == 'accepted' ? Brand.teal : status == 'invited' ? Brand.brass : Brand.red),
                      ]),
                      const SizedBox(height: 8),
                      Text('${s['title']}', style: tt.titleLarge),
                      Text('From ${(s['owner'] as Map?)?['name'] ?? ''}${s['job'] != null ? ' for ${(s['job'] as Map)['title']}' : ''}', style: tt.bodySmall),
                      if ('${d['message'] ?? ''}'.isNotEmpty) ...[const SizedBox(height: 10), Text('${d['message']}')],
                      if ('${s['notes'] ?? ''}'.isNotEmpty) ...[const SizedBox(height: 8), Text('${s['notes']}', style: tt.bodySmall)],
                      if ('${s['venue'] ?? ''}'.isNotEmpty) ...[const SizedBox(height: 8), Text('${s['venue']}')],
                      if ('${s['map_url'] ?? ''}'.isNotEmpty)
                        TextButton.icon(
                          style: TextButton.styleFrom(padding: EdgeInsets.zero),
                          onPressed: () => launchUrl(Uri.parse('${s['map_url']}'), mode: LaunchMode.externalApplication),
                          icon: const Icon(Icons.map_outlined, size: 18),
                          label: const Text('Open the map'),
                        ),
                      if ('${s['meeting_link'] ?? ''}'.isNotEmpty)
                        TextButton.icon(
                          style: TextButton.styleFrom(padding: EdgeInsets.zero),
                          onPressed: () => launchUrl(Uri.parse('${s['meeting_link']}'), mode: LaunchMode.externalApplication),
                          icon: const Icon(Icons.videocam_outlined, size: 18),
                          label: const Text('Open the meeting link'),
                        ),
                    ],
                  ),
                ),
                const SizedBox(height: 12),
                if (status == 'cancelled')
                  const Glass(child: Text('This invitation is cancelled.'))
                else ...[
                  Text(status == 'accepted' ? 'Your time' : 'Choose a time', style: tt.titleMedium),
                  const SizedBox(height: 6),
                  if (slots.isEmpty) Text('No times are open right now.', style: tt.bodySmall),
                  RadioGroup<String>(
                    groupValue: _slot,
                    onChanged: (v) => setState(() => _slot = v),
                    child: Column(
                      children: [
                        for (final x in slots)
                          Padding(
                            padding: const EdgeInsets.only(bottom: 8),
                            child: Glass(
                              blur: false,
                              padding: EdgeInsets.zero,
                              child: RadioListTile<String>(
                                value: '${x['id']}',
                                enabled: ((x['taken'] as num?) ?? 0) < ((x['capacity'] as num?) ?? 1) || '${x['id']}' == '${(d['slot'] as Map?)?['id']}',
                                title: Text(whenLabel('${x['starts_at']}')),
                                subtitle: Text('${((x['capacity'] as num?) ?? 1) - ((x['taken'] as num?) ?? 0)} place(s) left'),
                              ),
                            ),
                          ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 8),
                  BusyButton(label: status == 'accepted' ? 'Change my time' : 'Accept', onPressed: () => _answer('accept')),
                  if (status != 'declined') TextButton(onPressed: () => _answer('decline'), child: const Text('Decline', style: TextStyle(color: Brand.red))),
                ],
              ],
            ),
    );
  }
}

/// Taking a test: the timer starts when you open it, answers save as you
/// go, and the test sends itself when the time runs out.
class TakeTestScreen extends StatefulWidget {
  const TakeTestScreen({super.key, required this.id});

  final int id;

  @override
  State<TakeTestScreen> createState() => _TakeTestScreenState();
}

class _TakeTestScreenState extends State<TakeTestScreen> {
  Map<String, dynamic>? _test;
  String? _error;
  final Map<int, Object?> _answers = {};
  final Map<int, TextEditingController> _texts = {};
  Timer? _tick;
  Timer? _save;
  int _left = 0;
  bool _sending = false;

  String get _path => '/tests/${widget.id}/';

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  @override
  void dispose() {
    _tick?.cancel();
    _save?.cancel();
    for (final c in _texts.values) {
      c.dispose();
    }
    super.dispose();
  }

  void _take(Map<String, dynamic> t) {
    for (final q in (t['questions'] as List?) ?? const []) {
      final m = q as Map;
      final id = m['id'] as int;
      if (m['kind'] == 'choice') {
        _answers[id] = m['chosen'];
      } else {
        if (!_texts.containsKey(id)) _texts[id] = TextEditingController(text: '${m['written'] ?? ''}')..addListener(_changed);
      }
    }
    _left = (t['seconds_left'] as int?) ?? 0;
    _tick?.cancel();
    if (t['status'] == 'started') {
      _tick = Timer.periodic(const Duration(seconds: 1), (_) {
        if (!mounted) return;
        setState(() => _left = _left > 0 ? _left - 1 : 0);
        if (_left == 0) _send(finish: true);
      });
    }
    setState(() => _test = t);
  }

  Future<void> _load() async {
    try {
      final data = await SessionScope.read(context).api.get(_path);
      if (mounted) _take(Map<String, dynamic>.from(data['test'] as Map));
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _start() async {
    try {
      final data = await SessionScope.read(context).api.post('${_path}start/');
      if (mounted) _take(Map<String, dynamic>.from(data['test'] as Map));
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  void _changed() {
    _save?.cancel();
    _save = Timer(const Duration(seconds: 2), () => _send(finish: false));
  }

  Future<void> _send({required bool finish}) async {
    if (_sending || _test?['status'] != 'started') return;
    _sending = true;
    final answers = <String, Object?>{
      for (final e in _answers.entries) '${e.key}': e.value == null ? '' : '${e.value}',
      for (final e in _texts.entries) '${e.key}': e.value.text,
    };
    try {
      final data = await SessionScope.read(context).api.post('${_path}answers/', body: {'answers': answers, 'finish': finish});
      if (!mounted) return;
      if (data['status'] == 'submitted') {
        _tick?.cancel();
        toast(context, '${data['message'] ?? 'Your answers are sent.'}');
        await _load();
      }
    } on ApiError catch (e) {
      if (mounted && finish) toast(context, e.message);
    } finally {
      _sending = false;
    }
  }

  Future<void> _finish() async {
    final yes = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Send your answers?'),
        content: const Text('You cannot change them after this.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Keep going')),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Send')),
        ],
      ),
    );
    if (yes == true) await _send(finish: true);
  }

  @override
  Widget build(BuildContext context) {
    final t = _test;
    final tt = Theme.of(context).textTheme;
    final status = '${t?['status'] ?? ''}';
    return GlassScaffold(
      title: t == null ? 'Test' : '${t['title']}',
      actions: [
        if (status == 'started')
          Padding(
            padding: const EdgeInsets.only(right: 14),
            child: Center(
              child: StatusPill('${_left ~/ 60}:${(_left % 60).toString().padLeft(2, '0')} left', color: _left < 120 ? Brand.red : Brand.maroon),
            ),
          ),
      ],
      body: t == null
          ? (_error != null
              ? EmptyState(icon: Icons.wifi_off_rounded, title: 'Could not open the test', text: _error, action: 'Try again', onAction: _load)
              : const Center(child: CircularProgressIndicator(strokeWidth: 2)))
          : ListView(
              padding: Layout.page(context, top: 12, bottom: MediaQuery.paddingOf(context).bottom + 28),
              keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
              children: [
                if (status != 'started')
                  Glass(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Text('${t['title']}', style: tt.titleLarge),
                        Text('From ${(t['from'] as Map?)?['name'] ?? ''}. ${t['count']} questions. ${t['minutes']} minutes.', style: tt.bodySmall),
                        if ('${t['instructions'] ?? ''}'.isNotEmpty) ...[const SizedBox(height: 10), Text('${t['instructions']}')],
                        const SizedBox(height: 16),
                        if (status == 'submitted')
                          const Notice('Your answers are sent. Thank you.', good: true, error: false)
                        else if (t['closed'] == true)
                          const Notice('This test is closed.')
                        else ...[
                          Text('The timer starts when you begin and keeps running if you leave.', style: tt.bodySmall),
                          const SizedBox(height: 10),
                          BusyButton(label: 'Begin the test', onPressed: _start),
                        ],
                      ],
                    ),
                  )
                else ...[
                  for (final (i, raw) in ((t['questions'] as List?) ?? const []).indexed)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 10),
                      child: Builder(builder: (context) {
                        final q = Map<String, dynamic>.from(raw as Map);
                        final id = q['id'] as int;
                        final choices = [for (final c in (q['choices'] as List?) ?? const []) '$c'];
                        return Glass(
                          blur: false,
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              Text('${i + 1}. ${q['text']}', style: tt.titleSmall),
                              Text('${q['points']} point${q['points'] == 1 ? '' : 's'}', style: tt.bodySmall),
                              const SizedBox(height: 6),
                              if (q['kind'] == 'choice')
                                RadioGroup<int>(
                                  groupValue: _answers[id] as int?,
                                  onChanged: (v) {
                                    setState(() => _answers[id] = v);
                                    _changed();
                                  },
                                  child: Column(children: [
                                    for (final (c, label) in choices.indexed)
                                      RadioListTile<int>(contentPadding: EdgeInsets.zero, value: c, title: Text(label)),
                                  ]),
                                )
                              else
                                TextField(
                                  controller: _texts[id],
                                  minLines: 3,
                                  maxLines: 10,
                                  maxLength: 3000,
                                  textCapitalization: TextCapitalization.sentences,
                                  decoration: const InputDecoration(labelText: 'Your answer', alignLabelWithHint: true),
                                ),
                            ],
                          ),
                        );
                      }),
                    ),
                  BusyButton(label: 'Send my answers', onPressed: _finish),
                ],
              ],
            ),
    );
  }
}
