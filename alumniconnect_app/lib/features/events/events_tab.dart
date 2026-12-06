import 'package:material_ui/material_ui.dart';

import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/money.dart';
import '../../core/paging.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import 'event_form.dart';
import 'event_screen.dart';

/// Events, as on the portal: upcoming, the ones you are going to, past
/// events and the events you created, twenty at a time.
class EventsTab extends StatefulWidget {
  const EventsTab({super.key});

  @override
  State<EventsTab> createState() => _EventsTabState();
}

class _EventsTabState extends State<EventsTab> {
  static const _tabs = [('upcoming', 'Upcoming'), ('going', 'Going'), ('past', 'Past'), ('mine', 'Mine')];
  String _tab = 'upcoming';
  String _q = '';
  late final Map<String, Pager<Map<String, dynamic>>> _pagers = {
    for (final (key, _) in _tabs)
      key: Pager((page) async {
        final data = await SessionScope.read(context).api.get('/events/', query: {'tab': key, 'page': '$page', if (_q.isNotEmpty) 'q': _q});
        final rows = [for (final e in (data['events'] as List?) ?? const []) Map<String, dynamic>.from(e as Map)];
        return (rows, data['has_more'] == true);
      }, saveAs: () => _q.isEmpty ? 'events_$key' : null),
  };

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _pagers[_tab]!.reload());
  }

  @override
  void dispose() {
    for (final p in _pagers.values) {
      p.dispose();
    }
    super.dispose();
  }

  void _show(String tab) {
    setState(() => _tab = tab);
    final p = _pagers[tab]!;
    if (p.items == null && !p.busy) p.reload();
  }

  Future<void> _open(Map<String, dynamic> e) async {
    await Navigator.of(context).push(GlassRoute(builder: (_) => EventScreen(slug: '${e['slug']}')));
    if (mounted) await _pagers[_tab]!.reload();
  }

  Future<void> _create() async {
    final saved = await Navigator.of(context).push<bool>(GlassRoute(builder: (_) => const EventForm()));
    if (saved == true && mounted) _show('mine');
    if (saved == true && mounted) await _pagers['mine']!.reload();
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
              children: [
                Expanded(child: Text('Events', style: Theme.of(context).textTheme.headlineMedium)),
                FilledButton.icon(
                  onPressed: _create,
                  icon: const Icon(Icons.add_rounded, size: 18),
                  label: const Text('Create'),
                  style: FilledButton.styleFrom(minimumSize: const Size(0, 38), padding: const EdgeInsets.symmetric(horizontal: 14)),
                ),
              ],
            ),
          ),
          Padding(
            padding: pad.copyWith(top: 12, bottom: 4),
            child: Segments(value: _tab, onChanged: _show, items: [for (final (k, l) in _tabs) (k, l, 0)]),
          ),
          Expanded(
            child: AnimatedSwitcher(
              duration: const Duration(milliseconds: 240),
              child: PagedList<Map<String, dynamic>>(
                key: ValueKey(_tab),
                pager: _pagers[_tab]!,
                skeletonHeight: 92,
                errorTitle: 'Could not load events',
                header: [
                  Padding(
                    padding: pad.copyWith(top: 10),
                    child: ListSearch(
                      hint: 'Search events',
                      initial: _q,
                      onSearch: (q) {
                        _q = q;
                        for (final p in _pagers.values) {
                          if (p != _pagers[_tab]) p.clear();
                        }
                        _pagers[_tab]!.reload();
                      },
                    ),
                  ),
                ],
                empty: Glass(
                  child: EmptyState(
                    icon: Icons.event_outlined,
                    title: _q.isNotEmpty
                        ? 'No events match'
                        : switch (_tab) {
                            'going' => 'No tickets yet',
                            'past' => 'No past events',
                            'mine' => 'You have not created an event',
                            _ => 'No events coming up',
                          },
                    text: _tab == 'mine' ? 'Create a reunion, a dinner or a career talk for your classmates.' : 'New events will show here.',
                    action: _tab == 'mine' ? 'Create event' : null,
                    onAction: _tab == 'mine' ? _create : null,
                  ),
                ),
                itemBuilder: (context, e, i) => Reveal(
                  delay: Reveal.step(i % 20),
                  offset: 10,
                  child: EventCard(event: e, showStatus: _tab == 'mine', onTap: () => _open(e)),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

Color eventColour(String key) => switch (key) {
  'teal' => Brand.teal,
  'brass' => Brand.brass,
  _ => Brand.maroon,
};

String eventStatusLabel(String status) => switch (status) {
  'pending' => 'Waiting to open',
  'rejected' => 'Needs a change',
  'cancelled' => 'Cancelled',
  _ => 'Live',
};

class EventCard extends StatelessWidget {
  const EventCard({super.key, required this.event, required this.onTap, this.showStatus = false});

  final Map<String, dynamic> event;
  final VoidCallback onTap;
  final bool showStatus;

  @override
  Widget build(BuildContext context) {
    final e = event;
    final tt = Theme.of(context).textTheme;
    final colour = eventColour('${e['colour'] ?? ''}');
    final fee = (e['fee'] as num?) ?? 0;
    final status = '${e['status'] ?? 'published'}';
    return Pressable(
      onTap: onTap,
      child: Glass(
        blur: false,
        padding: const EdgeInsets.all(12),
        child: Row(
          children: [
            Container(
              width: 54,
              height: 60,
              decoration: BoxDecoration(color: colour.withValues(alpha: .1), borderRadius: BorderRadius.circular(14)),
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Text(
                    monthShort('${e['starts_at']}'),
                    style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: colour, letterSpacing: .6),
                  ),
                  Text(
                    dayNumber('${e['starts_at']}'),
                    style: TextStyle(fontFamily: 'Marcellus', fontSize: 22, color: colour),
                  ),
                ],
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if ('${e['type'] ?? ''}'.isNotEmpty)
                    Text(
                      '${e['type']}'.toUpperCase(),
                      maxLines: 1,
                      style: TextStyle(fontSize: 10.5, letterSpacing: .6, fontWeight: FontWeight.w700, color: colour),
                    ),
                  Text('${e['title'] ?? ''}', maxLines: 2, overflow: TextOverflow.ellipsis, style: tt.titleSmall),
                  const SizedBox(height: 2),
                  Text(
                    [whenLabel('${e['starts_at']}'), '${e['place'] ?? ''}'].where((v) => v.isNotEmpty).join('. '),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: tt.bodySmall,
                  ),
                  const SizedBox(height: 4),
                  Wrap(
                    spacing: 6,
                    runSpacing: 4,
                    children: [
                      StatusPill(fee > 0 ? tsh(fee) : 'No charge', color: fee > 0 ? Brand.brass : Brand.teal),
                      if (((e['going'] as num?) ?? 0) > 0) StatusPill('${e['going']} going', color: Brand.muted),
                      if (showStatus && status != 'published')
                        StatusPill(eventStatusLabel(status), color: status == 'cancelled' || status == 'rejected' ? Brand.red : Brand.brass),
                    ],
                  ),
                ],
              ),
            ),
            const Icon(Icons.chevron_right_rounded, color: Brand.grey),
          ],
        ),
      ),
    );
  }
}
