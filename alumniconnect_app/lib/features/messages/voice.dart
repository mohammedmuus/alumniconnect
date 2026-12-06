import 'dart:async';
import 'dart:io';
import 'dart:math' as math;

import 'package:audioplayers/audioplayers.dart';
import 'package:flutter/scheduler.dart' show Ticker;
import 'package:material_ui/material_ui.dart';
import 'package:record/record.dart';

import '../../core/api.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';

String clock(Duration d) {
  final s = d.inSeconds;
  return '${s ~/ 60}:${(s % 60).toString().padLeft(2, '0')}';
}

/// Records one voice note of up to five minutes, as on the portal.
class VoiceRecorder {
  final AudioRecorder _rec = AudioRecorder();
  DateTime? _started;
  String? _path;

  static const limit = Duration(minutes: 5);

  Duration get elapsed => _started == null ? Duration.zero : DateTime.now().difference(_started!);

  /// Returns false when the microphone is not allowed.
  Future<bool> start() async {
    if (!await _rec.hasPermission()) return false;
    final dir = await Directory.systemTemp.createTemp('voice');
    _path = '${dir.path}/voice-note.m4a';
    await _rec.start(const RecordConfig(encoder: AudioEncoder.aacLc, bitRate: 64000, sampleRate: 44100, numChannels: 1), path: _path!);
    _started = DateTime.now();
    return true;
  }

  /// Stops and returns the file and its length in seconds.
  Future<(String, int)?> finish() async {
    final seconds = elapsed.inSeconds;
    final path = await _rec.stop();
    _started = null;
    if (path == null || seconds < 1) return null;
    return (path, seconds);
  }

  Future<void> cancel() async {
    _started = null;
    await _rec.cancel();
  }

  Future<void> dispose() => _rec.dispose();
}

/// The bar that replaces the message box while recording.
class RecordingBar extends StatefulWidget {
  const RecordingBar({super.key, required this.recorder, required this.onCancel, required this.onSend});

  final VoiceRecorder recorder;
  final VoidCallback onCancel;
  final VoidCallback onSend;

  @override
  State<RecordingBar> createState() => _RecordingBarState();
}

class _RecordingBarState extends State<RecordingBar> with SingleTickerProviderStateMixin {
  late final Timer _tick;
  late final AnimationController _pulse = AnimationController(vsync: this, duration: const Duration(milliseconds: 900))..repeat(reverse: true);

  @override
  void initState() {
    super.initState();
    _tick = Timer.periodic(const Duration(milliseconds: 250), (_) {
      if (!mounted) return;
      if (widget.recorder.elapsed >= VoiceRecorder.limit) {
        widget.onSend();
        return;
      }
      setState(() {});
    });
  }

  @override
  void dispose() {
    _tick.cancel();
    _pulse.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        IconButton(tooltip: 'Cancel', onPressed: widget.onCancel, icon: const Icon(Icons.delete_outline_rounded, color: Brand.red)),
        FadeTransition(
          opacity: Tween(begin: .35, end: 1.0).animate(_pulse),
          child: Container(width: 10, height: 10, decoration: const BoxDecoration(color: Brand.red, shape: BoxShape.circle)),
        ),
        const SizedBox(width: 8),
        Expanded(child: Text('Recording ${clock(widget.recorder.elapsed)}', style: const TextStyle(fontWeight: FontWeight.w600))),
        IconButton.filled(
          tooltip: 'Send voice note',
          onPressed: widget.onSend,
          style: IconButton.styleFrom(backgroundColor: Brand.maroon),
          icon: const Icon(Icons.send_rounded, size: 20, color: Colors.white),
        ),
      ],
    );
  }
}

/// Plays a voice note from a conversation. The file is private, so it is
/// fetched with the sign in token and played from the phone's cache.
class VoiceNote extends StatefulWidget {
  const VoiceNote({super.key, required this.url, required this.seconds, required this.mine});

  final String url;
  final int seconds;
  final bool mine;

  @override
  State<VoiceNote> createState() => _VoiceNoteState();
}

/// A voice note with a waveform: the played part fills in as it plays,
/// the bars near the playhead move gently, and a tap or drag on the wave
/// jumps to that point. Tap the speed chip for 1x, 1.5x or 2x.
class _VoiceNoteState extends State<VoiceNote> with SingleTickerProviderStateMixin {
  final AudioPlayer _player = AudioPlayer();
  final List<StreamSubscription<Object?>> _subs = [];
  late final Ticker _ticker = createTicker(_tick);
  late final List<double> _bars = _shape(widget.url);
  String? _file;
  bool _loading = false;
  PlayerState _state = PlayerState.stopped;
  Duration _at = Duration.zero;
  Duration _reported = Duration.zero;
  DateTime _reportedAt = DateTime.now();
  Duration? _length;
  double _speed = 1;
  double _wave = 0;

  @override
  void initState() {
    super.initState();
    _subs.add(_player.onPlayerStateChanged.listen((s) {
      if (!mounted) return;
      setState(() => _state = s);
      if (s == PlayerState.playing) {
        _reportedAt = DateTime.now();
        if (!_ticker.isActive) _ticker.start();
      } else {
        _ticker.stop();
      }
    }));
    _subs.add(_player.onPositionChanged.listen((p) {
      _reported = p;
      _reportedAt = DateTime.now();
      if (mounted && _state != PlayerState.playing) setState(() => _at = p);
    }));
    _subs.add(_player.onDurationChanged.listen((d) {
      if (mounted && d > Duration.zero) setState(() => _length = d);
    }));
    _subs.add(_player.onPlayerComplete.listen((_) {
      _ticker.stop();
      _reported = Duration.zero;
      if (mounted) setState(() => _at = Duration.zero);
    }));
  }

  @override
  void dispose() {
    _ticker.dispose();
    for (final s in _subs) {
      s.cancel();
    }
    _player.dispose();
    super.dispose();
  }

  /// How long the note is. Some phones report zero for notes recorded in a
  /// browser, so the length saved with the message is used then.
  Duration get _total {
    final d = _length;
    if (d != null && d > Duration.zero) return d;
    return Duration(seconds: widget.seconds);
  }

  /// The same note always draws the same wave.
  static List<double> _shape(String seed) {
    var h = seed.hashCode & 0x7fffffff;
    return List.generate(32, (i) {
      h = (h * 1103515245 + 12345) & 0x7fffffff;
      final base = .28 + (h % 1000) / 1000 * .72;
      return i < 2 || i > 29 ? base * .55 : base;
    });
  }

  /// Moves the playhead smoothly between the player's own updates.
  void _tick(Duration _) {
    if (_dragging) return;
    final total = _total;
    final since = DateTime.now().difference(_reportedAt) * _speed;
    var next = _reported + since;
    if (total > Duration.zero && next > total) next = total;
    setState(() {
      _at = next;
      _wave = DateTime.now().millisecondsSinceEpoch / 160;
    });
  }

  Future<bool> _ensureFile() async {
    if (_file != null) return true;
    setState(() => _loading = true);
    try {
      final bytes = await SessionScope.read(context).api.download(widget.url);
      final dir = await Directory.systemTemp.createTemp('note');
      final file = File('${dir.path}/note.m4a');
      await file.writeAsBytes(bytes, flush: true);
      _file = file.path;
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    } on FileSystemException {
      if (mounted) toast(context, 'The voice note could not be played.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
    return _file != null;
  }

  Future<void> _toggle() async {
    if (_state == PlayerState.playing) {
      await _player.pause();
      return;
    }
    if (!await _ensureFile()) return;
    if (_state == PlayerState.paused) {
      await _player.resume();
    } else {
      await _player.play(DeviceFileSource(_file!), position: _at > Duration.zero ? _at : null);
      await _player.setPlaybackRate(_speed);
      if (_length == null || _length == Duration.zero) {
        final d = await _player.getDuration();
        if (mounted && d != null && d > Duration.zero) setState(() => _length = d);
      }
    }
  }

  /// Tapping or dragging on the wave moves to that point. A note that has
  /// not started yet starts playing from there when the finger lifts.
  bool _dragging = false;

  void _move(double fraction) {
    final total = _total;
    if (total == Duration.zero) return;
    final to = total * fraction.clamp(0.0, 1.0);
    setState(() {
      _at = to;
      _reported = to;
      _reportedAt = DateTime.now();
    });
  }

  Future<void> _seekDone() async {
    _dragging = false;
    if (_state == PlayerState.playing || _state == PlayerState.paused) {
      await _player.seek(_at);
      _reported = _at;
      _reportedAt = DateTime.now();
    } else {
      await _toggle();
    }
  }

  Future<void> _nextSpeed() async {
    final next = _speed == 1 ? 1.5 : (_speed == 1.5 ? 2.0 : 1.0);
    setState(() => _speed = next);
    _reported = _at;
    _reportedAt = DateTime.now();
    if (_state == PlayerState.playing) await _player.setPlaybackRate(next);
  }

  @override
  Widget build(BuildContext context) {
    final colour = widget.mine ? Colors.white : Brand.maroon;
    final total = _total;
    final progress = total.inMilliseconds == 0 ? 0.0 : (_at.inMilliseconds / total.inMilliseconds).clamp(0.0, 1.0);
    final playing = _state == PlayerState.playing;
    final started = playing || _at > Duration.zero;
    return SizedBox(
      width: 236,
      child: Row(
        children: [
          SizedBox(
            width: 38,
            height: 38,
            child: _loading
                ? Padding(padding: const EdgeInsets.all(10), child: CircularProgressIndicator(strokeWidth: 2, color: colour))
                : Material(
                    color: colour.withValues(alpha: .14),
                    shape: const CircleBorder(),
                    child: InkWell(
                      customBorder: const CircleBorder(),
                      onTap: _toggle,
                      child: Tooltip(
                        message: playing ? 'Pause' : 'Play',
                        child: AnimatedSwitcher(
                          duration: const Duration(milliseconds: 160),
                          transitionBuilder: (child, a) => ScaleTransition(scale: a, child: child),
                          child: Icon(playing ? Icons.pause_rounded : Icons.play_arrow_rounded, key: ValueKey(playing), color: colour, size: 24),
                        ),
                      ),
                    ),
                  ),
          ),
          const SizedBox(width: 8),
          Expanded(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                LayoutBuilder(
                  builder: (context, box) => GestureDetector(
                    behavior: HitTestBehavior.opaque,
                    onTapDown: (d) {
                      _dragging = true;
                      _move(d.localPosition.dx / box.maxWidth);
                    },
                    onTapUp: (_) => _seekDone(),
                    onHorizontalDragStart: (d) {
                      _dragging = true;
                      _move(d.localPosition.dx / box.maxWidth);
                    },
                    onHorizontalDragUpdate: (d) => _move(d.localPosition.dx / box.maxWidth),
                    onHorizontalDragEnd: (_) => _seekDone(),
                    child: SizedBox(
                      height: 28,
                      width: box.maxWidth,
                      child: CustomPaint(
                        painter: _WavePainter(bars: _bars, progress: progress, colour: colour, playing: playing, phase: _wave),
                      ),
                    ),
                  ),
                ),
                const SizedBox(height: 2),
                Row(
                  children: [
                    Text(started ? '${clock(_at)} / ${clock(total)}' : clock(total), style: TextStyle(fontSize: 11, color: colour.withValues(alpha: .85), fontFeatures: const [FontFeature.tabularFigures()])),
                    const Spacer(),
                    if (started)
                      GestureDetector(
                        onTap: _nextSpeed,
                        child: Container(
                          padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1),
                          decoration: BoxDecoration(color: colour.withValues(alpha: .16), borderRadius: BorderRadius.circular(8)),
                          child: Text('${_speed == 1.5 ? '1.5' : _speed.toStringAsFixed(0)}x',
                              style: TextStyle(fontSize: 10.5, fontWeight: FontWeight.w700, color: colour)),
                        ),
                      ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _WavePainter extends CustomPainter {
  _WavePainter({required this.bars, required this.progress, required this.colour, required this.playing, required this.phase});

  final List<double> bars;
  final double progress;
  final Color colour;
  final bool playing;
  final double phase;

  @override
  void paint(Canvas canvas, Size size) {
    final n = bars.length;
    final gap = size.width / n;
    final width = (gap * .55).clamp(2.0, 4.0);
    final done = Paint()..color = colour;
    final todo = Paint()..color = colour.withValues(alpha: .32);
    final head = progress * n;
    for (var i = 0; i < n; i++) {
      var h = bars[i];
      // Bars close to the playhead rise and fall a little while playing.
      if (playing) {
        final near = (1 - ((i - head).abs() / 4)).clamp(0.0, 1.0);
        h = (h + near * .22 * (0.5 + 0.5 * math.sin(phase + i))).clamp(.15, 1.0);
      }
      final height = size.height * h;
      final x = i * gap + (gap - width) / 2;
      final rect = RRect.fromRectAndRadius(Rect.fromLTWH(x, (size.height - height) / 2, width, height), Radius.circular(width / 2));
      canvas.drawRRect(rect, i < head ? done : todo);
    }
    // A round handle at the play point, so it is clear where it is and that
    // it can be dragged.
    if (progress > 0 || playing) {
      final x = (progress * size.width).clamp(5.0, size.width - 5);
      canvas.drawCircle(Offset(x, size.height / 2), 5.5, done);
    }
  }

  @override
  bool shouldRepaint(_WavePainter old) =>
      old.progress != progress || old.playing != playing || old.phase != phase || old.colour != colour;
}
