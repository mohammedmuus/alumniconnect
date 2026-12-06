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

const _kinds = [('full_time', 'Full time'), ('part_time', 'Part time'), ('internship', 'Internship'), ('contract', 'Contract'), ('volunteer', 'Volunteer')];
const _modes = [('on_site', 'On site'), ('remote', 'Remote'), ('hybrid', 'Hybrid')];

/// Posting or editing a job, as on the portal.
class JobForm extends StatefulWidget {
  const JobForm({super.key, this.job});

  final Map<String, dynamic>? job;

  @override
  State<JobForm> createState() => _JobFormState();
}

class _JobFormState extends State<JobForm> {
  final _title = TextEditingController();
  final _workplace = TextEditingController();
  final _location = TextEditingController();
  final _link = TextEditingController();
  final _about = TextEditingController();
  String _kind = 'full_time';
  String _mode = 'on_site';
  DateTime? _closes;
  XFile? _logo;
  Map<String, String> _errors = const {};
  String? _notice;

  bool get _editing => widget.job != null;

  @override
  void initState() {
    super.initState();
    final j = widget.job;
    if (j != null) {
      _title.text = '${j['title'] ?? ''}';
      _workplace.text = '${j['workplace'] ?? ''}';
      _location.text = '${j['location'] ?? ''}';
      _link.text = '${j['apply_link'] ?? ''}';
      _about.text = '${j['description'] ?? ''}';
      _kind = '${j['kind'] ?? 'full_time'}';
      _mode = '${j['work_mode'] ?? 'on_site'}';
      _closes = DateTime.tryParse('${j['closes_on'] ?? ''}');
    }
  }

  @override
  void dispose() {
    for (final c in [_title, _workplace, _location, _link, _about]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _pickLogo() async {
    try {
      final x = await ImagePicker().pickImage(source: ImageSource.gallery, maxWidth: 800, maxHeight: 800, imageQuality: 85);
      if (x != null && mounted) setState(() => _logo = x);
    } on PlatformException {
      if (mounted) toast(context, 'The photo could not be opened. Please allow access and try again.');
    }
  }

  Future<void> _save() async {
    setState(() {
      _errors = const {};
      _notice = null;
    });
    final fields = {
      'title': _title.text.trim(),
      'workplace': _workplace.text.trim(),
      'location': _location.text.trim(),
      'kind': _kind,
      'work_mode': _mode,
      'closes_on': _closes == null ? '' : isoDay(_closes!),
      'apply_link': _link.text.trim(),
      'description': _about.text.trim(),
    };
    final path = _editing ? '/jobs/${widget.job!['id']}/edit/' : '/jobs/new/';
    try {
      final data = await SessionScope.read(context).api.multipart(path, fields, [if (_logo != null) Upload('logo', _logo!.path)]);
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
      title: _editing ? 'Edit job' : 'Post a job',
      body: ListView(
        padding: Layout.page(context, top: 12, max: 560, bottom: MediaQuery.paddingOf(context).bottom + 28),
        keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
        children: [
          Glass(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (_notice != null) ...[Notice(_notice!), gap],
                AppField(controller: _title, label: 'Job title', error: _errors['title'], maxLength: 150, capitalization: TextCapitalization.sentences),
                gap,
                AppField(controller: _workplace, label: 'Workplace', error: _errors['workplace'], maxLength: 150, capitalization: TextCapitalization.words),
                gap,
                AppField(controller: _location, label: 'Location', error: _errors['location'], maxLength: 120, capitalization: TextCapitalization.words),
                gap,
                PickField(label: 'Type', value: _kind, options: _kinds, error: _errors['kind'], onChanged: (v) => setState(() => _kind = v ?? 'full_time')),
                gap,
                PickField(label: 'Where', value: _mode, options: _modes, error: _errors['work_mode'], onChanged: (v) => setState(() => _mode = v ?? 'on_site')),
                gap,
                DateTimeField(
                  label: 'Closes on (optional)',
                  value: _closes,
                  withTime: false,
                  optional: true,
                  error: _errors['closes_on'],
                  onChanged: (v) => setState(() => _closes = v),
                ),
                gap,
                AppField(
                  controller: _link,
                  label: 'Also apply by link or email (optional)',
                  helper: 'Members can always apply here with their profile.',
                  error: _errors['apply_link'],
                  keyboard: TextInputType.url,
                  maxLength: 200,
                ),
                gap,
                AreaField(controller: _about, label: 'About the role', error: _errors['description'], lines: 6, maxLength: 8000),
                gap,
                OutlinedButton.icon(
                  onPressed: _pickLogo,
                  icon: const Icon(Icons.image_outlined, size: 18),
                  label: Text(_logo != null ? 'Logo chosen' : 'Add the workplace logo'),
                ),
                if (_errors['logo'] != null) Padding(padding: const EdgeInsets.only(top: 6), child: Text(_errors['logo']!, style: const TextStyle(color: Brand.red, fontSize: 12))),
                const SizedBox(height: 18),
                BusyButton(label: _editing ? 'Save changes' : 'Post job', onPressed: _save),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
