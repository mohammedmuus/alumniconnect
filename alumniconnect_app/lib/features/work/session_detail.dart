import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/money.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../people/person_tap.dart';
import 'eventdesk_screen.dart';
import 'session_form.dart';

/// An interview or a programme you run: its times, who is invited and
/// who booked, with edit, cancel and reports. Programmes also invite the
/// people you mentor from here.
class SessionDetailScreen extends StatefulWidget {
  const SessionDetailScreen({super.key, required this.id, required this.programme, this.kinds = const []});

  final int id;
  final bool programme;
  final List<(String, String)> kinds;

  @override
  State<SessionDetailScreen> createState() => _SessionDetailScreenState();
}

class _SessionDetailScreenState extends State<SessionDetailScreen> {
  Map<String, dynamic>? _data;
  String? _error;

  String get _base => widget.programme ? '/mentorship/programmes/${widget.id}/' : '/hiring/interviews/${widget.id}/';

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final data = await SessionScope.read(context).api.get(_base);
      if (mounted) setState(() => _data = data);
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Map<String, dynamic> get _session => (_data?['session'] as Map?)?.cast<String, dynamic>() ?? const {};

  Future<bool> _ask(String title, String text, String yes) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(title),
        content: Text(text),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Keep')),
          FilledButton(style: FilledButton.styleFrom(backgroundColor: Brand.red), onPressed: () => Navigator.pop(context, true), child: Text(yes)),
        ],
      ),
    );
    return ok == true;
  }

  Future<void> _cancel() async {
    if (!await _ask('Cancel ${_session['title']}?', 'Everyone invited will be told.', 'Cancel it')) return;
    if (!mounted) return;
    try {
      final data = await SessionScope.read(context).api.post('${_base}cancel/');
      if (!mounted) return;
      toast(context, '${data['message'] ?? ''}');
      await _load();
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Future<void> _delete() async {
    if (!await _ask('Delete ${_session['title']}?', 'This cannot be undone.', 'Delete')) return;
    if (!mounted) return;
    try {
      final data = await SessionScope.read(context).api.delete(_base);
      if (!mounted) return;
      toast(context, '${data['message'] ?? ''}');
      Navigator.of(context).pop(true);
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Future<void> _edit() async {
    final s = _session;
    final job = (s['job'] as Map?)?.cast<String, dynamic>();
    final path = widget.programme ? '${_base}edit/' : '/hiring/jobs/${job?['id']}/interviews/${widget.id}/';
    final saved = await Navigator.of(context).push<Map<String, dynamic>>(GlassRoute(
      builder: (_) => SessionForm(
        path: path,
        session: s,
        kinds: widget.kinds,
        slots: [for (final x in (_data?['slots'] as List?) ?? const []) Map<String, dynamic>.from(x as Map)],
      ),
    ));
    if (saved != null && mounted) await _load();
  }

  Future<void> _invite() async {
    final candidates = [for (final c in (_data?['candidates'] as List?) ?? const []) Map<String, dynamic>.from(c as Map)];
    if (candidates.isEmpty) {
      toast(context, 'Everyone you mentor is already invited.');
      return;
    }
    final sent = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _InviteSheet(path: '${_base}invite/', people: candidates),
    );
    if (sent == true && mounted) await _load();
  }

  @override
  Widget build(BuildContext context) {
    final data = _data;
    final s = _session;
    final tt = Theme.of(context).textTheme;
    final reports = (data?['reports'] as Map?)?.cast<String, dynamic>();
    final cancelled = s['cancelled'] == true;
    return GlassScaffold(
      title: data == null ? (widget.programme ? 'Programme' : 'Interview') : '${s['title'] ?? ''}',
      actions: [
        if (reports != null) ReportMenu(reports: {'Report as PDF': '${reports['pdf']}', 'Report as Excel': '${reports['excel']}'}),
      ],
      body: data == null
          ? (_error != null
              ? EmptyState(icon: Icons.wifi_off_rounded, title: 'Could not load this', text: _error, action: 'Try again', onAction: _load)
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
                        Wrap(spacing: 6, children: [
                          StatusPill('${s['kind_label'] ?? ''}', color: Brand.teal),
                          StatusPill(s['mode'] == 'online' ? 'Online' : 'In person', color: Brand.muted),
                          if (cancelled) const StatusPill('Cancelled', color: Brand.red),
                        ]),
                        const SizedBox(height: 8),
                        Text('${s['title'] ?? ''}', style: tt.titleLarge),
                        if (s['job'] != null) Text('For ${(s['job'] as Map)['title']}', style: tt.bodySmall),
                        if ('${s['venue'] ?? ''}'.isNotEmpty) ...[const SizedBox(height: 6), Text('${s['venue']}')],
                        if ('${s['meeting_link'] ?? ''}'.isNotEmpty)
                          TextButton.icon(
                            style: TextButton.styleFrom(padding: EdgeInsets.zero),
                            onPressed: () => launchUrl(Uri.parse('${s['meeting_link']}'), mode: LaunchMode.externalApplication),
                            icon: const Icon(Icons.videocam_outlined, size: 18),
                            label: const Text('Open the meeting link'),
                          ),
                        if ('${s['notes'] ?? ''}'.isNotEmpty) ...[const SizedBox(height: 6), Text('${s['notes']}', style: tt.bodySmall)],
                      ],
                    ),
                  ),
                  const SizedBox(height: 12),
                  Text('Times', style: tt.titleMedium),
                  const SizedBox(height: 6),
                  for (final x in (data['slots'] as List?) ?? const [])
                    Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Glass(
                        blur: false,
                        padding: const EdgeInsets.all(12),
                        child: Row(children: [
                          const Icon(Icons.schedule_rounded, size: 18, color: Brand.maroon),
                          const SizedBox(width: 8),
                          Expanded(child: Text(whenLabel('${(x as Map)['starts_at']}'))),
                          Text('${x['taken'] ?? 0} of ${x['capacity']}', style: tt.bodySmall),
                        ]),
                      ),
                    ),
                  const SizedBox(height: 6),
                  Row(children: [
                    Expanded(child: Text('Invited', style: tt.titleMedium)),
                    if (widget.programme && !cancelled) TextButton.icon(onPressed: _invite, icon: const Icon(Icons.person_add_alt_1_rounded, size: 18), label: const Text('Invite')),
                  ]),
                  const SizedBox(height: 6),
                  if (((data['invites'] as List?) ?? const []).isEmpty)
                    Text(widget.programme ? 'Invite the people you mentor.' : 'Choose applicants on the board to invite them.', style: tt.bodySmall),
                  for (final i in (data['invites'] as List?) ?? const [])
                    Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Glass(
                        blur: false,
                        padding: const EdgeInsets.all(10),
                        child: Row(children: [
                          PersonAvatar(person: ((i as Map)['member'] as Map).cast<String, dynamic>(), size: 36),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                              Text('${(i['member'] as Map)['name']}', maxLines: 1, overflow: TextOverflow.ellipsis, style: tt.titleSmall),
                              if (i['slot'] != null) Text(whenLabel('${(i['slot'] as Map)['starts_at']}'), style: tt.bodySmall),
                            ]),
                          ),
                          StatusPill(_inviteLabel('${i['status']}'), color: i['status'] == 'accepted' ? Brand.teal : i['status'] == 'invited' ? Brand.brass : Brand.red),
                        ]),
                      ),
                    ),
                  const SizedBox(height: 12),
                  if (!cancelled) ...[
                    OutlinedButton.icon(onPressed: _edit, icon: const Icon(Icons.edit_outlined, size: 18), label: const Text('Edit')),
                    const SizedBox(height: 8),
                    OutlinedButton.icon(onPressed: _cancel, icon: const Icon(Icons.event_busy_outlined, size: 18, color: Brand.red), label: const Text('Cancel', style: TextStyle(color: Brand.red))),
                  ],
                  TextButton(onPressed: _delete, child: const Text('Delete', style: TextStyle(color: Brand.red))),
                ],
              ),
            ),
    );
  }
}

String _inviteLabel(String status) => switch (status) {
      'accepted' => 'Booked',
      'declined' => 'Declined',
      'cancelled' => 'Cancelled',
      _ => 'Waiting',
    };

class _InviteSheet extends StatefulWidget {
  const _InviteSheet({required this.path, required this.people});

  final String path;
  final List<Map<String, dynamic>> people;

  @override
  State<_InviteSheet> createState() => _InviteSheetState();
}

class _InviteSheetState extends State<_InviteSheet> {
  final _chosen = <String>{};
  final _message = TextEditingController();

  @override
  void dispose() {
    _message.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    if (_chosen.isEmpty) {
      toast(context, 'Choose at least one person.');
      return;
    }
    try {
      final data = await SessionScope.read(context).api.post(widget.path, body: {'ids': _chosen.toList(), 'message': _message.text.trim()});
      if (!mounted) return;
      toast(context, '${data['message'] ?? 'Sent.'}');
      Navigator.pop(context, true);
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Glass(
            tint: .9,
            child: ConstrainedBox(
              constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * .8),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text('Invite people you mentor', style: Theme.of(context).textTheme.titleLarge),
                  const SizedBox(height: 8),
                  Flexible(
                    child: ListView.builder(
                      shrinkWrap: true,
                      itemCount: widget.people.length,
                      itemBuilder: (context, i) {
                        final p = widget.people[i];
                        final id = '${p['id']}';
                        return CheckboxListTile(
                          contentPadding: EdgeInsets.zero,
                          value: _chosen.contains(id),
                          onChanged: (v) => setState(() => v == true ? _chosen.add(id) : _chosen.remove(id)),
                          title: Text('${p['name'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis),
                          subtitle: Text('${p['class_label'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis),
                        );
                      },
                    ),
                  ),
                  const SizedBox(height: 8),
                  TextField(
                    controller: _message,
                    minLines: 2,
                    maxLines: 4,
                    maxLength: 800,
                    textCapitalization: TextCapitalization.sentences,
                    decoration: const InputDecoration(labelText: 'Message (optional)', alignLabelWithHint: true),
                  ),
                  BusyButton(label: _chosen.isEmpty ? 'Send invitation' : 'Invite ${_chosen.length}', onPressed: _send),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
