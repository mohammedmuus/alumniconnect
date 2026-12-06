import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/paging.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';

/// Asks before blocking a member. Returns true when they were blocked.
Future<bool> blockMember(BuildContext context, Map<String, dynamic> person) async {
  final name = '${person['first_name'] ?? 'this member'}';
  final yes = await showDialog<bool>(
    context: context,
    builder: (dialog) => AlertDialog(
      title: Text('Block $name?'),
      content: const Text(
          "You will not see each other's profiles or posts, and neither of you can send messages or invitations. Your connection ends. You can unblock later in More."),
      actions: [
        TextButton(onPressed: () => Navigator.pop(dialog, false), child: const Text('Cancel')),
        FilledButton(style: FilledButton.styleFrom(backgroundColor: Brand.red), onPressed: () => Navigator.pop(dialog, true), child: const Text('Block')),
      ],
    ),
  );
  if (yes != true || !context.mounted) return false;
  try {
    final data = await SessionScope.read(context).api.post('/members/${person['id']}/block/', body: {'block': true});
    if (context.mounted) toast(context, '${data['message'] ?? 'Blocked.'}');
    HapticFeedback.mediumImpact();
    return true;
  } on ApiError catch (e) {
    if (context.mounted) toast(context, e.message);
    return false;
  }
}

/// The report form, in a sheet. Returns true when the member was also blocked.
Future<bool> reportMember(BuildContext context, Map<String, dynamic> person) async {
  final blocked = await showModalBottomSheet<bool>(
    context: context,
    isScrollControlled: true,
    backgroundColor: Colors.transparent,
    builder: (_) => _ReportSheet(person: person),
  );
  return blocked == true;
}

class _ReportSheet extends StatefulWidget {
  const _ReportSheet({required this.person});

  final Map<String, dynamic> person;

  @override
  State<_ReportSheet> createState() => _ReportSheetState();
}

class _ReportSheetState extends State<_ReportSheet> {
  static const _reasons = [
    ('harassment', 'Harassment or bullying'),
    ('spam', 'Spam or scams'),
    ('fake', 'Fake profile or pretending to be someone'),
    ('hate', 'Hate or threats'),
    ('sexual', 'Sexual or inappropriate content'),
    ('other', 'Something else'),
  ];

  final _note = TextEditingController();
  String? _reason;
  bool _block = false;
  bool _busy = false;

  @override
  void dispose() {
    _note.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    if (_reason == null) {
      toast(context, 'Choose what is wrong.');
      return;
    }
    setState(() => _busy = true);
    try {
      final data = await SessionScope.read(context).api.post('/members/${widget.person['id']}/report/', body: {
        'reason': _reason,
        'note': _note.text.trim(),
        'block': _block,
      });
      if (!mounted) return;
      toast(context, '${data['message'] ?? 'Thanks for telling us.'}');
      Navigator.pop(context, _block);
    } on ApiError catch (e) {
      if (mounted) {
        setState(() => _busy = false);
        toast(context, e.message);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final name = '${widget.person['first_name'] ?? 'this member'}';
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Glass(
            tint: .9,
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 12),
            child: SingleChildScrollView(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text('Report $name', style: Theme.of(context).textTheme.titleMedium),
                  const SizedBox(height: 4),
                  Text('The team reads every report. $name is not told who sent it.', style: const TextStyle(fontSize: 13, color: Brand.muted)),
                  const SizedBox(height: 8),
                  RadioGroup<String>(
                    groupValue: _reason,
                    onChanged: (v) => setState(() => _reason = v),
                    child: Column(
                      children: [
                        for (final (key, label) in _reasons)
                          RadioListTile<String>(value: key, dense: true, contentPadding: EdgeInsets.zero, title: Text(label)),
                      ],
                    ),
                  ),
                  TextField(
                    controller: _note,
                    maxLength: 600,
                    minLines: 2,
                    maxLines: 4,
                    decoration: const InputDecoration(labelText: 'Anything else we should know', counterText: ''),
                  ),
                  CheckboxListTile(
                    value: _block,
                    onChanged: (v) => setState(() => _block = v ?? false),
                    contentPadding: EdgeInsets.zero,
                    controlAffinity: ListTileControlAffinity.leading,
                    title: Text('Also block $name'),
                  ),
                  Row(
                    children: [
                      const Spacer(),
                      TextButton(onPressed: _busy ? null : () => Navigator.pop(context, false), child: const Text('Cancel')),
                      const SizedBox(width: 8),
                      FilledButton(onPressed: _busy ? null : _send, child: Text(_busy ? 'Please wait' : 'Send report')),
                    ],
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

/// People the member blocked, a page at a time, with Unblock on each.
class BlockedScreen extends StatefulWidget {
  const BlockedScreen({super.key});

  @override
  State<BlockedScreen> createState() => _BlockedScreenState();
}

class _BlockedScreenState extends State<BlockedScreen> {
  late final Pager<Map<String, dynamic>> _pager = Pager((page) async {
    final data = await SessionScope.read(context).api.get('/me/blocked/', query: {'page': '$page'});
    return ([for (final p in (data['people'] as List?) ?? const []) Map<String, dynamic>.from(p as Map)], data['has_more'] == true);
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

  Future<void> _unblock(Map<String, dynamic> p) async {
    try {
      final data = await SessionScope.read(context).api.post('/members/${p['id']}/block/', body: {'block': false});
      if (!mounted) return;
      toast(context, '${data['message'] ?? 'Unblocked.'}');
      _pager.change((rows) => rows.removeWhere((r) => r['id'] == p['id']));
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    return GlassScaffold(
      title: 'Blocked members',
      body: PagedList<Map<String, dynamic>>(
        pager: _pager,
        gap: 8,
        skeletonHeight: 64,
        errorTitle: 'Could not load blocked members',
        empty: const Glass(
          child: EmptyState(icon: Icons.block_rounded, title: 'Nobody is blocked', text: 'People you block cannot see your profile or posts, message you or invite you.'),
        ),
        itemBuilder: (context, p, i) => Glass(
          padding: const EdgeInsets.fromLTRB(12, 10, 8, 10),
          child: Row(
            children: [
              Avatar(photo: '${p['photo'] ?? ''}', initials: '${p['initials'] ?? ''}', size: 40),
              const SizedBox(width: 12),
              Expanded(child: Text('${p['name'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontWeight: FontWeight.w600))),
              TextButton(onPressed: () => _unblock(p), child: const Text('Unblock')),
            ],
          ),
        ),
      ),
    );
  }
}
