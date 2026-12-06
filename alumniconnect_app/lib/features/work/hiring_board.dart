import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/format.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/links.dart';
import '../../core/paging.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../jobs/jobs_screen.dart';
import '../messages/chat_screen.dart';
import '../people/person_tap.dart';
import 'session_detail.dart';
import 'session_form.dart';
import 'test_form.dart';
import 'tests_screen.dart';

/// The applicants for one of your jobs, ranked by how well their CV fits.
/// Choose people to move them to a stage, invite them to an interview or
/// send them a test.
class HiringBoardScreen extends StatefulWidget {
  const HiringBoardScreen({super.key, required this.jobId});

  final int jobId;

  @override
  State<HiringBoardScreen> createState() => _HiringBoardScreenState();
}

class _HiringBoardScreenState extends State<HiringBoardScreen> {
  String _stage = 'all';
  String _sort = 'score';
  int _min = 0;
  String _q = '';
  Map<String, dynamic>? _meta;
  final _chosen = <int>{};
  late final Pager<Map<String, dynamic>> _pager = Pager((page) async {
    final data = await SessionScope.read(context).api.get('/hiring/jobs/${widget.jobId}/', query: {
      'page': '$page',
      'stage': _stage,
      if (_sort == 'date') 'sort': 'date',
      if (_min > 0) 'min': '$_min',
      if (_q.isNotEmpty) 'q': _q,
    });
    if (mounted) setState(() => _meta = data);
    final rows = [for (final a in (data['applicants'] as List?) ?? const []) Map<String, dynamic>.from(a as Map)];
    return (rows, data['has_more'] == true);
  });

  String get _base => '/hiring/jobs/${widget.jobId}/';

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _pager.reload());
  }

  @override
  void dispose() {
    _pager.dispose();
    super.dispose();
  }

  void _reload() {
    setState(_chosen.clear);
    _pager.reload();
  }

  Future<void> _run(Map<String, dynamic> body) async {
    try {
      final data = await SessionScope.read(context).api.post(_base, body: body);
      if (!mounted) return;
      toast(context, '${data['message'] ?? 'Done.'}');
      _reload();
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Future<void> _act() async {
    final meta = _meta ?? const {};
    final statuses = [for (final s in (meta['statuses'] as List?) ?? const []) ('${(s as Map)['key']}', '${s['label']}')];
    final sessions = [for (final s in (meta['sessions'] as List?) ?? const []) ('${(s as Map)['id']}', '${s['title']}')];
    final tests = [for (final t in (meta['tests'] as List?) ?? const []) ('${(t as Map)['id']}', '${t['title']}')];
    final body = await showModalBottomSheet<Map<String, dynamic>>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _ActionSheet(count: _chosen.length, statuses: statuses, sessions: sessions, tests: tests),
    );
    if (body == null || !mounted) return;
    await _run({...body, 'ids': _chosen.toList()});
  }

  Future<void> _newInterview() async {
    final saved = await Navigator.of(context).push<Map<String, dynamic>>(GlassRoute(builder: (_) => SessionForm(path: '${_base}interviews/')));
    if (saved != null && mounted) _reload();
  }

  Future<void> _newTest() async {
    final saved = await Navigator.of(context).push<bool>(GlassRoute(builder: (_) => TestForm(jobId: widget.jobId)));
    if (saved == true && mounted) _reload();
  }

  void _open(Map<String, dynamic> a) {
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _ApplicantSheet(application: a),
    );
  }

  Future<void> _menu(String key) async {
    final reports = (_meta?['reports'] as Map?)?.cast<String, dynamic>() ?? const {};
    switch (key) {
      case 'rescore':
        await _run({'action': 'rescore'});
      case 'interview':
        await _newInterview();
      case 'test':
        await _newTest();
      case 'pdf' || 'excel':
        if (reports[key] != null) await openPortalFile(context, '${reports[key]}');
    }
  }

  @override
  Widget build(BuildContext context) {
    final meta = _meta;
    final job = (meta?['job'] as Map?)?.cast<String, dynamic>();
    final stages = [for (final s in (meta?['stages'] as List?) ?? const []) Map<String, dynamic>.from(s as Map)];
    final sessions = [for (final s in (meta?['sessions'] as List?) ?? const []) Map<String, dynamic>.from(s as Map)];
    final tests = [for (final t in (meta?['tests'] as List?) ?? const []) Map<String, dynamic>.from(t as Map)];
    final pad = Layout.page(context, top: 0, bottom: 0);
    return GlassScaffold(
      title: job == null ? 'Applicants' : '${job['title']}',
      actions: [
        PopupMenuButton<String>(
          tooltip: 'More',
          icon: const Icon(Icons.more_vert_rounded, color: Brand.maroon),
          onSelected: _menu,
          itemBuilder: (_) => const [
            PopupMenuItem(value: 'interview', child: Text('New interview')),
            PopupMenuItem(value: 'test', child: Text('New test')),
            PopupMenuItem(value: 'rescore', child: Text('Update scores')),
            PopupMenuItem(value: 'pdf', child: Text('Applicants as PDF')),
            PopupMenuItem(value: 'excel', child: Text('Applicants as Excel')),
          ],
        ),
      ],
      floating: _chosen.isEmpty
          ? null
          : FloatingActionButton.extended(
              onPressed: _act,
              backgroundColor: Brand.maroon,
              foregroundColor: Colors.white,
              icon: const Icon(Icons.checklist_rounded),
              label: Text('${_chosen.length} chosen'),
            ),
      body: PagedList<Map<String, dynamic>>(
        pager: _pager,
        gap: 8,
        skeletonHeight: 74,
        errorTitle: 'Could not load applicants',
        header: [
          Padding(
            padding: pad.copyWith(top: 10),
            child: ListSearch(
              hint: 'Search applicants by name',
              initial: _q,
              onSearch: (q) {
                _q = q;
                _reload();
              },
            ),
          ),
          if (stages.isNotEmpty)
            Padding(
              padding: pad.copyWith(top: 10),
              child: Wrap(
                spacing: 6,
                runSpacing: 6,
                children: [
                  for (final s in stages)
                    FilterChipItem(
                      label: '${s['label']} ${s['count']}',
                      on: _stage == s['key'],
                      onTap: () {
                        setState(() => _stage = '${s['key']}');
                        _reload();
                      },
                    ),
                ],
              ),
            ),
          Padding(
            padding: pad.copyWith(top: 6),
            child: Row(
              children: [
                Expanded(
                  child: DropdownButton<String>(
                    value: _sort,
                    isExpanded: true,
                    underline: const SizedBox.shrink(),
                    items: const [DropdownMenuItem(value: 'score', child: Text('Best match first')), DropdownMenuItem(value: 'date', child: Text('Newest first'))],
                    onChanged: (v) {
                      setState(() => _sort = v ?? 'score');
                      _reload();
                    },
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: DropdownButton<int>(
                    value: _min,
                    isExpanded: true,
                    underline: const SizedBox.shrink(),
                    items: const [
                      DropdownMenuItem(value: 0, child: Text('Any score')),
                      DropdownMenuItem(value: 50, child: Text('50 and up')),
                      DropdownMenuItem(value: 70, child: Text('70 and up')),
                    ],
                    onChanged: (v) {
                      setState(() => _min = v ?? 0);
                      _reload();
                    },
                  ),
                ),
              ],
            ),
          ),
          if (sessions.isNotEmpty || tests.isNotEmpty)
            Padding(
              padding: pad.copyWith(top: 4),
              child: Wrap(
                spacing: 6,
                runSpacing: 6,
                children: [
                  for (final s in sessions)
                    ActionChip(
                      avatar: const Icon(Icons.event_available_outlined, size: 16),
                      label: Text('${s['title']}'),
                      onPressed: () => Navigator.of(context).push(GlassRoute(builder: (_) => SessionDetailScreen(id: s['id'] as int, programme: false))),
                    ),
                  for (final t in tests)
                    ActionChip(
                      avatar: const Icon(Icons.quiz_outlined, size: 16),
                      label: Text('${t['title']}'),
                      onPressed: () => Navigator.of(context).push(GlassRoute(builder: (_) => TestDetailScreen(id: t['id'] as int))),
                    ),
                ],
              ),
            ),
        ],
        empty: const Glass(child: EmptyState(icon: Icons.groups_outlined, title: 'No applicants here', text: 'People who apply show here, best match first.')),
        itemBuilder: (context, a, i) {
          final p = (a['applicant'] as Map?)?.cast<String, dynamic>() ?? const {};
          final id = a['id'] as int;
          final on = _chosen.contains(id);
          return Pressable(
            onTap: () => _open(a),
            child: Glass(
              blur: false,
              padding: const EdgeInsets.fromLTRB(4, 8, 12, 8),
              child: Row(
                children: [
                  Checkbox(value: on, onChanged: (v) => setState(() => v == true ? _chosen.add(id) : _chosen.remove(id))),
                  PersonAvatar(person: p, size: 40),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('${p['name'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.titleSmall),
                        Text(
                          ['${a['status_label'] ?? ''}', timeAgo('${a['created_at'] ?? ''}'), if (a['has_cv'] != true) 'No CV'].where((v) => v.isNotEmpty).join('. '),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                      ],
                    ),
                  ),
                  _Score(score: (a['score'] as num?)?.round(), stars: (a['stars'] as num?)?.round() ?? 0),
                ],
              ),
            ),
          );
        },
      ),
    );
  }
}

class _Score extends StatelessWidget {
  const _Score({required this.score, required this.stars});

  final int? score;
  final int stars;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.end,
      children: [
        Text(score == null ? '-' : '$score%', style: const TextStyle(fontFamily: 'Marcellus', fontSize: 18, color: Brand.maroon)),
        Row(
          mainAxisSize: MainAxisSize.min,
          children: [for (var i = 0; i < 5; i++) Icon(i < stars ? Icons.star_rounded : Icons.star_border_rounded, size: 12, color: Brand.brass)],
        ),
      ],
    );
  }
}

class _ApplicantSheet extends StatelessWidget {
  const _ApplicantSheet({required this.application});

  final Map<String, dynamic> application;

  @override
  Widget build(BuildContext context) {
    final a = application;
    final p = (a['applicant'] as Map?)?.cast<String, dynamic>() ?? const {};
    final d = (a['detail'] as Map?)?.cast<String, dynamic>() ?? const {};
    final matched = List<String>.from((d['matched'] as List?) ?? const []);
    final missing = List<String>.from((d['missing'] as List?) ?? const []);
    final tt = Theme.of(context).textTheme;
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Glass(
          tint: .92,
          child: ConstrainedBox(
            constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * .8),
            child: SingleChildScrollView(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(children: [
                    PersonAvatar(person: p, size: 46),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        Text('${p['name'] ?? ''}', style: tt.titleMedium),
                        Text('${p['class_label'] ?? ''}', style: tt.bodySmall),
                      ]),
                    ),
                    _Score(score: (a['score'] as num?)?.round(), stars: (a['stars'] as num?)?.round() ?? 0),
                  ]),
                  const SizedBox(height: 12),
                  StatusPill('${a['status_label'] ?? ''}', color: Brand.teal),
                  if ('${a['note'] ?? ''}'.isNotEmpty) ...[const SizedBox(height: 10), Text('${a['note']}', style: tt.bodyMedium)],
                  if (matched.isNotEmpty) ...[
                    const SizedBox(height: 12),
                    Text('Skills found', style: tt.titleSmall),
                    const SizedBox(height: 4),
                    Wrap(spacing: 6, runSpacing: 6, children: [for (final m in matched) StatusPill(m, color: Brand.teal)]),
                  ],
                  if (missing.isNotEmpty) ...[
                    const SizedBox(height: 12),
                    Text('Skills not found', style: tt.titleSmall),
                    const SizedBox(height: 4),
                    Wrap(spacing: 6, runSpacing: 6, children: [for (final m in missing) StatusPill(m, color: Brand.red)]),
                  ],
                  if ('${d['education'] ?? ''}'.isNotEmpty || ((d['years'] as num?) ?? 0) > 0) ...[
                    const SizedBox(height: 10),
                    Text([if (((d['years'] as num?) ?? 0) > 0) '${d['years']} years of experience', '${d['education'] ?? ''}'].where((v) => v.isNotEmpty).join('. '), style: tt.bodySmall),
                  ],
                  const SizedBox(height: 16),
                  if (a['has_cv'] == true)
                    OutlinedButton.icon(
                      onPressed: () => openPortalFile(context, '/portal/jobs/cv/${a['id']}/'),
                      icon: const Icon(Icons.description_outlined, size: 18),
                      label: const Text('Open CV'),
                    ),
                  const SizedBox(height: 8),
                  FilledButton.icon(
                    onPressed: () {
                      Navigator.pop(context);
                      Navigator.of(context).push(GlassRoute(builder: (_) => ChatScreen(person: p)));
                    },
                    icon: const Icon(Icons.chat_bubble_outline_rounded, size: 18),
                    label: const Text('Message'),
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

class _ActionSheet extends StatefulWidget {
  const _ActionSheet({required this.count, required this.statuses, required this.sessions, required this.tests});

  final int count;
  final List<(String, String)> statuses;
  final List<(String, String)> sessions;
  final List<(String, String)> tests;

  @override
  State<_ActionSheet> createState() => _ActionSheetState();
}

class _ActionSheetState extends State<_ActionSheet> {
  String _action = 'move';
  String? _stage;
  String? _session;
  String? _test;
  final _message = TextEditingController();

  @override
  void dispose() {
    _message.dispose();
    super.dispose();
  }

  void _done() {
    final body = <String, dynamic>{'action': _action, 'message': _message.text.trim()};
    if (_action == 'move') {
      if (_stage == null) return toast(context, 'Choose a stage.');
      body['stage_to'] = _stage;
    } else if (_action == 'invite_interview') {
      if (_session == null) return toast(context, 'Choose an interview.');
      body['session'] = _session;
    } else {
      if (_test == null) return toast(context, 'Choose a test.');
      body['test'] = _test;
    }
    Navigator.pop(context, body);
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Glass(
            tint: .92,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(widget.count == 1 ? '1 applicant' : '${widget.count} applicants', style: Theme.of(context).textTheme.titleLarge),
                const SizedBox(height: 12),
                Segments(
                  value: _action,
                  onChanged: (v) => setState(() => _action = v),
                  items: const [('move', 'Move', 0), ('invite_interview', 'Interview', 0), ('invite_test', 'Test', 0)],
                ),
                const SizedBox(height: 12),
                if (_action == 'move')
                  DropdownButtonFormField<String>(
                    initialValue: _stage,
                    isExpanded: true,
                    decoration: const InputDecoration(labelText: 'Move to'),
                    items: [for (final (k, l) in widget.statuses) DropdownMenuItem(value: k, child: Text(l))],
                    onChanged: (v) => setState(() => _stage = v),
                  )
                else if (_action == 'invite_interview')
                  widget.sessions.isEmpty
                      ? const Text('Create an interview first from the menu at the top.')
                      : DropdownButtonFormField<String>(
                          initialValue: _session,
                          isExpanded: true,
                          decoration: const InputDecoration(labelText: 'Interview'),
                          items: [for (final (k, l) in widget.sessions) DropdownMenuItem(value: k, child: Text(l, overflow: TextOverflow.ellipsis))],
                          onChanged: (v) => setState(() => _session = v),
                        )
                else
                  widget.tests.isEmpty
                      ? const Text('Create a test first from the menu at the top.')
                      : DropdownButtonFormField<String>(
                          initialValue: _test,
                          isExpanded: true,
                          decoration: const InputDecoration(labelText: 'Test'),
                          items: [for (final (k, l) in widget.tests) DropdownMenuItem(value: k, child: Text(l, overflow: TextOverflow.ellipsis))],
                          onChanged: (v) => setState(() => _test = v),
                        ),
                const SizedBox(height: 12),
                TextField(
                  controller: _message,
                  minLines: 2,
                  maxLines: 4,
                  maxLength: 800,
                  textCapitalization: TextCapitalization.sentences,
                  decoration: const InputDecoration(labelText: 'Message to them (optional)', alignLabelWithHint: true),
                ),
                FilledButton(onPressed: _done, child: const Text('Send')),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
