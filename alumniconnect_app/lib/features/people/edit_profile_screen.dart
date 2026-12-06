import 'dart:io';

import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';

/// Editing the profile: photo, cover, name, work, where you live and the
/// about text. The same fields as the portal's Edit profile.
class EditProfileScreen extends StatefulWidget {
  const EditProfileScreen({super.key, required this.profile});

  final Map<String, dynamic> profile;

  @override
  State<EditProfileScreen> createState() => _EditProfileScreenState();
}

class _EditProfileScreenState extends State<EditProfileScreen> {
  late final _first = TextEditingController(text: _v('first_name'));
  late final _last = TextEditingController(text: _v('last_name'));
  late final _phone = TextEditingController(text: _v('phone'));
  late final _headline = TextEditingController(text: _v('headline'));
  late final _workplace = TextEditingController(text: _v('workplace'));
  late final _city = TextEditingController(text: _v('city'));
  late final _country = TextEditingController(text: _v('country').isEmpty ? 'Tanzania' : _v('country'));
  late final _bio = TextEditingController(text: _v('bio'));
  late int? _field = widget.profile['field_id'] as int?;
  List<Map<String, dynamic>> _fields = const [];
  String? _photo;
  String? _cover;
  String? _error;
  Map<String, String> _errors = const {};

  String _v(String key) => '${widget.profile[key] ?? ''}';

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      try {
        final data = await SessionScope.read(context).api.get('/choices/', auth: false);
        if (mounted) setState(() => _fields = List<Map<String, dynamic>>.from((data['fields'] as List?) ?? const []));
      } on ApiError {
        // The field list is optional; the rest of the form still saves.
      }
    });
  }

  @override
  void dispose() {
    for (final c in [_first, _last, _phone, _headline, _workplace, _city, _country, _bio]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _pick({required bool cover}) async {
    try {
      final file = await ImagePicker().pickImage(
        source: ImageSource.gallery,
        maxWidth: cover ? 2000 : 1200,
        maxHeight: cover ? 1200 : 1200,
        imageQuality: 85,
      );
      if (file == null || !mounted) return;
      setState(() {
        if (cover) {
          _cover = file.path;
        } else {
          _photo = file.path;
        }
      });
    } catch (_) {
      if (mounted) toast(context, 'Could not open your photos. Check the app permissions.');
    }
  }

  Future<void> _save() async {
    setState(() {
      _error = null;
      _errors = const {};
    });
    final session = SessionScope.read(context);
    final fields = <String, dynamic>{
      'first_name': _first.text.trim(),
      'last_name': _last.text.trim(),
      'phone': _phone.text.trim(),
      'headline': _headline.text.trim(),
      'workplace': _workplace.text.trim(),
      'field': _field ?? '',
      'city': _city.text.trim(),
      'country': _country.text.trim(),
      'bio': _bio.text.trim(),
    };
    try {
      final files = [if (_photo != null) Upload('photo', _photo!), if (_cover != null) Upload('cover', _cover!)];
      final data = files.isEmpty ? await session.api.post('/me/', body: fields) : await session.api.multipart('/me/', fields, files);
      final p = Map<String, dynamic>.from(data['profile'] as Map);
      await session.updateUser({
        'name': p['name'], 'first_name': p['first_name'], 'photo': p['photo'], 'initials': p['initials'],
        'headline': p['headline'], 'city': p['city'], 'class_label': p['class_label'],
      });
      if (!mounted) return;
      toast(context, '${data['message'] ?? 'Your profile is saved.'}');
      Navigator.of(context).pop(true);
    } on ApiError catch (e) {
      if (mounted) {
        setState(() {
          _error = e.message;
          _errors = e.fields;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    const gap = SizedBox(height: 12);
    final coverUrl = '${widget.profile['cover'] ?? ''}';
    final photoUrl = '${widget.profile['photo'] ?? ''}';
    return GlassScaffold(
      title: 'Edit profile',
      body: ListView(
        keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
        padding: Layout.page(context, top: 14, max: 560),
        children: [
          Glass(
            padding: EdgeInsets.zero,
            child: Column(
              children: [
                GestureDetector(
                  onTap: () => _pick(cover: true),
                  child: SizedBox(
                    height: 130,
                    width: double.infinity,
                    child: Stack(
                      fit: StackFit.expand,
                      children: [
                        if (_cover != null)
                          Image.file(File(_cover!), fit: BoxFit.cover, cacheWidth: (MediaQuery.sizeOf(context).width * MediaQuery.devicePixelRatioOf(context)).round())
                        else if (coverUrl.isNotEmpty)
                          Image.network(coverUrl, fit: BoxFit.cover, cacheWidth: (MediaQuery.sizeOf(context).width * MediaQuery.devicePixelRatioOf(context)).round())
                        else
                          const DecoratedBox(decoration: BoxDecoration(gradient: LinearGradient(colors: [Brand.maroon, Brand.deep]))),
                        Center(
                          child: Glass(
                            dark: true,
                            shadow: false,
                            radius: 20,
                            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                            child: const Row(mainAxisSize: MainAxisSize.min, children: [
                              Icon(Icons.photo_camera_outlined, color: Colors.white, size: 17),
                              SizedBox(width: 6),
                              Text('Change cover', style: TextStyle(color: Colors.white, fontWeight: FontWeight.w600, fontSize: 13)),
                            ]),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
                Padding(
                  padding: const EdgeInsets.all(14),
                  child: Row(
                    children: [
                      GestureDetector(
                        onTap: () => _pick(cover: false),
                        child: Stack(
                          children: [
                            ClipOval(
                              child: SizedBox(
                                width: 72,
                                height: 72,
                                child: _photo != null
                                    ? Image.file(File(_photo!), fit: BoxFit.cover)
                                    : Avatar(photo: photoUrl, initials: '${widget.profile['initials'] ?? ''}', size: 72),
                              ),
                            ),
                            Positioned(
                              right: 0,
                              bottom: 0,
                              child: Container(
                                padding: const EdgeInsets.all(5),
                                decoration: BoxDecoration(color: Brand.maroon, shape: BoxShape.circle, border: Border.all(color: Colors.white, width: 2)),
                                child: const Icon(Icons.edit_rounded, size: 13, color: Colors.white),
                              ),
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(width: 14),
                      Expanded(child: Text('Tap your photo or the cover to change them.', style: Theme.of(context).textTheme.bodySmall)),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),
          Glass(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (_error != null) ...[Notice(_error!), gap],
                AppField(controller: _first, label: 'First name', capitalization: TextCapitalization.words, maxLength: 60, error: _errors['first_name']),
                gap,
                AppField(controller: _last, label: 'Last name', capitalization: TextCapitalization.words, maxLength: 60, error: _errors['last_name']),
                gap,
                AppField(controller: _phone, label: 'Mobile number (optional)', keyboard: TextInputType.phone, maxLength: 20, error: _errors['phone']),
                gap,
                AppField(controller: _headline, label: 'Job title', capitalization: TextCapitalization.sentences, maxLength: 120, error: _errors['headline']),
                gap,
                AppField(controller: _workplace, label: 'Workplace', capitalization: TextCapitalization.words, maxLength: 120, error: _errors['workplace']),
                gap,
                DropdownButtonFormField<int?>(
                  key: ValueKey('field${_fields.length}$_field'),
                  initialValue: _fields.any((f) => f['id'] == _field) ? _field : null,
                  isExpanded: true,
                  decoration: InputDecoration(labelText: 'Field of work', errorText: _errors['field']),
                  borderRadius: BorderRadius.circular(12),
                  menuMaxHeight: 360,
                  items: [
                    const DropdownMenuItem<int?>(value: null, child: Text('Choose one')),
                    for (final f in _fields) DropdownMenuItem<int?>(value: f['id'] as int, child: Text('${f['name']}', overflow: TextOverflow.ellipsis)),
                  ],
                  onChanged: (v) => setState(() => _field = v),
                ),
                gap,
                AppField(controller: _city, label: 'City', capitalization: TextCapitalization.words, maxLength: 80, error: _errors['city']),
                gap,
                AppField(controller: _country, label: 'Country', capitalization: TextCapitalization.words, maxLength: 80, error: _errors['country']),
                gap,
                TextField(
                  controller: _bio,
                  minLines: 4,
                  maxLines: 10,
                  maxLength: 600,
                  textCapitalization: TextCapitalization.sentences,
                  decoration: InputDecoration(labelText: 'About', alignLabelWithHint: true, hintText: 'A few lines about you, your work and what you are open to.', errorText: _errors['bio']),
                ),
                const SizedBox(height: 8),
                BusyButton(label: 'Save profile', onPressed: _save),
              ],
            ),
          ),
          SizedBox(height: MediaQuery.paddingOf(context).bottom + 20),
        ],
      ),
    );
  }
}
