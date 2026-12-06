import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/api.dart';
import '../../core/format.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/paging.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../people/person_tap.dart';
import '../people/profile_screen.dart';

/// Class representatives approve classmates who joined from their batch.
/// One yes is enough.
class ApprovalsScreen extends StatefulWidget {
  const ApprovalsScreen({super.key});

  @override
  State<ApprovalsScreen> createState() => _ApprovalsScreenState();
}

class _ApprovalsScreenState extends State<ApprovalsScreen> {
  final Set<String> _busy = {};

  late final Pager<Map<String, dynamic>> _pager = Pager((page) async {
    final data = await SessionScope.read(context).api.get('/approvals/', query: {'page': '$page'});
    final rows = [for (final r in (data['members'] as List?) ?? const []) Map<String, dynamic>.from(r as Map)];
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

  Future<void> _approve(Map<String, dynamic> m) async {
    final id = '${m['id']}';
    setState(() => _busy.add(id));
    try {
      final data = await SessionScope.read(context).api.post('/approvals/$id/approve/');
      if (!mounted) return;
      toast(context, '${data['message'] ?? 'Approved.'}');
      await _pager.reload();
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    } finally {
      if (mounted) setState(() => _busy.remove(id));
    }
  }

  @override
  Widget build(BuildContext context) {
    final pad = Layout.page(context, top: 0, bottom: 0);
    return GlassScaffold(
      title: 'Approve classmates',
      body: PagedList<Map<String, dynamic>>(
        pager: _pager,
        gap: 10,
        skeletonHeight: 76,
        errorTitle: 'Could not load who is waiting',
        header: [
          Padding(
            padding: pad.copyWith(top: 10),
            child: Text(
              'These members joined from a class you represent. Approve the ones you know studied with you. If you are not sure, leave them and an alumni admin will check.',
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ),
        ],
        empty: const Glass(
          child: EmptyState(icon: Icons.verified_outlined, title: 'Nobody is waiting', text: 'When someone from your class joins, they show here.'),
        ),
        itemBuilder: (context, m, i) => Glass(
          blur: false,
          padding: const EdgeInsets.all(12),
          child: Row(
            children: [
              GestureDetector(
                onTap: () => Navigator.of(context).push(GlassRoute(builder: (_) => ProfileScreen(id: '${m['id']}'))),
                child: PersonAvatar(person: m, size: 44),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      '${m['name'] ?? ''}',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontWeight: FontWeight.w600),
                    ),
                    Text(
                      '${m['class_label'] ?? ''}',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontSize: 12, color: Brand.teal),
                    ),
                    Text('Joined ${timeAgo('${m['joined'] ?? ''}')}', style: const TextStyle(fontSize: 11.5, color: Brand.grey)),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              FilledButton(
                onPressed: _busy.contains('${m['id']}') ? null : () => _approve(m),
                style: FilledButton.styleFrom(visualDensity: VisualDensity.compact),
                child: Text(_busy.contains('${m['id']}') ? 'Please wait' : 'Yes, I know them'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Shown once each time the app opens while the member waits for approval.
/// After seven days it lists the class representatives to ask instead.
Future<void> showWaitingNotice(BuildContext context, Map<String, dynamic> approval) async {
  final long = approval['long_wait'] == true;
  final reps = [for (final r in (approval['reps'] as List?) ?? const []) Map<String, dynamic>.from(r as Map)];
  final admin = (approval['admin'] as Map?)?.cast<String, dynamic>() ?? const {};
  await showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    backgroundColor: Colors.transparent,
    builder: (context) => SafeArea(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: ConstrainedBox(
          constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * .8, maxWidth: 560),
          child: Glass(
            padding: const EdgeInsets.fromLTRB(18, 16, 18, 12),
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(long ? 'Still waiting for approval' : 'Welcome to Alumni Connect', style: Theme.of(context).textTheme.titleMedium),
                  const SizedBox(height: 8),
                  if (!long) ...[
                    const Text('Your class representatives or the alumni admins will approve you soon.'),
                    const SizedBox(height: 6),
                    const Text(
                      'Until then you can view everything and like posts. Posting, comments, messages, connections, events, jobs and mentoring open once you are approved.',
                    ),
                  ] else ...[
                    const Text('A class representative or an alumni admin has not approved you yet. Ask them to approve you so you can take part.'),
                    const SizedBox(height: 10),
                    for (final r in reps)
                      ListTile(
                        contentPadding: EdgeInsets.zero,
                        leading: PersonAvatar(person: r, size: 40),
                        title: Text('${r['name'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis),
                        subtitle: Text('Class representative, ${r['class_label'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis),
                        onTap: () => Navigator.of(context).push(GlassRoute(builder: (_) => ProfileScreen(id: '${r['id']}'))),
                      ),
                    if (reps.isEmpty) const Text('Your class has no representative on Alumni Connect yet.', style: TextStyle(color: Brand.muted)),
                    if (reps.isNotEmpty) ...[
                      const SizedBox(height: 6),
                      BusyButton(
                        label: 'Ask them to approve me',
                        icon: Icons.notifications_active_outlined,
                        onPressed: () async {
                          try {
                            final data = await SessionScope.read(context).api.post('/me/approval/ask/');
                            if (context.mounted) toast(context, '${data['message'] ?? ''}');
                          } on ApiError catch (e) {
                            if (context.mounted) toast(context, e.message);
                          }
                        },
                      ),
                    ],
                    const SizedBox(height: 12),
                    const Text('Or contact the alumni admins, who can approve anyone:', style: TextStyle(fontSize: 13)),
                    Wrap(
                      spacing: 6,
                      children: [
                        if ('${admin['email'] ?? ''}'.isNotEmpty)
                          TextButton.icon(
                            onPressed: () => launchUrl(Uri(scheme: 'mailto', path: '${admin['email']}')),
                            icon: const Icon(Icons.mail_outline_rounded, size: 18),
                            label: Text('${admin['email']}'),
                          ),
                        if ('${admin['phone'] ?? ''}'.isNotEmpty)
                          TextButton.icon(
                            onPressed: () => launchUrl(Uri(scheme: 'tel', path: '${admin['phone']}')),
                            icon: const Icon(Icons.call_outlined, size: 18),
                            label: Text('${admin['phone']}'),
                          ),
                      ],
                    ),
                  ],
                  Align(
                    alignment: Alignment.centerRight,
                    child: TextButton(onPressed: () => Navigator.pop(context), child: const Text('OK')),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    ),
  );
}
