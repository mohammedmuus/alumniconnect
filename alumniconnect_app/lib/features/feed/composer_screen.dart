import 'dart:io';

import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import 'feed_widgets.dart';
import 'post_card.dart';

/// Writing a post or a question, with photos, mentions and who can see it.
/// The same post appears on the portal. With [editing], only the text changes.
class ComposerScreen extends StatefulWidget {
  const ComposerScreen({super.key, this.editing, this.startWithPhotos = false, this.question = false});

  final Map<String, dynamic>? editing;
  final bool startWithPhotos;
  final bool question;

  @override
  State<ComposerScreen> createState() => _ComposerScreenState();
}

class _ComposerScreenState extends State<ComposerScreen> {
  static const _maxPhotos = 10;
  static const _maxChars = 3000;

  late final MentionController _text = MentionController(text: _startText());
  late String _kind = widget.question ? 'question' : 'post';
  String _audience = 'all';
  final List<XFile> _photos = [];
  String? _error;

  bool get _editing => widget.editing != null;

  String _startText() {
    final body = (widget.editing?['body'] as Map?)?.cast<String, dynamic>();
    return '${body?['text'] ?? ''}';
  }

  @override
  void initState() {
    super.initState();
    if (_editing) {
      _audience = '${widget.editing!['audience'] ?? 'all'}';
      _text.seed((widget.editing!['body'] as Map?)?['mentions'] as List?);
    }
    if (widget.startWithPhotos) WidgetsBinding.instance.addPostFrameCallback((_) => _pick());
  }

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  static bool _isVideo(XFile f) {
    final name = f.path.toLowerCase();
    return name.endsWith('.mp4') || name.endsWith('.mov') || name.endsWith('.m4v');
  }

  /// Asks where the photo or video comes from: the camera now, or the gallery.
  Future<void> _pick() async {
    final left = _maxPhotos - _photos.length;
    if (left <= 0) return;
    final choice = await showModalBottomSheet<String>(
      context: context,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(22))),
      builder: (context) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 10),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              ListTile(leading: const Icon(Icons.photo_camera_outlined), title: const Text('Take a photo'), onTap: () => Navigator.pop(context, 'photo')),
              ListTile(leading: const Icon(Icons.videocam_outlined), title: const Text('Record a video'), onTap: () => Navigator.pop(context, 'video')),
              ListTile(
                leading: const Icon(Icons.photo_library_outlined),
                title: const Text('Choose from gallery'),
                onTap: () => Navigator.pop(context, 'gallery'),
              ),
            ],
          ),
        ),
      ),
    );
    if (choice == null || !mounted) return;
    try {
      final picker = ImagePicker();
      final List<XFile> files;
      switch (choice) {
        case 'photo':
          final shot = await picker.pickImage(source: ImageSource.camera, maxWidth: 2000, maxHeight: 2000, imageQuality: 85);
          files = shot == null ? const [] : [shot];
        case 'video':
          final clip = await picker.pickVideo(source: ImageSource.camera, maxDuration: const Duration(minutes: 2));
          files = clip == null ? const [] : [clip];
        default:
          if (left >= 2) {
            files = await picker.pickMultipleMedia(maxWidth: 2000, maxHeight: 2000, imageQuality: 85, limit: left);
          } else {
            final one = await picker.pickMedia(maxWidth: 2000, maxHeight: 2000, imageQuality: 85);
            files = one == null ? const [] : [one];
          }
      }
      if (files.isNotEmpty && mounted) setState(() => _photos.addAll(files.take(left)));
    } catch (_) {
      if (mounted) {
        toast(
          context,
          choice == 'gallery' ? 'Could not open your photos and videos. Check the app permissions.' : 'Could not open the camera. Check the app permissions.',
        );
      }
    }
  }

  Future<void> _send({bool draft = false}) async {
    final body = _text.forServer;
    if (body.isEmpty && _photos.isEmpty && !_editing) {
      setState(() => _error = 'Write something or add a photo.');
      return;
    }
    if (body.length > _maxChars) {
      setState(() => _error = 'Posts can be up to $_maxChars characters.');
      return;
    }
    setState(() => _error = null);
    final api = SessionScope.read(context).api;
    try {
      final Map<String, dynamic> data;
      if (_editing) {
        data = await api.post('/posts/${widget.editing!['id']}/', body: {'body': body});
      } else {
        final fields = {'body': body, 'kind': _kind, 'audience': _audience, 'action': draft ? 'draft' : 'publish'};
        data = _photos.isEmpty
            ? await api.post('/posts/', body: fields)
            : await api.multipart('/posts/', fields, [for (final p in _photos) Upload('files', p.path)]);
      }
      if (!mounted) return;
      toast(context, '${data['message'] ?? ''}');
      Navigator.of(context).pop(Map<String, dynamic>.from(data['post'] as Map));
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _chooseAudience() async {
    final choice = await showModalBottomSheet<String>(
      context: context,
      backgroundColor: Colors.transparent,
      builder: (context) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Glass(
            tint: .82,
            padding: const EdgeInsets.symmetric(vertical: 8),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Padding(
                  padding: EdgeInsets.fromLTRB(18, 8, 18, 6),
                  child: Align(
                    alignment: Alignment.centerLeft,
                    child: Text('Who can see this post', style: TextStyle(fontWeight: FontWeight.w600)),
                  ),
                ),
                for (final e in audienceLabels.entries)
                  ListTile(
                    leading: Icon(audienceIcons[e.key], size: 20, color: Brand.maroon),
                    title: Text(e.value),
                    trailing: e.key == _audience ? const Icon(Icons.check_rounded, color: Brand.maroon, size: 20) : null,
                    onTap: () => Navigator.pop(context, e.key),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
    if (choice != null && mounted) setState(() => _audience = choice);
  }

  @override
  Widget build(BuildContext context) {
    final user = SessionScope.of(context).user;
    final tt = Theme.of(context).textTheme;
    return GlassScaffold(
      title: _editing ? 'Edit post' : (_kind == 'question' ? 'Ask your network' : 'New post'),
      body: SafeArea(
        top: false,
        child: Column(
          children: [
            Expanded(
              child: ListView(
                padding: Layout.page(context, top: 14),
                children: [
                  Glass(
                    padding: const EdgeInsets.fromLTRB(14, 14, 14, 10),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Row(
                          children: [
                            Avatar(photo: '${user['photo'] ?? ''}', initials: '${user['initials'] ?? ''}', size: 42),
                            const SizedBox(width: 10),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text('${user['name'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis, style: tt.titleSmall),
                                  if (!_editing)
                                    GestureDetector(
                                      onTap: _chooseAudience,
                                      child: Container(
                                        margin: const EdgeInsets.only(top: 3),
                                        padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 3),
                                        decoration: BoxDecoration(
                                          border: Border.all(color: Brand.line),
                                          borderRadius: BorderRadius.circular(20),
                                          color: Colors.white.withValues(alpha: .7),
                                        ),
                                        child: Row(
                                          mainAxisSize: MainAxisSize.min,
                                          children: [
                                            Icon(audienceIcons[_audience], size: 13, color: Brand.maroon),
                                            const SizedBox(width: 5),
                                            Text(audienceLabels[_audience]!, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                                            const Icon(Icons.expand_more_rounded, size: 16, color: Brand.muted),
                                          ],
                                        ),
                                      ),
                                    ),
                                ],
                              ),
                            ),
                          ],
                        ),
                        if (!_editing) ...[
                          const SizedBox(height: 12),
                          SegmentedButton<String>(
                            showSelectedIcon: false,
                            style: SegmentedButton.styleFrom(
                              selectedBackgroundColor: Brand.maroon,
                              selectedForegroundColor: Colors.white,
                              backgroundColor: Colors.white.withValues(alpha: .7),
                              side: const BorderSide(color: Brand.line),
                              textStyle: const TextStyle(fontFamily: 'Bricolage', fontWeight: FontWeight.w600, fontSize: 13),
                            ),
                            segments: const [
                              ButtonSegment(value: 'post', label: Text('Post')),
                              ButtonSegment(value: 'question', label: Text('Question')),
                            ],
                            selected: {_kind},
                            onSelectionChanged: (s) => setState(() => _kind = s.first),
                          ),
                        ],
                        const SizedBox(height: 10),
                        if (_error != null) ...[Notice(_error!), const SizedBox(height: 10)],
                        TextField(
                          controller: _text,
                          autofocus: !widget.startWithPhotos,
                          minLines: 5,
                          maxLines: 14,
                          maxLength: _maxChars,
                          textCapitalization: TextCapitalization.sentences,
                          keyboardType: TextInputType.multiline,
                          decoration: InputDecoration(
                            hintText: _kind == 'question'
                                ? 'What would you like to ask your classmates?'
                                : 'Share news with your classmates. Type @ to mention someone.',
                            border: InputBorder.none,
                            enabledBorder: InputBorder.none,
                            focusedBorder: InputBorder.none,
                            filled: false,
                            contentPadding: EdgeInsets.zero,
                          ),
                        ),
                        MentionSuggestions(controller: _text),
                      ],
                    ),
                  ),
                  if (_photos.isNotEmpty) ...[
                    const SizedBox(height: 12),
                    LayoutBuilder(
                      builder: (context, box) {
                        const gap = 8.0;
                        final size = (box.maxWidth - gap * 2) / 3;
                        return Wrap(
                          spacing: gap,
                          runSpacing: gap,
                          children: [
                            for (var i = 0; i < _photos.length; i++)
                              SizedBox(
                                width: size,
                                height: size,
                                child: ClipRRect(
                                  borderRadius: BorderRadius.circular(14),
                                  child: Stack(
                                    fit: StackFit.expand,
                                    children: [
                                      if (_isVideo(_photos[i]))
                                        const ColoredBox(
                                          color: Color(0xFF1C1718),
                                          child: Center(child: Icon(Icons.play_circle_outline_rounded, color: Colors.white, size: 34)),
                                        )
                                      else
                                        Image.file(File(_photos[i].path), fit: BoxFit.cover, cacheWidth: 360),
                                      Positioned(
                                        right: 4,
                                        top: 4,
                                        child: GestureDetector(
                                          onTap: () => setState(() => _photos.removeAt(i)),
                                          child: Container(
                                            padding: const EdgeInsets.all(4),
                                            decoration: BoxDecoration(color: Brand.deep.withValues(alpha: .6), shape: BoxShape.circle),
                                            child: const Icon(Icons.close_rounded, size: 14, color: Colors.white),
                                          ),
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                              ),
                          ],
                        );
                      },
                    ),
                  ],
                ],
              ),
            ),
            Glass(
              radius: 0,
              shadow: false,
              tint: .6,
              padding: EdgeInsets.fromLTRB(14, 10, 14, 10 + MediaQuery.paddingOf(context).bottom),
              child: Row(
                children: [
                  if (!_editing)
                    IconButton(
                      onPressed: _photos.length >= _maxPhotos ? null : _pick,
                      tooltip: 'Add photos or videos',
                      icon: const Icon(Icons.photo_library_outlined, color: Brand.maroon),
                    ),
                  const Spacer(),
                  if (!_editing) ...[BusyButton(label: 'Save draft', outlined: true, onPressed: () => _send(draft: true)), const SizedBox(width: 10)],
                  BusyButton(label: _editing ? 'Save' : 'Post', onPressed: () => _send()),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
