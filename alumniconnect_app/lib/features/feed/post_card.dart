import 'dart:async';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/format.dart';
import '../../core/glass.dart';
import '../../core/seen.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import 'comments_screen.dart';
import 'composer_screen.dart';
import '../events/event_screen.dart';
import '../jobs/job_screen.dart';
import '../people/person_tap.dart';
import 'feed_widgets.dart';
import '../messages/share_sheet.dart';

const audienceLabels = {'all': 'All members', 'school': 'My school', 'class': 'My class', 'me': 'Only me'};
const audienceIcons = {'all': Icons.public_rounded, 'school': Icons.account_balance_outlined, 'class': Icons.school_outlined, 'me': Icons.lock_outline_rounded};

/// One post on the wall: who wrote it, the text with mentions, photos, and
/// like, comment and save. The same post the portal shows.
class PostCard extends StatefulWidget {
  const PostCard({super.key, required this.post, this.onRemoved, this.onChanged});

  final Map<String, dynamic> post;
  final VoidCallback? onRemoved;
  final ValueChanged<Map<String, dynamic>>? onChanged;

  @override
  State<PostCard> createState() => _PostCardState();
}

class _PostCardState extends State<PostCard> {
  late Map<String, dynamic> _p = widget.post;
  bool _expanded = false;
  bool _busy = false;
  Timer? _reading;

  @override
  void initState() {
    super.initState();
    // A card that stays on screen for four seconds counts as read.
    if (_p['status'] == 'published' && _p['mine'] != true) {
      _reading = Timer(const Duration(seconds: 4), () {
        if (mounted) SeenPosts.add(_api, '${_p['id']}');
      });
    }
  }

  @override
  void dispose() {
    _reading?.cancel();
    super.dispose();
  }

  @override
  void didUpdateWidget(PostCard old) {
    super.didUpdateWidget(old);
    if (old.post != widget.post) _p = widget.post;
  }

  Api get _api => SessionScope.read(context).api;

  void _set(Map<String, dynamic> next) {
    setState(() => _p = next);
    widget.onChanged?.call(next);
  }

  Future<void> _like() async {
    if (_busy) return;
    final was = _p['liked'] == true;
    final count = (_p['like_count'] as int?) ?? 0;
    HapticFeedback.lightImpact();
    _set({..._p, 'liked': !was, 'like_count': count + (was ? -1 : 1)});
    _busy = true;
    try {
      final data = await _api.post('/posts/${_p['id']}/like/');
      if (mounted) _set({..._p, 'liked': data['on'] == true, 'like_count': data['count'] ?? _p['like_count']});
    } on ApiError catch (e) {
      if (mounted) {
        _set({..._p, 'liked': was, 'like_count': count});
        toast(context, e.message);
      }
    } finally {
      _busy = false;
    }
  }

  Future<void> _save() async {
    try {
      final data = await _api.post('/posts/${_p['id']}/save/');
      if (!mounted) return;
      _set({..._p, 'saved': data['on'] == true});
      toast(context, '${data['message'] ?? ''}');
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Future<void> _comments() async {
    final count = await Navigator.of(context).push<int>(GlassRoute(builder: (_) => CommentsScreen(post: _p)));
    if (count != null && mounted) _set({..._p, 'comment_count': count});
  }

  Future<void> _publish() async {
    try {
      final data = await _api.post('/posts/${_p['id']}/publish/');
      if (!mounted) return;
      _set(Map<String, dynamic>.from(data['post'] as Map));
      toast(context, '${data['message'] ?? 'Your post is up.'}');
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Future<void> _edit() async {
    final updated = await Navigator.of(context).push<Map<String, dynamic>>(GlassRoute(builder: (_) => ComposerScreen(editing: _p)));
    if (updated != null && mounted) _set(updated);
  }

  Future<void> _audience() async {
    final choice = await _sheet<String>([
      for (final e in audienceLabels.entries) _SheetItem(audienceIcons[e.key]!, e.value, e.key, selected: _p['audience'] == e.key),
    ], title: 'Who can see this post');
    if (choice == null || !mounted) return;
    try {
      final data = await _api.post('/posts/${_p['id']}/audience/', body: {'audience': choice});
      if (!mounted) return;
      _set(Map<String, dynamic>.from(data['post'] as Map));
      toast(context, '${data['message'] ?? ''}');
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Future<void> _delete() async {
    final yes = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: Colors.white.withValues(alpha: .95),
        title: const Text('Delete this post?'),
        content: const Text('It is removed for everyone, with its comments.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Keep it')),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: Brand.red),
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (yes != true || !mounted) return;
    try {
      await _api.delete('/posts/${_p['id']}/');
      if (!mounted) return;
      toast(context, 'Post deleted.');
      widget.onRemoved?.call();
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Future<void> _menu() async {
    final mine = _p['mine'] == true;
    final choice = await _sheet<String>([
      if (mine) const _SheetItem(Icons.edit_outlined, 'Edit post', 'edit'),
      if (mine) const _SheetItem(Icons.visibility_outlined, 'Who can see this', 'audience'),
      if (!mine)
        _SheetItem(
          _p['saved'] == true ? Icons.bookmark_rounded : Icons.bookmark_border_rounded,
          _p['saved'] == true ? 'Remove from Saved' : 'Save post',
          'save',
        ),
      if (_p['status'] == null || _p['status'] == 'published') const _SheetItem(Icons.send_outlined, 'Send in a chat', 'send'),
      if (_p['status'] == null || _p['status'] == 'published') const _SheetItem(Icons.ios_share_rounded, 'Share outside the app', 'out'),
      const _SheetItem(Icons.link_rounded, 'Copy link', 'link'),
      if (!mine) const _SheetItem(Icons.visibility_off_outlined, 'See fewer posts like this', 'fewer'),
      if (!mine) const _SheetItem(Icons.flag_outlined, 'Report post', 'report'),
      if (mine) const _SheetItem(Icons.delete_outline_rounded, 'Delete post', 'delete', danger: true),
    ]);
    if (!mounted || choice == null) return;
    switch (choice) {
      case 'edit':
        await _edit();
      case 'audience':
        await _audience();
      case 'save':
        await _save();
      case 'send':
        await sendInChat(context, 'post', '${_p['id']}');
      case 'out':
        await shareLink(context, 'post', '${_p['id']}');
      case 'link':
        await Clipboard.setData(ClipboardData(text: '${_p['share_url'] ?? ''}'));
        if (mounted) toast(context, 'Link copied.');
      case 'fewer':
        try {
          final data = await _api.post('/posts/${_p['id']}/fewer/');
          if (!mounted) return;
          toast(context, '${data['message'] ?? ''}');
          widget.onRemoved?.call();
        } on ApiError catch (e) {
          if (mounted) toast(context, e.message);
        }
      case 'report':
        await reportPost(context, '${_p['id']}');
      case 'delete':
        await _delete();
    }
  }

  Future<T?> _sheet<T>(List<_SheetItem> items, {String? title}) {
    return showModalBottomSheet<T>(
      context: context,
      backgroundColor: Colors.transparent,
      builder: (context) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Glass(
            tint: .82,
            padding: const EdgeInsets.symmetric(vertical: 8),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (title != null)
                  Padding(
                    padding: const EdgeInsets.fromLTRB(18, 8, 18, 6),
                    child: Align(
                      alignment: Alignment.centerLeft,
                      child: Text(title, style: const TextStyle(fontWeight: FontWeight.w600)),
                    ),
                  ),
                for (final i in items)
                  ListTile(
                    leading: Icon(i.icon, size: 20, color: i.danger ? Brand.red : Brand.maroon),
                    title: Text(i.label, style: TextStyle(color: i.danger ? Brand.red : Brand.ink)),
                    trailing: i.selected ? const Icon(Icons.check_rounded, color: Brand.maroon, size: 20) : null,
                    onTap: () => Navigator.pop(context, i.value as T),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  void _openPhoto(int index) {
    final photos = List<Map<String, dynamic>>.from((_p['media'] as List?) ?? const []).where((m) => m['kind'] == 'image').toList();
    final urls = photos.map((m) => '${m['url']}').toList();
    final media = List<Map<String, dynamic>>.from((_p['media'] as List?) ?? const []);
    final start = urls.indexOf('${media[index]['url']}');
    Navigator.of(context).push(
      GlassRoute(
        builder: (_) => PhotoViewer(urls: urls, start: start < 0 ? 0 : start),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final p = _p;
    final author = (p['author'] as Map?)?.cast<String, dynamic>() ?? const {};
    final body = (p['body'] as Map?)?.cast<String, dynamic>() ?? const {};
    final text = '${body['text'] ?? ''}';
    final media = List<Map<String, dynamic>>.from((p['media'] as List?) ?? const []);
    final job = (p['job'] as Map?)?.cast<String, dynamic>();
    final event = (p['event'] as Map?)?.cast<String, dynamic>();
    final likes = (p['like_count'] as int?) ?? 0;
    final comments = (p['comment_count'] as int?) ?? 0;
    final draft = p['status'] == 'draft';
    final sub = ['${author['class_label'] ?? ''}'.isNotEmpty ? '${author['class_label']}' : '${author['headline'] ?? ''}'].where((s) => s.isNotEmpty).join();
    final tt = Theme.of(context).textTheme;
    return Glass(
      blur: false,
      radius: 22,
      tint: .6,
      padding: EdgeInsets.zero,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(14, 12, 4, 6),
            child: Row(
              children: [
                PersonAvatar(person: author, size: 42),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      GestureDetector(
                        onTap: () => openPerson(context, author, askFirst: false),
                        child: Text('${author['name'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis, style: tt.titleSmall),
                      ),
                      if (sub.isNotEmpty) Text(sub, maxLines: 1, overflow: TextOverflow.ellipsis, style: tt.bodySmall),
                      Row(
                        children: [
                          Text(draft ? 'Draft' : timeAgo('${p['published_at'] ?? ''}'), style: tt.bodySmall?.copyWith(fontSize: 11.5)),
                          if (p['edited_at'] != null) Text('. Edited', style: tt.bodySmall?.copyWith(fontSize: 11.5)),
                          const SizedBox(width: 5),
                          Icon(audienceIcons['${p['audience']}'] ?? Icons.public_rounded, size: 12, color: Brand.grey),
                        ],
                      ),
                    ],
                  ),
                ),
                if (p['kind'] == 'question')
                  Container(
                    margin: const EdgeInsets.only(right: 2),
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                    decoration: BoxDecoration(color: Brand.teal.withValues(alpha: .1), borderRadius: BorderRadius.circular(20)),
                    child: const Text(
                      'Question',
                      style: TextStyle(color: Brand.teal, fontSize: 11, fontWeight: FontWeight.w600),
                    ),
                  ),
                IconButton(
                  onPressed: _menu,
                  icon: const Icon(Icons.more_horiz_rounded, color: Brand.muted),
                  tooltip: 'More',
                ),
              ],
            ),
          ),
          if (text.isNotEmpty)
            Padding(
              padding: const EdgeInsets.fromLTRB(14, 0, 14, 10),
              child: GestureDetector(
                onTap: text.length > 280 ? () => setState(() => _expanded = !_expanded) : null,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    RichBody(body: body, maxLines: _expanded || text.length <= 280 ? null : 5),
                    if (text.length > 280 && !_expanded)
                      const Padding(
                        padding: EdgeInsets.only(top: 2),
                        child: Text(
                          'See more',
                          style: TextStyle(color: Brand.maroon, fontWeight: FontWeight.w600, fontSize: 13),
                        ),
                      ),
                  ],
                ),
              ),
            ),
          if (job != null)
            _Attachment(
              icon: Icons.work_outline_rounded,
              title: '${job['title']}',
              sub: '${job['kind']}. ${job['location']}',
              action: 'View job',
              onTap: () => Navigator.of(context).push(GlassRoute(builder: (_) => JobScreen(id: job['id'] as int))),
            ),
          if (event != null)
            _Attachment(
              icon: Icons.event_outlined,
              title: '${event['title']}',
              sub: '${event['place']}. ${timeAgoFuture(event['starts_at'])}',
              action: 'View',
              onTap: () => Navigator.of(context).push(GlassRoute(builder: (_) => EventScreen(slug: '${event['slug']}'))),
            ),
          if (media.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: MediaGrid(
                media: media,
                onOpen: _openPhoto,
                edge: true,
                onDoubleTap: () {
                  if (_p['liked'] != true) _like();
                },
              ),
            ),
          if (draft)
            Padding(
              padding: const EdgeInsets.fromLTRB(14, 0, 14, 12),
              child: Row(
                children: [
                  Expanded(
                    child: OutlinedButton(onPressed: _edit, child: const Text('Edit')),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: BusyButton(label: 'Post now', onPressed: _publish),
                  ),
                ],
              ),
            )
          else ...[
            if (likes > 0 || comments > 0)
              Padding(
                padding: const EdgeInsets.fromLTRB(14, 0, 14, 6),
                child: Row(
                  children: [
                    if (likes > 0) ...[
                      Container(
                        padding: const EdgeInsets.all(3),
                        decoration: const BoxDecoration(color: Brand.maroon, shape: BoxShape.circle),
                        child: const Icon(Icons.thumb_up_rounded, size: 10, color: Colors.white),
                      ),
                      const SizedBox(width: 5),
                      Text('$likes', style: tt.bodySmall),
                    ],
                    const Spacer(),
                    if (comments > 0)
                      GestureDetector(
                        onTap: _comments,
                        child: Text(countLabel(comments, 'comment', 'comments'), style: tt.bodySmall),
                      ),
                  ],
                ),
              ),
            Divider(height: 1, indent: 12, endIndent: 12, color: Brand.line.withValues(alpha: .8)),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 2),
              child: Row(
                children: [
                  Expanded(
                    child: _Action(
                      icon: p['liked'] == true ? Icons.thumb_up_rounded : Icons.thumb_up_outlined,
                      label: 'Like',
                      on: p['liked'] == true,
                      onTap: _like,
                    ),
                  ),
                  Expanded(
                    child: _Action(icon: Icons.mode_comment_outlined, label: 'Comment', onTap: _comments),
                  ),
                  Expanded(
                    child: _Action(
                      icon: p['saved'] == true ? Icons.bookmark_rounded : Icons.bookmark_border_rounded,
                      label: p['saved'] == true ? 'Saved' : 'Save',
                      on: p['saved'] == true,
                      onTap: _save,
                    ),
                  ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }
}

String timeAgoFuture(Object? iso) {
  final when = DateTime.tryParse('${iso ?? ''}')?.toLocal();
  if (when == null) return '';
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  final h = when.hour.toString().padLeft(2, '0');
  final m = when.minute.toString().padLeft(2, '0');
  return '${when.day} ${months[when.month - 1]}, $h:$m';
}

class _SheetItem {
  const _SheetItem(this.icon, this.label, this.value, {this.danger = false, this.selected = false});

  final IconData icon;
  final String label;
  final Object value;
  final bool danger;
  final bool selected;
}

class _Attachment extends StatelessWidget {
  const _Attachment({required this.icon, required this.title, required this.sub, required this.action, required this.onTap});

  final IconData icon;
  final String title;
  final String sub;
  final String action;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(12, 0, 12, 10),
      child: Pressable(
        onTap: onTap,
        scale: .98,
        child: Container(
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(
            color: Brand.cream.withValues(alpha: .85),
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: Brand.line),
          ),
          child: Row(
            children: [
              Container(
                width: 38,
                height: 38,
                decoration: BoxDecoration(color: Brand.maroon.withValues(alpha: .1), borderRadius: BorderRadius.circular(10)),
                child: Icon(icon, color: Brand.maroon, size: 19),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, maxLines: 1, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.titleSmall),
                    Text(sub, maxLines: 1, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.bodySmall),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 7),
                decoration: BoxDecoration(color: Brand.maroon, borderRadius: BorderRadius.circular(20)),
                child: Text(
                  action,
                  style: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w600),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// A post action. The icon gives a small pop when it turns on.
class _Action extends StatelessWidget {
  const _Action({required this.icon, required this.label, required this.onTap, this.on = false});

  final IconData icon;
  final String label;
  final VoidCallback onTap;
  final bool on;

  @override
  Widget build(BuildContext context) {
    final color = on ? Brand.maroon : Brand.muted;
    return InkWell(
      borderRadius: BorderRadius.circular(12),
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 10),
        child: Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            TweenAnimationBuilder<double>(
              key: ValueKey(on),
              tween: Tween(begin: on ? .7 : 1, end: 1),
              duration: const Duration(milliseconds: 320),
              curve: Curves.easeOutBack,
              builder: (context, v, child) => Transform.scale(scale: v, child: child),
              child: Icon(icon, size: 19, color: color),
            ),
            const SizedBox(width: 6),
            Flexible(
              child: Text(
                label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(color: color, fontSize: 13, fontWeight: FontWeight.w600),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
