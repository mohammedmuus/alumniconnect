import 'dart:async';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/format.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../messages/chat_screen.dart';
import '../messages/pick_person.dart';
import '../people/person_tap.dart';
import 'feed_widgets.dart';

/// Comments on one post, with one level of replies, likes, search and
/// mentions. Pops with the new comment count.
class CommentsScreen extends StatefulWidget {
  const CommentsScreen({super.key, required this.post});

  final Map<String, dynamic> post;

  @override
  State<CommentsScreen> createState() => _CommentsScreenState();
}

class _CommentsScreenState extends State<CommentsScreen> {
  final _text = MentionController();
  final _search = TextEditingController();
  final _focus = FocusNode();
  List<Map<String, dynamic>>? _comments;
  int _total = 0;
  String? _error;
  Map<String, dynamic>? _replyTo;
  Timer? _wait;
  bool _searching = false;

  /// Threads whose replies are showing. Replies start folded, as on TikTok.
  final Set<Object?> _open = {};

  String get _id => '${widget.post['id']}';

  @override
  void initState() {
    super.initState();
    _total = (widget.post['comment_count'] as int?) ?? 0;
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  @override
  void dispose() {
    _text.dispose();
    _search.dispose();
    _focus.dispose();
    _wait?.cancel();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final q = _search.text.trim();
      final data = await SessionScope.read(context).api.get('/posts/$_id/comments/', query: {if (q.isNotEmpty) 'q': q});
      if (!mounted) return;
      setState(() {
        _comments = List<Map<String, dynamic>>.from((data['comments'] as List?) ?? const []);
        _total = (data['total'] as int?) ?? _total;
        _error = null;
      });
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  void _searchChanged(String _) {
    _wait?.cancel();
    _wait = Timer(const Duration(milliseconds: 350), _load);
  }

  Future<void> _send() async {
    final body = _text.forServer;
    if (body.isEmpty) return;
    try {
      final data = await SessionScope.read(context).api.post('/posts/$_id/comments/', body: {
        'body': body,
        if (_replyTo != null) 'parent': _replyTo!['id'],
      });
      if (!mounted) return;
      HapticFeedback.lightImpact();
      _text.reset();
      final thread = _replyTo?['thread'] ?? _replyTo?['id'];
      setState(() {
        if (thread != null) _open.add(thread);
        _replyTo = null;
        _total = (data['count'] as int?) ?? _total + 1;
      });
      await _load();
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Future<void> _like(Map<String, dynamic> c) async {
    try {
      final data = await SessionScope.read(context).api.post('/comments/${c['id']}/like/');
      if (!mounted) return;
      setState(() {
        c['liked'] = data['on'] == true;
        c['like_count'] = data['count'] ?? c['like_count'];
      });
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Future<void> _delete(Map<String, dynamic> c) async {
    final yes = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: Colors.white.withValues(alpha: .95),
        title: const Text('Delete this comment?'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Keep it')),
          FilledButton(style: FilledButton.styleFrom(backgroundColor: Brand.red), onPressed: () => Navigator.pop(context, true), child: const Text('Delete')),
        ],
      ),
    );
    if (yes != true || !mounted) return;
    try {
      final data = await SessionScope.read(context).api.delete('/comments/${c['id']}/');
      if (!mounted) return;
      setState(() => _total = (data['count'] as int?) ?? _total);
      await _load();
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  /// Sends the comment to a connection's inbox, with an optional note.
  Future<void> _share(Map<String, dynamic> c) async {
    final to = await pickConnection(context, title: 'Send to a connection', withNote: true);
    if (to == null || !mounted) return;
    try {
      final data = await SessionScope.read(context).api.post('/comments/${c['id']}/share/', body: {'to': to['id'], 'note': to['note'] ?? ''});
      if (mounted) toast(context, '${data['message'] ?? 'Sent.'}');
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  /// Replies to the comment in private. Without a connection the author's
  /// profile opens so you can connect first.
  Future<void> _private(Map<String, dynamic> c) async {
    try {
      final data = await SessionScope.read(context).api.get('/comments/${c['id']}/private/');
      if (!mounted) return;
      final member = Map<String, dynamic>.from((data['member'] as Map?) ?? const {});
      if (data['allowed'] == true) {
        final comment = (data['comment'] as Map?)?.cast<String, dynamic>() ?? const {};
        await Navigator.of(context).push(GlassRoute(
          builder: (_) => ChatScreen(person: member, comment: {'id': comment['id'], 'author': member['name'] ?? '', 'text': comment['text'] ?? ''}),
        ));
      } else {
        toast(context, '${data['message'] ?? ''}');
        await openPerson(context, member, askFirst: false);
      }
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  void _reply(Map<String, dynamic> c, {Object? thread}) {
    setState(() => _replyTo = {...c, 'thread': thread ?? c['id']});
    _focus.requestFocus();
  }

  /// Long press on a comment: the less used actions, kept out of the way.
  Future<void> _more(Map<String, dynamic> c, {Object? thread}) async {
    final pick = await showModalBottomSheet<String>(
      context: context,
      backgroundColor: Colors.transparent,
      builder: (context) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Glass(
            padding: const EdgeInsets.symmetric(vertical: 6),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                ListTile(leading: const Icon(Icons.reply_rounded, color: Brand.maroon), title: const Text('Reply'), onTap: () => Navigator.pop(context, 'reply')),
                ListTile(leading: const Icon(Icons.send_outlined, color: Brand.maroon), title: const Text('Send to a connection'), onTap: () => Navigator.pop(context, 'send')),
                if (c['mine'] != true)
                  ListTile(leading: const Icon(Icons.mail_outline_rounded, color: Brand.maroon), title: const Text('Reply in private'), onTap: () => Navigator.pop(context, 'private')),
                if (c['can_delete'] == true)
                  ListTile(
                    leading: const Icon(Icons.delete_outline_rounded, color: Brand.red),
                    title: const Text('Delete', style: TextStyle(color: Brand.red)),
                    onTap: () => Navigator.pop(context, 'delete'),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
    if (!mounted) return;
    switch (pick) {
      case 'reply':
        _reply(c, thread: thread);
      case 'send':
        await _share(c);
      case 'private':
        await _private(c);
      case 'delete':
        await _delete(c);
    }
  }

  @override
  Widget build(BuildContext context) {
    final comments = _comments;
    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) Navigator.of(context).pop(_total);
      },
      child: GlassScaffold(
        title: _total == 0 ? 'Comments' : countLabel(_total, 'comment', 'comments'),
        actions: [
          IconButton(
            tooltip: 'Search comments',
            onPressed: () => setState(() {
              _searching = !_searching;
              if (!_searching && _search.text.isNotEmpty) {
                _search.clear();
                _load();
              }
            }),
            icon: Icon(_searching ? Icons.close_rounded : Icons.search_rounded),
          ),
        ],
        body: Column(
          children: [
            if (_searching)
              Padding(
                padding: Layout.page(context, top: 10, bottom: 0),
                child: TextField(
                  controller: _search,
                  autofocus: true,
                  onChanged: _searchChanged,
                  decoration: const InputDecoration(hintText: 'Search comments', prefixIcon: Icon(Icons.search_rounded, size: 20)),
                ),
              ),
            Expanded(
              child: _error != null && comments == null
                  ? EmptyState(icon: Icons.wifi_off_rounded, title: 'Could not load comments', text: _error, action: 'Try again', onAction: _load)
                  : comments == null
                      ? ListView(padding: Layout.page(context), children: const [_CommentSkeleton(), _CommentSkeleton(), _CommentSkeleton()])
                      : comments.isEmpty
                          ? EmptyState(
                              icon: Icons.mode_comment_outlined,
                              title: _search.text.isEmpty ? 'No comments yet' : 'No comments match',
                              text: _search.text.isEmpty ? 'Be the first to comment.' : null,
                            )
                          : RefreshIndicator(
                              color: Brand.maroon,
                              onRefresh: _load,
                              child: ListView.builder(
                                padding: Layout.page(context, top: 12),
                                itemCount: comments.length,
                                itemBuilder: (context, i) {
                                  final c = comments[i];
                                  final replies = List<Map<String, dynamic>>.from((c['replies'] as List?) ?? const []);
                                  // A search hit inside a thread opens it so the match shows.
                                  final open = _open.contains(c['id']) || replies.any((r) => r['hit'] == true);
                                  return Reveal(
                                    delay: Reveal.step(i),
                                    offset: 10,
                                    child: Padding(
                                      padding: const EdgeInsets.only(bottom: 18),
                                      child: Column(
                                        crossAxisAlignment: CrossAxisAlignment.stretch,
                                        children: [
                                          _CommentTile(comment: c, onLike: () => _like(c), onReply: () => _reply(c), onMore: () => _more(c)),
                                          if (replies.isNotEmpty)
                                            AnimatedSize(
                                              duration: const Duration(milliseconds: 240),
                                              curve: Curves.easeOutCubic,
                                              alignment: Alignment.topCenter,
                                              child: Column(
                                                crossAxisAlignment: CrossAxisAlignment.stretch,
                                                children: [
                                                  if (open)
                                                    for (final r in replies)
                                                      Padding(
                                                        padding: const EdgeInsets.only(left: 46, top: 12),
                                                        child: _CommentTile(
                                                          comment: r,
                                                          small: true,
                                                          onLike: () => _like(r),
                                                          onReply: () => _reply(r, thread: c['id']),
                                                          onMore: () => _more(r, thread: c['id']),
                                                        ),
                                                      ),
                                                  _ThreadToggle(
                                                    open: open,
                                                    count: replies.length,
                                                    onTap: () => setState(() => open ? _open.remove(c['id']) : _open.add(c['id'])),
                                                  ),
                                                ],
                                              ),
                                            ),
                                        ],
                                      ),
                                    ),
                                  );
                                },
                              ),
                            ),
            ),
            Padding(
              padding: Layout.page(context, top: 0, bottom: 0),
              child: MentionSuggestions(controller: _text),
            ),
            Glass(
              radius: 0,
              shadow: false,
              tint: .62,
              padding: EdgeInsets.fromLTRB(12, 8, 8, 8 + MediaQuery.paddingOf(context).bottom),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (_replyTo != null)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 6, left: 4),
                      child: Row(
                        children: [
                          const Icon(Icons.reply_rounded, size: 16, color: Brand.maroon),
                          const SizedBox(width: 6),
                          Expanded(
                            child: Text(
                              'Replying to ${(_replyTo!['author'] as Map?)?['first_name'] ?? ''}',
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(fontSize: 12.5, color: Brand.muted),
                            ),
                          ),
                          GestureDetector(onTap: () => setState(() => _replyTo = null), child: const Icon(Icons.close_rounded, size: 18, color: Brand.muted)),
                        ],
                      ),
                    ),
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.end,
                    children: [
                      Expanded(
                        child: TextField(
                          controller: _text,
                          focusNode: _focus,
                          minLines: 1,
                          maxLines: 5,
                          maxLength: 1500,
                          buildCounter: (_, {required currentLength, required isFocused, maxLength}) => null,
                          textCapitalization: TextCapitalization.sentences,
                          decoration: const InputDecoration(hintText: 'Write a comment. Type @ to mention.'),
                        ),
                      ),
                      const SizedBox(width: 6),
                      _SendButton(onSend: _send),
                    ],
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _SendButton extends StatefulWidget {
  const _SendButton({required this.onSend});

  final Future<void> Function() onSend;

  @override
  State<_SendButton> createState() => _SendButtonState();
}

class _SendButtonState extends State<_SendButton> {
  bool _busy = false;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: 46,
      height: 46,
      child: IconButton.filled(
        style: IconButton.styleFrom(backgroundColor: Brand.maroon, foregroundColor: Colors.white),
        tooltip: 'Send',
        onPressed: _busy
            ? null
            : () async {
                setState(() => _busy = true);
                try {
                  await widget.onSend();
                } finally {
                  if (mounted) setState(() => _busy = false);
                }
              },
        icon: _busy
            ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
            : const Icon(Icons.send_rounded, size: 19),
      ),
    );
  }
}

/// One comment, TikTok style: no bubble, name above the words, the time
/// and Reply under them and the like heart on the right. Long press for
/// the other actions.
class _CommentTile extends StatelessWidget {
  const _CommentTile({required this.comment, required this.onLike, required this.onReply, required this.onMore, this.small = false});

  final Map<String, dynamic> comment;
  final VoidCallback onLike;
  final VoidCallback onReply;
  final VoidCallback onMore;
  final bool small;

  @override
  Widget build(BuildContext context) {
    final c = comment;
    final author = (c['author'] as Map?)?.cast<String, dynamic>() ?? const {};
    final likes = (c['like_count'] as int?) ?? 0;
    final liked = c['liked'] == true;
    final tt = Theme.of(context).textTheme;
    return GestureDetector(
      behavior: HitTestBehavior.opaque,
      onLongPress: () {
        HapticFeedback.selectionClick();
        onMore();
      },
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 300),
        padding: const EdgeInsets.symmetric(vertical: 2),
        decoration: BoxDecoration(color: c['hit'] == true ? Brand.gold.withValues(alpha: .22) : Colors.transparent, borderRadius: BorderRadius.circular(10)),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            GestureDetector(onTap: () => openPerson(context, author, askFirst: false), child: PersonAvatar(person: author, size: small ? 28 : 36)),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('${author['name'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis, style: tt.bodySmall?.copyWith(fontSize: 12.5, color: Brand.muted, fontWeight: FontWeight.w600)),
                  const SizedBox(height: 2),
                  RichBody(body: (c['body'] as Map?)?.cast<String, dynamic>() ?? const {}, style: tt.bodyMedium?.copyWith(fontSize: 14, height: 1.35)),
                  const SizedBox(height: 4),
                  Row(
                    children: [
                      Text(timeAgo('${c['created_at'] ?? ''}'), style: tt.bodySmall?.copyWith(fontSize: 11.5, color: Brand.grey)),
                      const SizedBox(width: 14),
                      GestureDetector(
                        onTap: onReply,
                        child: const Text('Reply', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: Brand.muted)),
                      ),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(width: 6),
            _LikeHeart(liked: liked, count: likes, onTap: onLike),
          ],
        ),
      ),
    );
  }
}

/// The heart on the right of a comment, with its count under it.
class _LikeHeart extends StatelessWidget {
  const _LikeHeart({required this.liked, required this.count, required this.onTap});

  final bool liked;
  final int count;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return InkResponse(
      onTap: () {
        HapticFeedback.lightImpact();
        onTap();
      },
      radius: 22,
      child: SizedBox(
        width: 36,
        child: Column(
          children: [
            const SizedBox(height: 4),
            AnimatedSwitcher(
              duration: const Duration(milliseconds: 220),
              transitionBuilder: (child, a) => ScaleTransition(scale: Tween(begin: .6, end: 1.0).animate(CurvedAnimation(parent: a, curve: Curves.easeOutBack)), child: child),
              child: Icon(
                liked ? Icons.favorite_rounded : Icons.favorite_border_rounded,
                key: ValueKey(liked),
                size: 19,
                color: liked ? Brand.maroon : Brand.grey,
              ),
            ),
            if (count > 0) Text('$count', style: TextStyle(fontSize: 11, color: liked ? Brand.maroon : Brand.grey)),
          ],
        ),
      ),
    );
  }
}

/// "View 3 replies" under a comment, and "Hide" once they are open.
class _ThreadToggle extends StatelessWidget {
  const _ThreadToggle({required this.open, required this.count, required this.onTap});

  final bool open;
  final int count;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(left: 46, top: 8),
      child: GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTap: onTap,
        child: Row(
          children: [
            Container(width: 22, height: 1, color: Brand.line),
            const SizedBox(width: 8),
            Text(
              open ? 'Hide replies' : (count == 1 ? 'View 1 reply' : 'View $count replies'),
              style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: Brand.muted),
            ),
            Icon(open ? Icons.keyboard_arrow_up_rounded : Icons.keyboard_arrow_down_rounded, size: 18, color: Brand.muted),
          ],
        ),
      ),
    );
  }
}

class _CommentSkeleton extends StatelessWidget {
  const _CommentSkeleton();

  @override
  Widget build(BuildContext context) {
    return const Padding(
      padding: EdgeInsets.only(bottom: 14),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Skeleton(height: 36, width: 36, radius: 18),
          SizedBox(width: 8),
          Expanded(child: Skeleton(height: 58, radius: 14)),
        ],
      ),
    );
  }
}
