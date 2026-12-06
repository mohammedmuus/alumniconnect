import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/links.dart';
import '../../core/money.dart';
import '../../core/paging.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../events/event_people.dart';
import '../events/event_screen.dart';
import '../events/events_tab.dart';

/// Event desk: the events you organise with registrations and money, and
/// branded reports to download.
class EventDeskScreen extends StatefulWidget {
  const EventDeskScreen({super.key});

  @override
  State<EventDeskScreen> createState() => _EventDeskScreenState();
}

class _EventDeskScreenState extends State<EventDeskScreen> {
  Map<String, dynamic>? _meta;
  String _q = '';
  late final Pager<Map<String, dynamic>> _pager = Pager((page) async {
    final data = await SessionScope.read(context).api.get('/event-management/', query: {'page': '$page', if (_q.isNotEmpty) 'q': _q});
    if (mounted) setState(() => _meta = data);
    final rows = [for (final r in (data['events'] as List?) ?? const []) Map<String, dynamic>.from(r as Map)];
    return (rows, data['has_more'] == true);
  });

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

  @override
  Widget build(BuildContext context) {
    final totals = (_meta?['totals'] as Map?)?.cast<String, dynamic>();
    final reports = (_meta?['reports'] as Map?)?.cast<String, dynamic>();
    final pad = Layout.page(context, top: 0, bottom: 0);
    return GlassScaffold(
      title: 'Event desk',
      actions: [
        if (reports != null)
          ReportMenu(reports: {'Report as PDF': '${reports['pdf']}', 'Report as Excel': '${reports['excel']}'}),
      ],
      body: PagedList<Map<String, dynamic>>(
        pager: _pager,
        skeletonHeight: 92,
        errorTitle: 'Could not load your events',
        header: [
          if (totals != null)
            Padding(
              padding: pad.copyWith(top: 12),
              child: StatGrid(stats: [
                ('Events', '${totals['events']}'),
                ('Upcoming', '${totals['upcoming']}'),
                ('People', '${totals['people']}'),
                ('Paid', tsh(totals['paid'])),
              ]),
            ),
          Padding(
            padding: pad.copyWith(top: 10),
            child: ListSearch(
              hint: 'Search your events',
              initial: _q,
              onSearch: (q) {
                _q = q;
                _pager.reload();
              },
            ),
          ),
        ],
        empty: Glass(
          child: EmptyState(icon: Icons.flag_outlined, title: _q.isEmpty ? 'No events yet' : 'No events match', text: _q.isEmpty ? 'Events you create show here with their registrations.' : null),
        ),
        itemBuilder: (context, e, i) => Column(
          children: [
            EventCard(
              event: e,
              showStatus: true,
              onTap: () => Navigator.of(context).push(GlassRoute(builder: (_) => EventDeskEventScreen(slug: '${e['slug']}'))),
            ),
            if (((e['waiting'] as num?) ?? 0) > 0)
              Padding(
                padding: const EdgeInsets.only(top: 4, left: 8),
                child: Align(alignment: Alignment.centerLeft, child: Text('${tsh(e['waiting'])} waiting', style: const TextStyle(fontSize: 12, color: Brand.brass))),
              ),
          ],
        ),
      ),
    );
  }
}

/// One event's numbers: places taken, money in and owed, people by status.
class EventDeskEventScreen extends StatefulWidget {
  const EventDeskEventScreen({super.key, required this.slug});

  final String slug;

  @override
  State<EventDeskEventScreen> createState() => _EventDeskEventScreenState();
}

class _EventDeskEventScreenState extends State<EventDeskEventScreen> {
  Map<String, dynamic>? _data;
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final data = await SessionScope.read(context).api.get('/event-management/${widget.slug}/');
      if (mounted) setState(() => _data = data);
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final data = _data;
    final e = (data?['event'] as Map?)?.cast<String, dynamic>() ?? const {};
    final s = (data?['summary'] as Map?)?.cast<String, dynamic>() ?? const {};
    final reports = (data?['reports'] as Map?)?.cast<String, dynamic>() ?? const {};
    final tt = Theme.of(context).textTheme;
    return GlassScaffold(
      title: data == null ? 'Event' : '${e['title'] ?? ''}',
      actions: [
        if (reports.isNotEmpty)
          ReportMenu(reports: {
            if (reports['people_pdf'] != null) 'People as PDF': '${reports['people_pdf']}',
            if (reports['people_excel'] != null) 'People as Excel': '${reports['people_excel']}',
            if (reports['payments_pdf'] != null) 'Payments as PDF': '${reports['payments_pdf']}',
            if (reports['payments_excel'] != null) 'Payments as Excel': '${reports['payments_excel']}',
          }),
      ],
      body: data == null
          ? (_error != null
              ? EmptyState(icon: Icons.wifi_off_rounded, title: 'Could not load the event', text: _error, action: 'Try again', onAction: _load)
              : const Center(child: CircularProgressIndicator(strokeWidth: 2)))
          : RefreshIndicator(
              color: Brand.maroon,
              onRefresh: _load,
              child: ListView(
                padding: Layout.page(context, top: 12, bottom: MediaQuery.paddingOf(context).bottom + 24),
                children: [
                  StatGrid(stats: [
                    ('Registrations', '${s['regs'] ?? 0}'),
                    ('People', '${s['people'] ?? 0}${s['fill'] != null ? ' (${s['fill']}%)' : ''}'),
                    if (((s['expected'] as num?) ?? 0) > 0) ...[
                      ('Paid', '${tsh(s['paid'])} (${s['collected_pct']}%)'),
                      ('Waiting', tsh(s['owed'])),
                    ],
                  ]),
                  const SizedBox(height: 12),
                  Glass(
                    blur: false,
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('By status', style: tt.titleSmall),
                        const SizedBox(height: 6),
                        if (((s['by_status'] as List?) ?? const []).isEmpty) Text('No registrations yet.', style: tt.bodySmall),
                        for (final row in (s['by_status'] as List?) ?? const [])
                          Padding(
                            padding: const EdgeInsets.symmetric(vertical: 4),
                            child: Row(children: [
                              Expanded(child: Text('${(row as Map)['status']}')),
                              Text('${row['people']} ${row['people'] == 1 ? 'person' : 'people'}', style: tt.bodySmall),
                            ]),
                          ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 12),
                  FilledButton.icon(
                    onPressed: () => Navigator.of(context).push(GlassRoute(builder: (_) => EventPeopleScreen(slug: widget.slug))),
                    icon: const Icon(Icons.people_outline_rounded, size: 18),
                    label: const Text('People registered'),
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton.icon(
                    onPressed: () => Navigator.of(context).push(GlassRoute(builder: (_) => EventScreen(slug: widget.slug))),
                    icon: const Icon(Icons.event_outlined, size: 18),
                    label: const Text('Open the event'),
                  ),
                ],
              ),
            ),
    );
  }
}

/// Small number tiles that wrap to fit the width.
class StatGrid extends StatelessWidget {
  const StatGrid({super.key, required this.stats});

  final List<(String, String)> stats;

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(builder: (context, box) {
      const gap = 10.0;
      final columns = box.maxWidth < 330 ? 1 : 2;
      final width = (box.maxWidth - gap * (columns - 1)) / columns;
      return Wrap(
        spacing: gap,
        runSpacing: gap,
        children: [
          for (final (label, value) in stats)
            SizedBox(
              width: width,
              child: Glass(
                blur: false,
                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(label, style: Theme.of(context).textTheme.bodySmall),
                    const SizedBox(height: 2),
                    FittedBox(fit: BoxFit.scaleDown, alignment: Alignment.centerLeft, child: Text(value, style: const TextStyle(fontFamily: 'Marcellus', fontSize: 20))),
                  ],
                ),
              ),
            ),
        ],
      );
    });
  }
}

/// A download button that offers the branded reports by name.
class ReportMenu extends StatelessWidget {
  const ReportMenu({super.key, required this.reports});

  final Map<String, String> reports;

  @override
  Widget build(BuildContext context) {
    return PopupMenuButton<String>(
      tooltip: 'Download',
      icon: const Icon(Icons.download_rounded, color: Brand.maroon),
      onSelected: (path) => openPortalFile(context, path),
      itemBuilder: (_) => [for (final r in reports.entries) PopupMenuItem(value: r.value, child: Text(r.key))],
    );
  }
}
