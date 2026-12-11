import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/links.dart';
import '../../core/paging.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../feed/feed_widgets.dart';
import '../people/person_tap.dart';
import '../people/safety.dart';
import 'chat_parts.dart';

/// What two people shared in a conversation, opened by tapping the name at
/// the top of the chat: photos in a grid, documents and links in lists.
class ChatInfoScreen extends StatefulWidget {
  const ChatInfoScreen({super.key, required this.person, required this.id, this.scope = 'messages'});

  final Map<String, dynamic> person;
  final String id;
  final String scope;

  @override
  State<ChatInfoScreen> createState() => _ChatInfoScreenState();
}

class _ChatInfoScreenState extends State<ChatInfoScreen> {
  final _scroll = ScrollController();
  String _kind = 'media';
  late final Map<String, Pager<Map<String, dynamic>>> _pagers = {
    for (final k in const ['media', 'docs', 'links']) k: Pager((page) => _fetch(k, page)),
  };
  final Map<String, int> _totals = {'media': 0, 'docs': 0, 'links': 0};

  /// Search words for documents and links, kept apart so each tab keeps its own search.
  final Map<String, String> _query = {'docs': '', 'links': ''};
  final _search = TextEditingController();
  Timer? _typing;

  Pager<Map<String, dynamic>> get _pager => _pagers[_kind]!;

  @override
  void initState() {
    super.initState();
    for (final p in _pagers.values) {
      p.addListener(_changed);
    }
    _scroll.addListener(_nearEnd);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      for (final p in _pagers.values) {
        p.reload();
      }
    });
  }

  @override
  void dispose() {
    for (final p in _pagers.values) {
      p.dispose();
    }
    _typing?.cancel();
    _search.dispose();
    _scroll.dispose();
    super.dispose();
  }

  void _changed() {
    if (mounted) setState(() {});
  }

  void _nearEnd() {
    if (_scroll.hasClients && _scroll.position.extentAfter < 500) _pager.next();
  }

  Future<(List<Map<String, dynamic>>, bool)> _fetch(String kind, int page) async {
    final q = _query[kind] ?? '';
    final data = await SessionScope.read(context).api
        .get('/${widget.scope}/${widget.id}/shared/', query: {'kind': kind, 'page': '$page', if (q.isNotEmpty) 'q': q});
    if (q.isEmpty) _totals[kind] = (data['total'] as int?) ?? 0;
    final rows = [for (final r in (data['items'] as List?) ?? const []) Map<String, dynamic>.from(r as Map)];
    return (rows, data['has_more'] == true);
  }

  void _searchChanged(String text) {
    _typing?.cancel();
    _typing = Timer(const Duration(milliseconds: 350), () {
      final words = text.trim();
      if (words == _query[_kind]) return;
      _query[_kind] = words;
      _pager.reload();
    });
  }

  Future<void> _openLink(String raw) async {
    final uri = Uri.tryParse(raw.startsWith('www.') ? 'https://$raw' : raw);
    if (uri == null || !(uri.scheme == 'http' || uri.scheme == 'https')) return;
    final opened = await launchUrl(uri, mode: LaunchMode.externalApplication);
    if (!opened && mounted) toast(context, 'The link could not be opened.');
  }

  String _when(Map<String, dynamic> r) {
    final d = DateTime.tryParse('${r['created_at'] ?? ''}')?.toLocal();
    if (d == null) return '';
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    return '${r['mine'] == true
        ? 'You'
        : widget.scope == 'groups'
        ? 'Shared'
        : widget.person['first_name'] ?? ''}, ${d.day} ${months[d.month - 1]} ${d.year}';
  }

  @override
  Widget build(BuildContext context) {
    final p = widget.person;
    final pad = Layout.page(context, top: 0, bottom: 0);
    final rows = _pager.items;
    return GlassScaffold(
      title: 'Shared',
      body: RefreshIndicator(
        color: Brand.maroon,
        onRefresh: () => _pager.reload(),
        child: CustomScrollView(
          controller: _scroll,
          physics: const AlwaysScrollableScrollPhysics(),
          slivers: [
            SliverPadding(
              padding: pad.copyWith(top: 10),
              sliver: SliverToBoxAdapter(
                child: Glass(
                  padding: const EdgeInsets.all(14),
                  child: Row(
                    children: [
                      Avatar(photo: '${p['photo'] ?? ''}', initials: '${p['initials'] ?? ''}', size: 48),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              '${p['name'] ?? ''}',
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                            ),
                            if ('${p['class_label'] ?? ''}'.isNotEmpty)
                              Text(
                                '${p['class_label']}',
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(fontSize: 12, color: Brand.teal),
                              ),
                          ],
                        ),
                      ),
                      if (widget.scope == 'messages') TextButton(onPressed: () => openPerson(context, p, askFirst: false), child: const Text('Profile')),
                    ],
                  ),
                ),
              ),
            ),
            if (widget.scope == 'messages')
              SliverToBoxAdapter(
                child: Padding(
                  padding: pad.copyWith(top: 10),
                  child: Glass(
                    padding: EdgeInsets.zero,
                    child: Column(
                      children: [
                        ListTile(
                          leading: const Icon(Icons.flag_outlined, color: Brand.red),
                          title: Text('Report ${p['first_name'] ?? ''}', style: const TextStyle(color: Brand.red)),
                          onTap: () async {
                            if (await reportMember(context, p) && context.mounted) Navigator.of(context).popUntil((r) => r.isFirst);
                          },
                        ),
                        const Divider(height: 1, indent: 56),
                        ListTile(
                          leading: const Icon(Icons.block_rounded, color: Brand.red),
                          title: Text('Block ${p['first_name'] ?? ''}', style: const TextStyle(color: Brand.red)),
                          onTap: () async {
                            if (await blockMember(context, p) && context.mounted) Navigator.of(context).popUntil((r) => r.isFirst);
                          },
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            SliverPadding(
              padding: pad.copyWith(top: 12, bottom: 10),
              sliver: SliverToBoxAdapter(
                child: Segments(
                  items: [('media', 'Photos', _totals['media']!), ('docs', 'Documents', _totals['docs']!), ('links', 'Links', _totals['links']!)],
                  value: _kind,
                  onChanged: (k) {
                    _typing?.cancel();
                    setState(() => _kind = k);
                    _search.text = _query[k] ?? '';
                    if (_scroll.hasClients) _scroll.jumpTo(0);
                  },
                ),
              ),
            ),
            if (_kind != 'media')
              SliverPadding(
                padding: pad.copyWith(bottom: 10),
                sliver: SliverToBoxAdapter(
                  child: SearchBox(controller: _search, hint: _kind == 'docs' ? 'Search documents by name' : 'Search links', onChanged: _searchChanged),
                ),
              ),
            if (rows == null)
              _pager.error != null
                  ? SliverFillRemaining(
                      hasScrollBody: false,
                      child: EmptyState(
                        icon: Icons.wifi_off_rounded,
                        title: 'Could not load this list',
                        text: _pager.error,
                        action: 'Try again',
                        onAction: _pager.reload,
                      ),
                    )
                  : SliverPadding(
                      padding: pad,
                      sliver: _kind == 'media'
                          ? SliverGrid.count(
                              crossAxisCount: 3,
                              mainAxisSpacing: 4,
                              crossAxisSpacing: 4,
                              children: [for (var i = 0; i < 9; i++) const Skeleton(height: 100, radius: 10)],
                            )
                          : SliverList.list(
                              children: [
                                for (var i = 0; i < 5; i++) const Padding(padding: EdgeInsets.only(bottom: 8), child: Skeleton(height: 64, radius: 14)),
                              ],
                            ),
                    )
            else if (rows.isEmpty)
              SliverFillRemaining(
                hasScrollBody: false,
                child: EmptyState(
                  icon: switch (_kind) {
                    'docs' => Icons.description_outlined,
                    'links' => Icons.link_rounded,
                    _ => Icons.photo_outlined,
                  },
                  title: (_query[_kind] ?? '').isNotEmpty
                      ? 'Nothing matches "${_query[_kind]}"'
                      : switch (_kind) {
                          'docs' => 'No documents yet',
                          'links' => 'No links yet',
                          _ => 'No photos yet',
                        },
                ),
              )
            else
              SliverPadding(padding: pad, sliver: _content(rows)),
            SliverToBoxAdapter(
              child: Padding(
                padding: EdgeInsets.only(top: 12, bottom: MediaQuery.paddingOf(context).bottom + 20),
                child: _pager.busy && rows != null
                    ? const Center(child: SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2)))
                    : const SizedBox.shrink(),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _content(List<Map<String, dynamic>> rows) {
    if (_kind == 'media') {
      final urls = [for (final r in rows) '${(r['file'] as Map?)?['url'] ?? ''}'];
      final small = [for (final r in rows) '${(r['file'] as Map?)?['thumb'] ?? ''}'];
      return SliverGrid.builder(
        gridDelegate: const SliverGridDelegateWithMaxCrossAxisExtent(maxCrossAxisExtent: 140, mainAxisSpacing: 4, crossAxisSpacing: 4),
        itemCount: rows.length,
        itemBuilder: (context, i) => GestureDetector(
          onTap: () => Navigator.of(context).push(
            GlassRoute(
              builder: (_) => PhotoViewer(urls: urls, start: i),
            ),
          ),
          child: ClipRRect(
            borderRadius: BorderRadius.circular(10),
            child: AuthImage(url: small[i].isNotEmpty ? small[i] : urls[i], cacheWidth: 300),
          ),
        ),
      );
    }
    if (_kind == 'docs') {
      return SliverList.builder(
        itemCount: rows.length,
        itemBuilder: (context, i) {
          final r = rows[i];
          final file = ((r['file'] as Map?) ?? const {}).cast<String, dynamic>();
          return Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: DocCard(file: file, note: _when(r), wide: true, onTap: () => openPortalFile(context, '/portal/messages/files/${r['id']}/')),
          );
        },
      );
    }
    return SliverList.builder(
      itemCount: rows.length,
      itemBuilder: (context, i) {
        final r = rows[i];
        final links = [for (final l in (r['links'] as List?) ?? const []) '$l'];
        return Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: Glass(
            padding: const EdgeInsets.fromLTRB(12, 10, 12, 10),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                for (final l in links)
                  InkWell(
                    borderRadius: BorderRadius.circular(8),
                    onTap: () => _openLink(l),
                    child: Padding(
                      padding: const EdgeInsets.symmetric(vertical: 4),
                      child: Row(
                        children: [
                          const Icon(Icons.link_rounded, size: 18, color: Brand.maroon),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              l,
                              maxLines: 2,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(color: Brand.maroon, fontWeight: FontWeight.w600, decoration: TextDecoration.underline),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                const SizedBox(height: 2),
                Text(_when(r), style: const TextStyle(fontSize: 11.5, color: Brand.muted)),
              ],
            ),
          ),
        );
      },
    );
  }
}
