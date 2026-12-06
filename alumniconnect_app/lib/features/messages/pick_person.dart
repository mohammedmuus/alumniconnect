import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';

/// Picks one of your connections by name, for a new message or for sending
/// a comment to someone's inbox. The note box shows when [withNote] is set.
/// With [anyone] every member can be found, not only connections.
Future<Map<String, dynamic>?> pickConnection(BuildContext context, {required String title, bool withNote = false, bool anyone = false, String? noteHint}) {
  return showModalBottomSheet<Map<String, dynamic>>(
    context: context,
    isScrollControlled: true,
    backgroundColor: Colors.transparent,
    builder: (_) => _PickSheet(title: title, withNote: withNote, anyone: anyone, noteHint: noteHint),
  );
}

class _PickSheet extends StatefulWidget {
  const _PickSheet({required this.title, required this.withNote, this.anyone = false, this.noteHint});

  final String title;
  final bool withNote;
  final bool anyone;
  final String? noteHint;

  @override
  State<_PickSheet> createState() => _PickSheetState();
}

class _PickSheetState extends State<_PickSheet> {
  final _q = TextEditingController();
  final _note = TextEditingController();
  Timer? _wait;
  List<Map<String, dynamic>>? _people;
  Map<String, dynamic>? _chosen;
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _find());
  }

  @override
  void dispose() {
    _wait?.cancel();
    _q.dispose();
    _note.dispose();
    super.dispose();
  }

  Future<void> _find() async {
    try {
      final data = await SessionScope.read(context).api.get('/members/find/', query: {if (!widget.anyone) 'for': 'message', 'q': _q.text.trim()});
      if (!mounted) return;
      setState(() {
        _people = [for (final p in (data['people'] as List?) ?? const []) Map<String, dynamic>.from(p as Map)];
        _error = null;
      });
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  void _choose(Map<String, dynamic> p) {
    if (!widget.withNote) {
      Navigator.pop(context, p);
      return;
    }
    setState(() => _chosen = p);
  }

  @override
  Widget build(BuildContext context) {
    final people = _people;
    final chosen = _chosen;
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Glass(
            tint: .9,
            child: ConstrainedBox(
              constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * .7),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(widget.title, style: Theme.of(context).textTheme.titleLarge),
                  const SizedBox(height: 12),
                  if (chosen != null) ...[
                    Row(
                      children: [
                        Avatar(photo: '${chosen['photo'] ?? ''}', initials: '${chosen['initials'] ?? ''}', size: 36),
                        const SizedBox(width: 10),
                        Expanded(child: Text('${chosen['name'] ?? ''}', style: Theme.of(context).textTheme.titleSmall)),
                        TextButton(onPressed: () => setState(() => _chosen = null), child: const Text('Change')),
                      ],
                    ),
                    const SizedBox(height: 10),
                    TextField(
                      controller: _note,
                      minLines: 2,
                      maxLines: 4,
                      maxLength: 500,
                      textCapitalization: TextCapitalization.sentences,
                      decoration: InputDecoration(labelText: widget.noteHint ?? 'Add a note (optional)', alignLabelWithHint: true),
                    ),
                    const SizedBox(height: 6),
                    FilledButton(onPressed: () => Navigator.pop(context, {...chosen, 'note': _note.text.trim()}), child: const Text('Send')),
                  ] else ...[
                    SearchBox(
                      controller: _q,
                      hint: widget.anyone ? 'Search members by name' : 'Search your connections',
                      onChanged: (_) {
                        _wait?.cancel();
                        _wait = Timer(const Duration(milliseconds: 320), _find);
                      },
                    ),
                    const SizedBox(height: 8),
                    Flexible(
                      child: people == null
                          ? (_error != null
                              ? EmptyState(icon: Icons.wifi_off_rounded, title: 'Could not load connections', text: _error, action: 'Try again', onAction: _find)
                              : const Padding(padding: EdgeInsets.all(20), child: Center(child: CircularProgressIndicator(strokeWidth: 2))))
                          : people.isEmpty
                              ? EmptyState(
                                  icon: Icons.people_outline_rounded,
                                  title: _q.text.isEmpty ? 'No connections yet' : 'No connections match',
                                  text: 'You can message members you are connected with.',
                                )
                              : ListView.builder(
                                  shrinkWrap: true,
                                  itemCount: people.length,
                                  itemBuilder: (context, i) {
                                    final p = people[i];
                                    return ListTile(
                                      contentPadding: const EdgeInsets.symmetric(horizontal: 4),
                                      leading: Avatar(photo: '${p['photo'] ?? ''}', initials: '${p['initials'] ?? ''}', size: 40),
                                      title: Text('${p['name'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis),
                                      subtitle: Text('${p['class_label'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis),
                                      onTap: () => _choose(p),
                                    );
                                  },
                                ),
                    ),
                    if (people != null && people.length >= 10)
                      const Padding(
                        padding: EdgeInsets.only(top: 6),
                        child: Text('Type a name to find others.', textAlign: TextAlign.center, style: TextStyle(fontSize: 12, color: Brand.muted)),
                      ),
                  ],
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
