import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../events/event_screen.dart';
import '../jobs/job_screen.dart';
import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../account/me_parts.dart';
import '../feed/featured_carousel.dart';
import '../feed/post_card.dart';
import '../people/person_tap.dart';

/// One search for the whole network, as on the portal: people, posts,
/// events, jobs and mentors. Results come in as you type.
class SearchScreen extends StatefulWidget {
  const SearchScreen({super.key});

  @override
  State<SearchScreen> createState() => _SearchScreenState();
}

class _SearchScreenState extends State<SearchScreen> {
  final _q = TextEditingController();
  String _kind = 'all';
  Map<String, dynamic>? _data;
  bool _busy = false;
  String? _error;
  Timer? _wait;
  int _ask = 0;
  int _page = 1;
  bool _more = false;
  bool _loadingMore = false;
  final _scroll = ScrollController();

  static const _kinds = [('all', 'All'), ('people', 'People'), ('posts', 'Posts'), ('events', 'Events'), ('jobs', 'Jobs'), ('mentors', 'Mentors')];

  @override
  void initState() {
    super.initState();
    _scroll.addListener(() {
      if (_more && !_loadingMore && _kind != 'all' && _scroll.position.extentAfter < 600) _loadMore();
    });
  }

  Future<void> _loadMore() async {
    final data = _data;
    if (data == null) return;
    setState(() => _loadingMore = true);
    try {
      final next = await SessionScope.read(context).api.get('/search/', query: {'q': _q.text.trim(), 'kind': _kind, 'page': '${_page + 1}'});
      if (!mounted) return;
      setState(() {
        final key = _kind;
        data[key] = [...List.from((data[key] as List?) ?? const []), ...List.from((next[key] as List?) ?? const [])];
        _page += 1;
        _more = next['has_more'] == true;
      });
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    } finally {
      if (mounted) setState(() => _loadingMore = false);
    }
  }

  @override
  void dispose() {
    _scroll.dispose();
    _q.dispose();
    _wait?.cancel();
    super.dispose();
  }

  void _changed(String _) {
    _wait?.cancel();
    _wait = Timer(const Duration(milliseconds: 380), _run);
  }

  Future<void> _run() async {
    final q = _q.text.trim();
    if (q.length < 2) {
      setState(() {
        _data = null;
        _busy = false;
      });
      return;
    }
    final ask = ++_ask;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final data = await SessionScope.read(context).api.get('/search/', query: {'q': q, 'kind': _kind});
      if (!mounted || ask != _ask) return;
      setState(() {
        _data = data;
        _busy = false;
        _page = 1;
        _more = data['has_more'] == true;
      });
    } on ApiError catch (e) {
      if (!mounted || ask != _ask) return;
      setState(() {
        _error = e.message;
        _busy = false;
      });
    }
  }

  void _setKind(String k) {
    if (k == _kind) return;
    setState(() => _kind = k);
    _run();
  }

  @override
  Widget build(BuildContext context) {
    final data = _data;
    List<Map<String, dynamic>> list(String key) => List<Map<String, dynamic>>.from((data?[key] as List?) ?? const []);
    final people = list('people'), posts = list('posts'), events = list('events'), jobs = list('jobs'), mentors = list('mentors');
    final total = people.length + posts.length + events.length + jobs.length + mentors.length;
    final pad = Layout.page(context, top: 0, bottom: 0);

    Widget section(String title, String kind, Widget child) => Padding(
          padding: pad.copyWith(top: 14),
          child: Reveal(
            child: GlassSection(title: title, action: _kind == 'all' ? 'See all' : null, onAction: () => _setKind(kind), child: child),
          ),
        );

    return GlassScaffold(
      title: 'Search',
      body: Column(
        children: [
          Padding(
            padding: pad.copyWith(top: 12),
            child: Glass(
              padding: const EdgeInsets.symmetric(horizontal: 6),
              radius: 26,
              child: TextField(
                controller: _q,
                autofocus: true,
                onChanged: _changed,
                onSubmitted: (_) => _run(),
                textInputAction: TextInputAction.search,
                maxLength: 80,
                buildCounter: (_, {required currentLength, required isFocused, maxLength}) => null,
                decoration: InputDecoration(
                  hintText: 'Search people, posts, events, jobs',
                  filled: false,
                  border: InputBorder.none,
                  enabledBorder: InputBorder.none,
                  focusedBorder: InputBorder.none,
                  prefixIcon: const Icon(Icons.search_rounded, size: 20, color: Brand.muted),
                  suffixIcon: _busy
                      ? const Padding(padding: EdgeInsets.all(14), child: SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2)))
                      : (_q.text.isEmpty
                          ? null
                          : IconButton(
                              icon: const Icon(Icons.close_rounded, size: 18),
                              onPressed: () {
                                _q.clear();
                                _run();
                              },
                            )),
                ),
              ),
            ),
          ),
          Padding(
            padding: pad.copyWith(top: 10),
            child: Align(
              alignment: Alignment.centerLeft,
              child: Wrap(
                spacing: 6,
                runSpacing: 6,
                children: [
                  for (final k in _kinds)
                    ChoiceChip(
                      label: Text(k.$2),
                      selected: _kind == k.$1,
                      onSelected: (_) => _setKind(k.$1),
                      showCheckmark: false,
                      selectedColor: Brand.maroon,
                      backgroundColor: Colors.white.withValues(alpha: .7),
                      side: BorderSide(color: _kind == k.$1 ? Brand.maroon : Colors.white),
                      labelStyle: TextStyle(color: _kind == k.$1 ? Colors.white : Brand.ink, fontWeight: FontWeight.w600, fontSize: 12.5),
                      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
                      visualDensity: VisualDensity.compact,
                    ),
                ],
              ),
            ),
          ),
          Expanded(
            child: ListView(
              controller: _scroll,
              keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
              padding: EdgeInsets.only(bottom: MediaQuery.paddingOf(context).bottom + 24),
              children: [
                if (_error != null)
                  Padding(padding: pad.copyWith(top: 14), child: Notice(_error!))
                else if (data == null)
                  Padding(
                    padding: pad.copyWith(top: 30),
                    child: const EmptyState(
                      icon: Icons.travel_explore_rounded,
                      title: 'Search the network',
                      text: 'Find classmates by name, job or city, and posts, events, jobs and mentors by any word.',
                    ),
                  )
                else if (total == 0)
                  Padding(
                    padding: pad.copyWith(top: 30),
                    child: EmptyState(icon: Icons.search_off_rounded, title: 'Nothing found for "${data['q']}"', text: 'Try another word or a shorter name.'),
                  )
                else ...[
                  if (people.isNotEmpty)
                    section('People', 'people', Column(children: [for (final p in people) _PersonRow(person: p)])),
                  if (posts.isNotEmpty) ...[
                    Padding(
                      padding: pad.copyWith(top: 16),
                      child: Row(children: [
                        const Text('POSTS', style: TextStyle(fontSize: 11.5, letterSpacing: .8, fontWeight: FontWeight.w600, color: Brand.muted)),
                        const Spacer(),
                        if (_kind == 'all') TextButton(onPressed: () => _setKind('posts'), child: const Text('See all')),
                      ]),
                    ),
                    for (final p in posts) Padding(padding: pad.copyWith(top: 8), child: PostCard(key: ValueKey('s${p['id']}'), post: p)),
                  ],
                  if (events.isNotEmpty)
                    section('Events', 'events', Column(children: [for (final e in events) EventRow(event: e, onTap: () => Navigator.of(context).push(GlassRoute(builder: (_) => EventScreen(slug: '${e['slug']}'))))])),
                  if (jobs.isNotEmpty)
                    section('Jobs', 'jobs', JobsSlide(jobs: jobs, onOpen: (j) => Navigator.of(context).push(GlassRoute(builder: (_) => JobScreen(id: j['id'] as int))))),
                  if (mentors.isNotEmpty)
                    section('Mentors', 'mentors', Column(children: [for (final m in mentors) _MentorRow(offer: m)])),
                  if (_loadingMore)
                    const Padding(padding: EdgeInsets.all(18), child: Center(child: SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2)))),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _PersonRow extends StatelessWidget {
  const _PersonRow({required this.person});

  final Map<String, dynamic> person;

  @override
  Widget build(BuildContext context) {
    final sub = [person['class_label'], person['headline']].where((v) => '${v ?? ''}'.isNotEmpty).join('. ');
    return Pressable(
      onTap: () => openPerson(context, person, askFirst: false),
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 7),
        child: Row(
          children: [
            PersonAvatar(person: person, size: 44),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('${person['name'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.titleSmall),
                  if (sub.isNotEmpty) Text(sub, maxLines: 1, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.bodySmall),
                ],
              ),
            ),
            if (person['state'] == 'connected') const Icon(Icons.how_to_reg_rounded, size: 18, color: Brand.teal),
          ],
        ),
      ),
    );
  }
}

class _MentorRow extends StatelessWidget {
  const _MentorRow({required this.offer});

  final Map<String, dynamic> offer;

  @override
  Widget build(BuildContext context) {
    final mentor = (offer['mentor'] as Map?)?.cast<String, dynamic>() ?? const {};
    return Pressable(
      onTap: () => openPerson(context, mentor, askFirst: false),
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 7),
        child: Row(
          children: [
            PersonAvatar(person: mentor, size: 44),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('${mentor['name'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.titleSmall),
                  Text(List<String>.from((offer['topics'] as List?) ?? const []).join(', '), maxLines: 1, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.bodySmall),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
