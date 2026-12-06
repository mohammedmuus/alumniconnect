import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../events/event_screen.dart';
import '../giving/giving_screen.dart';
import '../jobs/job_screen.dart';
import '../jobs/jobs_screen.dart';
import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/pulse.dart';
import '../../core/tab_signal.dart';
import '../../core/saved.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../account/me_parts.dart';
import '../mentoring/mentoring_tab.dart';
import '../messages/messages_screen.dart';
import '../notifications/notifications_screen.dart';
import '../search/search_screen.dart';
import '../tastes/interests_screen.dart';
import 'composer_screen.dart';
import 'featured_carousel.dart';
import 'post_card.dart';
import 'reels_screen.dart';

/// Home: the same wall as the portal. Posts from classmates and the whole
/// network, newest first, with people to connect with and the open
/// campaign between them.
class FeedTab extends StatefulWidget {
  const FeedTab({super.key, required this.onOpenTab});

  final ValueChanged<int> onOpenTab;

  @override
  State<FeedTab> createState() => _FeedTabState();
}

class _FeedTabState extends State<FeedTab> with TabReselect<FeedTab> {
  final _scroll = ScrollController();
  final _refreshKey = GlobalKey<RefreshIndicatorState>();

  @override
  void onReselect() => toTopAndRefresh(_scroll, _refreshKey);
  String _filter = 'all';
  List<Map<String, dynamic>> _filters = const [
    {'key': 'all', 'label': 'All'},
    {'key': 'class', 'label': 'My class'},
    {'key': 'jobs', 'label': 'Jobs'},
    {'key': 'events', 'label': 'Events'},
    {'key': 'saved', 'label': 'Saved'},
  ];
  List<Map<String, dynamic>>? _posts;
  List<Map<String, dynamic>> _drafts = const [];
  List<Map<String, dynamic>> _people = const [];
  List<Map<String, dynamic>> _events = const [];
  List<Map<String, dynamic>> _jobs = const [];
  List<Map<String, dynamic>> _mentors = const [];
  Map<String, dynamic>? _campaign;
  String _before = '';
  bool _more = false;
  bool _loadingMore = false;
  String? _error;
  bool _askInterests = false;

  @override
  void initState() {
    super.initState();
    _scroll.addListener(_nearEnd);
    WidgetsBinding.instance.addPostFrameCallback((_) => _start());
  }

  /// Shows the feed kept from last time straight away, then refreshes.
  Future<void> _start() async {
    final feed = await Saved.read('feed_all');
    final side = await Saved.read('home_side');
    if (!mounted) return;
    if (_posts == null && feed is Map<String, dynamic>) setState(() => _applyFeed(feed));
    if (side is Map<String, dynamic>) setState(() => _applySide(side));
    await _refresh();
  }

  void _applyFeed(Map<String, dynamic> data) {
    _posts = List<Map<String, dynamic>>.from((data['posts'] as List?) ?? const []);
    _drafts = List<Map<String, dynamic>>.from((data['drafts'] as List?) ?? const []);
    _filters = List<Map<String, dynamic>>.from((data['filters'] as List?) ?? _filters);
    _before = '${data['before'] ?? ''}';
    _more = data['has_more'] == true;
    _error = null;
  }

  void _applySide(Map<String, dynamic> data) {
    List<Map<String, dynamic>> list(String key) => List<Map<String, dynamic>>.from((data[key] as List?) ?? const []);
    _people = list('people');
    _campaign = (data['campaign'] as Map?)?.cast<String, dynamic>();
    _events = list('events');
    _jobs = list('jobs');
    _mentors = list('mentors');
    _askInterests = data['ask_interests'] == true;
  }

  Future<void> _interestsLater() async {
    setState(() => _askInterests = false);
    final side = await Saved.read('home_side');
    if (side is Map<String, dynamic>) Saved.write('home_side', {...side, 'ask_interests': false});
  }

  @override
  void dispose() {
    _scroll.dispose();
    super.dispose();
  }

  /// The numbers on the bell and the messages icon come from the pulse
  /// the shell checks every half minute.
  Future<void> _checkBell() async => PulseScope.read(context)?.check();

  Future<void> _openBell() async {
    await Navigator.of(context).push(GlassRoute(builder: (_) => NotificationsScreen(onOpenTab: widget.onOpenTab)));
    if (mounted) PulseScope.read(context)?.seenNotifications();
    if (mounted) await _checkBell();
  }

  Future<void> _openMessages() async {
    await Navigator.of(context).push(GlassRoute(builder: (_) => const MessagesScreen()));
    await _checkBell();
  }

  void _openEvent(Map<String, dynamic> e) => Navigator.of(context).push(GlassRoute(builder: (_) => EventScreen(slug: '${e['slug']}')));

  void _openJobs() => Navigator.of(context).push(GlassRoute(builder: (_) => const JobsScreen()));

  void _openJob(Map<String, dynamic> j) => Navigator.of(context).push(GlassRoute(builder: (_) => JobScreen(id: j['id'] as int)));

  void _openCampaign() {
    final slug = '${_campaign?['slug'] ?? ''}';
    Navigator.of(context).push(GlassRoute(builder: (_) => slug.isEmpty ? const GivingScreen() : CampaignScreen(slug: slug)));
  }

  void _openSearch() => Navigator.of(context).push(GlassRoute(builder: (_) => const SearchScreen()));

  Future<void> _refresh() async {
    await Future.wait([_loadFeed(), _loadSide()]);
  }

  Future<void> _loadFeed() async {
    try {
      final data = await SessionScope.read(context).api.get('/feed/', query: {'f': _filter});
      if (!mounted) return;
      setState(() => _applyFeed(data));
      if (_filter == 'all') Saved.write('feed_all', data);
    } on ApiError catch (e) {
      // With last time's posts on screen, stay quiet when offline.
      if (mounted && _posts == null) setState(() => _error = e.message);
    }
  }

  /// The carousel and the campaign: people you may know and the campaign
  /// from the portal home summary, plus upcoming events, new jobs and open
  /// mentors. Each part is optional; the wall works without them.
  Future<void> _loadSide() async {
    final session = SessionScope.read(context);
    final api = session.api;
    Future<Map<String, dynamic>?> quiet(Future<Map<String, dynamic>> call) async {
      try {
        return await call;
      } on ApiError {
        return null;
      }
    }

    // Jobs, events and mentors come picked for this member, from their interests and what they read.
    final results = await Future.wait([quiet(api.get('/home/')), quiet(api.get('/for-you/'))]);
    if (!mounted) return;
    final home = results[0];
    final me = home?['me'];
    if (me is Map<String, dynamic>) await session.updateUser(me);
    if (!mounted) return;
    List<Map<String, dynamic>> list(Map<String, dynamic>? data, String key) =>
        List<Map<String, dynamic>>.from((data?[key] as List?) ?? const []).take(3).toList();
    if (results.every((r) => r == null)) return;
    final side = {
      'people': List<Map<String, dynamic>>.from((home?['people'] as List?) ?? const []).take(4).toList(),
      'campaign': home?['campaign'],
      'events': list(results[1], 'events'),
      'jobs': list(results[1], 'jobs'),
      'mentors': list(results[1], 'mentors'),
      'ask_interests': home?['ask_interests'] == true,
    };
    setState(() => _applySide(side));
    Saved.write('home_side', side);
  }

  void _openMentors() {
    careersView.value = 'find';
    widget.onOpenTab(3);
  }

  List<FeaturedSlide> _slides() {
    return [
      if (_people.isNotEmpty)
        FeaturedSlide(
          title: 'People you may know',
          icon: Icons.people_outline_rounded,
          onSeeAll: () => widget.onOpenTab(2),
          child: PeopleSlide(people: _people),
        ),
      if (_events.isNotEmpty)
        FeaturedSlide(
          title: 'Upcoming events',
          icon: Icons.event_outlined,
          onSeeAll: () => widget.onOpenTab(1),
          child: EventsSlide(events: _events, onOpen: _openEvent),
        ),
      if (_jobs.isNotEmpty)
        FeaturedSlide(
          title: 'Jobs for you',
          icon: Icons.work_outline_rounded,
          onSeeAll: _openJobs,
          child: JobsSlide(jobs: _jobs, onOpen: _openJob),
        ),
      if (_mentors.isNotEmpty)
        FeaturedSlide(
          title: 'Mentors for you',
          icon: Icons.star_border_rounded,
          onSeeAll: _openMentors,
          child: MentorsSlide(mentors: _mentors, onOpen: _openMentors),
        ),
    ];
  }

  void _nearEnd() {
    if (!_more || _loadingMore || _before.isEmpty) return;
    final p = _scroll.position;
    if (p.extentAfter < 900 || p.pixels >= p.maxScrollExtent * .7) _loadMore();
  }

  Future<void> _loadMore() async {
    setState(() => _loadingMore = true);
    try {
      final data = await SessionScope.read(context).api.get('/feed/', query: {'f': _filter, 'before': _before});
      if (!mounted) return;
      setState(() {
        _posts = [...?_posts, ...List<Map<String, dynamic>>.from((data['posts'] as List?) ?? const [])];
        _before = '${data['before'] ?? ''}';
        _more = data['has_more'] == true;
      });
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    } finally {
      if (mounted) setState(() => _loadingMore = false);
    }
  }

  void _setFilter(String key) {
    if (key == _filter) return;
    setState(() {
      _filter = key;
      _posts = null;
    });
    _loadFeed();
    if (_scroll.hasClients) _scroll.animateTo(0, duration: const Duration(milliseconds: 300), curve: Curves.easeOutCubic);
  }

  Future<void> _compose({bool photos = false, bool question = false}) async {
    final post = await Navigator.of(context).push<Map<String, dynamic>>(
      GlassRoute(
        builder: (_) => ComposerScreen(startWithPhotos: photos, question: question),
      ),
    );
    if (post == null || !mounted) return;
    setState(() {
      if (post['status'] == 'draft') {
        _drafts = [post, ..._drafts];
      } else {
        _posts = [post, ...?_posts];
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final session = SessionScope.of(context);
    final posts = _posts;
    final bottom = MediaQuery.paddingOf(context).bottom + 24;
    final pad = Layout.page(context, top: 0, bottom: 0);
    final slides = _slides();

    // The wall: header, composer, filters, drafts, then posts with the
    // suggestions after the third post and the campaign after the seventh.
    final items = <Widget>[
      Padding(
        padding: pad.copyWith(top: 10),
        child: _Header(
          session: session,
          unread: PulseScope.of(context)?.notifications ?? 0,
          messages: PulseScope.of(context)?.messages ?? 0,
          onAvatar: () => widget.onOpenTab(4),
          onBell: _openBell,
          onMessages: _openMessages,
        ),
      ),
      Padding(
        padding: pad.copyWith(top: 12),
        child: _SearchBar(onTap: _openSearch),
      ),
      Padding(
        padding: pad.copyWith(top: 14),
        child: _Composer(user: session.user, onWrite: () => _compose(), onPhoto: () => _compose(photos: true), onAsk: () => _compose(question: true)),
      ),
      Padding(
        padding: pad.copyWith(top: 14, bottom: 4),
        child: _Filters(filters: _filters, selected: _filter, onSelect: _setFilter),
      ),
    ];
    if (_filter == 'mentoring') {
      items.add(
        Padding(
          padding: pad.copyWith(top: 10),
          child: Glass(
            padding: const EdgeInsets.fromLTRB(16, 12, 8, 10),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(child: Text('Mentors open to help', style: Theme.of(context).textTheme.titleSmall)),
                    TextButton(onPressed: _openMentors, child: const Text('See all')),
                  ],
                ),
                if (_mentors.isEmpty)
                  const Padding(
                    padding: EdgeInsets.only(bottom: 6),
                    child: Text('No mentors are taking new mentees right now.', style: TextStyle(color: Brand.muted)),
                  )
                else
                  MentorsSlide(mentors: _mentors, onOpen: _openMentors),
              ],
            ),
          ),
        ),
      );
    }
    if (_askInterests && _filter == 'all') {
      items.add(
        Padding(
          padding: pad.copyWith(top: 10),
          child: InterestsPrompt(
            onLater: _interestsLater,
            onDone: () {
              _interestsLater();
              _refresh();
            },
          ),
        ),
      );
    }
    if (_drafts.isNotEmpty && _filter == 'all') {
      items.add(Padding(padding: pad.copyWith(top: 10), child: const _Label('Your drafts')));
      for (final d in _drafts) {
        items.add(
          Padding(
            padding: pad.copyWith(top: 8),
            child: PostCard(
              key: ValueKey('d${d['id']}'),
              post: d,
              onRemoved: () => setState(() => _drafts = _drafts.where((x) => x['id'] != d['id']).toList()),
              onChanged: (next) {
                if (next['status'] == 'published') {
                  setState(() {
                    _drafts = _drafts.where((x) => x['id'] != d['id']).toList();
                    _posts = [next, ...?_posts];
                  });
                }
              },
            ),
          ),
        );
      }
    }
    if (_error != null && posts == null) {
      items.add(
        Padding(
          padding: pad.copyWith(top: 12),
          child: Glass(
            child: EmptyState(icon: Icons.wifi_off_rounded, title: 'Could not load posts', text: _error, action: 'Try again', onAction: _refresh),
          ),
        ),
      );
    } else if (posts == null) {
      for (var i = 0; i < 3; i++) {
        items.add(Padding(padding: pad.copyWith(top: 12), child: const _PostSkeleton()));
      }
    } else if (posts.isEmpty) {
      items.add(
        Padding(
          padding: pad.copyWith(top: 12),
          child: Glass(
            child: EmptyState(
              icon: _filter == 'saved' ? Icons.bookmark_border_rounded : Icons.forum_outlined,
              title: _filter == 'saved' ? 'Nothing saved yet' : 'No posts here yet',
              text: _filter == 'saved'
                  ? 'Posts you save show here.'
                  : _filter == 'mentoring'
                  ? 'Advice and questions from mentors show here.'
                  : 'Share the first one with your classmates.',
              action: _filter == 'saved' ? null : 'Write a post',
              onAction: _filter == 'saved' ? null : () => _compose(),
            ),
          ),
        ),
      );
      if (_filter == 'all' && slides.isNotEmpty) {
        items.add(
          Padding(
            padding: pad.copyWith(top: 12),
            child: FeaturedCarousel(slides: slides),
          ),
        );
      }
    } else {
      for (var i = 0; i < posts.length; i++) {
        final p = posts[i];
        items.add(
          Padding(
            padding: pad.copyWith(top: 12),
            child: Reveal(
              key: ValueKey('r${p['id']}'),
              offset: 14,
              child: PostCard(
                key: ValueKey('p${p['id']}'),
                post: p,
                onRemoved: () => setState(() => _posts = posts.where((x) => x['id'] != p['id']).toList()),
                onChanged: (next) => posts[i] = next,
              ),
            ),
          ),
        );
        if ((i == 2 || (i == posts.length - 1 && posts.length < 3)) && _filter == 'all' && slides.isNotEmpty) {
          items.add(
            Padding(
              padding: pad.copyWith(top: 12),
              child: FeaturedCarousel(slides: slides),
            ),
          );
        }
        if (i == 6 && _campaign != null && _filter == 'all') {
          items.add(
            Padding(
              padding: pad.copyWith(top: 12),
              child: CampaignCard(campaign: _campaign!, onGive: _openCampaign),
            ),
          );
        }
      }
      if (_loadingMore) {
        items.add(
          const Padding(
            padding: EdgeInsets.all(18),
            child: Center(child: SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2))),
          ),
        );
      } else if (!_more && posts.length > 3) {
        items.add(
          Padding(
            padding: const EdgeInsets.all(20),
            child: Text("You're all caught up.", textAlign: TextAlign.center, style: Theme.of(context).textTheme.bodySmall),
          ),
        );
      }
    }
    items.add(SizedBox(height: bottom));

    return SafeArea(
      bottom: false,
      child: RefreshIndicator(
        key: _refreshKey,
        color: Brand.maroon,
        onRefresh: _refresh,
        child: ListView.builder(
          controller: _scroll,
          physics: const AlwaysScrollableScrollPhysics(parent: BouncingScrollPhysics()),
          itemCount: items.length,
          itemBuilder: (context, i) => items[i],
        ),
      ),
    );
  }
}

class _Header extends StatelessWidget {
  const _Header({required this.session, required this.unread, required this.messages, required this.onAvatar, required this.onBell, required this.onMessages});

  final Session session;
  final int unread;
  final int messages;
  final VoidCallback onAvatar;
  final VoidCallback onBell;
  final VoidCallback onMessages;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        const Expanded(
          child: Align(alignment: Alignment.centerLeft, child: BrandMark(size: 19)),
        ),
        _HeaderIcon(icon: Icons.chat_bubble_outline_rounded, count: messages, label: 'Messages', onTap: onMessages),
        const SizedBox(width: 8),
        _HeaderIcon(icon: Icons.notifications_none_rounded, count: unread, label: 'Notifications', onTap: onBell),
        const SizedBox(width: 10),
        Pressable(
          onTap: onAvatar,
          child: DecoratedBox(
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              border: Border.all(color: Colors.white, width: 2),
              boxShadow: [BoxShadow(color: Brand.deep.withValues(alpha: .15), blurRadius: 12, offset: const Offset(0, 4))],
            ),
            child: Avatar(photo: '${session.user['photo'] ?? ''}', initials: '${session.user['initials'] ?? ''}', size: 38),
          ),
        ),
      ],
    );
  }
}

/// A round glass button with a count, for messages and notifications.
class _HeaderIcon extends StatelessWidget {
  const _HeaderIcon({required this.icon, required this.count, required this.label, required this.onTap});

  final IconData icon;
  final int count;
  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      button: true,
      label: label,
      child: Pressable(
        onTap: onTap,
        child: Glass(
          blur: false,
          shadow: false,
          radius: 21,
          padding: const EdgeInsets.all(9),
          child: Badge(
            isLabelVisible: count > 0,
            backgroundColor: Brand.maroon,
            label: Text(count > 99 ? '99+' : '$count', style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w700)),
            child: Icon(icon, size: 21, color: Brand.ink),
          ),
        ),
      ),
    );
  }
}

/// The search bar, as on the portal header. It opens the search screen.
class _SearchBar extends StatelessWidget {
  const _SearchBar({required this.onTap});

  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Pressable(
      onTap: onTap,
      scale: .985,
      child: Glass(
        blur: false,
        radius: 24,
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        child: const Row(
          children: [
            Icon(Icons.search_rounded, size: 20, color: Brand.muted),
            SizedBox(width: 10),
            Expanded(
              child: Text(
                'Search people, posts, events, jobs',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(color: Brand.grey, fontSize: 14),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// The portal's "Share news" box with Photo and Ask beside it.
class _Composer extends StatelessWidget {
  const _Composer({required this.user, required this.onWrite, required this.onPhoto, required this.onAsk});

  final Map<String, dynamic> user;
  final VoidCallback onWrite;
  final VoidCallback onPhoto;
  final VoidCallback onAsk;

  @override
  Widget build(BuildContext context) {
    return Glass(
      padding: const EdgeInsets.fromLTRB(12, 12, 12, 6),
      child: Column(
        children: [
          Row(
            children: [
              Avatar(photo: '${user['photo'] ?? ''}', initials: '${user['initials'] ?? ''}', size: 40),
              const SizedBox(width: 10),
              Expanded(
                child: Pressable(
                  onTap: onWrite,
                  scale: .985,
                  child: Container(
                    height: 42,
                    alignment: Alignment.centerLeft,
                    padding: const EdgeInsets.symmetric(horizontal: 14),
                    decoration: BoxDecoration(
                      color: Colors.white.withValues(alpha: .8),
                      borderRadius: BorderRadius.circular(22),
                      border: Border.all(color: Brand.line),
                    ),
                    child: const Text(
                      'Share news with your classmates',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(color: Brand.grey, fontSize: 13.5),
                    ),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 4),
          Row(
            children: [
              Expanded(
                child: _ComposeAction(icon: Icons.image_outlined, label: 'Photo', onTap: onPhoto),
              ),
              Expanded(
                child: _ComposeAction(icon: Icons.help_outline_rounded, label: 'Ask', onTap: onAsk),
              ),
              Expanded(
                child: _ComposeAction(
                  icon: Icons.play_circle_outline_rounded,
                  label: 'Reels',
                  onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const ReelsScreen())),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _ComposeAction extends StatelessWidget {
  const _ComposeAction({required this.icon, required this.label, required this.onTap});

  final IconData icon;
  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(12),
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 8),
        child: Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(icon, size: 19, color: Brand.maroon),
            const SizedBox(width: 6),
            Flexible(
              child: Text(
                label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: Brand.text2),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Filters that wrap onto a second line instead of scrolling sideways.
class _Filters extends StatelessWidget {
  const _Filters({required this.filters, required this.selected, required this.onSelect});

  final List<Map<String, dynamic>> filters;
  final String selected;
  final ValueChanged<String> onSelect;

  @override
  Widget build(BuildContext context) {
    return Wrap(
      spacing: 8,
      runSpacing: 8,
      children: [for (final f in filters) _Chip(label: '${f['label']}', on: f['key'] == selected, onTap: () => onSelect('${f['key']}'))],
    );
  }
}

class _Chip extends StatelessWidget {
  const _Chip({required this.label, required this.on, required this.onTap});

  final String label;
  final bool on;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: onTap,
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 240),
        curve: Curves.easeOutCubic,
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 7),
        decoration: BoxDecoration(
          color: on ? Brand.maroon : Colors.white.withValues(alpha: .7),
          borderRadius: BorderRadius.circular(20),
          border: Border.all(color: on ? Brand.maroon : Colors.white),
          boxShadow: on ? [BoxShadow(color: Brand.maroon.withValues(alpha: .25), blurRadius: 10, offset: const Offset(0, 3))] : null,
        ),
        child: Text(
          label,
          style: TextStyle(color: on ? Colors.white : Brand.ink, fontSize: 12.5, fontWeight: FontWeight.w600),
        ),
      ),
    );
  }
}

class _Label extends StatelessWidget {
  const _Label(this.text);

  final String text;

  @override
  Widget build(BuildContext context) {
    return Text(
      text.toUpperCase(),
      style: const TextStyle(fontSize: 11.5, letterSpacing: .8, fontWeight: FontWeight.w600, color: Brand.muted),
    );
  }
}

class _PostSkeleton extends StatelessWidget {
  const _PostSkeleton();

  @override
  Widget build(BuildContext context) {
    return const Glass(
      blur: false,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Skeleton(height: 42, width: 42, radius: 21),
              SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [Skeleton(height: 12, width: 140), SizedBox(height: 6), Skeleton(height: 10, width: 90)],
                ),
              ),
            ],
          ),
          SizedBox(height: 14),
          Skeleton(height: 12),
          SizedBox(height: 6),
          Skeleton(height: 12, width: 220),
          SizedBox(height: 14),
          Skeleton(height: 160, radius: 14),
        ],
      ),
    );
  }
}
