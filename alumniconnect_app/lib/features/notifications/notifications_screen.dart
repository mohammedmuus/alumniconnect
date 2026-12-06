import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/format.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../approvals/approvals_screen.dart';
import '../feed/comments_screen.dart';
import '../feed/post_card.dart';
import '../events/event_screen.dart';
import '../events/ticket_screen.dart';
import '../jobs/job_screen.dart';
import '../jobs/jobs_screen.dart';
import '../mentoring/mentoring_tab.dart';
import '../messages/chat_screen.dart';
import '../work/hiring_board.dart';
import '../work/invites_screen.dart';
import '../work/session_detail.dart';
import '../work/tests_screen.dart';
import '../messages/messages_screen.dart';
import '../people/person_tap.dart';
import '../people/profile_screen.dart';
import '../messages/group_screens.dart';

const _kindIcons = {
  'connection': Icons.people_outline_rounded,
  'post': Icons.forum_outlined,
  'event': Icons.event_outlined,
  'job': Icons.work_outline_rounded,
  'mentoring': Icons.star_border_rounded,
  'message': Icons.chat_bubble_outline_rounded,
  'giving': Icons.volunteer_activism_outlined,
};

/// The bell: the same notes as the portal, newest first. Opening the list
/// marks them read. Tapping a note opens what it is about.
class NotificationsScreen extends StatefulWidget {
  const NotificationsScreen({super.key, required this.onOpenTab});

  final ValueChanged<int> onOpenTab;

  @override
  State<NotificationsScreen> createState() => _NotificationsScreenState();
}

class _NotificationsScreenState extends State<NotificationsScreen> {
  List<Map<String, dynamic>>? _notes;
  bool _more = false;
  bool _loadingMore = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  String _before = '';

  Future<void> _load() async {
    final api = SessionScope.read(context).api;
    try {
      final data = await api.get('/notifications/');
      if (!mounted) return;
      setState(() {
        _before = '${data['before'] ?? ''}';
        _notes = List<Map<String, dynamic>>.from((data['notifications'] as List?) ?? const []);
        _more = data['has_more'] == true;
        _error = null;
      });
      await api.post('/notifications/read/');
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _loadMore() async {
    final notes = _notes;
    if (notes == null || notes.isEmpty || _loadingMore) return;
    setState(() => _loadingMore = true);
    try {
      final data = await SessionScope.read(context).api.get('/notifications/', query: {'before': _before.isNotEmpty ? _before : '${notes.last['id']}'});
      if (!mounted) return;
      setState(() {
        _before = '${data['before'] ?? ''}';
        _notes = [...notes, ...List<Map<String, dynamic>>.from((data['notifications'] as List?) ?? const [])];
        _more = data['has_more'] == true;
      });
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    } finally {
      if (mounted) setState(() => _loadingMore = false);
    }
  }

  Future<void> _remove(Map<String, dynamic> n) async {
    final before = _notes;
    setState(() => _notes = before?.where((x) => x['id'] != n['id']).toList());
    try {
      // A grouped note removes every note in its group.
      final also = [
        for (final i in (n['ids'] as List?) ?? const [])
          if (i != n['id']) '$i',
      ];
      await SessionScope.read(context).api.post('/notifications/${n['id']}/', body: {'also': also});
    } on ApiError catch (e) {
      if (!mounted) return;
      setState(() => _notes = before);
      toast(context, e.message);
    }
  }

  Future<void> _clear() async {
    final yes = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: Colors.white.withValues(alpha: .95),
        title: const Text('Clear all notifications?'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Clear all')),
        ],
      ),
    );
    if (yes != true || !mounted) return;
    try {
      await SessionScope.read(context).api.post('/notifications/clear/');
      if (mounted) setState(() => _notes = const []);
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Future<void> _open(Map<String, dynamic> n) => openNote(context, n, widget.onOpenTab, fromList: true);

  @override
  Widget build(BuildContext context) {
    final notes = _notes;
    return GlassScaffold(
      title: 'Notifications',
      actions: [if (notes != null && notes.isNotEmpty) TextButton(onPressed: _clear, child: const Text('Clear all'))],
      body: notes == null
          ? (_error != null
                ? EmptyState(icon: Icons.wifi_off_rounded, title: 'Could not load notifications', text: _error, action: 'Try again', onAction: _load)
                : ListView(
                    padding: Layout.page(context, top: 14),
                    children: [for (var i = 0; i < 6; i++) const Padding(padding: EdgeInsets.only(bottom: 10), child: Skeleton(height: 64, radius: 18))],
                  ))
          : notes.isEmpty
          ? const EmptyState(icon: Icons.notifications_none_rounded, title: 'No notifications yet', text: 'Mentions, comments, invitations and news show here.')
          : RefreshIndicator(
              color: Brand.maroon,
              onRefresh: _load,
              child: ListView.builder(
                padding: Layout.page(context, top: 12, bottom: MediaQuery.paddingOf(context).bottom + 24),
                itemCount: notes.length + (_more ? 1 : 0),
                itemBuilder: (context, i) {
                  if (i == notes.length) {
                    WidgetsBinding.instance.addPostFrameCallback((_) => _loadMore());
                    return const Padding(
                      padding: EdgeInsets.all(16),
                      child: Center(child: SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))),
                    );
                  }
                  final n = notes[i];
                  final actor = (n['actor'] as Map?)?.cast<String, dynamic>();
                  final unread = n['read'] != true;
                  return Reveal(
                    delay: Reveal.step(i),
                    offset: 8,
                    child: Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Pressable(
                        onTap: () => _open(n),
                        scale: .985,
                        child: Glass(
                          blur: false,
                          radius: 18,
                          tint: unread ? .72 : .5,
                          padding: const EdgeInsets.all(12),
                          child: Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              actor != null
                                  ? PersonAvatar(person: actor, size: 40)
                                  : Container(
                                      width: 40,
                                      height: 40,
                                      decoration: BoxDecoration(color: Brand.maroon.withValues(alpha: .08), shape: BoxShape.circle),
                                      child: Icon(_kindIcons['${n['kind']}'] ?? Icons.notifications_none_rounded, size: 19, color: Brand.maroon),
                                    ),
                              const SizedBox(width: 12),
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      '${n['text'] ?? ''}',
                                      style: Theme.of(context).textTheme.bodyMedium?.copyWith(fontWeight: unread ? FontWeight.w600 : FontWeight.w400),
                                    ),
                                    const SizedBox(height: 3),
                                    Text(timeAgo('${n['created_at'] ?? ''}'), style: Theme.of(context).textTheme.bodySmall?.copyWith(fontSize: 11.5)),
                                  ],
                                ),
                              ),
                              if (unread)
                                Container(
                                  margin: const EdgeInsets.only(top: 6, left: 6),
                                  width: 8,
                                  height: 8,
                                  decoration: const BoxDecoration(color: Brand.maroon, shape: BoxShape.circle),
                                ),
                              SizedBox(
                                width: 32,
                                height: 32,
                                child: IconButton(
                                  padding: EdgeInsets.zero,
                                  tooltip: 'Remove',
                                  onPressed: () => _remove(n),
                                  icon: const Icon(Icons.close_rounded, size: 17, color: Brand.grey),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                  );
                },
              ),
            ),
    );
  }
}

/// One post on its own, for notes and shared links.
class PostScreen extends StatefulWidget {
  const PostScreen({super.key, required this.id, this.openComments = false});

  final String id;
  final bool openComments;

  @override
  State<PostScreen> createState() => _PostScreenState();
}

class _PostScreenState extends State<PostScreen> {
  Map<String, dynamic>? _post;
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final data = await SessionScope.read(context).api.get('/posts/${widget.id}/');
      if (!mounted) return;
      final post = Map<String, dynamic>.from(data['post'] as Map);
      setState(() => _post = post);
      if (widget.openComments) {
        await Navigator.of(context).push(GlassRoute(builder: (_) => CommentsScreen(post: post)));
      }
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final post = _post;
    return GlassScaffold(
      title: 'Post',
      body: post == null
          ? (_error != null
                ? EmptyState(icon: Icons.forum_outlined, title: 'Could not open this post', text: _error)
                : Padding(padding: Layout.page(context, top: 14), child: const Skeleton(height: 220, radius: 22)))
          : ListView(
              padding: Layout.page(context, top: 14),
              children: [PostCard(post: post, onRemoved: () => Navigator.of(context).pop())],
            ),
    );
  }
}

/// Opens the screen a notification points to. From the list, switching
/// tab first closes the list.
Future<void> openNote(BuildContext context, Map<String, dynamic> n, ValueChanged<int> onOpenTab, {bool fromList = false}) async {
  final target = (n['target'] as Map?)?.cast<String, dynamic>() ?? const {};
  final screen = '${target['screen'] ?? ''}';
  final id = '${target['id'] ?? ''}';
  final nav = Navigator.of(context);
  switch (screen) {
    case 'post':
      await nav.push(
        GlassRoute(
          builder: (_) => PostScreen(id: id, openComments: '${target['extra'] ?? ''}'.isNotEmpty),
        ),
      );
    case 'member':
      await nav.push(GlassRoute(builder: (_) => ProfileScreen(id: id)));
    case 'network':
      if (fromList) nav.pop();
      onOpenTab(2);
    case 'event':
      await nav.push(GlassRoute(builder: (_) => EventScreen(slug: id)));
    case 'ticket':
      await nav.push(GlassRoute(builder: (_) => TicketScreen(slug: id)));
    case 'events':
      if (fromList) nav.pop();
      onOpenTab(1);
    case 'job':
      await nav.push(GlassRoute(builder: (_) => JobScreen(id: int.tryParse(id) ?? 0)));
    case 'jobs':
      await nav.push(GlassRoute(builder: (_) => const JobsScreen()));
    case 'approvals':
      await nav.push(GlassRoute(builder: (_) => const ApprovalsScreen()));
    case 'hiring_board':
      await nav.push(GlassRoute(builder: (_) => HiringBoardScreen(jobId: int.tryParse(id) ?? 0)));
    case 'interview':
      await nav.push(GlassRoute(builder: (_) => SessionDetailScreen(id: int.tryParse(id) ?? 0, programme: false)));
    case 'programme':
      await nav.push(GlassRoute(builder: (_) => SessionDetailScreen(id: int.tryParse(id) ?? 0, programme: true)));
    case 'hiring_test':
      await nav.push(GlassRoute(builder: (_) => TestDetailScreen(id: int.tryParse(id) ?? 0)));
    case 'invite':
      await nav.push(GlassRoute(builder: (_) => InviteScreen(id: int.tryParse(id) ?? 0)));
    case 'invites':
      await nav.push(GlassRoute(builder: (_) => const InvitesScreen()));
    case 'test':
      await nav.push(GlassRoute(builder: (_) => TakeTestScreen(id: int.tryParse(id) ?? 0)));
    case 'chat':
      await nav.push(GlassRoute(builder: (_) => id.isEmpty ? const MessagesScreen() : ChatScreen(person: {'id': id})));
    case 'group':
      await nav.push(GlassRoute(builder: (_) => ChatScreen(person: {'id': id}, group: true)));
    case 'group_join':
      final g = await nav.push<Map<String, dynamic>>(GlassRoute(builder: (_) => JoinGroupScreen(code: id)));
      if (g != null) await nav.push(GlassRoute(builder: (_) => ChatScreen(person: {'id': g['id'], 'name': g['name']}, group: true)));
    case 'mentoring':
      if (fromList) nav.pop();
      careersView.value = 'requests';
      onOpenTab(3);
    default:
      final actor = (n['actor'] as Map?)?.cast<String, dynamic>();
      if (actor != null) {
        await nav.push(GlassRoute(builder: (_) => ProfileScreen(id: '${actor['id']}')));
      }
  }
}
