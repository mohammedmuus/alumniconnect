import 'package:material_ui/material_ui.dart';

import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/money.dart';
import '../../core/paging.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../jobs/job_form.dart';
import 'hiring_board.dart';
import 'session_detail.dart';
import 'tests_screen.dart';

/// Hiring: your jobs with their applicants, the interviews you set up and
/// the tests you sent.
class HiringScreen extends StatefulWidget {
  const HiringScreen({super.key});

  @override
  State<HiringScreen> createState() => _HiringScreenState();
}

class _HiringScreenState extends State<HiringScreen> {
  String _view = 'jobs';
  String _q = '';
  late final Pager<Map<String, dynamic>> _jobs = _pager('', 'jobs');
  late final Pager<Map<String, dynamic>> _sessions = _pager('interviews', 'sessions');
  late final Pager<Map<String, dynamic>> _tests = _pager('tests', 'tests');

  Pager<Map<String, dynamic>> _pager(String view, String key) => Pager((page) async {
        final data = await SessionScope.read(context).api.get('/hiring/', query: {'page': '$page', if (view.isNotEmpty) 'view': view, if (_q.isNotEmpty) 'q': _q});
        final rows = [for (final j in (data[key] as List?) ?? const []) Map<String, dynamic>.from(j as Map)];
        return (rows, data['has_more'] == true);
      });

  Pager<Map<String, dynamic>> get _current => switch (_view) {
        'interviews' => _sessions,
        'tests' => _tests,
        _ => _jobs,
      };

  void _show(String view) {
    setState(() => _view = view);
    if (_current.items == null && !_current.busy) _current.reload();
  }

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _jobs.reload());
  }

  @override
  void dispose() {
    _jobs.dispose();
    _sessions.dispose();
    _tests.dispose();
    super.dispose();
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
      title: 'Hiring',
      actions: [TextButton.icon(onPressed: () => _push(const JobForm()), icon: const Icon(Icons.add_rounded, size: 18), label: const Text('Post a job'))],
      body: Column(
        children: [
          Padding(
            padding: pad.copyWith(top: 10, bottom: 4),
            child: Segments(
              value: _view,
              onChanged: _show,
              items: const [('jobs', 'Jobs', 0), ('interviews', 'Interviews', 0), ('tests', 'Tests', 0)],
            ),
          ),
          Padding(
            padding: pad.copyWith(top: 8, bottom: 2),
            child: ListSearch(
              hint: 'Search jobs, interviews and tests',
              initial: _q,
              onSearch: (q) {
                _q = q;
                for (final p in [_jobs, _sessions, _tests]) {
                  if (p != _current) p.clear();
                }
                _current.reload();
              },
            ),
          ),
          Expanded(
            child: switch (_view) {
              'interviews' => PagedList<Map<String, dynamic>>(
                  key: const ValueKey('interviews'),
                  pager: _sessions,
                  gap: 8,
                  skeletonHeight: 64,
                  errorTitle: 'Could not load interviews',
                  empty: const Glass(child: EmptyState(icon: Icons.event_available_outlined, title: 'No interviews yet', text: 'Create one from a job\'s applicants.')),
                  itemBuilder: (context, s, i) => _row(
                    '${s['title']}',
                    [(s['job'] as Map?)?['title'], s['cancelled'] == true ? 'Cancelled' : ''].where((v) => '${v ?? ''}'.isNotEmpty).join('. '),
                    () => _push(SessionDetailScreen(id: s['id'] as int, programme: false)),
                  ),
                ),
              'tests' => PagedList<Map<String, dynamic>>(
                  key: const ValueKey('tests'),
                  pager: _tests,
                  gap: 8,
                  skeletonHeight: 64,
                  errorTitle: 'Could not load tests',
                  empty: const Glass(child: EmptyState(icon: Icons.quiz_outlined, title: 'No tests yet', text: 'Create one from a job\'s applicants.')),
                  itemBuilder: (context, t, i) => _row(
                    '${t['title']}',
                    '${t['job']}. ${t['done']} of ${t['invited']} done',
                    () => _push(TestDetailScreen(id: t['id'] as int)),
                  ),
                ),
              _ => PagedList<Map<String, dynamic>>(
                  key: const ValueKey('jobs'),
                  pager: _jobs,
                  skeletonHeight: 90,
                  errorTitle: 'Could not load your jobs',
                  empty: const Glass(child: EmptyState(icon: Icons.work_outline_rounded, title: 'No jobs yet', text: 'Post a job and screen the people who apply.')),
                  itemBuilder: (context, j, i) => Pressable(
                    onTap: () => _push(HiringBoardScreen(jobId: j['id'] as int)),
                    child: Glass(
                      blur: false,
                      padding: const EdgeInsets.all(14),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(children: [
                            Expanded(child: Text('${j['title']}', maxLines: 1, overflow: TextOverflow.ellipsis, style: tt.titleSmall)),
                            StatusPill(j['status'] == 'open' ? 'Open' : 'Closed', color: j['status'] == 'open' ? Brand.teal : Brand.red),
                          ]),
                          Text('${j['workplace']}. Posted ${dateLabel('${j['created_at']}')}', maxLines: 1, overflow: TextOverflow.ellipsis, style: tt.bodySmall),
                          const SizedBox(height: 8),
                          Wrap(spacing: 6, runSpacing: 4, children: [
                            StatusPill('${j['applicants']} applied', color: Brand.maroon),
                            StatusPill('${j['moved_on']} moved on', color: Brand.teal),
                            StatusPill('Average match ${j['average']}%', color: Brand.brass),
                          ]),
                        ],
                      ),
                    ),
                  ),
                ),
            },
          ),
        ],
      ),
    );
  }

  Widget _row(String title, String sub, VoidCallback onTap) {
    return Pressable(
      onTap: onTap,
      child: Glass(
        blur: false,
        padding: const EdgeInsets.all(14),
        child: Row(children: [
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(title, maxLines: 1, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.titleSmall),
              if (sub.isNotEmpty) Text(sub, maxLines: 1, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.bodySmall),
            ]),
          ),
          const Icon(Icons.chevron_right_rounded, color: Brand.grey),
        ]),
      ),
    );
  }
}
