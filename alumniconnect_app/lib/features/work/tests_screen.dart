import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/money.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../people/person_tap.dart';
import 'eventdesk_screen.dart';
import 'test_form.dart';

/// A test you made: its questions and everyone's results, best first.
class TestDetailScreen extends StatefulWidget {
  const TestDetailScreen({super.key, required this.id});

  final int id;

  @override
  State<TestDetailScreen> createState() => _TestDetailScreenState();
}

class _TestDetailScreenState extends State<TestDetailScreen> {
  Map<String, dynamic>? _test;
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final data = await SessionScope.read(context).api.get('/hiring/tests/${widget.id}/');
      if (mounted) setState(() => _test = Map<String, dynamic>.from(data['test'] as Map));
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _delete() async {
    final yes = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Delete this test?'),
        content: const Text('Its results are deleted too. This cannot be undone.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Keep')),
          FilledButton(style: FilledButton.styleFrom(backgroundColor: Brand.red), onPressed: () => Navigator.pop(context, true), child: const Text('Delete')),
        ],
      ),
    );
    if (yes != true || !mounted) return;
    try {
      final data = await SessionScope.read(context).api.delete('/hiring/tests/${widget.id}/');
      if (!mounted) return;
      toast(context, '${data['message'] ?? ''}');
      Navigator.of(context).pop(true);
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = _test;
    final tt = Theme.of(context).textTheme;
    final reports = (t?['reports'] as Map?)?.cast<String, dynamic>();
    return GlassScaffold(
      title: t == null ? 'Test' : '${t['title']}',
      actions: [if (reports != null) ReportMenu(reports: {'Results as PDF': '${reports['pdf']}', 'Results as Excel': '${reports['excel']}'})],
      body: t == null
          ? (_error != null
              ? EmptyState(icon: Icons.wifi_off_rounded, title: 'Could not load the test', text: _error, action: 'Try again', onAction: _load)
              : const Center(child: CircularProgressIndicator(strokeWidth: 2)))
          : RefreshIndicator(
              color: Brand.maroon,
              onRefresh: _load,
              child: ListView(
                padding: Layout.page(context, top: 12, bottom: MediaQuery.paddingOf(context).bottom + 28),
                children: [
                  Glass(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('${t['title']}', style: tt.titleLarge),
                        if (t['job'] != null) Text('For ${(t['job'] as Map)['title']}', style: tt.bodySmall),
                        const SizedBox(height: 6),
                        Text('${t['minutes']} minutes. ${((t['questions'] as List?) ?? const []).length} questions. ${t['max_score']} points${t['closes_at'] != null ? '. Closes ${whenLabel('${t['closes_at']}')}' : ''}.',
                            style: tt.bodySmall),
                        if ('${t['instructions'] ?? ''}'.isNotEmpty) ...[const SizedBox(height: 8), Text('${t['instructions']}')],
                      ],
                    ),
                  ),
                  const SizedBox(height: 14),
                  Text('Results', style: tt.titleMedium),
                  const SizedBox(height: 6),
                  if (((t['results'] as List?) ?? const []).isEmpty) Text('Send the test from the applicants board.', style: tt.bodySmall),
                  for (final r in (t['results'] as List?) ?? const [])
                    Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Pressable(
                        onTap: (r as Map)['status'] == 'submitted'
                            ? () async {
                                await Navigator.of(context).push(GlassRoute(builder: (_) => MarkingScreen(inviteId: r['id'] as int)));
                                if (mounted) await _load();
                              }
                            : null,
                        child: Glass(
                          blur: false,
                          padding: const EdgeInsets.all(10),
                          child: Row(children: [
                            PersonAvatar(person: (r['member'] as Map).cast<String, dynamic>(), size: 36),
                            const SizedBox(width: 10),
                            Expanded(child: Text('${(r['member'] as Map)['name']}', maxLines: 1, overflow: TextOverflow.ellipsis, style: tt.titleSmall)),
                            if (r['needs_marking'] == true) const Padding(padding: EdgeInsets.only(right: 6), child: StatusPill('To mark', color: Brand.brass)),
                            Text(
                              r['status'] == 'submitted' ? '${r['score'] ?? 0} / ${t['max_score']}' : (r['status'] == 'started' ? 'Taking it' : 'Not started'),
                              style: const TextStyle(fontWeight: FontWeight.w600),
                            ),
                          ]),
                        ),
                      ),
                    ),
                  const SizedBox(height: 12),
                  if (t['locked'] != true && t['job'] != null)
                    OutlinedButton.icon(
                      onPressed: () async {
                        final saved = await Navigator.of(context).push<bool>(GlassRoute(builder: (_) => TestForm(jobId: (t['job'] as Map)['id'] as int, test: t)));
                        if (saved == true && mounted) await _load();
                      },
                      icon: const Icon(Icons.edit_outlined, size: 18),
                      label: const Text('Edit questions'),
                    ),
                  TextButton(onPressed: _delete, child: const Text('Delete test', style: TextStyle(color: Brand.red))),
                ],
              ),
            ),
    );
  }
}

/// One person's answers. Choice questions are marked already; give points
/// for each written answer.
class MarkingScreen extends StatefulWidget {
  const MarkingScreen({super.key, required this.inviteId});

  final int inviteId;

  @override
  State<MarkingScreen> createState() => _MarkingScreenState();
}

class _MarkingScreenState extends State<MarkingScreen> {
  Map<String, dynamic>? _data;
  String? _error;
  final Map<int, TextEditingController> _points = {};

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  @override
  void dispose() {
    for (final c in _points.values) {
      c.dispose();
    }
    super.dispose();
  }

  void _take(Map<String, dynamic> data) {
    for (final a in (data['answers'] as List?) ?? const []) {
      final m = a as Map;
      if (m['kind'] != 'short') continue;
      final id = m['question'] as int;
      final text = m['given'] == null ? '' : '${m['given']}';
      (_points[id] ??= TextEditingController()).text = text;
    }
    setState(() => _data = data);
  }

  Future<void> _load() async {
    try {
      final data = await SessionScope.read(context).api.get('/hiring/answers/${widget.inviteId}/');
      if (mounted) _take(data);
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _save() async {
    try {
      final data = await SessionScope.read(context).api.post('/hiring/answers/${widget.inviteId}/', body: {
        'points': {for (final e in _points.entries) if (e.value.text.trim().isNotEmpty) '${e.key}': e.value.text.trim()},
      });
      if (!mounted) return;
      toast(context, '${data['message'] ?? 'Marks saved.'}');
      _take(data);
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final d = _data;
    final tt = Theme.of(context).textTheme;
    return GlassScaffold(
      title: d == null ? 'Answers' : '${(d['member'] as Map)['name']}',
      body: d == null
          ? (_error != null
              ? EmptyState(icon: Icons.wifi_off_rounded, title: 'Could not load the answers', text: _error, action: 'Try again', onAction: _load)
              : const Center(child: CircularProgressIndicator(strokeWidth: 2)))
          : ListView(
              padding: Layout.page(context, top: 12, bottom: MediaQuery.paddingOf(context).bottom + 28),
              keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
              children: [
                Glass(child: Text('Score: ${d['score'] ?? 0} of ${d['max_score']}${d['needs_marking'] == true ? '. Some answers still need marks.' : ''}', style: tt.titleSmall)),
                const SizedBox(height: 12),
                for (final (i, raw) in ((d['answers'] as List?) ?? const []).indexed)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: Builder(builder: (context) {
                      final a = Map<String, dynamic>.from(raw as Map);
                      final choices = [for (final c in (a['choices'] as List?) ?? const []) '$c'];
                      return Glass(
                        blur: false,
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text('${i + 1}. ${a['text']}', style: tt.titleSmall),
                            Text('${a['points']} point${a['points'] == 1 ? '' : 's'}', style: tt.bodySmall),
                            const SizedBox(height: 8),
                            if (a['kind'] == 'choice')
                              for (final (c, label) in choices.indexed)
                                Row(children: [
                                  Icon(
                                    c == a['answer'] ? Icons.check_circle_rounded : (c == a['chosen'] ? Icons.cancel_rounded : Icons.circle_outlined),
                                    size: 18,
                                    color: c == a['answer'] ? Brand.teal : (c == a['chosen'] ? Brand.red : Brand.grey),
                                  ),
                                  const SizedBox(width: 8),
                                  Expanded(child: Text(label, style: TextStyle(fontWeight: c == a['chosen'] ? FontWeight.w600 : FontWeight.w400))),
                                ])
                            else ...[
                              Container(
                                width: double.infinity,
                                padding: const EdgeInsets.all(10),
                                decoration: BoxDecoration(color: Brand.cream, borderRadius: BorderRadius.circular(10)),
                                child: Text('${a['written'] ?? ''}'.isEmpty ? 'No answer' : '${a['written']}'),
                              ),
                              const SizedBox(height: 8),
                              SizedBox(
                                width: 140,
                                child: TextField(
                                  controller: _points[a['question'] as int],
                                  keyboardType: TextInputType.number,
                                  inputFormatters: [FilteringTextInputFormatter.digitsOnly, LengthLimitingTextInputFormatter(2)],
                                  decoration: InputDecoration(labelText: 'Points out of ${a['points']}', isDense: true),
                                ),
                              ),
                            ],
                          ],
                        ),
                      );
                    }),
                  ),
                if (_points.isNotEmpty) BusyButton(label: 'Save marks', onPressed: _save),
              ],
            ),
    );
  }
}
