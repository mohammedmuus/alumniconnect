import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/forms.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';

class _Slot {
  _Slot({this.day, this.start, this.end, this.places = '1'});

  DateTime? day;
  TimeOfDay? start;
  TimeOfDay? end;
  String places;
}

/// An interview for a job, or a programme for the people you mentor: how
/// it runs and the times people can choose from.
class SessionForm extends StatefulWidget {
  const SessionForm({super.key, required this.path, this.session, this.slots = const [], this.kinds = const []});

  /// Where to save, for example /hiring/jobs/4/interviews/.
  final String path;
  final Map<String, dynamic>? session;
  final List<Map<String, dynamic>> slots;

  /// Programme types; empty for interviews.
  final List<(String, String)> kinds;

  @override
  State<SessionForm> createState() => _SessionFormState();
}

class _SessionFormState extends State<SessionForm> {
  final _title = TextEditingController();
  final _link = TextEditingController();
  final _venue = TextEditingController();
  final _map = TextEditingController();
  final _notes = TextEditingController();
  String _mode = 'online';
  String? _kind;
  final List<_Slot> _slots = [];
  final List<TextEditingController> _places = [];
  Map<String, String> _errors = const {};
  String? _notice;

  @override
  void initState() {
    super.initState();
    final s = widget.session;
    if (s != null) {
      _title.text = '${s['title'] ?? ''}';
      _link.text = '${s['meeting_link'] ?? ''}';
      _venue.text = '${s['venue'] ?? ''}';
      _map.text = '${s['map_url'] ?? ''}';
      _notes.text = '${s['notes'] ?? ''}';
      _mode = '${s['mode'] ?? 'online'}';
      _kind = '${s['kind'] ?? ''}';
    }
    for (final x in widget.slots) {
      final a = DateTime.tryParse('${x['starts_at'] ?? ''}')?.toLocal();
      final b = DateTime.tryParse('${x['ends_at'] ?? ''}')?.toLocal();
      if (a == null || b == null) continue;
      _add(_Slot(day: DateTime(a.year, a.month, a.day), start: TimeOfDay.fromDateTime(a), end: TimeOfDay.fromDateTime(b), places: '${x['capacity'] ?? 1}'));
    }
    if (_slots.isEmpty) _add(_Slot());
    if (widget.kinds.isNotEmpty && (_kind == null || !widget.kinds.any((k) => k.$1 == _kind))) _kind = widget.kinds.first.$1;
  }

  void _add(_Slot slot) {
    _slots.add(slot);
    _places.add(TextEditingController(text: slot.places));
  }

  @override
  void dispose() {
    for (final c in [_title, _link, _venue, _map, _notes, ..._places]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _pickDay(_Slot s) async {
    final now = DateTime.now();
    final day = await showDatePicker(context: context, initialDate: s.day ?? now, firstDate: DateTime(now.year, now.month, now.day), lastDate: DateTime(now.year + 2));
    if (day != null) setState(() => s.day = day);
  }

  Future<void> _pickTime(_Slot s, bool start) async {
    final t = await showTimePicker(context: context, initialTime: (start ? s.start : s.end) ?? const TimeOfDay(hour: 9, minute: 0));
    if (t != null) setState(() => start ? s.start = t : s.end = t);
  }

  Future<void> _save() async {
    setState(() {
      _errors = const {};
      _notice = null;
    });
    final slots = <Map<String, String>>[];
    for (var i = 0; i < _slots.length; i++) {
      final s = _slots[i];
      if (s.day == null && s.start == null && s.end == null) continue;
      if (s.day == null || s.start == null || s.end == null) {
        setState(() => _notice = 'Choose the day, start and end of each time.');
        return;
      }
      slots.add({'day': isoDay(s.day!), 'start': hhmm(s.start!), 'end': hhmm(s.end!), 'places': _places[i].text.trim().isEmpty ? '1' : _places[i].text.trim()});
    }
    final body = <String, dynamic>{
      'title': _title.text.trim(),
      'mode': _mode,
      'meeting_link': _link.text.trim(),
      'venue': _venue.text.trim(),
      'map_url': _map.text.trim(),
      'notes': _notes.text.trim(),
      'slots': slots,
      'kind': ?_kind,
    };
    try {
      final data = await SessionScope.read(context).api.post(widget.path, body: body);
      if (!mounted) return;
      toast(context, '${data['message'] ?? 'Saved.'}');
      Navigator.of(context).pop(data);
    } on ApiError catch (e) {
      if (mounted) {
        setState(() {
          _errors = e.fields;
          _notice = e.message;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    const gap = SizedBox(height: 12);
    final interview = widget.kinds.isEmpty;
    return GlassScaffold(
      title: widget.session != null ? 'Edit' : (interview ? 'New interview' : 'New programme'),
      body: ListView(
        padding: Layout.page(context, top: 12, max: 560, bottom: MediaQuery.paddingOf(context).bottom + 28),
        keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
        children: [
          Glass(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (_notice != null) ...[Notice(_notice!), gap],
                if (!interview) ...[
                  PickField(label: 'Type', value: _kind, options: widget.kinds, error: _errors['kind'], onChanged: (v) => setState(() => _kind = v)),
                  gap,
                ],
                AppField(controller: _title, label: 'Title', error: _errors['title'], maxLength: 150, capitalization: TextCapitalization.sentences),
                gap,
                PickField(
                  label: 'How it runs',
                  value: _mode,
                  options: const [('online', 'Online'), ('physical', 'In person')],
                  error: _errors['mode'],
                  onChanged: (v) => setState(() => _mode = v ?? 'online'),
                ),
                gap,
                if (_mode == 'online')
                  AppField(controller: _link, label: 'Meeting link', hint: 'https://', keyboard: TextInputType.url, error: _errors['meeting_link'], maxLength: 300)
                else ...[
                  AppField(controller: _venue, label: 'Place', error: _errors['venue'], maxLength: 200, capitalization: TextCapitalization.words),
                  gap,
                  AppField(controller: _map, label: 'Map link (optional)', hint: 'https://', keyboard: TextInputType.url, error: _errors['map_url'], maxLength: 300),
                ],
                gap,
                AreaField(controller: _notes, label: 'Notes for the people invited (optional)', error: _errors['notes'], lines: 3, maxLength: 2000),
              ],
            ),
          ),
          const SizedBox(height: 14),
          Text('Times people can choose', style: Theme.of(context).textTheme.titleMedium),
          if (_errors['slots'] != null) Text(_errors['slots']!, style: const TextStyle(color: Brand.red, fontSize: 12)),
          const SizedBox(height: 8),
          for (var i = 0; i < _slots.length; i++)
            Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: Glass(
                blur: false,
                padding: const EdgeInsets.fromLTRB(12, 10, 4, 10),
                child: Row(
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Wrap(
                            spacing: 6,
                            runSpacing: 6,
                            children: [
                              ActionChip(
                                avatar: const Icon(Icons.calendar_month_outlined, size: 16),
                                label: Text(_slots[i].day == null ? 'Day' : readableDay(_slots[i].day!)),
                                onPressed: () => _pickDay(_slots[i]),
                              ),
                              ActionChip(label: Text(_slots[i].start == null ? 'Start' : readableTime(_slots[i].start!)), onPressed: () => _pickTime(_slots[i], true)),
                              ActionChip(label: Text(_slots[i].end == null ? 'End' : readableTime(_slots[i].end!)), onPressed: () => _pickTime(_slots[i], false)),
                            ],
                          ),
                          const SizedBox(height: 6),
                          SizedBox(
                            width: 130,
                            child: TextField(
                              controller: _places[i],
                              keyboardType: TextInputType.number,
                              inputFormatters: [FilteringTextInputFormatter.digitsOnly, LengthLimitingTextInputFormatter(3)],
                              decoration: const InputDecoration(labelText: 'Places', isDense: true),
                            ),
                          ),
                        ],
                      ),
                    ),
                    if (_slots.length > 1)
                      IconButton(
                        tooltip: 'Remove',
                        onPressed: () => setState(() {
                          _slots.removeAt(i);
                          _places.removeAt(i).dispose();
                        }),
                        icon: const Icon(Icons.close_rounded, color: Brand.muted),
                      ),
                  ],
                ),
              ),
            ),
          if (_slots.length < 30)
            TextButton.icon(onPressed: () => setState(() => _add(_Slot())), icon: const Icon(Icons.add_rounded, size: 18), label: const Text('Add another time')),
          const SizedBox(height: 14),
          BusyButton(label: 'Save', onPressed: _save),
        ],
      ),
    );
  }
}
