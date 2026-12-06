import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../feed/feed_widgets.dart';
import '../feed/post_card.dart';
import '../messages/chat_screen.dart';
import '../notifications/notifications_screen.dart';
import 'edit_profile_screen.dart';
import 'person_tap.dart';
import 'safety.dart';

/// A member's wall, like the portal profile: cover, photo, about and
/// details, then their posts. A private profile shows its about and
/// details only to connections; posts follow each post's own audience.
class ProfileScreen extends StatefulWidget {
  const ProfileScreen({super.key, required this.id});

  /// The member's public id, or "me".
  final String id;

  @override
  State<ProfileScreen> createState() => _ProfileScreenState();
}

class _ProfileScreenState extends State<ProfileScreen> {
  Map<String, dynamic>? _p;
  bool _blocked = false;
  List<Map<String, dynamic>>? _posts;
  String _before = '';
  bool _more = false;
  bool _loadingMore = false;
  String? _error;
  final _scroll = ScrollController();

  /// Posts or Photos, as on Instagram: the photos tab is a grid of every
  /// photo the member shared that you can see.
  String _view = 'posts';
  List<Map<String, dynamic>>? _photos;
  int _photoPage = 0;
  bool _photosMore = false;

  bool get _own => widget.id == 'me' || _p?['own'] == true;

  @override
  void initState() {
    super.initState();
    _scroll.addListener(() {
      if (_scroll.position.extentAfter > 800 || _loadingMore) return;
      if (_view == 'posts' && _more) _loadPosts(more: true);
      if (_view == 'photos' && _photosMore) _loadPhotos(more: true);
    });
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  @override
  void dispose() {
    _scroll.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    final api = SessionScope.read(context).api;
    try {
      final data = await api.get(widget.id == 'me' ? '/me/' : '/members/${widget.id}/');
      if (!mounted) return;
      setState(() {
        _p = Map<String, dynamic>.from(data['profile'] as Map);
        _blocked = data['blocked'] == true;
        _error = null;
      });
      if (!_blocked) await _loadPosts();
      if (!_blocked && _view == 'photos') await _loadPhotos();
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _loadPosts({bool more = false}) async {
    final id = '${_p?['id'] ?? ''}';
    if (id.isEmpty) return;
    if (more) setState(() => _loadingMore = true);
    try {
      final data = await SessionScope.read(context).api.get('/members/$id/posts/', query: {if (more) 'before': _before});
      if (!mounted) return;
      final list = List<Map<String, dynamic>>.from((data['posts'] as List?) ?? const []);
      setState(() {
        _posts = more ? [...?_posts, ...list] : list;
        _before = '${data['before'] ?? ''}';
        _more = data['has_more'] == true;
      });
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    } finally {
      if (mounted && more) setState(() => _loadingMore = false);
    }
  }

  Future<void> _loadPhotos({bool more = false}) async {
    final id = '${_p?['id'] ?? ''}';
    if (id.isEmpty) return;
    setState(() => _loadingMore = more);
    try {
      final page = more ? _photoPage + 1 : 1;
      final data = await SessionScope.read(context).api.get('/members/$id/photos/', query: {'page': '$page'});
      if (!mounted) return;
      final list = List<Map<String, dynamic>>.from((data['photos'] as List?) ?? const []);
      setState(() {
        _photos = more ? [...?_photos, ...list] : list;
        _photoPage = page;
        _photosMore = data['has_more'] == true;
      });
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    } finally {
      if (mounted) setState(() => _loadingMore = false);
    }
  }

  Widget _photoGrid(EdgeInsets pad) {
    final photos = _photos;
    if (photos == null) {
      return SliverToBoxAdapter(child: Padding(padding: pad.copyWith(top: 10), child: const Skeleton(height: 240, radius: 18)));
    }
    if (photos.isEmpty) {
      return SliverToBoxAdapter(
        child: Padding(
          padding: pad.copyWith(top: 10),
          child: const Glass(child: EmptyState(icon: Icons.photo_library_outlined, title: 'No photos yet', text: 'Photos shared in posts show here.')),
        ),
      );
    }
    final cache = (MediaQuery.sizeOf(context).width / 3 * MediaQuery.devicePixelRatioOf(context)).round();
    return SliverPadding(
      padding: pad.copyWith(top: 10),
      sliver: SliverGrid.builder(
        gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(crossAxisCount: 3, mainAxisSpacing: 3, crossAxisSpacing: 3),
        itemCount: photos.length,
        itemBuilder: (context, i) {
          final m = photos[i];
          final url = '${m['thumb'] ?? ''}'.isNotEmpty ? '${m['thumb']}' : '${m['url']}';
          return GestureDetector(
            onTap: () => Navigator.of(context).push(GlassRoute(builder: (_) => PostScreen(id: '${m['post']}'))),
            child: ClipRRect(borderRadius: BorderRadius.circular(4), child: AuthImage(url: url, cacheWidth: cache)),
          );
        },
      ),
    );
  }

  Future<void> _act(String action) async {
    try {
      final data = await SessionScope.read(context).api.post('/members/${_p!['id']}/$action/');
      if (!mounted) return;
      final message = '${data['message'] ?? ''}';
      if (message.isNotEmpty) toast(context, message);
      await _load();
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Future<void> _block() async {
    if (await blockMember(context, _p!) && mounted) Navigator.of(context).maybePop();
  }

  Future<void> _report() async {
    if (await reportMember(context, _p!) && mounted) Navigator.of(context).maybePop();
  }

  Future<void> _unblock() async {
    try {
      final data = await SessionScope.read(context).api.post('/members/${_p!['id']}/block/', body: {'block': false});
      if (!mounted) return;
      toast(context, '${data['message'] ?? 'Unblocked.'}');
      await _load();
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Future<void> _edit() async {
    final saved = await Navigator.of(context).push<bool>(GlassRoute(builder: (_) => EditProfileScreen(profile: _p!)));
    if (saved == true && mounted) await _load();
  }

  @override
  Widget build(BuildContext context) {
    final p = _p;
    if (p == null) {
      return GlassScaffold(
        title: 'Profile',
        body: _error != null
            ? EmptyState(icon: Icons.person_off_outlined, title: 'Could not open this profile', text: _error, action: 'Try again', onAction: _load)
            : ListView(padding: Layout.page(context), children: const [Skeleton(height: 150, radius: 22), SizedBox(height: 14), Skeleton(height: 18, width: 180), SizedBox(height: 8), Skeleton(height: 14, width: 120)]),
      );
    }
    if (_blocked) {
      return GlassScaffold(
        title: '${p['name'] ?? 'Profile'}',
        body: Center(
          child: Padding(
            padding: Layout.page(context),
            child: Glass(
              child: EmptyState(
                icon: Icons.block_rounded,
                title: 'You blocked ${p['name'] ?? 'this member'}',
                text: "You do not see each other's profiles or posts, and neither of you can send messages or invitations.",
                action: 'Unblock',
                onAction: _unblock,
              ),
            ),
          ),
        ),
      );
    }
    final posts = _posts;
    final pad = Layout.page(context, top: 0, bottom: 0);
    return Stack(
      children: [
        const Positioned.fill(child: GlassBackdrop(still: true)),
        Scaffold(
          backgroundColor: Colors.transparent,
          body: RefreshIndicator(
            color: Brand.maroon,
            onRefresh: _load,
            child: CustomScrollView(
              controller: _scroll,
              physics: const AlwaysScrollableScrollPhysics(parent: BouncingScrollPhysics()),
              slivers: [
                SliverToBoxAdapter(child: _Head(p: p, own: _own, onEdit: _edit, onAct: _act)),
                SliverToBoxAdapter(child: Padding(padding: pad.copyWith(top: 14), child: Reveal(child: _About(p: p, onAsk: () => _act('ask'))))),
                if (!_own)
                  SliverToBoxAdapter(
                    child: Padding(
                      padding: pad.copyWith(top: 6),
                      child: Row(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          TextButton.icon(
                            onPressed: _report,
                            style: TextButton.styleFrom(foregroundColor: Brand.muted),
                            icon: const Icon(Icons.flag_outlined, size: 17),
                            label: const Text('Report'),
                          ),
                          TextButton.icon(
                            onPressed: _block,
                            style: TextButton.styleFrom(foregroundColor: Brand.muted),
                            icon: const Icon(Icons.block_rounded, size: 17),
                            label: const Text('Block'),
                          ),
                        ],
                      ),
                    ),
                  ),
                SliverToBoxAdapter(
                  child: Padding(
                    padding: pad.copyWith(top: 18, bottom: 4),
                    child: Center(
                      child: SegmentedButton<String>(
                        showSelectedIcon: false,
                        style: SegmentedButton.styleFrom(
                          selectedBackgroundColor: Brand.maroon,
                          selectedForegroundColor: Colors.white,
                          backgroundColor: Colors.white.withValues(alpha: .7),
                          side: const BorderSide(color: Brand.line),
                          textStyle: const TextStyle(fontFamily: 'Bricolage', fontWeight: FontWeight.w600, fontSize: 13),
                        ),
                        segments: const [
                          ButtonSegment(value: 'posts', icon: Icon(Icons.view_agenda_outlined, size: 17), label: Text('Posts')),
                          ButtonSegment(value: 'photos', icon: Icon(Icons.grid_on_rounded, size: 17), label: Text('Photos')),
                        ],
                        selected: {_view},
                        onSelectionChanged: (v) {
                          setState(() => _view = v.first);
                          if (_view == 'photos' && _photos == null) _loadPhotos();
                        },
                      ),
                    ),
                  ),
                ),
                if (_view == 'photos')
                  _photoGrid(pad)
                else if (posts == null)
                  SliverToBoxAdapter(child: Padding(padding: pad.copyWith(top: 10), child: const Skeleton(height: 180, radius: 22)))
                else if (posts.isEmpty)
                  SliverToBoxAdapter(
                    child: Padding(
                      padding: pad.copyWith(top: 10),
                      child: Glass(
                        child: EmptyState(
                          icon: Icons.forum_outlined,
                          title: 'No posts to show',
                          text: _own ? 'Posts you share show here.' : 'Posts ${p['first_name']} shares with you show here.',
                        ),
                      ),
                    ),
                  )
                else
                  SliverList.builder(
                    itemCount: posts.length,
                    itemBuilder: (context, i) => Padding(
                      padding: pad.copyWith(top: 12),
                      child: PostCard(
                        key: ValueKey('pp${posts[i]['id']}'),
                        post: posts[i],
                        onRemoved: () => setState(() => _posts = posts.where((x) => x['id'] != posts[i]['id']).toList()),
                      ),
                    ),
                  ),
                if (_loadingMore)
                  const SliverToBoxAdapter(child: Padding(padding: EdgeInsets.all(18), child: Center(child: SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2))))),
                SliverToBoxAdapter(child: SizedBox(height: MediaQuery.paddingOf(context).bottom + 28)),
              ],
            ),
          ),
        ),
      ],
    );
  }
}

/// Cover, photo, name and the buttons.
class _Head extends StatelessWidget {
  const _Head({required this.p, required this.own, required this.onEdit, required this.onAct});

  final Map<String, dynamic> p;
  final bool own;
  final VoidCallback onEdit;
  final Future<void> Function(String) onAct;

  @override
  Widget build(BuildContext context) {
    final top = MediaQuery.paddingOf(context).top;
    final cover = '${p['cover'] ?? ''}';
    final tt = Theme.of(context).textTheme;
    final locked = p['locked'] == true;
    final line = locked ? '' : [p['headline'], p['workplace']].where((v) => '${v ?? ''}'.isNotEmpty).join(', ');
    final state = '${p['state'] ?? 'none'}';
    final chips = <String>[
      if (!locked && '${p['class_label'] ?? ''}'.isNotEmpty) '${p['class_label']}',
      if (!locked && '${p['city'] ?? ''}'.isNotEmpty) '${p['city']}${'${p['country'] ?? ''}'.isNotEmpty ? ', ${p['country']}' : ''}',
      '${p['connections'] ?? 0} connection${p['connections'] == 1 ? '' : 's'}',
      if (p['mentors'] == true) 'Open to mentoring',
      if (p['posts_jobs'] == true) 'Posts jobs',
    ];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        SizedBox(
          height: 170 + top,
          child: Stack(
            fit: StackFit.expand,
            children: [
              cover.isEmpty
                  ? Stack(
                      fit: StackFit.expand,
                      children: [
                        const DecoratedBox(
                          decoration: BoxDecoration(
                            gradient: LinearGradient(colors: [Color(0xFF8A1B2E), Brand.maroon, Brand.deep], begin: Alignment.topLeft, end: Alignment.bottomRight),
                          ),
                        ),
                        Opacity(opacity: .18, child: Image.asset('assets/images/hero.jpg', fit: BoxFit.cover)),
                      ],
                    )
                  : Image.network(cover, fit: BoxFit.cover, cacheWidth: (MediaQuery.sizeOf(context).width * MediaQuery.devicePixelRatioOf(context)).round(), errorBuilder: (_, _, _) => const ColoredBox(color: Brand.maroon)),
              DecoratedBox(
                decoration: BoxDecoration(
                  gradient: LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter, colors: [Brand.deep.withValues(alpha: .45), Colors.transparent]),
                ),
              ),
              Positioned(
                left: 10,
                top: top + 6,
                child: _RoundButton(icon: Icons.arrow_back_rounded, onTap: () => Navigator.of(context).maybePop()),
              ),
              if (own)
                Positioned(
                  right: 12,
                  top: top + 6,
                  child: _RoundButton(icon: Icons.photo_camera_outlined, label: 'Cover', onTap: onEdit),
                ),
            ],
          ),
        ),
        Transform.translate(
          offset: const Offset(0, -46),
          child: Padding(
            padding: Layout.page(context, top: 0, bottom: 0),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                GestureDetector(
                  onTap: '${p['photo'] ?? ''}'.isEmpty
                      ? null
                      : () => Navigator.of(context).push(GlassRoute(builder: (_) => PublicPhoto(url: '${p['photo_full'] ?? p['photo']}', name: '${p['name'] ?? ''}'))),
                  child: DecoratedBox(
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      border: Border.all(color: Colors.white, width: 4),
                      boxShadow: [BoxShadow(color: Brand.deep.withValues(alpha: .2), blurRadius: 18, offset: const Offset(0, 6))],
                    ),
                    child: Avatar(photo: '${p['photo'] ?? ''}', initials: '${p['initials'] ?? ''}', size: 92),
                  ),
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Flexible(child: Text('${p['name'] ?? ''}', style: tt.headlineSmall)),
                    if (p['private'] == true) ...[
                      const SizedBox(width: 6),
                      const Tooltip(message: 'Private profile', child: Icon(Icons.lock_outline_rounded, size: 17, color: Brand.muted)),
                    ],
                  ],
                ),
                if (line.isNotEmpty) Padding(padding: const EdgeInsets.only(top: 2), child: Text(line, style: tt.bodyMedium?.copyWith(color: Brand.muted))),
                const SizedBox(height: 10),
                Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  children: [
                    for (final c in chips)
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                        decoration: BoxDecoration(color: Colors.white.withValues(alpha: .75), borderRadius: BorderRadius.circular(20), border: Border.all(color: Colors.white)),
                        child: Text(c, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: Brand.text2)),
                      ),
                  ],
                ),
                const SizedBox(height: 14),
                if (own)
                  Row(children: [
                    Expanded(child: FilledButton.icon(onPressed: onEdit, icon: const Icon(Icons.edit_outlined, size: 18), label: const Text('Edit profile'))),
                  ])
                else
                  Row(
                    children: [
                      Expanded(
                        child: switch (state) {
                          'connected' => OutlinedButton.icon(
                              onPressed: () => Navigator.of(context).push(GlassRoute(builder: (_) => ChatScreen(person: p))),
                              icon: const Icon(Icons.chat_bubble_outline_rounded, size: 18),
                              label: const Text('Message'),
                            ),
                          'sent' => BusyButton(label: 'Pending', outlined: true, onPressed: () => onAct('withdraw')),
                          'received' => BusyButton(label: 'Accept', onPressed: () => onAct('accept')),
                          _ => BusyButton(label: 'Connect', icon: Icons.person_add_alt_1_rounded, onPressed: () => onAct('connect')),
                        },
                      ),
                    ],
                  ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}

class _RoundButton extends StatelessWidget {
  const _RoundButton({required this.icon, required this.onTap, this.label});

  final IconData icon;
  final VoidCallback onTap;
  final String? label;

  @override
  Widget build(BuildContext context) {
    return Pressable(
      onTap: onTap,
      child: Glass(
        dark: true,
        shadow: false,
        radius: 22,
        padding: EdgeInsets.symmetric(horizontal: label == null ? 9 : 12, vertical: 9),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, color: Colors.white, size: 19),
            if (label != null) ...[const SizedBox(width: 6), Text(label!, style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w600, fontSize: 13))],
          ],
        ),
      ),
    );
  }
}

/// About and details, or the private profile note with "Ask to see".
class _About extends StatelessWidget {
  const _About({required this.p, required this.onAsk});

  final Map<String, dynamic> p;
  final Future<void> Function() onAsk;

  @override
  Widget build(BuildContext context) {
    final tt = Theme.of(context).textTheme;
    if (p['locked'] == true) {
      final state = '${p['state'] ?? 'none'}';
      final asked = p['asked'] == true || state == 'sent';
      return Glass(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(Icons.lock_outline_rounded, color: Brand.maroon, size: 22),
                const SizedBox(width: 10),
                Expanded(child: Text('${p['first_name']} keeps their profile private', style: tt.titleSmall)),
              ],
            ),
            const SizedBox(height: 8),
            Text('Only their connections see their about and details. You can still see posts they share with you.', style: tt.bodySmall),
            const SizedBox(height: 14),
            if (asked)
              const Notice('You asked to see this profile. It opens here once they accept.', good: true)
            else if (state == 'received')
              Text('${p['first_name']} invited you to connect. Accept above to see the profile.', style: tt.bodySmall)
            else
              Align(alignment: Alignment.centerLeft, child: BusyButton(label: 'Ask to see profile', icon: Icons.lock_open_rounded, onPressed: onAsk)),
          ],
        ),
      );
    }
    final bio = '${p['bio'] ?? ''}';
    final ol = (p['olevel'] as Map?)?.cast<String, dynamic>();
    final al = (p['alevel'] as Map?)?.cast<String, dynamic>();
    final rows = <(String, String)>[
      if (ol != null) ('Form 4 / Year 10', '${(ol['school'] as Map?)?['name'] ?? ''}, ${ol['year']}'),
      if (al != null) ('A-level / Year 12-13', '${(al['school'] as Map?)?['name'] ?? ''}, ${al['year']}'),
      if ('${p['workplace'] ?? ''}'.isNotEmpty) ('Works at', '${p['workplace']}'),
      if ('${p['field'] ?? ''}'.isNotEmpty) ('Field', '${p['field']}'),
      if ('${p['city'] ?? ''}'.isNotEmpty || '${p['country'] ?? ''}'.isNotEmpty)
        ('Lives in', [p['city'], p['country']].where((v) => '${v ?? ''}'.isNotEmpty).join(', ')),
      if ('${p['email'] ?? ''}'.isNotEmpty) ('Email', '${p['email']}'),
      if ('${p['phone'] ?? ''}'.isNotEmpty) ('Phone', '${p['phone']}'),
      if ('${p['member_id'] ?? ''}'.isNotEmpty) ('Member ID', '${p['member_id']}'),
    ];
    final offer = (p['offer'] as Map?)?.cast<String, dynamic>();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (bio.isNotEmpty) ...[
          Glass(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('About', style: tt.titleMedium),
                const SizedBox(height: 6),
                RichBody(body: {'raw': bio}),
              ],
            ),
          ),
          const SizedBox(height: 12),
        ],
        Glass(
          padding: const EdgeInsets.fromLTRB(18, 14, 18, 8),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text('Details', style: tt.titleMedium),
              const SizedBox(height: 4),
              for (final r in rows)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 8),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      SizedBox(width: 92, child: Text(r.$1, style: tt.bodySmall)),
                      Expanded(child: SelectableText(r.$2, style: tt.bodyMedium)),
                    ],
                  ),
                ),
            ],
          ),
        ),
        if (offer != null) ...[
          const SizedBox(height: 12),
          Glass(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(children: [
                  const Icon(Icons.star_border_rounded, color: Brand.maroon, size: 20),
                  const SizedBox(width: 8),
                  Text('Mentoring', style: tt.titleMedium),
                ]),
                const SizedBox(height: 6),
                Text(List<String>.from((offer['topics'] as List?) ?? const []).join(', '), style: tt.titleSmall),
                if ('${offer['about'] ?? ''}'.isNotEmpty) Padding(padding: const EdgeInsets.only(top: 4), child: RichBody(body: {'raw': '${offer['about']}'})),
                const SizedBox(height: 4),
                Text([offer['mode'], offer['available']].where((v) => '${v ?? ''}'.isNotEmpty).join('. '), style: tt.bodySmall),
              ],
            ),
          ),
        ],
      ],
    );
  }
}
