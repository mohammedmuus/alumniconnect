import 'package:material_ui/material_ui.dart';

import '../../core/glass.dart';
import '../../core/session.dart';
import '../../core/theme.dart';

const _icons = {
  'home': Icons.home_outlined,
  'people': Icons.people_outline_rounded,
  'calendar': Icons.event_outlined,
  'chat': Icons.chat_bubble_outline_rounded,
  'bell': Icons.notifications_none_rounded,
  'star': Icons.auto_awesome_outlined,
};

/// The welcome tour on the first open, or the update tour once after the
/// alumni office publishes what changed. Closing it in any way marks it seen.
Future<void> showTour(BuildContext context, Map<String, dynamic> tour) async {
  final first = [for (final s in (tour['first'] as List?) ?? const []) (s as Map).cast<String, dynamic>()];
  final news = (tour['news'] as Map?)?.cast<String, dynamic>();
  final steps = first.isNotEmpty ? first : [for (final s in (news?['steps'] as List?) ?? const []) (s as Map).cast<String, dynamic>()];
  if (steps.isEmpty) return;
  final session = SessionScope.read(context);
  final api = session.api;
  await showDialog<void>(
    context: context,
    barrierDismissible: true,
    builder: (_) => _Tour(steps: steps),
  );
  try {
    await session.updateUser({'tour': null});
    await api.post('/me/tour/', body: {'which': first.isNotEmpty ? 'first' : 'news'});
  } catch (_) {
    // Seen again next time if this did not reach the server.
  }
}

class _Tour extends StatefulWidget {
  const _Tour({required this.steps});

  final List<Map<String, dynamic>> steps;

  @override
  State<_Tour> createState() => _TourState();
}

class _TourState extends State<_Tour> {
  int _i = 0;

  @override
  Widget build(BuildContext context) {
    final s = widget.steps[_i];
    final last = _i == widget.steps.length - 1;
    return Dialog(
      backgroundColor: Colors.transparent,
      insetPadding: const EdgeInsets.all(20),
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 400),
        child: Glass(
          tint: .96,
          padding: const EdgeInsets.fromLTRB(20, 24, 20, 12),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              AnimatedSwitcher(
                duration: const Duration(milliseconds: 220),
                child: Column(
                  key: ValueKey(_i),
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    CircleAvatar(
                      radius: 28,
                      backgroundColor: const Color(0xFFF4E4E6),
                      child: Icon(_icons[s['icon']] ?? Icons.auto_awesome_outlined, color: Brand.maroon, size: 26),
                    ),
                    const SizedBox(height: 12),
                    Text(
                      '${s['title'] ?? ''}',
                      textAlign: TextAlign.center,
                      style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700),
                    ),
                    const SizedBox(height: 8),
                    Text(
                      '${s['text'] ?? ''}',
                      textAlign: TextAlign.center,
                      style: const TextStyle(fontSize: 14.5, height: 1.5, color: Brand.muted),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 16),
              Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  for (var n = 0; n < widget.steps.length; n++)
                    AnimatedContainer(
                      duration: const Duration(milliseconds: 200),
                      margin: const EdgeInsets.symmetric(horizontal: 3),
                      width: n == _i ? 20 : 7,
                      height: 7,
                      decoration: BoxDecoration(color: n == _i ? Brand.maroon : const Color(0xFFE6D9CB), borderRadius: BorderRadius.circular(8)),
                    ),
                ],
              ),
              const SizedBox(height: 8),
              Row(
                children: [
                  TextButton(onPressed: () => Navigator.pop(context), child: Text(widget.steps.length > 1 ? 'Skip' : 'Close')),
                  const Spacer(),
                  FilledButton(
                    onPressed: last ? () => Navigator.pop(context) : () => setState(() => _i++),
                    child: Text(last ? (widget.steps.length > 1 ? 'Done' : 'Got it') : 'Next'),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}
