import 'dart:io';

import 'package:material_ui/material_ui.dart';
import 'package:image_picker/image_picker.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import 'join_verify_screen.dart';

/// Joining takes three short steps, the same as on the website:
/// about you, your schools, and your work.
class JoinScreen extends StatefulWidget {
  const JoinScreen({super.key});

  @override
  State<JoinScreen> createState() => _JoinScreenState();
}

class _JoinScreenState extends State<JoinScreen> {
  static const _steps = {
    1: ['photo', 'first_name', 'last_name', 'email', 'phone', 'password'],
    2: ['olevel_school', 'olevel_year', 'alevel_school', 'alevel_year'],
    3: ['headline', 'workplace', 'field', 'country', 'city', 'posts_jobs', 'mentors', 'terms'],
  };

  final _first = TextEditingController();
  final _last = TextEditingController();
  final _email = TextEditingController();
  final _phone = TextEditingController();
  final _password = TextEditingController();
  final _headline = TextEditingController();
  final _workplace = TextEditingController();
  final _country = TextEditingController(text: 'Tanzania');
  final _city = TextEditingController();

  int _step = 1;
  String? _photo;
  int? _olevelSchool, _olevelYear, _alevelSchool, _alevelYear, _field;
  bool _postsJobs = false, _mentors = false, _terms = false;
  String? _error;
  Map<String, String> _fields = const {};

  List<Map<String, dynamic>> _schools = const [];
  List<Map<String, dynamic>> _fieldsOfWork = const [];
  List<int> _years = const [];
  bool _loading = true;
  String? _loadError;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _loadChoices());
  }

  @override
  void dispose() {
    for (final c in [_first, _last, _email, _phone, _password, _headline, _workplace, _country, _city]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _loadChoices() async {
    setState(() {
      _loading = true;
      _loadError = null;
    });
    try {
      final data = await SessionScope.read(context).api.get('/choices/', auth: false);
      if (!mounted) return;
      setState(() {
        _schools = List<Map<String, dynamic>>.from((data['schools'] as List?) ?? const []);
        _fieldsOfWork = List<Map<String, dynamic>>.from((data['fields'] as List?) ?? const []);
        _years = List<int>.from((data['years'] as List?) ?? const []);
        _loading = false;
      });
    } on ApiError catch (e) {
      if (mounted) {
        setState(() {
          _loading = false;
          _loadError = e.message;
        });
      }
    }
  }

  Future<void> _pickPhoto() async {
    try {
      final file = await ImagePicker().pickImage(source: ImageSource.gallery, maxWidth: 1200, maxHeight: 1200, imageQuality: 85);
      if (file != null && mounted) setState(() => _photo = file.path);
    } catch (_) {
      if (mounted) toast(context, 'Could not open your photos. Check the app permissions.');
    }
  }

  /// Checks the current step on the phone before moving on.
  String? _checkStep() {
    final f = <String, String>{};
    if (_step == 1) {
      if (_first.text.trim().isEmpty) f['first_name'] = 'Enter your first name.';
      if (_last.text.trim().isEmpty) f['last_name'] = 'Enter your last name.';
      if (!RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(_email.text.trim())) f['email'] = 'Enter a valid email address.';
      if (_password.text.length < 10) f['password'] = 'Use at least 10 characters.';
    } else if (_step == 2) {
      if ((_olevelSchool == null) != (_olevelYear == null)) f['olevel_year'] = 'Choose both the Form 4 / Year 10 school and year, or N/A for both.';
      if ((_alevelSchool == null) != (_alevelYear == null)) f['alevel_year'] = 'Choose both the A-level / Year 12-13 school and year, or N/A for both.';
    } else {
      if (_country.text.trim().isEmpty) f['country'] = 'Enter your country.';
      if (!_terms) f['terms'] = 'Please agree to the terms and privacy policy.';
    }
    setState(() => _fields = f);
    return f.isEmpty ? null : f.values.first;
  }

  Future<void> _next() async {
    final problem = _checkStep();
    setState(() => _error = problem);
    if (problem != null) return;
    if (_step < 3) {
      setState(() => _step += 1);
      return;
    }
    await _submit();
  }

  Future<void> _submit() async {
    final session = SessionScope.read(context);
    final values = <String, dynamic>{
      'first_name': _first.text.trim(),
      'last_name': _last.text.trim(),
      'email': _email.text.trim(),
      'phone': _phone.text.trim(),
      'password': _password.text,
      'olevel_school': _olevelSchool ?? '',
      'olevel_year': _olevelYear ?? '',
      'alevel_school': _alevelSchool ?? '',
      'alevel_year': _alevelYear ?? '',
      'headline': _headline.text.trim(),
      'workplace': _workplace.text.trim(),
      'field': _field ?? '',
      'country': _country.text.trim(),
      'city': _city.text.trim(),
      'posts_jobs': _postsJobs,
      'mentors': _mentors,
      'terms': _terms,
      'platform': (await session.deviceFields())['platform'],
    };
    try {
      final data = _photo == null
          ? await session.api.post('/auth/join/', auth: false, body: values)
          : await session.api.multipart('/auth/join/', values, [Upload('photo', _photo!)], auth: false);
      if (!mounted) return;
      await Navigator.of(context).push(GlassRoute(
        builder: (_) => JoinVerifyScreen(email: '${data['email'] ?? _email.text.trim()}', message: '${data['message'] ?? ''}'),
      ));
    } on ApiError catch (e) {
      if (!mounted) return;
      final stepWithError = _steps.entries.firstWhere(
        (s) => s.value.any(e.fields.containsKey),
        orElse: () => MapEntry(_step, const []),
      );
      setState(() {
        _error = e.message;
        _fields = e.fields;
        _step = stepWithError.key;
      });
    }
  }

  Future<void> _open(String key) async {
    final link = '${SessionScope.read(context).config[key] ?? ''}';
    if (link.isEmpty) return;
    await launchUrl(Uri.parse(link), mode: LaunchMode.externalApplication);
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final titles = {1: 'About you', 2: 'Your schools', 3: 'Your work'};
    return PopScope(
      canPop: _step == 1,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) setState(() => _step -= 1);
      },
      child: GlassScaffold(
        title: 'Join',
        body: _loading
            ? const _JoinSkeleton()
            : _loadError != null
                ? EmptyState(icon: Icons.wifi_off_rounded, title: 'Could not load the form', text: _loadError, action: 'Try again', onAction: _loadChoices)
                : FormColumn(
                    children: [
                      _StepBar(step: _step),
                      const SizedBox(height: 16),
                      Text(titles[_step]!, style: text.headlineSmall),
                      const SizedBox(height: 16),
                      if (_error != null) ...[Notice(_error!), const SizedBox(height: 14)],
                      ..._stepFields(),
                      const SizedBox(height: 20),
                      Row(
                        children: [
                          if (_step > 1) ...[
                            Expanded(child: OutlinedButton(onPressed: () => setState(() => _step -= 1), child: const Text('Back'))),
                            const SizedBox(width: 12),
                          ],
                          Expanded(child: BusyButton(label: _step < 3 ? 'Next' : 'Create account', onPressed: _next)),
                        ],
                      ),
                    ],
                  ),
      ),
    );
  }

  List<Widget> _stepFields() {
    const gap = SizedBox(height: 12);
    switch (_step) {
      case 1:
        return [
          Center(child: _PhotoPicker(path: _photo, onPick: _pickPhoto, onClear: () => setState(() => _photo = null), error: _fields['photo'])),
          const SizedBox(height: 16),
          _Pair(
            AppField(controller: _first, label: 'First name', autofill: const [AutofillHints.givenName], capitalization: TextCapitalization.words, maxLength: 60, error: _fields['first_name']),
            AppField(controller: _last, label: 'Last name', autofill: const [AutofillHints.familyName], capitalization: TextCapitalization.words, maxLength: 60, error: _fields['last_name']),
          ),
          gap,
          AppField(controller: _email, label: 'Email', keyboard: TextInputType.emailAddress, autofill: const [AutofillHints.email], maxLength: 254, error: _fields['email']),
          gap,
          AppField(
            controller: _phone,
            label: 'Mobile number (optional)',
            hint: '0712 345 678',
            keyboard: TextInputType.phone,
            autofill: const [AutofillHints.telephoneNumber],
            maxLength: 20,
            error: _fields['phone'],
          ),
          gap,
          AppField(
            controller: _password,
            label: 'Password',
            password: true,
            autofill: const [AutofillHints.newPassword],
            helper: 'At least 10 characters, not only numbers.',
            action: TextInputAction.done,
            error: _fields['password'],
          ),
        ];
      case 2:
        return [
          Text('Where did you finish Form 4 / Year 10 and A-level / Year 12-13? Choose N/A if it does not apply.', style: Theme.of(context).textTheme.bodySmall),
          const SizedBox(height: 14),
          _schoolPicker('Form 4 / Year 10 school', _olevelSchool, (v) => setState(() => _olevelSchool = v), _fields['olevel_school']),
          gap,
          _yearPicker('Form 4 / Year 10, year finished', _olevelYear, (v) => setState(() => _olevelYear = v), _fields['olevel_year']),
          const SizedBox(height: 20),
          _schoolPicker('A-level / Year 12-13 school', _alevelSchool, (v) => setState(() => _alevelSchool = v), _fields['alevel_school']),
          gap,
          _yearPicker('A-level / Year 12-13, year finished', _alevelYear, (v) => setState(() => _alevelYear = v), _fields['alevel_year']),
        ];
      default:
        return [
          AppField(controller: _headline, label: 'Job title', capitalization: TextCapitalization.sentences, maxLength: 120, error: _fields['headline']),
          gap,
          AppField(controller: _workplace, label: 'Workplace', capitalization: TextCapitalization.words, maxLength: 120, error: _fields['workplace']),
          gap,
          _picker<int>(
            label: 'Field of work',
            value: _field,
            items: [for (final f in _fieldsOfWork) DropdownMenuItem(value: f['id'] as int, child: Text('${f['name']}', overflow: TextOverflow.ellipsis))],
            emptyLabel: 'Choose one',
            onChanged: (v) => setState(() => _field = v),
            error: _fields['field'],
          ),
          gap,
          _Pair(
            AppField(controller: _country, label: 'Country', capitalization: TextCapitalization.words, maxLength: 80, error: _fields['country']),
            AppField(controller: _city, label: 'City', capitalization: TextCapitalization.words, maxLength: 80, error: _fields['city']),
          ),
          const SizedBox(height: 8),
          _Check(value: _postsJobs, label: 'I will post jobs', onChanged: (v) => setState(() => _postsJobs = v)),
          _Check(value: _mentors, label: 'I will mentor', onChanged: (v) => setState(() => _mentors = v)),
          _Check(
            value: _terms,
            onChanged: (v) => setState(() => _terms = v),
            error: _fields['terms'],
            labelWidget: Wrap(
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                const Text('I agree to the '),
                _Link('terms', () => _open('terms_url')),
                const Text(' and '),
                _Link('privacy policy', () => _open('privacy_url')),
              ],
            ),
          ),
        ];
    }
  }

  Widget _schoolPicker(String label, int? value, ValueChanged<int?> onChanged, String? error) {
    return _picker<int>(
      label: label,
      value: value,
      items: [for (final s in _schools) DropdownMenuItem(value: s['id'] as int, child: Text('${s['name']}', overflow: TextOverflow.ellipsis))],
      emptyLabel: 'N/A',
      onChanged: onChanged,
      error: error,
    );
  }

  Widget _yearPicker(String label, int? value, ValueChanged<int?> onChanged, String? error) {
    return _picker<int>(
      label: label,
      value: value,
      items: [for (final y in _years) DropdownMenuItem(value: y, child: Text('$y'))],
      emptyLabel: 'N/A',
      onChanged: onChanged,
      error: error,
    );
  }

  Widget _picker<T>({
    required String label,
    required T? value,
    required List<DropdownMenuItem<T>> items,
    required String emptyLabel,
    required ValueChanged<T?> onChanged,
    String? error,
  }) {
    return DropdownButtonFormField<T?>(
      key: ValueKey('$label$value'),
      initialValue: value,
      isExpanded: true,
      decoration: InputDecoration(labelText: label, errorText: error),
      borderRadius: BorderRadius.circular(12),
      menuMaxHeight: 360,
      items: [DropdownMenuItem<T?>(value: null, child: Text(emptyLabel)), ...items],
      onChanged: onChanged,
    );
  }
}

class _StepBar extends StatelessWidget {
  const _StepBar({required this.step});

  final int step;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        for (var i = 1; i <= 3; i++) ...[
          Expanded(
            child: AnimatedContainer(
              duration: const Duration(milliseconds: 250),
              height: 4,
              decoration: BoxDecoration(color: i <= step ? Brand.maroon : Brand.line, borderRadius: BorderRadius.circular(4)),
            ),
          ),
          if (i < 3) const SizedBox(width: 6),
        ],
        const SizedBox(width: 10),
        Text('Step $step of 3', style: Theme.of(context).textTheme.bodySmall),
      ],
    );
  }
}

/// Two inputs side by side, stacked on narrow screens.
class _Pair extends StatelessWidget {
  const _Pair(this.a, this.b);

  final Widget a;
  final Widget b;

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(builder: (context, box) {
      if (box.maxWidth < 340) {
        return Column(children: [a, const SizedBox(height: 12), b]);
      }
      return Row(crossAxisAlignment: CrossAxisAlignment.start, children: [Expanded(child: a), const SizedBox(width: 12), Expanded(child: b)]);
    });
  }
}

class _PhotoPicker extends StatelessWidget {
  const _PhotoPicker({required this.path, required this.onPick, required this.onClear, this.error});

  final String? path;
  final VoidCallback onPick;
  final VoidCallback onClear;
  final String? error;

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        InkWell(
          onTap: onPick,
          customBorder: const CircleBorder(),
          child: Container(
            width: 84,
            height: 84,
            decoration: BoxDecoration(shape: BoxShape.circle, color: Colors.white, border: Border.all(color: Brand.line)),
            clipBehavior: Clip.antiAlias,
            child: path == null
                ? const Icon(Icons.add_a_photo_outlined, color: Brand.brass, size: 26)
                : Image.file(File(path!), fit: BoxFit.cover, cacheWidth: 300),
          ),
        ),
        const SizedBox(height: 4),
        TextButton(onPressed: path == null ? onPick : onClear, child: Text(path == null ? 'Add a photo (optional)' : 'Remove photo')),
        if (error != null) Text(error!, style: const TextStyle(color: Brand.red, fontSize: 12.5)),
      ],
    );
  }
}

class _Check extends StatelessWidget {
  const _Check({required this.value, required this.onChanged, this.label, this.labelWidget, this.error});

  final bool value;
  final ValueChanged<bool> onChanged;
  final String? label;
  final Widget? labelWidget;
  final String? error;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        InkWell(
          onTap: () => onChanged(!value),
          borderRadius: BorderRadius.circular(8),
          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: 2),
            child: Row(
              children: [
                Checkbox(value: value, onChanged: (v) => onChanged(v ?? false)),
                Expanded(child: labelWidget ?? Text(label ?? '')),
              ],
            ),
          ),
        ),
        if (error != null) Padding(padding: const EdgeInsets.only(left: 48), child: Text(error!, style: const TextStyle(color: Brand.red, fontSize: 12.5))),
      ],
    );
  }
}

class _Link extends StatelessWidget {
  const _Link(this.label, this.onTap);

  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: onTap,
      child: Text(label, style: const TextStyle(color: Brand.maroon, fontWeight: FontWeight.w600, decoration: TextDecoration.underline, decorationColor: Brand.maroon)),
    );
  }
}

class _JoinSkeleton extends StatelessWidget {
  const _JoinSkeleton();

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: Layout.page(context, top: 24, max: 460),
      child: const Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Skeleton(height: 4),
          SizedBox(height: 22),
          Skeleton(height: 22, width: 140),
          SizedBox(height: 22),
          Skeleton(height: 46),
          SizedBox(height: 12),
          Skeleton(height: 46),
          SizedBox(height: 12),
          Skeleton(height: 46),
        ],
      ),
    );
  }
}
