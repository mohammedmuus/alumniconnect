import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/format.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/paging.dart';
import '../../core/session.dart';
import '../../core/tab_signal.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../feed/feed_widgets.dart';
import '../jobs/jobs_screen.dart';
import '../messages/chat_screen.dart';
import '../people/person_tap.dart';
import '../messages/share_sheet.dart';

/// Careers: jobs from members, finding a mentor, and mentoring requests,
/// in one tab so the bottom bar stays at five.
/// Opens a part of the Careers tab from elsewhere: 'jobs', 'find' or 'requests'.
final careersView = ValueNotifier<String?>(null);

class CareersTab extends StatefulWidget {
  const CareersTab({super.key});

  @override
  State<CareersTab> createState() => _CareersTabState();
}

class _CareersTabState extends State<CareersTab> {
  String _view = 'jobs';

  @override
  void initState() {
    super.initState();
    careersView.addListener(_jump);
    _jump();
  }

  @override
  void dispose() {
    careersView.removeListener(_jump);
    super.dispose();
  }

  void _jump() {
    final next = careersView.value;
    if (next == null) return;
    careersView.value = null;
    if (mounted && next != _view) setState(() => _view = next);
  }

  @override
  Widget build(BuildContext context) {
    return SafeArea(
      bottom: false,
      child: Column(
        children: [
          Padding(
            padding: Layout.page(context, top: 12, bottom: 0),
            child: Row(
              children: [Expanded(child: Text('Careers', style: Theme.of(context).textTheme.headlineMedium))],
            ),
          ),
          Padding(
            padding: Layout.page(context, top: 12, bottom: 4),
            child: Segments(
              value: _view,
              onChanged: (v) => setState(() => _view = v),
              items: const [('jobs', 'Jobs', 0), ('find', 'Find a mentor', 0), ('requests', 'Requests', 0)],
            ),
          ),
          Expanded(
            child: AnimatedSwitcher(
              duration: const Duration(milliseconds: 260),
              child: switch (_view) {
                'find' => const _FindMentor(key: ValueKey('find')),
                'requests' => const _Requests(key: ValueKey('requests')),
                _ => const JobsView(key: ValueKey('jobs')),
              },
            ),
          ),
        ],
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────
// FIND A MENTOR
// Twenty mentors a page, more as you scroll.
// ─────────────────────────────────────────────────────────────
class _FindMentor extends StatefulWidget {
  const _FindMentor({super.key});

  @override
  State<_FindMentor> createState() => _FindMentorState();
}

class _FindMentorState extends State<_FindMentor> with TabReselect<_FindMentor> {
  final _refreshKey = GlobalKey<RefreshIndicatorState>();

  @override
  void onReselect() => toTopAndRefresh(_scroll, _refreshKey);

  final _q = TextEditingController();
  final _scroll = ScrollController();
  List<Map<String, dynamic>>? _mentors;
  List<String> _topics = const [];
  String _topic = '';
  int _page = 1;
  bool _more = false;
  bool _loadingMore = false;
  String? _error;
  Timer? _wait;

  @override
  void initState() {
    super.initState();
    _scroll.addListener(() {
      if (_more && !_loadingMore && _scroll.position.extentAfter < 600) _load(more: true);
    });
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  @override
  void dispose() {
    _q.dispose();
    _scroll.dispose();
    _wait?.cancel();
    super.dispose();
  }

  Future<void> _load({bool more = false}) async {
    if (more) setState(() => _loadingMore = true);
    final page = more ? _page + 1 : 1;
    try {
      final data = await SessionScope.read(context).api
          .get('/mentoring/', query: {if (_q.text.trim().isNotEmpty) 'q': _q.text.trim(), if (_topic.isNotEmpty) 'topic': _topic, 'page': '$page'});
      if (!mounted) return;
      final list = List<Map<String, dynamic>>.from((data['mentors'] as List?) ?? const []);
      setState(() {
        _mentors = more ? [...?_mentors, ...list] : list;
        _topics = List<String>.from((data['topics'] as List?) ?? _topics);
        _page = page;
        _more = data['has_more'] == true;
        _error = null;
      });
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted && more) setState(() => _loadingMore = false);
    }
  }

  void _search(String _) {
    _wait?.cancel();
    _wait = Timer(const Duration(milliseconds: 380), _load);
  }

  void _pickTopic(String t) {
    setState(() {
      _topic = t == _topic ? '' : t;
      _mentors = null;
    });
    _load();
  }

  Future<void> _ask(Map<String, dynamic> offer) async {
    final sent = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _AskSheet(offer: offer),
    );
    if (sent == true && mounted) {
      setState(() => offer['asked'] = true);
    }
  }

  @override
  Widget build(BuildContext context) {
    final mentors = _mentors;
    final pad = Layout.page(context, top: 0, bottom: 0);
    return RefreshIndicator(
      key: _refreshKey,
      color: Brand.maroon,
      onRefresh: _load,
      child: ListView(
        controller: _scroll,
        physics: const AlwaysScrollableScrollPhysics(parent: BouncingScrollPhysics()),
        keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
        padding: EdgeInsets.only(bottom: MediaQuery.paddingOf(context).bottom + 24),
        children: [
          Padding(
            padding: pad.copyWith(top: 10),
            child: Glass(
              blur: false,
              radius: 24,
              padding: const EdgeInsets.symmetric(horizontal: 6),
              child: TextField(
                controller: _q,
                onChanged: _search,
                textInputAction: TextInputAction.search,
                decoration: const InputDecoration(
                  hintText: 'Search by name or topic',
                  filled: false,
                  border: InputBorder.none,
                  enabledBorder: InputBorder.none,
                  focusedBorder: InputBorder.none,
                  prefixIcon: Icon(Icons.search_rounded, size: 20, color: Brand.muted),
                ),
              ),
            ),
          ),
          if (_topics.isNotEmpty)
            Padding(
              padding: pad.copyWith(top: 10),
              child: Wrap(
                spacing: 6,
                runSpacing: 6,
                children: [
                  for (final t in _topics)
                    ChoiceChip(
                      label: Text(t),
                      selected: _topic == t,
                      onSelected: (_) => _pickTopic(t),
                      showCheckmark: false,
                      selectedColor: Brand.maroon,
                      backgroundColor: Colors.white.withValues(alpha: .7),
                      side: BorderSide(color: _topic == t ? Brand.maroon : Colors.white),
                      labelStyle: TextStyle(color: _topic == t ? Colors.white : Brand.ink, fontWeight: FontWeight.w600, fontSize: 12),
                      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
                      visualDensity: VisualDensity.compact,
                    ),
                ],
              ),
            ),
          if (_error != null && mentors == null)
            Padding(
              padding: pad.copyWith(top: 14),
              child: Glass(
                child: EmptyState(icon: Icons.wifi_off_rounded, title: 'Could not load mentors', text: _error, action: 'Try again', onAction: _load),
              ),
            )
          else if (mentors == null)
            for (var i = 0; i < 3; i++) Padding(padding: pad.copyWith(top: 12), child: const Skeleton(height: 150, radius: 22))
          else if (mentors.isEmpty)
            Padding(
              padding: pad.copyWith(top: 14),
              child: Glass(
                child: EmptyState(
                  icon: Icons.star_border_rounded,
                  title: _q.text.isEmpty && _topic.isEmpty ? 'No mentors yet' : 'No mentors match',
                  text: _q.text.isEmpty && _topic.isEmpty ? 'Members who offer mentoring show here.' : 'Try another name or topic.',
                ),
              ),
            )
          else ...[
            for (var i = 0; i < mentors.length; i++)
              Padding(
                padding: pad.copyWith(top: 12),
                child: Reveal(
                  delay: Reveal.step(i % 20),
                  offset: 10,
                  child: _MentorCard(offer: mentors[i], onAsk: () => _ask(mentors[i])),
                ),
              ),
            if (_loadingMore)
              const Padding(
                padding: EdgeInsets.all(18),
                child: Center(child: SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2))),
              ),
          ],
        ],
      ),
    );
  }
}

class _MentorCard extends StatelessWidget {
  const _MentorCard({required this.offer, required this.onAsk});

  final Map<String, dynamic> offer;
  final VoidCallback onAsk;

  @override
  Widget build(BuildContext context) {
    final m = (offer['mentor'] as Map?)?.cast<String, dynamic>() ?? const {};
    final topics = List<String>.from((offer['topics'] as List?) ?? const []);
    final tt = Theme.of(context).textTheme;
    final asked = offer['asked'] == true;
    final sub = [m['class_label'], m['headline']].where((v) => '${v ?? ''}'.isNotEmpty).join('. ');
    return Glass(
      blur: false,
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              PersonAvatar(person: m, size: 48),
              const SizedBox(width: 12),
              Expanded(
                child: GestureDetector(
                  onTap: () => openPerson(context, m, askFirst: false),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('${m['name'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis, style: tt.titleSmall),
                      if (sub.isNotEmpty) Text(sub, maxLines: 1, overflow: TextOverflow.ellipsis, style: tt.bodySmall),
                    ],
                  ),
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(color: Brand.teal.withValues(alpha: .1), borderRadius: BorderRadius.circular(20)),
                child: Text(
                  '${offer['mode_label'] ?? ''}',
                  style: const TextStyle(color: Brand.teal, fontSize: 11, fontWeight: FontWeight.w600),
                ),
              ),
            ],
          ),
          if (topics.isNotEmpty) ...[
            const SizedBox(height: 10),
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [
                for (final t in topics.take(4))
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
                    decoration: BoxDecoration(color: Brand.gold.withValues(alpha: .35), borderRadius: BorderRadius.circular(20)),
                    child: Text(
                      t,
                      style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600, color: Color(0xFF6B4A16)),
                    ),
                  ),
              ],
            ),
          ],
          if ('${offer['about'] ?? ''}'.isNotEmpty) ...[
            const SizedBox(height: 8),
            RichBody(body: {'raw': '${offer['about']}'}, maxLines: 4),
          ],
          if ('${offer['available'] ?? ''}'.isNotEmpty) ...[
            const SizedBox(height: 6),
            Row(
              children: [
                const Icon(Icons.schedule_rounded, size: 14, color: Brand.muted),
                const SizedBox(width: 5),
                Flexible(child: Text('${offer['available']}', style: tt.bodySmall)),
              ],
            ),
          ],
          const SizedBox(height: 12),
          Row(
            children: [
              Expanded(
                child: asked
                    ? OutlinedButton.icon(onPressed: null, icon: const Icon(Icons.check_rounded, size: 18), label: const Text('Request sent'))
                    : FilledButton.icon(onPressed: onAsk, icon: const Icon(Icons.star_rounded, size: 18), label: const Text('Ask for mentoring')),
              ),
              const SizedBox(width: 8),
              IconButton.outlined(
                tooltip: 'Share',
                onPressed: () => shareOptions(context, kind: 'mentor', id: '${m['id']}'),
                icon: const Icon(Icons.ios_share_rounded, size: 18, color: Brand.maroon),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _AskSheet extends StatefulWidget {
  const _AskSheet({required this.offer});

  final Map<String, dynamic> offer;

  @override
  State<_AskSheet> createState() => _AskSheetState();
}

class _AskSheetState extends State<_AskSheet> {
  final _message = TextEditingController();
  String? _topic;
  String? _error;

  @override
  void dispose() {
    _message.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    if (_message.text.trim().isEmpty) {
      setState(() => _error = 'Write a short message so the mentor knows how to help.');
      return;
    }
    final m = (widget.offer['mentor'] as Map?) ?? const {};
    try {
      final data = await SessionScope.read(context).api.post('/mentoring/ask/${m['id']}/', body: {'message': _message.text.trim(), 'topic': _topic ?? ''});
      if (!mounted) return;
      toast(context, '${data['message'] ?? 'Your request is sent.'}');
      Navigator.of(context).pop(true);
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final topics = List<String>.from((widget.offer['topics'] as List?) ?? const []);
    final m = (widget.offer['mentor'] as Map?) ?? const {};
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Glass(
            tint: .86,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text('Ask ${m['first_name'] ?? ''} for mentoring', style: Theme.of(context).textTheme.titleLarge),
                const SizedBox(height: 12),
                if (_error != null) ...[Notice(_error!), const SizedBox(height: 10)],
                if (topics.isNotEmpty) ...[
                  DropdownButtonFormField<String>(
                    initialValue: _topic,
                    isExpanded: true,
                    decoration: const InputDecoration(labelText: 'Topic'),
                    items: [for (final t in topics) DropdownMenuItem(value: t, child: Text(t))],
                    onChanged: (v) => setState(() => _topic = v),
                  ),
                  const SizedBox(height: 12),
                ],
                TextField(
                  controller: _message,
                  minLines: 3,
                  maxLines: 6,
                  maxLength: 800,
                  textCapitalization: TextCapitalization.sentences,
                  decoration: const InputDecoration(labelText: 'Message', alignLabelWithHint: true, hintText: 'Say what you would like help with.'),
                ),
                const SizedBox(height: 6),
                BusyButton(label: 'Send request', onPressed: _send),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────
// MY REQUESTS
// ─────────────────────────────────────────────────────────────
class _Requests extends StatefulWidget {
  const _Requests({super.key});

  @override
  State<_Requests> createState() => _RequestsState();
}

class _RequestsState extends State<_Requests> {
  String _side = 'received';
  String _q = '';
  late final Pager<Map<String, dynamic>> _received = _pager('received');
  late final Pager<Map<String, dynamic>> _sent = _pager('sent');

  Pager<Map<String, dynamic>> _pager(String side) => Pager((page) async {
    final data = await SessionScope.read(context).api.get('/mentoring/requests/', query: {'side': side, 'page': '$page', if (_q.isNotEmpty) 'q': _q});
    return ([for (final r in (data[side] as List?) ?? const []) Map<String, dynamic>.from(r as Map)], data['has_more'] == true);
  });

  Pager<Map<String, dynamic>> get _current => _side == 'sent' ? _sent : _received;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _current.reload());
  }

  @override
  void dispose() {
    _received.dispose();
    _sent.dispose();
    super.dispose();
  }

  void _show(String side) {
    setState(() => _side = side);
    if (_current.items == null && !_current.busy) _current.reload();
  }

  Future<void> _post(String path) async {
    try {
      final data = await SessionScope.read(context).api.post(path);
      if (!mounted) return;
      toast(context, '${data['message'] ?? ''}');
      await _current.reload();
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Widget _card(Map<String, dynamic> r, {required bool mine}) {
    final member = (r['member'] as Map?)?.cast<String, dynamic>() ?? const {};
    final status = '${r['status'] ?? ''}';
    return Glass(
      blur: false,
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              PersonAvatar(person: member, size: 40),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('${member['name'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.titleSmall),
                    Text(
                      [
                        if (r['from_mentor'] == true) mine ? 'You offered to mentor them' : 'Wants to mentor you',
                        '${r['topic'] ?? ''}',
                        timeAgo('${r['created_at'] ?? ''}'),
                      ].where((v) => v.isNotEmpty).join('. '),
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                  ],
                ),
              ),
              _Status(status),
            ],
          ),
          if ('${r['message'] ?? ''}'.isNotEmpty) ...[
            const SizedBox(height: 8),
            RichBody(body: {'raw': '${r['message']}'}),
          ],
          if ('${r['reply'] ?? ''}'.isNotEmpty) ...[const SizedBox(height: 6), Text('Reply: ${r['reply']}', style: Theme.of(context).textTheme.bodySmall)],
          if (status == 'pending') ...[
            const SizedBox(height: 12),
            mine
                ? Align(
                    alignment: Alignment.centerLeft,
                    child: BusyButton(label: 'Withdraw', outlined: true, onPressed: () => _post('/mentoring/requests/${r['id']}/withdraw/')),
                  )
                : Row(
                    children: [
                      Expanded(
                        child: BusyButton(label: 'Decline', outlined: true, onPressed: () => _post('/mentoring/requests/${r['id']}/decline/')),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: BusyButton(label: 'Accept', onPressed: () => _post('/mentoring/requests/${r['id']}/accept/')),
                      ),
                    ],
                  ),
          ],
          if (status == 'accepted')
            Align(
              alignment: Alignment.centerLeft,
              child: TextButton.icon(
                onPressed: () => Navigator.of(context).push(GlassRoute(builder: (_) => ChatScreen(person: member))),
                icon: const Icon(Icons.chat_bubble_outline_rounded, size: 18),
                label: const Text('Message'),
              ),
            ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final pad = Layout.page(context, top: 0, bottom: 0);
    final sent = _side == 'sent';
    return PagedList<Map<String, dynamic>>(
      key: ValueKey(_side),
      pager: _current,
      errorTitle: 'Could not load requests',
      header: [
        Padding(
          padding: pad.copyWith(top: 10),
          child: Segments(value: _side, onChanged: _show, items: const [('received', 'Sent to you', 0), ('sent', 'Your requests', 0)]),
        ),
        Padding(
          padding: pad.copyWith(top: 10),
          child: ListSearch(
            hint: 'Search by name or topic',
            initial: _q,
            onSearch: (q) {
              _q = q;
              (sent ? _received : _sent).clear();
              _current.reload();
            },
          ),
        ),
      ],
      empty: Glass(
        child: EmptyState(
          icon: Icons.star_border_rounded,
          title: 'No requests yet',
          text: sent ? 'Requests you send to mentors show here.' : 'Requests from people who want your help show here.',
        ),
      ),
      itemBuilder: (context, r, i) => _card(r, mine: sent),
    );
  }
}

class _Status extends StatelessWidget {
  const _Status(this.status);

  final String status;

  @override
  Widget build(BuildContext context) {
    final (label, color) = switch (status) {
      'accepted' => ('Accepted', Brand.teal),
      'declined' => ('Declined', Brand.red),
      'cancelled' => ('Cancelled', Brand.grey),
      _ => ('Waiting', Brand.brass),
    };
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(color: color.withValues(alpha: .12), borderRadius: BorderRadius.circular(20)),
      child: Text(
        label,
        style: TextStyle(color: color, fontSize: 11, fontWeight: FontWeight.w700),
      ),
    );
  }
}
