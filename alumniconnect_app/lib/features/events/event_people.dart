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

/// The people registered for your event, thirty at a time. You set each
/// person's status and, when people pay you directly, confirm payments.
class EventPeopleScreen extends StatefulWidget {
  const EventPeopleScreen({super.key, required this.slug});

  final String slug;

  @override
  State<EventPeopleScreen> createState() => _EventPeopleScreenState();
}

class _EventPeopleScreenState extends State<EventPeopleScreen> {
  final _q = TextEditingController();
  Timer? _wait;
  Map<String, dynamic>? _meta;
  late final Pager<Map<String, dynamic>> _pager = Pager((page) async {
    final data = await SessionScope.read(context).api
        .get('/events/${widget.slug}/people/', query: {'page': '$page', if (_q.text.trim().isNotEmpty) 'q': _q.text.trim()});
    if (mounted) setState(() => _meta = data);
    final rows = [for (final r in (data['registrations'] as List?) ?? const []) Map<String, dynamic>.from(r as Map)];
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

  Future<void> _edit(Map<String, dynamic> r) async {
    final meta = _meta ?? const {};
    final event = (meta['event'] as Map?)?.cast<String, dynamic>() ?? const {};
    final statuses = List<String>.from((meta['statuses'] as List?) ?? const []);
    final changed = await showModalBottomSheet<Map<String, dynamic>>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _PersonSheet(slug: widget.slug, reg: r, statuses: statuses, paysOrganiser: event['payment_mode'] == 'organiser'),
    );
    if (changed != null && mounted) _pager.change((rows) => rows[rows.indexOf(r)] = changed);
  }

  @override
  Widget build(BuildContext context) {
    final totals = (_meta?['totals'] as Map?)?.cast<String, dynamic>();
    final event = (_meta?['event'] as Map?)?.cast<String, dynamic>();
    final pad = Layout.page(context, top: 0, bottom: 0);
    return GlassScaffold(
      title: 'People registered',
      body: PagedList<Map<String, dynamic>>(
        pager: _pager,
        gap: 8,
        skeletonHeight: 64,
        errorTitle: 'Could not load registrations',
        header: [
          if (totals != null)
            Padding(
              padding: pad.copyWith(top: 10),
              child: Text(
                '${event?['title'] ?? ''}. ${totals['people']} going${((totals['paid'] as num?) ?? 0) > 0 ? ', ${tsh(totals['paid'])} paid' : ''}',
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ),
          Padding(
            padding: pad.copyWith(top: 10),
            child: SearchBox(
              controller: _q,
              hint: 'Name, member ID, phone or ticket',
              onChanged: (_) {
                _wait?.cancel();
                _wait = Timer(const Duration(milliseconds: 380), _pager.reload);
              },
            ),
          ),
        ],
        empty: Glass(
          child: EmptyState(icon: Icons.people_outline_rounded, title: _q.text.isEmpty ? 'No one has registered yet' : 'No one matches'),
        ),
        itemBuilder: (context, r, i) {
          final pay = '${r['payment_status'] ?? 'none'}';
          return Pressable(
            onTap: () => _edit(r),
            child: Glass(
              blur: false,
              padding: const EdgeInsets.all(12),
              child: Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('${r['name'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.titleSmall),
                        Text(
                          [
                            '${r['member_id'] ?? ''}'.isEmpty ? 'Guest' : '${r['member_id']}',
                            '${r['people']} place${r['people'] == 1 ? '' : 's'}',
                            'Ticket ${r['ticket_code'] ?? ''}',
                          ].join('. '),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 8),
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.end,
                    children: [
                      if ('${r['status'] ?? ''}'.isNotEmpty) StatusPill('${r['status']}', color: Brand.teal),
                      if (pay != 'none') ...[
                        const SizedBox(height: 4),
                        StatusPill(
                          '${tsh(r['amount'])} ${pay == 'paid'
                              ? 'paid'
                              : pay == 'failed'
                              ? 'failed'
                              : 'waiting'}',
                          color: pay == 'paid'
                              ? Brand.teal
                              : pay == 'failed'
                              ? Brand.red
                              : Brand.brass,
                        ),
                      ],
                    ],
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }
}

class _PersonSheet extends StatefulWidget {
  const _PersonSheet({required this.slug, required this.reg, required this.statuses, required this.paysOrganiser});

  final String slug;
  final Map<String, dynamic> reg;
  final List<String> statuses;
  final bool paysOrganiser;

  @override
  State<_PersonSheet> createState() => _PersonSheetState();
}

class _PersonSheetState extends State<_PersonSheet> {
  late String? _status = widget.statuses.contains(widget.reg['status']) ? '${widget.reg['status']}' : null;
  late bool _paid = widget.reg['payment_status'] == 'paid';

  Future<void> _save() async {
    if (_status == null) {
      toast(context, 'Choose a status.');
      return;
    }
    try {
      final data = await SessionScope.read(context).api
          .post('/events/${widget.slug}/people/', body: {'registration': widget.reg['id'], 'status': _status, 'paid': _paid});
      if (!mounted) return;
      toast(context, '${data['message'] ?? 'Saved.'}');
      Navigator.pop(context, Map<String, dynamic>.from((data['registration'] as Map?) ?? widget.reg));
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final r = widget.reg;
    final contact = ['${r['phone'] ?? ''}', '${r['email'] ?? ''}'].where((v) => v.isNotEmpty).join('. ');
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Glass(
          tint: .9,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text('${r['name'] ?? ''}', style: Theme.of(context).textTheme.titleLarge),
              if (contact.isNotEmpty) SelectableText(contact, style: Theme.of(context).textTheme.bodySmall),
              if ('${r['reference'] ?? ''}'.isNotEmpty) Text('Payment reference: ${r['reference']}', style: Theme.of(context).textTheme.bodySmall),
              const SizedBox(height: 14),
              DropdownButtonFormField<String>(
                initialValue: _status,
                isExpanded: true,
                decoration: const InputDecoration(labelText: 'Status'),
                items: [for (final s in widget.statuses) DropdownMenuItem(value: s, child: Text(s))],
                onChanged: (v) => setState(() => _status = v),
              ),
              if (widget.paysOrganiser && r['payment_status'] != 'paid')
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  value: _paid,
                  onChanged: (v) => setState(() => _paid = v),
                  title: Text('Payment of ${tsh(r['amount'])} received'),
                ),
              const SizedBox(height: 12),
              BusyButton(label: 'Save', onPressed: _save),
            ],
          ),
        ),
      ),
    );
  }
}
