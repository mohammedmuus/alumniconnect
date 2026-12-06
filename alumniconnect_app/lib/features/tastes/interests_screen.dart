import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';

/// The interests a member picks. Their feed, jobs, events and mentors
/// show more of these.
class InterestsScreen extends StatefulWidget {
  const InterestsScreen({super.key});

  @override
  State<InterestsScreen> createState() => _InterestsScreenState();
}

class _InterestsScreenState extends State<InterestsScreen> {
  List<Map<String, dynamic>>? _items;
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final data = await SessionScope.read(context).api.get('/me/interests/');
      if (!mounted) return;
      setState(() {
        _items = [for (final r in (data['interests'] as List?) ?? const []) Map<String, dynamic>.from(r as Map)];
        _error = null;
      });
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _save() async {
    final ids = [for (final i in _items ?? const <Map<String, dynamic>>[]) if (i['on'] == true) i['id']];
    try {
      await SessionScope.read(context).api.post('/me/interests/', body: {'ids': ids});
      if (!mounted) return;
      toast(context, 'Your interests are saved. Your feed will show more of what you like.');
      Navigator.of(context).pop(true);
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final items = _items;
    return GlassScaffold(
      title: 'Your interests',
      body: items == null
          ? (_error != null
              ? EmptyState(icon: Icons.wifi_off_rounded, title: 'Could not load interests', text: _error, action: 'Try again', onAction: _load)
              : ListView(padding: Layout.page(context, top: 14), children: const [Skeleton(height: 220, radius: 18)]))
          : ListView(
              padding: Layout.page(context, top: 14),
              children: [
                Text('Pick what you like to read about. Your feed shows more of it.', style: Theme.of(context).textTheme.bodySmall),
                const SizedBox(height: 12),
                InterestChips(items: items, onChanged: () => setState(() {})),
                const SizedBox(height: 18),
                Align(alignment: Alignment.centerRight, child: BusyButton(label: 'Save', icon: Icons.check_rounded, onPressed: _save)),
              ],
            ),
    );
  }
}

/// Tappable interest chips that wrap to the screen width.
class InterestChips extends StatelessWidget {
  const InterestChips({super.key, required this.items, required this.onChanged});

  final List<Map<String, dynamic>> items;
  final VoidCallback onChanged;

  @override
  Widget build(BuildContext context) {
    return Wrap(
      spacing: 8,
      runSpacing: 8,
      children: [
        for (final i in items)
          FilterChip(
            label: Text('${i['name']}'),
            selected: i['on'] == true,
            showCheckmark: false,
            selectedColor: Brand.maroon,
            labelStyle: TextStyle(color: i['on'] == true ? Colors.white : Brand.ink, fontSize: 13),
            backgroundColor: Colors.white,
            side: BorderSide(color: i['on'] == true ? Brand.maroon : Brand.line),
            onSelected: (v) {
              i['on'] = v;
              onChanged();
            },
          ),
      ],
    );
  }
}

/// The card at the top of the feed asking a new member what they like.
class InterestsPrompt extends StatelessWidget {
  const InterestsPrompt({super.key, required this.onDone, required this.onLater});

  final VoidCallback onDone;
  final VoidCallback onLater;

  @override
  Widget build(BuildContext context) {
    return Glass(
      padding: const EdgeInsets.fromLTRB(16, 12, 8, 10),
      child: Row(
        children: [
          const Icon(Icons.favorite_border_rounded, color: Brand.maroon, size: 22),
          const SizedBox(width: 10),
          const Expanded(child: Text('What do you like to read about? Pick a few and your feed shows more of them.', style: TextStyle(fontSize: 13.5))),
          TextButton(
            onPressed: () async {
              final saved = await Navigator.of(context).push<bool>(GlassRoute(builder: (_) => const InterestsScreen()));
              if (saved == true) onDone();
            },
            child: const Text('Pick'),
          ),
          IconButton(onPressed: onLater, tooltip: 'Not now', icon: const Icon(Icons.close_rounded, size: 18, color: Brand.muted)),
        ],
      ),
    );
  }
}
