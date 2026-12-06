import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/money.dart';
import '../../core/paging.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import 'job_form.dart';
import 'job_screen.dart';

/// Jobs on their own screen, opened from Me, home and notifications.
class JobsScreen extends StatelessWidget {
  const JobsScreen({super.key, this.filter = 'all'});

  final String filter;

  @override
  Widget build(BuildContext context) => GlassScaffold(title: 'Jobs', body: JobsView(filter: filter));
}

/// Jobs shared by members, as on the portal: by kind, saved, the ones you
/// applied to and your own posts, twenty at a time. Also the Jobs part of
/// the Careers tab.
class JobsView extends StatefulWidget {
  const JobsView({super.key, this.filter = 'all'});

  final String filter;

  @override
  State<JobsView> createState() => _JobsViewState();
}

class _JobsViewState extends State<JobsView> {
  final _q = TextEditingController();
  Timer? _wait;
  late String _f = widget.filter;
  List<(String, String)> _filters = const [('all', 'All'), ('saved', 'Saved'), ('applied', 'Applied'), ('mine', 'My posts')];
  bool _canPost = false;
  late final Pager<Map<String, dynamic>> _pager = Pager((page) async {
    final data = await SessionScope.read(context).api.get('/jobs/', query: {
      'f': _f,
      'page': '$page',
      if (_q.text.trim().isNotEmpty) 'q': _q.text.trim(),
    });
    if (mounted) {
      setState(() {
        _canPost = data['can_post'] == true;
        final f = [for (final x in (data['filters'] as List?) ?? const []) ('${(x as Map)['key']}', '${x['label']}')];
        if (f.isNotEmpty) _filters = f;
      });
    }
    final rows = [for (final j in (data['jobs'] as List?) ?? const []) Map<String, dynamic>.from(j as Map)];
    return (rows, data['has_more'] == true);
  }, saveAs: () => _q.text.trim().isEmpty ? 'jobs_$_f' : null);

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

  void _pick(String f) {
    if (f == _f) return;
    setState(() => _f = f);
    _pager.reload();
  }

  Future<void> _post() async {
    if (!_canPost) {
      final yes = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('Share jobs with members'),
          content: const Text('Turn on job posting to share jobs, see applicants and screen CVs. You can switch it off any time in Settings.'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Not now')),
            FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Turn on')),
          ],
        ),
      );
      if (yes != true || !mounted) return;
      try {
        await SessionScope.read(context).api.post('/settings/turn-on/jobs/');
        if (!mounted) return;
        setState(() => _canPost = true);
      } on ApiError catch (e) {
        if (mounted) toast(context, e.message);
        return;
      }
    }
    if (!mounted) return;
    final saved = await Navigator.of(context).push<bool>(GlassRoute(builder: (_) => const JobForm()));
    if (saved == true && mounted) {
      setState(() => _f = 'mine');
      await _pager.reload();
    }
  }

  Future<void> _open(Map<String, dynamic> j) async {
    await Navigator.of(context).push(GlassRoute(builder: (_) => JobScreen(id: j['id'] as int)));
    if (mounted) await _pager.reload();
  }

  @override
  Widget build(BuildContext context) {
    final pad = Layout.page(context, top: 0, bottom: 0);
    return PagedList<Map<String, dynamic>>(
        pager: _pager,
        skeletonHeight: 96,
        errorTitle: 'Could not load jobs',
        header: [
          Padding(
            padding: pad.copyWith(top: 10),
            child: SearchBox(
              controller: _q,
              hint: 'Title, workplace or place',
              onChanged: (_) {
                _wait?.cancel();
                _wait = Timer(const Duration(milliseconds: 380), _pager.reload);
              },
            ),
          ),
          Padding(
            padding: pad.copyWith(top: 10),
            child: Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [
                for (final (k, l) in _filters) FilterChipItem(label: l, on: _f == k, onTap: () => _pick(k)),
                ActionChip(
                  avatar: const Icon(Icons.add_rounded, size: 16, color: Brand.maroon),
                  label: const Text('Post a job'),
                  onPressed: _post,
                  visualDensity: VisualDensity.compact,
                  backgroundColor: Colors.white.withValues(alpha: .7),
                  side: const BorderSide(color: Brand.maroon),
                  labelStyle: const TextStyle(color: Brand.maroon, fontWeight: FontWeight.w600, fontSize: 12),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
                ),
              ],
            ),
          ),
        ],
        empty: Glass(
          child: EmptyState(
            icon: Icons.work_outline_rounded,
            title: switch (_f) {
              'saved' => 'No saved jobs',
              'applied' => 'No applications yet',
              'mine' => 'You have not posted a job',
              _ => _q.text.isEmpty ? 'No jobs right now' : 'No jobs match',
            },
            text: _f == 'mine' ? 'Share a role with members. They apply with their profile and CV.' : 'New jobs from members show here.',
          ),
        ),
        itemBuilder: (context, j, i) => Reveal(delay: Reveal.step(i % 20), offset: 10, child: JobCard(job: j, onTap: () => _open(j))),
    );
  }
}

class FilterChipItem extends StatelessWidget {
  const FilterChipItem({super.key, required this.label, required this.on, required this.onTap});

  final String label;
  final bool on;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return ChoiceChip(
      label: Text(label),
      selected: on,
      onSelected: (_) => onTap(),
      showCheckmark: false,
      selectedColor: Brand.maroon,
      backgroundColor: Colors.white.withValues(alpha: .7),
      side: BorderSide(color: on ? Brand.maroon : Colors.white),
      labelStyle: TextStyle(color: on ? Colors.white : Brand.ink, fontWeight: FontWeight.w600, fontSize: 12),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
      visualDensity: VisualDensity.compact,
    );
  }
}

class JobCard extends StatelessWidget {
  const JobCard({super.key, required this.job, required this.onTap});

  final Map<String, dynamic> job;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final j = job;
    final tt = Theme.of(context).textTheme;
    final logo = '${j['logo'] ?? ''}';
    final status = '${j['status'] ?? 'open'}';
    return Pressable(
      onTap: onTap,
      child: Glass(
        blur: false,
        padding: const EdgeInsets.all(12),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            ClipRRect(
              borderRadius: BorderRadius.circular(12),
              child: Container(
                width: 48,
                height: 48,
                color: Brand.cream,
                child: logo.isEmpty
                    ? const Icon(Icons.business_rounded, color: Brand.brass)
                    : Image.network(logo, fit: BoxFit.cover, cacheWidth: 150, errorBuilder: (_, _, _) => const Icon(Icons.business_rounded, color: Brand.brass)),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('${j['title'] ?? ''}', maxLines: 2, overflow: TextOverflow.ellipsis, style: tt.titleSmall),
                  Text([j['workplace'], j['location']].where((v) => '${v ?? ''}'.isNotEmpty).join('. '), maxLines: 1, overflow: TextOverflow.ellipsis, style: tt.bodySmall),
                  const SizedBox(height: 6),
                  Wrap(
                    spacing: 6,
                    runSpacing: 4,
                    children: [
                      StatusPill('${j['kind_label'] ?? ''}', color: Brand.teal),
                      StatusPill('${j['work_mode_label'] ?? ''}', color: Brand.muted),
                      if (j['saved'] == true) const StatusPill('Saved', color: Brand.brass),
                      if (status != 'open') StatusPill(status == 'closed' ? 'Closed' : 'Removed', color: Brand.red),
                      if (j['mine'] == true) StatusPill('${j['applicants'] ?? 0} applied', color: Brand.maroon),
                      if (j['closes_on'] != null) StatusPill('Closes ${dateLabel('${j['closes_on']}')}', color: Brand.muted),
                    ],
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
