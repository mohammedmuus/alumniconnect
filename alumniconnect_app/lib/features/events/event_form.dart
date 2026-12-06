import 'package:flutter/services.dart';
import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/forms.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';

const _when = [('before', 'Before the event'), ('during', 'At the event'), ('after', 'After the event')];
const _networks = [
  ('mpesa', 'M-Pesa'),
  ('mixx', 'Mixx by Yas'),
  ('airtel', 'Airtel Money'),
  ('halopesa', 'HaloPesa'),
  ('azampesa', 'AzamPesa'),
  ('bank', 'Bank account'),
];

/// Creating or editing your own event, as on the portal. Free events go
/// live at once; events that take money first may wait to open.
class EventForm extends StatefulWidget {
  const EventForm({super.key, this.event, this.payout});

  final Map<String, dynamic>? event;

  /// The account the fees go to, shown only to the event's creator.
  final Map<String, dynamic>? payout;

  @override
  State<EventForm> createState() => _EventFormState();
}

class _EventFormState extends State<EventForm> {
  final _title = TextEditingController();
  final _place = TextEditingController();
  final _capacity = TextEditingController();
  final _fee = TextEditingController();
  final _about = TextEditingController();
  final _orgName = TextEditingController();
  final _orgNumber = TextEditingController();
  List<(String, String)> _types = const [];
  String? _type;
  DateTime? _starts;
  DateTime? _ends;
  bool _hasFee = false;
  bool _remindReps = false;
  String _payWhen = 'before';
  String? _network;
  XFile? _cover;
  Map<String, String> _errors = const {};
  String? _notice;

  bool get _editing => widget.event != null;

  @override
  void initState() {
    super.initState();
    final e = widget.event;
    if (e != null) {
      _title.text = '${e['title'] ?? ''}';
      _place.text = '${e['place'] ?? ''}';
      _capacity.text = e['capacity'] == null ? '' : '${e['capacity']}';
      _fee.text = ((e['fee'] as num?) ?? 0) > 0 ? '${e['fee']}' : '';
      _about.text = '${e['description'] ?? ''}';
      _type = e['type_id'] == null ? null : '${e['type_id']}';
      _starts = DateTime.tryParse('${e['starts_at'] ?? ''}')?.toLocal();
      _ends = DateTime.tryParse('${e['ends_at'] ?? ''}')?.toLocal();
      _hasFee = ((e['fee'] as num?) ?? 0) > 0;
      _payWhen = '${e['pay_when'] ?? 'before'}';
      _remindReps = widget.payout?['remind_reps'] == true;
      final org = widget.payout ?? (e['organiser'] as Map?)?.cast<String, dynamic>();
      if (org != null) {
        _orgName.text = '${org['name'] ?? ''}';
        _orgNumber.text = '${org['number'] ?? ''}';
        final key = '${org['network_key'] ?? ''}';
        _network = key.isEmpty ? null : key;
      }
    }
    WidgetsBinding.instance.addPostFrameCallback((_) => _loadTypes());
  }

  @override
  void dispose() {
    for (final c in [_title, _place, _capacity, _fee, _about, _orgName, _orgNumber]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _loadTypes() async {
    try {
      final data = await SessionScope.read(context).api.get('/events/types/');
      if (!mounted) return;
      setState(() => _types = [for (final t in (data['types'] as List?) ?? const []) ('${(t as Map)['id']}', '${t['name']}')]);
    } on ApiError catch (e) {
      if (mounted) setState(() => _notice = e.message);
    }
  }

  Future<void> _pickCover() async {
    try {
      final x = await ImagePicker().pickImage(source: ImageSource.gallery, maxWidth: 2000, maxHeight: 2000, imageQuality: 85);
      if (x != null && mounted) setState(() => _cover = x);
    } on PlatformException {
      if (mounted) toast(context, 'The photo could not be opened. Please allow access and try again.');
    }
  }

  Future<void> _save() async {
    setState(() {
      _errors = const {};
      _notice = null;
    });
    final fields = <String, dynamic>{
      'title': _title.text.trim(),
      'event_type': _type ?? '',
      'starts_at': _starts == null ? '' : isoMinute(_starts!),
      'ends_at': _ends == null ? '' : isoMinute(_ends!),
      'place': _place.text.trim(),
      'capacity': _capacity.text.trim(),
      'has_fee': _hasFee ? 'yes' : 'no',
      'fee': !_hasFee || _fee.text.trim().isEmpty ? '0' : _fee.text.trim(),
      'pay_when': _payWhen,
      'organiser_name': _hasFee ? _orgName.text.trim() : '',
      'organiser_network': _hasFee ? (_network ?? '') : '',
      'organiser_number': _hasFee ? _orgNumber.text.trim() : '',
      if (_remindReps) 'remind_reps': 'on',
      'description': _about.text.trim(),
    };
    final path = _editing ? '/events/${widget.event!['slug']}/edit/' : '/events/new/';
    try {
      final data = await SessionScope.read(context).api.multipart(path, fields, [if (_cover != null) Upload('cover', _cover!.path)]);
      if (!mounted) return;
      toast(context, '${data['message'] ?? 'Saved.'}');
      Navigator.of(context).pop(true);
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
    return GlassScaffold(
      title: _editing ? 'Edit event' : 'Create event',
      body: ListView(
        padding: Layout.page(context, top: 12, max: 560, bottom: MediaQuery.paddingOf(context).bottom + 28),
        keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
        children: [
          Glass(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (_notice != null) ...[Notice(_notice!), gap],
                AppField(controller: _title, label: 'Event name', error: _errors['title'], maxLength: 150, capitalization: TextCapitalization.sentences),
                gap,
                PickField(label: 'Type', value: _type, options: _types, error: _errors['event_type'], onChanged: (v) => setState(() => _type = v)),
                gap,
                DateTimeField(label: 'Date and time', value: _starts, error: _errors['starts_at'], onChanged: (v) => setState(() => _starts = v)),
                gap,
                DateTimeField(label: 'Ends (optional)', value: _ends, optional: true, error: _errors['ends_at'], onChanged: (v) => setState(() => _ends = v)),
                gap,
                AppField(
                  controller: _place,
                  label: 'Place',
                  hint: 'Venue, or online',
                  error: _errors['place'],
                  maxLength: 200,
                  capitalization: TextCapitalization.words,
                ),
                gap,
                AppField(
                  controller: _capacity,
                  label: 'Places available',
                  hint: 'No limit',
                  keyboard: TextInputType.number,
                  formatters: [FilteringTextInputFormatter.digitsOnly],
                  error: _errors['capacity'],
                  maxLength: 6,
                ),
                gap,
                Text('Does the event need an entry fee?', style: Theme.of(context).textTheme.titleSmall),
                const SizedBox(height: 6),
                SegmentedButton<bool>(
                  showSelectedIcon: false,
                  segments: const [
                    ButtonSegment(value: false, label: Text('No')),
                    ButtonSegment(value: true, label: Text('Yes')),
                  ],
                  selected: {_hasFee},
                  onSelectionChanged: (v) => setState(() => _hasFee = v.first),
                ),
                if (_hasFee) ...[
                  gap,
                  AppField(
                    controller: _fee,
                    label: 'Entry fee in TSh',
                    keyboard: TextInputType.number,
                    formatters: [FilteringTextInputFormatter.digitsOnly],
                    error: _errors['fee'],
                    maxLength: 9,
                  ),
                  gap,
                  PickField(
                    label: 'When do people pay?',
                    value: _payWhen,
                    options: _when,
                    error: _errors['pay_when'],
                    onChanged: (v) => setState(() => _payWhen = v ?? 'before'),
                  ),
                  if (_payWhen == 'before') ...[
                    const SizedBox(height: 6),
                    const Text(
                      'Payments before the event must be approved by the alumni admins first. Please contact them to get this approved so it can be listed.',
                      style: TextStyle(fontSize: 12.5, color: Brand.maroon),
                    ),
                  ],
                  const SizedBox(height: 6),
                  const Text(
                    'People pay through Alumni Connect into the alumni account. We send the money collected to you.',
                    style: TextStyle(fontSize: 12.5, color: Brand.muted),
                  ),
                  gap,
                  AppField(
                    controller: _orgName,
                    label: 'Name on the account we send the money to',
                    error: _errors['organiser_name'],
                    maxLength: 120,
                    capitalization: TextCapitalization.words,
                  ),
                  gap,
                  PickField(
                    label: 'Network or bank',
                    value: _network,
                    options: _networks,
                    error: _errors['organiser_network'],
                    onChanged: (v) => setState(() => _network = v),
                  ),
                  gap,
                  AppField(
                    controller: _orgNumber,
                    label: 'Phone or account number',
                    error: _errors['organiser_number'],
                    keyboard: TextInputType.phone,
                    maxLength: 40,
                  ),
                ],
                gap,
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  value: _remindReps,
                  onChanged: (v) => setState(() => _remindReps = v),
                  title: const Text('Ask class representatives to remind their classes to register'),
                  subtitle: const Text(
                    'For events like the Eid al-Adha meat distribution. Every class representative gets an email with the event and its link.',
                  ),
                ),
                gap,
                AreaField(controller: _about, label: 'About the event', error: _errors['description'], lines: 5),
                gap,
                OutlinedButton.icon(
                  onPressed: _pickCover,
                  icon: const Icon(Icons.image_outlined, size: 18),
                  label: Text(
                    _cover != null
                        ? 'Cover photo chosen'
                        : (_editing && '${widget.event!['cover'] ?? ''}'.isNotEmpty ? 'Change cover photo' : 'Add a cover photo or poster'),
                  ),
                ),
                if (_errors['cover'] != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 6),
                    child: Text(_errors['cover']!, style: const TextStyle(color: Brand.red, fontSize: 12)),
                  ),
                const SizedBox(height: 18),
                BusyButton(label: _editing ? 'Save changes' : 'Create event', onPressed: _save),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
