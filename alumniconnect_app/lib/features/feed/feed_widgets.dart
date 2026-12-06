import 'dart:async';

import 'package:flutter/gestures.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:video_player/video_player.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../people/profile_screen.dart';

final _token = RegExp(r'@\[([^\[\]\n]{1,80})\]\(([0-9a-fA-F-]{36})\)');
final _link = RegExp(r'(https?://[^\s<>"]+|www\.[^\s<>"]+)', caseSensitive: false);

/// Post, comment or about text with @Name and web links drawn as links,
/// the same way the portal shows them. A mention opens the member's profile.
class RichBody extends StatelessWidget {
  const RichBody({super.key, required this.body, this.style, this.maxLines, this.onMention});

  final Map<String, dynamic> body;
  final TextStyle? style;
  final int? maxLines;
  final ValueChanged<String>? onMention;

  @override
  Widget build(BuildContext context) {
    final raw = '${body['raw'] ?? body['text'] ?? ''}';
    final base = style ?? Theme.of(context).textTheme.bodyMedium;
    final spans = <InlineSpan>[];
    var at = 0;
    for (final m in _token.allMatches(raw)) {
      if (m.start > at) spans.addAll(linkSpans(context, raw.substring(at, m.start)));
      final id = m.group(2)!;
      spans.add(
        TextSpan(
          text: '@${m.group(1)}',
          style: const TextStyle(color: Brand.maroon, fontWeight: FontWeight.w600),
          recognizer: TapGestureRecognizer()
            ..onTap = () => onMention != null ? onMention!(id) : Navigator.of(context).push(GlassRoute(builder: (_) => ProfileScreen(id: id))),
        ),
      );
      at = m.end;
    }
    if (at < raw.length) spans.addAll(linkSpans(context, raw.substring(at)));
    return Text.rich(
      TextSpan(style: base, children: spans),
      maxLines: maxLines,
      overflow: maxLines == null ? TextOverflow.clip : TextOverflow.ellipsis,
    );
  }
}

/// Plain text with any web address turned into a tappable link.
List<InlineSpan> linkSpans(BuildContext context, String text, {Color color = Brand.maroon}) {
  final out = <InlineSpan>[];
  var at = 0;
  for (final m in _link.allMatches(text)) {
    var url = m.group(0)!;
    // Leave closing punctuation outside the link, as the portal does.
    final trail = RegExp(r'[.,;:!?)\]]+$').firstMatch(url)?.group(0) ?? '';
    url = url.substring(0, url.length - trail.length);
    if (m.start > at) out.add(TextSpan(text: text.substring(at, m.start)));
    final target = url.toLowerCase().startsWith('http') ? url : 'https://$url';
    out.add(
      TextSpan(
        text: url,
        style: TextStyle(color: color, decoration: TextDecoration.underline, decorationColor: color.withValues(alpha: .5)),
        recognizer: TapGestureRecognizer()..onTap = () => launchUrl(Uri.parse(target), mode: LaunchMode.externalApplication),
      ),
    );
    if (trail.isNotEmpty) out.add(TextSpan(text: trail));
    at = m.end;
  }
  if (at < text.length) out.add(TextSpan(text: text.substring(at)));
  return out;
}

/// A post photo. Post files are private to members, so the request carries
/// the sign in token.
class AuthImage extends StatefulWidget {
  const AuthImage({super.key, required this.url, this.fit = BoxFit.cover, this.cacheWidth});

  final String url;
  final BoxFit fit;
  final int? cacheWidth;

  @override
  State<AuthImage> createState() => _AuthImageState();
}

class _AuthImageState extends State<AuthImage> {
  Map<String, String>? _headers;

  @override
  void initState() {
    super.initState();
    SessionScope.read(context).api
        .fileHeaders()
        .then((h) {
          if (mounted) setState(() => _headers = h);
        })
        .catchError((Object _) {});
  }

  @override
  Widget build(BuildContext context) {
    final headers = _headers;
    if (headers == null) return const Skeleton(height: double.infinity, radius: 0);
    return Image.network(
      widget.url,
      headers: headers,
      fit: widget.fit,
      cacheWidth: widget.cacheWidth,
      filterQuality: FilterQuality.high,
      gaplessPlayback: true,
      frameBuilder: (context, child, frame, sync) =>
          AnimatedOpacity(opacity: frame == null && !sync ? 0 : 1, duration: const Duration(milliseconds: 260), child: child),
      errorBuilder: (_, _, _) => const ColoredBox(
        color: Color(0xFFEDE4D9),
        child: Center(child: Icon(Icons.image_not_supported_outlined, color: Brand.grey)),
      ),
    );
  }
}

/// Photos and videos laid out like a small wall, as on the portal: one fills
/// the width, two stand side by side, three put one tall tile next to two,
/// four make a square and five or more show two large over three small, with
/// "+n" on the last tile. Documents follow as rows.
class MediaGrid extends StatelessWidget {
  const MediaGrid({super.key, required this.media, required this.onOpen, this.onDoubleTap, this.edge = false});

  final List<Map<String, dynamic>> media;

  /// Called with the tapped item's place in [media].
  final ValueChanged<int> onOpen;

  /// Double tap on the photos, as on Instagram: likes the post with a heart.
  final VoidCallback? onDoubleTap;

  /// Photos run edge to edge across the card, with no rounded corners.
  final bool edge;

  static bool isVisual(Map<String, dynamic> m) => m['kind'] == 'image' || m['kind'] == 'video';

  @override
  Widget build(BuildContext context) {
    final visual = media.where(isVisual).toList();
    final others = media.where((m) => !isVisual(m)).toList();
    final width = MediaQuery.sizeOf(context).width;
    final cache = (width * MediaQuery.devicePixelRatioOf(context)).round();
    const gap = 3.0;

    Widget tile(int i, {int? more}) {
      final m = visual[i];
      return GestureDetector(
        onTap: () => onOpen(media.indexOf(m)),
        child: Stack(
          fit: StackFit.expand,
          children: [
            if (m['kind'] == 'video')
              VideoTile(item: m)
            else
              AuthImage(url: '${m['thumb'] ?? ''}'.isNotEmpty ? '${m['thumb']}' : '${m['url']}', cacheWidth: cache),
            if (more != null)
              ColoredBox(
                color: Brand.deep.withValues(alpha: .55),
                child: Center(
                  child: Text(
                    '+$more',
                    style: const TextStyle(color: Colors.white, fontSize: 22, fontWeight: FontWeight.w600),
                  ),
                ),
              ),
          ],
        ),
      );
    }

    Widget row(List<Widget> tiles, {List<int>? flex}) => Row(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (var i = 0; i < tiles.length; i++) ...[if (i > 0) const SizedBox(width: gap), Expanded(flex: flex?[i] ?? 1, child: tiles[i])],
      ],
    );

    Widget grid;
    final n = visual.length;
    if (n == 0) {
      grid = const SizedBox.shrink();
    } else if (n == 1) {
      final w = (visual[0]['width'] as num?)?.toDouble() ?? (visual[0]['kind'] == 'video' ? 16 : 4);
      final h = (visual[0]['height'] as num?)?.toDouble() ?? (visual[0]['kind'] == 'video' ? 9 : 3);
      grid = AspectRatio(aspectRatio: (w / h).clamp(.8, 1.9), child: tile(0));
    } else if (n == 2) {
      grid = AspectRatio(aspectRatio: 1.6, child: row([tile(0), tile(1)]));
    } else if (n == 3) {
      grid = AspectRatio(
        aspectRatio: 1.6,
        child: row(
          [
            tile(0),
            Column(
              children: [
                Expanded(child: tile(1)),
                const SizedBox(height: gap),
                Expanded(child: tile(2)),
              ],
            ),
          ],
          flex: [3, 2],
        ),
      );
    } else if (n == 4) {
      grid = AspectRatio(
        aspectRatio: 1,
        child: Column(
          children: [
            Expanded(child: row([tile(0), tile(1)])),
            const SizedBox(height: gap),
            Expanded(child: row([tile(2), tile(3)])),
          ],
        ),
      );
    } else {
      grid = AspectRatio(
        aspectRatio: 1.2,
        child: Column(
          children: [
            Expanded(flex: 3, child: row([tile(0), tile(1)])),
            const SizedBox(height: gap),
            Expanded(flex: 2, child: row([tile(2), tile(3), tile(4, more: n > 5 ? n - 5 : null)])),
          ],
        ),
      );
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (visual.isNotEmpty)
          ClipRRect(
            borderRadius: BorderRadius.circular(edge ? 0 : 16),
            child: onDoubleTap == null ? grid : HeartBurst(onDoubleTap: onDoubleTap!, child: grid),
          ),
        for (final f in others)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
              decoration: BoxDecoration(
                color: Colors.white.withValues(alpha: .7),
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: Brand.line),
              ),
              child: Row(
                children: [
                  const Icon(Icons.picture_as_pdf_outlined, color: Brand.maroon, size: 20),
                  const SizedBox(width: 10),
                  Expanded(child: Text('${f['name'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis)),
                ],
              ),
            ),
          ),
      ],
    );
  }
}

/// A video in the wall: its first frame, a play sign and its length. Only
/// the start of the file loads, so the feed stays quick.
class VideoTile extends StatefulWidget {
  const VideoTile({super.key, required this.item});

  final Map<String, dynamic> item;

  @override
  State<VideoTile> createState() => _VideoTileState();
}

class _VideoTileState extends State<VideoTile> {
  VideoPlayerController? _player;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    final url = '${widget.item['url'] ?? ''}';
    if (url.isEmpty) return;
    try {
      final headers = await SessionScope.read(context).api.fileHeaders();
      if (!mounted) return;
      final player = VideoPlayerController.networkUrl(Uri.parse(url), httpHeaders: headers, videoPlayerOptions: VideoPlayerOptions(mixWithOthers: true));
      _player = player;
      await player.initialize();
      await player.setVolume(0);
      if (mounted) setState(() {});
    } catch (_) {
      // The play sign still shows; the full player opens on a tap.
    }
  }

  @override
  void dispose() {
    _player?.dispose();
    super.dispose();
  }

  String _length() {
    final s = (widget.item['seconds'] as num?)?.round() ?? 0;
    if (s <= 0) return '';
    return '${s ~/ 60}:${(s % 60).toString().padLeft(2, '0')}';
  }

  @override
  Widget build(BuildContext context) {
    final p = _player;
    final length = _length();
    return Stack(
      fit: StackFit.expand,
      children: [
        const ColoredBox(color: Color(0xFF1C1718)),
        if (p != null && p.value.isInitialized)
          FittedBox(
            fit: BoxFit.cover,
            clipBehavior: Clip.hardEdge,
            child: SizedBox(width: p.value.size.width, height: p.value.size.height, child: VideoPlayer(p)),
          ),
        Center(
          child: Container(
            width: 46,
            height: 46,
            decoration: BoxDecoration(color: Colors.black.withValues(alpha: .45), shape: BoxShape.circle),
            child: const Icon(Icons.play_arrow_rounded, color: Colors.white, size: 30),
          ),
        ),
        if (length.isNotEmpty)
          Positioned(
            right: 8,
            bottom: 8,
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
              decoration: BoxDecoration(color: Colors.black.withValues(alpha: .55), borderRadius: BorderRadius.circular(6)),
              child: Text(
                length,
                style: const TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.w600),
              ),
            ),
          ),
      ],
    );
  }
}

/// Plays a white heart over its child on a double tap.
class HeartBurst extends StatefulWidget {
  const HeartBurst({super.key, required this.child, required this.onDoubleTap});

  final Widget child;
  final VoidCallback onDoubleTap;

  @override
  State<HeartBurst> createState() => _HeartBurstState();
}

class _HeartBurstState extends State<HeartBurst> with SingleTickerProviderStateMixin {
  late final AnimationController _run = AnimationController(vsync: this, duration: const Duration(milliseconds: 850));

  @override
  void dispose() {
    _run.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onDoubleTap: () {
        HapticFeedback.lightImpact();
        _run.forward(from: 0);
        widget.onDoubleTap();
      },
      child: Stack(
        fit: StackFit.passthrough,
        alignment: Alignment.center,
        children: [
          widget.child,
          IgnorePointer(
            child: AnimatedBuilder(
              animation: _run,
              builder: (context, _) {
                final t = _run.value;
                if (t == 0 || t == 1) return const SizedBox.shrink();
                final scale = t < .25 ? .2 + t / .25 * .95 : (t < .45 ? 1.15 - (t - .25) / .2 * .2 : .95 + (t - .45) * .27);
                final fade = t < .7 ? 1.0 : 1 - (t - .7) / .3;
                return Opacity(
                  opacity: fade.clamp(0.0, 1.0),
                  child: Transform.scale(
                    scale: scale,
                    child: const Icon(
                      Icons.favorite_rounded,
                      size: 92,
                      color: Colors.white,
                      shadows: [Shadow(color: Color(0x66000000), blurRadius: 18)],
                    ),
                  ),
                );
              },
            ),
          ),
        ],
      ),
    );
  }
}

/// Full screen photos with pinch to zoom.
class PhotoViewer extends StatelessWidget {
  const PhotoViewer({super.key, required this.urls, this.start = 0});

  final List<String> urls;
  final int start;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.black,
      appBar: AppBar(backgroundColor: Colors.black, foregroundColor: Colors.white),
      body: PageView.builder(
        controller: PageController(initialPage: start),
        itemCount: urls.length,
        itemBuilder: (context, i) => InteractiveViewer(
          maxScale: 4,
          child: Center(
            child: AuthImage(url: urls[i], fit: BoxFit.contain),
          ),
        ),
      ),
    );
  }
}

/// Full screen photos and videos of one post, swiped side to side. Photos
/// zoom with a pinch; a video plays with sound when its page is open.
class MediaViewer extends StatefulWidget {
  const MediaViewer({super.key, required this.items, this.start = 0});

  final List<Map<String, dynamic>> items;
  final int start;

  @override
  State<MediaViewer> createState() => _MediaViewerState();
}

class _MediaViewerState extends State<MediaViewer> {
  late final _pages = PageController(initialPage: widget.start);
  late int _index = widget.start;

  @override
  void dispose() {
    _pages.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.black,
      appBar: AppBar(
        backgroundColor: Colors.black,
        foregroundColor: Colors.white,
        title: widget.items.length > 1 ? Text('${_index + 1} of ${widget.items.length}', style: const TextStyle(fontSize: 15)) : null,
      ),
      body: PageView.builder(
        controller: _pages,
        itemCount: widget.items.length,
        onPageChanged: (i) => setState(() => _index = i),
        itemBuilder: (context, i) {
          final m = widget.items[i];
          if (m['kind'] == 'video') return _VideoPage(item: m, active: i == _index);
          return InteractiveViewer(
            maxScale: 4,
            child: Center(
              child: AuthImage(url: '${m['url']}', fit: BoxFit.contain),
            ),
          );
        },
      ),
    );
  }
}

class _VideoPage extends StatefulWidget {
  const _VideoPage({required this.item, required this.active});

  final Map<String, dynamic> item;
  final bool active;

  @override
  State<_VideoPage> createState() => _VideoPageState();
}

class _VideoPageState extends State<_VideoPage> {
  VideoPlayerController? _player;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final headers = await SessionScope.read(context).api.fileHeaders();
      if (!mounted) return;
      final player = VideoPlayerController.networkUrl(Uri.parse('${widget.item['url']}'), httpHeaders: headers);
      _player = player;
      await player.initialize();
      await player.setLooping(true);
      if (widget.active) await player.play();
      if (mounted) setState(() {});
    } catch (_) {
      if (mounted) setState(() {});
    }
  }

  @override
  void didUpdateWidget(covariant _VideoPage old) {
    super.didUpdateWidget(old);
    final p = _player;
    if (p == null || !p.value.isInitialized) return;
    widget.active ? p.play() : p.pause();
  }

  @override
  void dispose() {
    _player?.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final p = _player;
    if (p == null || !p.value.isInitialized) {
      return const Center(child: CircularProgressIndicator(color: Colors.white54, strokeWidth: 2));
    }
    return GestureDetector(
      onTap: () => setState(() => p.value.isPlaying ? p.pause() : p.play()),
      child: Stack(
        alignment: Alignment.center,
        children: [
          Center(
            child: AspectRatio(aspectRatio: p.value.aspectRatio == 0 ? 16 / 9 : p.value.aspectRatio, child: VideoPlayer(p)),
          ),
          ValueListenableBuilder<VideoPlayerValue>(
            valueListenable: p,
            builder: (context, v, _) => IgnorePointer(
              child: AnimatedOpacity(
                opacity: v.isPlaying ? 0 : 1,
                duration: const Duration(milliseconds: 150),
                child: const Icon(Icons.play_arrow_rounded, size: 72, color: Colors.white70),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────
// MENTIONS WHILE TYPING
// Typing @ and a name shows matching members. A picked name shows as
// "@Full Name" in the box and is sent as the portal's mention token.
// ─────────────────────────────────────────────────────────────
class MentionController extends TextEditingController {
  MentionController({super.text});

  final Map<String, String> _picked = {};

  /// The word being typed after @, or null.
  String? get query {
    final caret = selection.baseOffset;
    if (caret < 0 || caret > text.length) return null;
    final m = RegExp(r'(?:^|\s)@(\w{1,20})$').firstMatch(text.substring(0, caret));
    return m?.group(1);
  }

  /// Remembers the mentions already in a post being edited.
  void seed(List<dynamic>? mentions) {
    for (final m in mentions ?? const []) {
      if (m is Map && m['name'] != null && m['id'] != null) _picked['${m['name']}'] = '${m['id']}';
    }
  }

  void pick(String name, String id) {
    final caret = selection.baseOffset;
    final before = text.substring(0, caret);
    final start = before.lastIndexOf('@');
    final after = text.substring(caret);
    final inserted = '@$name ';
    value = TextEditingValue(
      text: '${text.substring(0, start)}$inserted$after',
      selection: TextSelection.collapsed(offset: start + inserted.length),
    );
    _picked[name] = id;
  }

  /// The text with each picked @Name turned into a mention token.
  String get forServer {
    var out = text.trim();
    final names = _picked.keys.toList()..sort((a, b) => b.length.compareTo(a.length));
    for (final name in names) {
      out = out.replaceAll('@$name', '@[$name](${_picked[name]})');
    }
    return out;
  }

  void reset() {
    clear();
    _picked.clear();
  }
}

/// The member list that appears while someone types @name.
class MentionSuggestions extends StatefulWidget {
  const MentionSuggestions({super.key, required this.controller});

  final MentionController controller;

  @override
  State<MentionSuggestions> createState() => _MentionSuggestionsState();
}

class _MentionSuggestionsState extends State<MentionSuggestions> {
  List<Map<String, dynamic>> _people = const [];
  String? _last;
  Timer? _wait;

  @override
  void initState() {
    super.initState();
    widget.controller.addListener(_changed);
  }

  @override
  void dispose() {
    widget.controller.removeListener(_changed);
    _wait?.cancel();
    super.dispose();
  }

  void _changed() {
    final q = widget.controller.query;
    if (q == _last) return;
    _last = q;
    _wait?.cancel();
    if (q == null) {
      setState(() => _people = const []);
      return;
    }
    _wait = Timer(const Duration(milliseconds: 250), () => _search(q));
  }

  Future<void> _search(String q) async {
    try {
      final data = await SessionScope.read(context).api.get('/members/find/', query: {'q': q});
      if (!mounted || _last != q) return;
      setState(() => _people = List<Map<String, dynamic>>.from((data['people'] as List?) ?? const []).take(5).toList());
    } on ApiError {
      if (mounted) setState(() => _people = const []);
    }
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedSize(
      duration: const Duration(milliseconds: 200),
      curve: Curves.easeOut,
      child: _people.isEmpty
          ? const SizedBox(width: double.infinity)
          : Glass(
              blur: false,
              radius: 16,
              padding: const EdgeInsets.symmetric(vertical: 4),
              child: Column(
                children: [
                  for (final p in _people)
                    ListTile(
                      dense: true,
                      leading: Avatar(photo: '${p['photo'] ?? ''}', initials: '${p['initials'] ?? ''}', size: 32),
                      title: Text('${p['name'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis),
                      subtitle: Text('${p['reason'] ?? p['class_label'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis),
                      onTap: () {
                        widget.controller.pick('${p['name']}', '${p['id']}');
                        setState(() => _people = const []);
                      },
                    ),
                ],
              ),
            ),
    );
  }
}

/// Choosing why a post is reported, as on the portal.
Future<void> reportPost(BuildContext context, String postId) async {
  const reasons = [
    ('spam', 'Spam or selling'),
    ('abuse', 'Abusive or hateful'),
    ('false', 'False information'),
    ('private', 'Shares private details'),
    ('other', 'Something else'),
  ];
  final reason = await showModalBottomSheet<String>(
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
              const Padding(
                padding: EdgeInsets.fromLTRB(18, 8, 18, 6),
                child: Align(
                  alignment: Alignment.centerLeft,
                  child: Text('Why are you reporting this post?', style: TextStyle(fontWeight: FontWeight.w600)),
                ),
              ),
              for (final r in reasons) ListTile(title: Text(r.$2), onTap: () => Navigator.pop(context, r.$1)),
            ],
          ),
        ),
      ),
    ),
  );
  if (reason == null || !context.mounted) return;
  try {
    final data = await SessionScope.read(context).api.post('/posts/$postId/report/', body: {'reason': reason});
    if (context.mounted) toast(context, '${data['message'] ?? 'Thank you.'}');
  } on ApiError catch (e) {
    if (context.mounted) toast(context, e.message);
  }
}
