import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:video_player/video_player.dart';

import '../../core/api.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../messages/share_sheet.dart';
import '../people/person_tap.dart';
import 'comments_screen.dart';

/// Videos from posts, one full screen at a time. Swipe up for the next.
/// Only the video on screen plays; the next one is made ready while you
/// watch, so it starts at once.
class ReelsScreen extends StatefulWidget {
  const ReelsScreen({super.key});

  @override
  State<ReelsScreen> createState() => _ReelsScreenState();
}

class _ReelsScreenState extends State<ReelsScreen> {
  final _pages = PageController();
  final List<Map<String, dynamic>> _reels = [];
  final Map<int, VideoPlayerController> _players = {};
  Map<String, String> _headers = const {};
  String _before = '';
  bool _more = true;
  bool _loading = false;
  bool _sound = false;
  int _index = 0;
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      try {
        _headers = await SessionScope.read(context).api.fileHeaders();
      } catch (_) {
        // Loading the videos below shows the error if there is one.
      }
      await _load();
      _prepare(0);
    });
  }

  @override
  void dispose() {
    for (final p in _players.values) {
      p.dispose();
    }
    _pages.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    if (_loading || !_more) return;
    _loading = true;
    try {
      final data = await SessionScope.read(context).api.get('/reels/', query: {if (_before.isNotEmpty) 'before': _before});
      if (!mounted) return;
      setState(() {
        _reels.addAll([for (final r in (data['reels'] as List?) ?? const []) Map<String, dynamic>.from(r as Map)]);
        _before = '${data['before'] ?? ''}';
        _more = data['has_more'] == true;
        _error = null;
      });
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      _loading = false;
    }
  }

  /// Keeps players for the video on screen and its neighbours, and lets the rest go.
  void _prepare(int index) {
    for (final i in _players.keys.toList()) {
      if ((i - index).abs() > 1) _players.remove(i)?.dispose();
    }
    for (final i in [index, index + 1, index - 1]) {
      if (i < 0 || i >= _reels.length || _players.containsKey(i)) continue;
      final video = (_reels[i]['video'] as Map?)?.cast<String, dynamic>();
      final url = '${video?['url'] ?? ''}';
      if (url.isEmpty) continue;
      final player = VideoPlayerController.networkUrl(Uri.parse(url), httpHeaders: _headers, videoPlayerOptions: VideoPlayerOptions(mixWithOthers: true));
      _players[i] = player;
      player
          .initialize()
          .then((_) {
            if (!mounted || _players[i] != player) return;
            player.setLooping(true);
            player.setVolume(_sound ? 1 : 0);
            if (i == _index) player.play();
            setState(() {});
          })
          .catchError((Object _) {});
    }
    for (final entry in _players.entries) {
      if (entry.key == index) {
        if (entry.value.value.isInitialized) entry.value.play();
      } else {
        entry.value.pause();
      }
    }
    if (index >= _reels.length - 3) _load();
  }

  void _toggleSound() {
    setState(() => _sound = !_sound);
    for (final p in _players.values) {
      p.setVolume(_sound ? 1 : 0);
    }
  }

  Future<void> _like(int i) async {
    final r = _reels[i];
    final was = r['liked'] == true;
    HapticFeedback.lightImpact();
    setState(() => _reels[i] = {...r, 'liked': !was, 'like_count': ((r['like_count'] as int?) ?? 0) + (was ? -1 : 1)});
    try {
      final data = await SessionScope.read(context).api.post('/posts/${r['id']}/like/');
      if (mounted) setState(() => _reels[i] = {..._reels[i], 'liked': data['on'] == true, 'like_count': data['count'] ?? _reels[i]['like_count']});
    } on ApiError catch (e) {
      if (mounted) {
        setState(() => _reels[i] = r);
        toast(context, e.message);
      }
    }
  }

  Future<void> _comments(int i) async {
    _players[i]?.pause();
    final count = await Navigator.of(context).push<int>(MaterialPageRoute(builder: (_) => CommentsScreen(post: _reels[i])));
    if (!mounted) return;
    if (count != null) setState(() => _reels[i] = {..._reels[i], 'comment_count': count});
    if (i == _index) _players[i]?.play();
  }

  @override
  Widget build(BuildContext context) {
    final pad = MediaQuery.paddingOf(context);
    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: SystemUiOverlayStyle.light,
      child: Scaffold(
        backgroundColor: Colors.black,
        body: Stack(
          children: [
            if (_reels.isEmpty)
              Center(
                child: _error != null
                    ? Padding(
                        padding: const EdgeInsets.all(24),
                        child: Text(
                          _error!,
                          textAlign: TextAlign.center,
                          style: const TextStyle(color: Colors.white),
                        ),
                      )
                    : _more || _loading
                    ? const CircularProgressIndicator(color: Colors.white)
                    : const Padding(
                        padding: EdgeInsets.all(24),
                        child: Text(
                          'No videos yet. Videos people share in posts show here.',
                          textAlign: TextAlign.center,
                          style: TextStyle(color: Colors.white),
                        ),
                      ),
              )
            else
              PageView.builder(
                controller: _pages,
                scrollDirection: Axis.vertical,
                itemCount: _reels.length,
                onPageChanged: (i) {
                  _index = i;
                  _prepare(i);
                },
                itemBuilder: (context, i) => _Reel(
                  reel: _reels[i],
                  player: _players[i],
                  sound: _sound,
                  onSound: _toggleSound,
                  onLike: () => _like(i),
                  onComments: () => _comments(i),
                  onShare: () => shareOptions(context, kind: 'post', id: '${_reels[i]['id']}'),
                  bottom: pad.bottom,
                ),
              ),
            Positioned(
              top: pad.top + 8,
              left: 8,
              child: IconButton.filled(
                style: IconButton.styleFrom(backgroundColor: Colors.black45),
                tooltip: 'Back',
                onPressed: () => Navigator.of(context).maybePop(),
                icon: const Icon(Icons.arrow_back_rounded, color: Colors.white),
              ),
            ),
            Positioned(
              top: pad.top + 8,
              right: 8,
              child: IconButton.filled(
                style: IconButton.styleFrom(backgroundColor: _sound ? Brand.maroon : Colors.black45),
                tooltip: _sound ? 'Turn sound off' : 'Turn sound on',
                onPressed: _toggleSound,
                icon: Icon(_sound ? Icons.volume_up_rounded : Icons.volume_off_rounded, color: Colors.white),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _Reel extends StatelessWidget {
  const _Reel({
    required this.reel,
    required this.player,
    required this.sound,
    required this.onSound,
    required this.onLike,
    required this.onComments,
    required this.onShare,
    required this.bottom,
  });

  final Map<String, dynamic> reel;
  final VideoPlayerController? player;
  final bool sound;
  final VoidCallback onSound;
  final VoidCallback onLike;
  final VoidCallback onComments;
  final VoidCallback onShare;
  final double bottom;

  @override
  Widget build(BuildContext context) {
    final p = player;
    final author = (reel['author'] as Map?)?.cast<String, dynamic>() ?? const {};
    final body = '${(reel['body'] as Map?)?['text'] ?? ''}';
    final ready = p != null && p.value.isInitialized;
    return Stack(
      fit: StackFit.expand,
      children: [
        GestureDetector(
          onTap: () {
            if (!ready) return;
            p.value.isPlaying ? p.pause() : p.play();
          },
          onDoubleTap: reel['liked'] == true ? null : onLike,
          child: ColoredBox(
            color: Colors.black,
            child: Center(
              child: ready
                  ? AspectRatio(aspectRatio: p.value.aspectRatio == 0 ? 9 / 16 : p.value.aspectRatio, child: VideoPlayer(p))
                  : const CircularProgressIndicator(color: Colors.white54, strokeWidth: 2),
            ),
          ),
        ),
        if (ready)
          ValueListenableBuilder<VideoPlayerValue>(
            valueListenable: p,
            builder: (context, v, _) => IgnorePointer(
              child: AnimatedOpacity(
                opacity: v.isPlaying ? 0 : 1,
                duration: const Duration(milliseconds: 150),
                child: const Center(child: Icon(Icons.play_arrow_rounded, size: 72, color: Colors.white70)),
              ),
            ),
          ),
        Positioned(
          left: 0,
          right: 72,
          bottom: 0,
          child: DecoratedBox(
            decoration: const BoxDecoration(
              gradient: LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter, colors: [Colors.transparent, Colors.black54]),
            ),
            child: Padding(
              padding: EdgeInsets.fromLTRB(16, 40, 8, 18 + bottom),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  GestureDetector(
                    onTap: () => openPerson(context, author, askFirst: false),
                    child: Row(
                      children: [
                        Avatar(photo: '${author['photo'] ?? ''}', initials: '${author['initials'] ?? ''}', size: 32),
                        const SizedBox(width: 8),
                        Flexible(
                          child: Text(
                            '${author['name'] ?? ''}',
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700),
                          ),
                        ),
                      ],
                    ),
                  ),
                  if (body.isNotEmpty) ...[
                    const SizedBox(height: 8),
                    Text(
                      body,
                      maxLines: 3,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(color: Colors.white, height: 1.4),
                    ),
                  ],
                ],
              ),
            ),
          ),
        ),
        Positioned(
          right: 6,
          bottom: 18 + bottom,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              _Action(
                icon: reel['liked'] == true ? Icons.favorite_rounded : Icons.favorite_border_rounded,
                color: reel['liked'] == true ? const Color(0xFFFF5A6E) : Colors.white,
                label: '${reel['like_count'] ?? 0}',
                tooltip: 'Like',
                onTap: onLike,
              ),
              _Action(icon: Icons.mode_comment_outlined, label: '${reel['comment_count'] ?? 0}', tooltip: 'Comments', onTap: onComments),
              _Action(icon: Icons.ios_share_rounded, label: '', tooltip: 'Share', onTap: onShare),
            ],
          ),
        ),
      ],
    );
  }
}

class _Action extends StatelessWidget {
  const _Action({required this.icon, required this.label, required this.tooltip, required this.onTap, this.color = Colors.white});

  final IconData icon;
  final String label;
  final String tooltip;
  final VoidCallback onTap;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(top: 10),
      child: Column(
        children: [
          IconButton.filled(
            style: IconButton.styleFrom(backgroundColor: Colors.black38),
            tooltip: tooltip,
            onPressed: onTap,
            icon: Icon(icon, color: color, size: 26),
          ),
          if (label.isNotEmpty)
            Text(
              label,
              style: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w600),
            ),
        ],
      ),
    );
  }
}
